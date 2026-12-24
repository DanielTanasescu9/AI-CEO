"""One-shot first owner provisioning, without opening public registration.

The API and this private operator command use the same transaction. On a fresh
PostgreSQL database, the table lock serializes even concurrent first-owner
requests from distinct processes. SQLite uses an immediate write transaction
for local fixtures only. No account or password is embedded in the installation.
"""
from __future__ import annotations

from getpass import getpass
import sys

from pydantic import BaseModel, ConfigDict, EmailStr, Field, ValidationError, field_validator
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .config import Settings
from .db import connect
from .modelhub import ensure_policy
from .models import Agent, Membership, User, Workspace
from .security import ph


class OwnerInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    workspace_name: str = Field(min_length=2, max_length=120)

    @field_validator('workspace_name', mode='before')
    @classmethod
    def strip_company_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class OwnerExists(ValueError):
    pass


def create_first_owner(db: Session, owner: OwnerInput) -> User:
    """Must be called in a fresh session; caller commits or rolls back.

    The lock and existence check must be in the same transaction as creation.
    No account is issued if any user already exists, including an invited user.
    """
    dialect = db.get_bind().dialect.name
    if dialect == 'postgresql':
        db.execute(text('LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE'))
    elif dialect == 'sqlite':
        db.execute(text('BEGIN IMMEDIATE'))
    else:
        raise ValueError('Unsupported first-owner database')
    if db.scalar(select(User.id).limit(1)):
        raise OwnerExists('Owner already configured. Sign in instead')
    user = User(email=owner.email.lower(), password_hash=ph.hash(owner.password))
    workspace = Workspace(name=owner.workspace_name)
    db.add_all([user, workspace]); db.flush()
    workspace.created_by = user.id
    db.add(Membership(user_id=user.id, workspace_id=workspace.id, role='owner'))
    db.add(Agent(workspace_id=workspace.id, name='General analyst',
        instruction='Analyze the objective carefully, distinguish facts and assumptions, propose practical next steps.'))
    db.add(Agent(workspace_id=workspace.id, name='Software planner',
        instruction='Produce a realistic software implementation plan, risks, proposed changes and test cases.'))
    ensure_policy(db, workspace.id)
    db.flush()
    return user


def provision(settings: Settings, owner: OwnerInput) -> None:
    """Private operator provisioning only; never launches an HTTP listener."""
    settings.validate_deployment()
    if settings.deployment_mode != 'production' or settings.allow_signup:
        raise ValueError('Require production mode with public signup disabled')
    if not settings.database_url.startswith('postgresql'):
        raise ValueError('Production owner provisioning requires PostgreSQL')
    engine, session_factory = connect(settings.database_url, settings.artifact_root)
    try:
        with session_factory.begin() as db:
            create_first_owner(db, owner)
    finally:
        engine.dispose()


def main() -> int:
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        print('First-owner setup requires a private interactive terminal.', file=sys.stderr)
        return 2
    try:
        settings = Settings.from_env()
        settings.validate_deployment()
        if settings.deployment_mode != 'production' or settings.allow_signup:
            raise ValueError('Invalid production settings')
        email = input('First owner email: ').strip()
        workspace_name = input('Company name: ').strip()
        password = getpass('New password (12-128 characters): ')
        if password != getpass('Repeat password: '):
            raise ValueError('Passwords do not match')
        owner = OwnerInput(email=email, workspace_name=workspace_name, password=password)
        provision(settings, owner)
        print('First owner created. Public signup remains disabled; no session token was issued.')
        return 0
    except OwnerExists:
        print('First owner already exists; no changes made.', file=sys.stderr)
    except (ValidationError, ValueError, EOFError, KeyboardInterrupt):
        print('First-owner setup refused: verify inputs and private production configuration.', file=sys.stderr)
    except Exception:
        # Never include database URLs, Pydantic input repr, or secrets in diagnostics.
        print('First-owner setup failed: inspect the target database privately.', file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
