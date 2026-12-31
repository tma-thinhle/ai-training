"""Local lab access registry. Store token hashes, re-read grants on every check."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import secrets

from pydantic import Field

from week5.jira.models import ProjectKey, StrictModel

REGISTRY_PATH = Path(__file__).resolve().parent / ".secrets" / "tokens.json"


class TokenRecord(StrictModel):
    token_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    user_id: str = Field(min_length=1, max_length=100)
    projects: list[ProjectKey] = Field(min_length=1)


class Registry(StrictModel):
    tokens: list[TokenRecord]


def load_registry() -> Registry:
    # No implicit identities, projects or default credentials.
    if not REGISTRY_PATH.exists():
        return Registry(tokens=[])
    return Registry.model_validate_json(REGISTRY_PATH.read_text(encoding="utf-8"))


def verify_token(token: str) -> str:
    if not isinstance(token, str) or not 32 <= len(token) <= 256:
        raise PermissionError("Invalid or inactive token.")
    digest = sha256(token.encode()).hexdigest()
    matches = [row for row in load_registry().tokens
               if secrets.compare_digest(row.token_sha256, digest)]
    if len(matches) != 1:
        raise PermissionError("Invalid or inactive token.")
    return matches[0].user_id


def allowed_projects(user_id: str) -> list[str]:
    return sorted({project for row in load_registry().tokens if row.user_id == user_id
                   for project in row.projects})


def require_project_access(user_id: str, project_id: str) -> None:
    if project_id not in allowed_projects(user_id):
        raise PermissionError("Project access denied.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "revoke"))
    parser.add_argument("--user", required=True)
    parser.add_argument("--project", action="append", default=[])
    args = parser.parse_args(argv)
    registry = load_registry()
    token = None
    if args.action == "create":
        if not args.project:
            parser.error("create requires at least one --project")
        token = secrets.token_urlsafe(32)
        registry.tokens.append(TokenRecord(token_sha256=sha256(token.encode()).hexdigest(),
                                           user_id=args.user, projects=args.project))
    else:
        registry.tokens = [row for row in registry.tokens if row.user_id != args.user]
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = REGISTRY_PATH.with_suffix(".tmp")
    temporary.write_text(registry.model_dump_json(indent=2) + "\n", encoding="utf-8")
    temporary.replace(REGISTRY_PATH)
    if token:
        print(token)  # Intentional one-time output to the operator; never logged by the API.
    else:
        print("User tokens revoked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
