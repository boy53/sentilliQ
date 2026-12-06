"""Tests for deploy-time and startup model delivery and SHA-256 verification."""

from __future__ import annotations

import shutil
import sys
import tarfile
import types
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from app.core.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient

from ai.base.fetch import (
    ModelChecksumError,
    ModelDeliveryError,
    ensure_registered_models,
    verify_present_models,
)
from ai.base.fetch import (
    main as fetch_main,
)
from ai.base.registry import ModelRegistry, RegistryEntry, register_model, sha256_file
from ai.nlp.models.errors import ModelIntegrityError
from ai.nlp.models.loader import load_from_registry


class _QuietHTTPHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


def _write_fake_hf_artifact_dir(
    directory: Path, weights_bytes: bytes = b"valid-weights-v1"
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    weights = directory / "model.safetensors"
    weights.write_bytes(weights_bytes)
    (directory / "config.json").write_text('{"model_type": "deberta-v2"}', encoding="utf-8")
    (directory / "model_card.json").write_text(
        """{
  "model_id": "deberta-v3-small-liar-binary",
  "version": "1.0.0",
  "task": "credibility",
  "base_model": "microsoft/deberta-v3-small",
  "labels": ["reliable", "fake"],
  "label_polarity": {"reliable": "reliable", "fake": "fake"},
  "label_slant": null,
  "biased_label": null,
  "max_length": 128,
  "temperature": 1.0,
  "calibrated": true,
  "is_baseline": false,
  "training_datasets": ["LIAR"],
  "dataset_label_scheme": "LIAR_BINARY",
  "license": "MIT",
  "source_url": null,
  "source_revision": null,
  "preprocessing_version": "1.0.0",
  "created_at": "2026-11-30T00:00:00Z",
  "metrics_files": []
}""",
        encoding="utf-8",
    )
    return weights


def _register_nlp_entry(registry_path: Path, expected_sha: str) -> None:
    register_model(
        registry_path,
        "nlp_credibility",
        RegistryEntry(
            model_id="deberta-v3-small-liar-binary",
            version="1.0.0",
            task="credibility",
            runtime="pytorch",
            path="nlp/deberta-v3-small-liar-binary",
            weights_sha256=expected_sha,
            base_model="microsoft/deberta-v3-small",
            is_baseline=False,
            calibrated=True,
        ),
    )


def test_signed_url_archive_downloads_verifies_and_rejects_tampering(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Signed HTTPS archive downloads, passes SHA-256 verification, and rejects tampering."""
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    serve_dir = tmp_path / "serve"
    src_model_dir = tmp_path / "src_artifact"
    weights = _write_fake_hf_artifact_dir(src_model_dir, b"deberta-v1-exact-weights-payload")
    expected_sha = sha256_file(weights)

    serve_dir.mkdir(parents=True, exist_ok=True)
    archive_path = serve_dir / "deberta-v3-small.tar.gz"
    with tarfile.open(archive_path, "w:gz") as tf:
        for item in src_model_dir.iterdir():
            tf.add(item, arcname=f"deberta-v3-small-liar-binary/{item.name}")

    tampered_archive = serve_dir / "tampered.tar.gz"
    tampered_dir = tmp_path / "tampered_artifact"
    _write_fake_hf_artifact_dir(tampered_dir, b"corrupted-or-tampered-weights")
    with tarfile.open(tampered_archive, "w:gz") as tf:
        for item in tampered_dir.iterdir():
            tf.add(item, arcname=item.name)

    handler = partial(_QuietHTTPHandler, directory=str(serve_dir))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        registry_path = tmp_path / "model_artifacts" / "registry.yaml"
        _register_nlp_entry(registry_path, expected_sha)

        # Bad/tampered archive URL must fail checksum verification without activating weights.
        bad_url = f"http://127.0.0.1:{port}/tampered.tar.gz?sig=tampered"
        with pytest.raises(ModelChecksumError, match="SHA-256 mismatch"):
            ensure_registered_models(
                registry_path,
                weights_url=bad_url,
                strict=True,
                include_vision=False,
            )
        target_weights = (
            tmp_path
            / "model_artifacts"
            / "nlp"
            / "deberta-v3-small-liar-binary"
            / "model.safetensors"
        )
        assert not target_weights.exists()

        # Valid signed archive downloads cleanly with zero Drive dependency.
        good_url = f"http://127.0.0.1:{port}/deberta-v3-small.tar.gz?sig=valid"
        exit_code = fetch_main(
            [
                "--registry",
                str(registry_path),
                "--weights-url",
                good_url,
                "--strict",
                "--skip-vision",
            ]
        )
        assert exit_code == 0
        assert target_weights.is_file()
        assert sha256_file(target_weights) == expected_sha

        # Startup check passes on valid weights, and fails fast if tampered after deploy.
        app_settings = Settings(
            _env_file=None,
            app_env="test",
            model_registry_path=str(registry_path),
            verify_model_checksums_on_startup=True,
            warmup_on_startup=False,
        )
        with TestClient(create_app(app_settings)):
            pass

        target_weights.write_bytes(b"post-deploy-tamper")
        with pytest.raises(ModelChecksumError, match="SHA-256 mismatch"):
            verify_present_models(ModelRegistry.load(registry_path))

        with pytest.raises(ModelChecksumError, match="SHA-256 mismatch"):
            with TestClient(create_app(app_settings)):
                pass

        from ai.nlp.config import NLPConfig

        with pytest.raises(ModelIntegrityError, match="SHA-256 verification failed"):
            load_from_registry(
                ModelRegistry.load(registry_path),
                "nlp_credibility",
                NLPConfig(registry_path=registry_path),
            )
    finally:
        server.shutdown()
        server.server_close()


def test_hf_private_repo_delivery_and_drive_url_rejection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Private Hugging Face Hub repos authenticate with HF_TOKEN; Drive links are rejected."""
    src_model_dir = tmp_path / "hf_source"
    weights = _write_fake_hf_artifact_dir(src_model_dir, b"hf-private-weights-bytes")
    expected_sha = sha256_file(weights)

    registry_path = tmp_path / "model_artifacts" / "registry.yaml"
    _register_nlp_entry(registry_path, expected_sha)

    with pytest.raises(ModelDeliveryError, match="Google Drive links are not supported"):
        ensure_registered_models(
            registry_path,
            weights_url="https://drive.google.com/uc?id=fake",
            strict=True,
            include_vision=False,
        )

    captured_calls: list[dict[str, object]] = []

    def _fake_snapshot_download(
        *,
        repo_id: str,
        local_dir: str,
        token: str | None = None,
    ) -> str:
        captured_calls.append({"repo_id": repo_id, "local_dir": local_dir, "token": token})
        dest = Path(local_dir)
        dest.mkdir(parents=True, exist_ok=True)
        for item in src_model_dir.iterdir():
            shutil.copy2(item, dest / item.name)
        return str(dest)

    fake_hf_mod = types.SimpleNamespace(snapshot_download=_fake_snapshot_download)
    monkeypatch.setitem(sys.modules, "huggingface_hub", fake_hf_mod)

    outcomes = ensure_registered_models(
        registry_path,
        hf_repo_id="boy53/sentilliq-deberta-private",
        hf_token="hf_secret_test_token",
        strict=True,
        include_vision=False,
    )
    assert len(outcomes) == 1
    assert outcomes[0].status == "downloaded"
    assert outcomes[0].sha256 == expected_sha
    assert captured_calls[0]["repo_id"] == "boy53/sentilliq-deberta-private"
    assert captured_calls[0]["token"] == "hf_secret_test_token"


def test_repo_registered_vision_weights_match_registry_sha256() -> None:
    """All locally present registered vision artifacts pass registry SHA-256 verification."""
    repo_root = Path(__file__).resolve().parents[2]
    registry = ModelRegistry.load(repo_root / "model_artifacts" / "registry.yaml")
    verified = verify_present_models(registry, require_all=False)
    present_vision = [role for role in verified if role.startswith("vision_")]
    if not present_vision:
        pytest.skip("Vision artifacts are gitignored and not downloaded in this checkout.")
    for role in ("vision_face_detector", "vision_deepfake", "vision_manipulation"):
        assert role in verified
