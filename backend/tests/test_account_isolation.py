"""HTTP regressions for anonymous, account-owned and workspace-scoped investigations."""

from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

from app.core.config import Settings
from app.db.models import AccessAudit, Analysis, Base, LoginSession
from app.db.session import dispose_engine, get_engine, session_scope
from app.dependencies.access import cookie_name
from app.dependencies.services import get_geolocation_service, get_nlp_service
from app.main import create_app
from app.repositories import AnalysisRepository
from fastapi.testclient import TestClient
from sqlalchemy import select

from shared.contracts.enums import InputType, ModuleStatus
from shared.contracts.geolocation import GeolocationResult
from shared.contracts.nlp import NLPResult


def _setup(tmp_path: Path, *, require_auth: bool = False):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{(tmp_path / 'access.sqlite').as_posix()}",
        media_storage_dir=str(tmp_path),
        require_auth=require_auth,
        auth_registration_enabled=True,
        verification_allow_live=False,
        geocoder_allow_live=False,
        verify_model_checksums_on_startup=False,
    )
    Base.metadata.create_all(get_engine(settings))
    app = create_app(settings)
    app.dependency_overrides[get_nlp_service] = lambda: SimpleNamespace(
        analyze=lambda **_: NLPResult(status=ModuleStatus.UNAVAILABLE_MODEL)
    )
    app.dependency_overrides[get_geolocation_service] = lambda: SimpleNamespace(
        analyze=lambda **_: GeolocationResult(status=ModuleStatus.MISSING_RESULTS)
    )
    return app, settings


def _register(client: TestClient, name: str):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{name}@example.org",
            "password": "A lengthy unique password",
            "workspace": {"name": name},
        },
    )
    assert response.status_code == 201, response.text
    assert "httponly" in response.headers["set-cookie"].lower()
    return response.json()


def _analyze(client: TestClient, headers: dict[str, str] | None = None):
    response = client.post(
        "/api/v1/analyze/text",
        headers=headers,
        json={
            "text": (
                "Officials released a maintenance timetable for the central water district "
                "and additional storage facilities early this morning."
            )
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_authenticated_workspaces_recheck_membership_and_isolate_reports(tmp_path: Path) -> None:
    app, settings = _setup(tmp_path, require_auth=True)
    try:
        with TestClient(app) as one, TestClient(app) as two, TestClient(app) as visitor:
            assert visitor.get("/api/v1/analyses").status_code == 401
            assert (
                visitor.post("/api/v1/verify", json={"claim": "A relevant claim."}).status_code
                == 401
            )
            first = _register(one, "first")
            second = _register(two, "second")
            workspace = first["workspaces"][0]["id"]
            scope = {"X-Workspace-ID": workspace}
            analysis = _analyze(one, scope)
            report_id = analysis["analysis_id"]
            report_path = f"/api/v1/analyses/{report_id}"
            png_path = tmp_path / "ela" / f"{report_id}.png"
            png_path.parent.mkdir()
            png_path.write_bytes(b"\x89PNG\r\n\x1a\n")

            assert one.get(report_path, headers=scope).status_code == 200
            assert (
                one.get(f"/media/ela/{report_id}.png", params={"workspace": workspace}).status_code
                == 200
            )
            assert two.get(report_path).status_code == 404
            assert two.get(f"/media/ela/{report_id}.png").status_code == 404
            assert two.delete(report_path).status_code == 404
            assert two.get("/api/v1/analyses", headers=scope).status_code == 404

            target = f"/api/v1/workspaces/{workspace}/members"
            member = {"account_id": second["account_id"], "role": "viewer"}
            assert one.put(target, json=member).status_code == 200
            assert two.get("/api/v1/analyses", headers=scope).json()["total"] == 0
            assert two.delete(report_path, headers=scope).status_code == 403
            assert two.put(target, json=member).status_code == 403
            assert one.put(target, json={**member, "role": "analyst"}).status_code == 200
            second_analysis = _analyze(two, scope)
            assert second_analysis["analysis_id"] != report_id
            assert (
                one.get(
                    f"/api/v1/analyses/{second_analysis['analysis_id']}", headers=scope
                ).status_code
                == 404
            )
            assert one.delete(f"{target}/{second['account_id']}").status_code == 204
            assert two.get("/api/v1/analyses", headers=scope).status_code == 404

            stale_token = one.cookies.get(cookie_name(settings, "session"))
            assert one.post("/api/v1/auth/logout").status_code == 204
            assert (
                visitor.get(
                    report_path, cookies={cookie_name(settings, "session"): stale_token}
                ).status_code
                == 401
            )
            with session_scope(settings) as db:
                statements = set(db.scalars(select(AccessAudit.action)))
                assert {
                    "membership.viewer",
                    "membership.analyst",
                    "membership.removed",
                    "session.revoked",
                } <= statements
                assert all(len(key) == 64 for key in db.scalars(select(LoginSession.token_hash)))
    finally:
        dispose_engine()


def test_optional_anonymous_access_never_reveals_legacy_or_private_data(tmp_path: Path) -> None:
    app, settings = _setup(tmp_path)
    with session_scope(settings) as db:
        legacy = AnalysisRepository(db).create(input_type=InputType.TEXT, analysis_id=uuid4())
        legacy_id = legacy.id
    try:
        with TestClient(app) as one, TestClient(app) as two:
            anonymous = _analyze(one)
            path = f"/api/v1/analyses/{anonymous['analysis_id']}"
            assert one.get(path).status_code == 200
            assert two.get(path).status_code == 404
            assert two.get(f"/api/v1/analyses/{legacy_id}").status_code == 404
            assert two.get("/api/v1/analyses").json()["total"] == 0
            assert (
                one.delete(path, headers={"Origin": "https://untrusted.example"}).status_code == 403
            )
            account = _register(one, "private")
            private = _analyze(one)
            private_path = f"/api/v1/analyses/{private['analysis_id']}"
            assert one.get(path).status_code == 404
            assert two.delete(private_path).status_code == 404
            assert one.delete(private_path).status_code == 204
            with session_scope(settings) as db:
                assert db.get(Analysis, legacy_id).access_scope is None
                assert (
                    db.scalar(
                        select(AccessAudit).where(
                            AccessAudit.action == "analysis.deleted",
                            AccessAudit.actor_id == UUID(account["account_id"]),
                        )
                    )
                    is not None
                )
    finally:
        dispose_engine()
