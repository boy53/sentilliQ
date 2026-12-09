"""Create a verified operator-provisioned account with an initial workspace."""

import sys
from argparse import ArgumentParser
from getpass import getpass
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "backend"), str(root)]

from app.core.dependencies import get_settings  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.services.accounts import Credentials, WorkspaceCreate, create_account, create_workspace  # noqa: E402


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("workspace")
    values = parser.parse_args()
    password = getpass("Initial password: ")
    if password != getpass("Confirm password: "):
        parser.error("The passwords did not match.")
    credentials = Credentials(email=values.email, password=password)
    workspace_name = WorkspaceCreate(name=values.workspace)
    with session_scope(get_settings()) as db:
        account = create_account(db, credentials)
        workspace = create_workspace(db, account.id, workspace_name.name)
    print(f"Account and workspace created. Workspace ID: {workspace.id}")


if __name__ == "__main__":
    main()
