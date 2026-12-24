"""One-time installation of AI-CEO's greenfield canonical master schema.

Never mutates or upgrades an existing database; there is no migration chain.
For PostgreSQL it executes the current master SQL's verified statements.
For local SQLite development it creates the same tables from ORM metadata.
"""
from sqlalchemy import create_engine,inspect
from .config import Settings
from .models import Base
from .master_sql import ensure_matching, statements


def initialize(url: str|None=None):
    url=url or Settings.from_env().database_url
    ensure_matching()
    if url.startswith("sqlite:///") and url != "sqlite:///:memory:":
        from pathlib import Path
        Path(url.split("///", 1)[-1]).parent.mkdir(parents=True, exist_ok=True)
    engine=create_engine(url)
    try:
        if inspect(engine).get_table_names():
            from .db import verify_schema
            verify_schema(engine)
            return {'mode':'existing_exact_master','tables':len(Base.metadata.tables),'master_sql':True}
        if url.startswith('sqlite'):
            Base.metadata.create_all(engine)
        elif url.startswith('postgresql'):
            with engine.begin() as conn:
                for stmt in statements():conn.exec_driver_sql(stmt)
        else:raise RuntimeError('Only SQLite for local development and PostgreSQL are supported')
        from .db import verify_schema
        verify_schema(engine)
        return {'mode':'fresh_install','tables':len(Base.metadata.tables),'master_sql':True}
    finally:engine.dispose()


def main():
    info=initialize()
    print('AI-CEO fresh master database initialized:',info,flush=True)


if __name__=='__main__':main()
