"""Session factory and strict fresh-schema verification; no database upgrades."""
from pathlib import Path
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from .models import Base
from .master_sql import ensure_matching


def verify_schema(engine):
    inspector=inspect(engine)
    current=set(inspector.get_table_names())
    expected=set(Base.metadata.tables)
    if current!=expected:
        raise RuntimeError(f'AI-CEO master schema mismatch: missing {sorted(expected-current)[:8]}; unexpected {sorted(current-expected)[:8]}. Use an empty database and fresh master SQL, never a migration.')
    for name in sorted(expected):
        actual={x['name'] for x in inspector.get_columns(name)}
        defined=set(Base.metadata.tables[name].columns.keys())
        if actual!=defined:
            raise RuntimeError('AI-CEO master schema column mismatch at '+name+'. Fresh installation required, no migration workflow.')


def connect(database_url: str,artifact_root: str|None=None):
    ensure_matching()
    if database_url.startswith('sqlite'):
        path=database_url.split('///',1)[-1]
        if path!=':memory:':Path(path).parent.mkdir(parents=True,exist_ok=True)
    engine=create_engine(database_url,pool_pre_ping=True)
    if database_url.startswith('sqlite'):
        if not inspect(engine).get_table_names():
            # Local development/test databases are newly created ONLY; there is
            # no hidden ALTER/update of an old or partially initialized schema.
            Base.metadata.create_all(engine)
        verify_schema(engine)
    elif database_url.startswith('postgresql'):
        verify_schema(engine)
    else:raise RuntimeError('Only SQLite for local development and PostgreSQL are supported')
    if not artifact_root:
        artifact_root=str(Path(database_url.split('///',1)[-1]).absolute().parent/'artifacts') if database_url.startswith('sqlite:///') else './data/artifacts'
    return engine,sessionmaker(engine,expire_on_commit=False,info={'artifact_root':str(Path(artifact_root).resolve())})
