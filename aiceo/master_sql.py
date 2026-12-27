"""One canonical fresh-install PostgreSQL SQL document. No migration chains.

The SQL file is generated deterministically from the complete application model
and verified against that model before a fresh database is initialized.
"""
from pathlib import Path
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable, CreateIndex
from .models import Base

MASTER=Path(__file__).resolve().parent.parent/'database'/'AI_CEO_MASTER_DATABASE.sql'


def statements():
    dialect=postgresql.dialect()
    tables=list(Base.metadata.sorted_tables)
    results=[]
    for t in tables:
        results.append(str(CreateTable(t).compile(dialect=dialect)).strip())
    for t in tables:
        for idx in sorted(t.indexes,key=lambda i:i.name):
            results.append(str(CreateIndex(idx).compile(dialect=dialect)).strip())
    return results


def expected_sql():
    return ('-- AI-CEO CANONICAL MASTER DATABASE SQL / FRESH POSTGRESQL INSTALL ONLY\n'
        '-- Complete schema for an EMPTY database. No ALTER upgrades or migrations.\n'
        '-- Derived from all current SQLAlchemy application models; never run over existing data.\n'
        '-- SQLite local tests use the same declarative metadata without PostgreSQL-specific SQL.\n\n'
        + '\n\n'.join(stmt+';' for stmt in statements())+'\n')


def ensure_matching():
    if not MASTER.is_file() or MASTER.read_text()!=expected_sql():
        raise RuntimeError('Canonical master database SQL differs from current application models; regenerate in development')


if __name__=='__main__':
    MASTER.parent.mkdir(parents=True,exist_ok=True)
    MASTER.write_text(expected_sql())
    print(f'Wrote canonical fresh PostgreSQL master SQL: {MASTER} ({len(Base.metadata.tables)} tables)')
