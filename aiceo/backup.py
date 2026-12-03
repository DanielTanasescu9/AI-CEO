"""Offline SQLite backup/restore with artifacts and SHA-256 verification.

Production PostgreSQL uses pg_dump/pg_restore and artifact backup; not hidden
inside this SQLite-only helper. Restore always targets a new empty directory.
"""
from pathlib import Path
from hashlib import sha256
import sqlite3,zipfile,json,argparse,os


def _database_file(url:str)->Path:
    if not url.startswith('sqlite:///'):
        raise ValueError('SQLite backup supports sqlite:/// URLs only; use pg_dump for PostgreSQL')
    return Path(url.split('///',1)[-1]).resolve()


def backup(database_url:str,artifact_root:str,archive_path:str)->dict:
    dbpath=_database_file(database_url)
    if not dbpath.is_file():raise FileNotFoundError(dbpath)
    archive=Path(archive_path)
    artifact_path=Path(artifact_root).resolve()
    archive.parent.mkdir(parents=True,exist_ok=True)
    tmp=archive.with_suffix(archive.suffix+'.part')
    try:
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED) as z:
            # Snapshot DB through sqlite native backup, not raw copying a live WAL file.
            import tempfile
            with tempfile.TemporaryDirectory() as d:
                snap=Path(d)/'snapshot.sqlite'
                with sqlite3.connect(dbpath) as source, sqlite3.connect(snap) as target:
                    source.backup(target)
                raw=snap.read_bytes()
            manifest={'format':'aiceo-sqlite-backup-v1','items':{'database.sqlite':sha256(raw).hexdigest()}}
            z.writestr('database.sqlite',raw)
            if artifact_path.exists():
                for p in sorted(artifact_path.rglob('*')):
                    if not p.is_file():continue
                    rel=p.relative_to(artifact_path)
                    if p.is_symlink():raise ValueError('Refusing symlink in artifact directory')
                    if len(p.name)!=64 or not all(c in '0123456789abcdef' for c in p.name):
                        raise ValueError('Unexpected file in immutable artifact store')
                    raw=p.read_bytes()
                    if sha256(raw).hexdigest()!=p.name:
                        raise ValueError('Artifact hash mismatch during backup')
                    name='artifacts/'+rel.as_posix()
                    manifest['items'][name]=sha256(raw).hexdigest()
                    z.writestr(name,raw)
            z.writestr('manifest.json',json.dumps(manifest,indent=2,sort_keys=True))
        tmp.replace(archive)
        return {'archive':str(archive),'objects':len(manifest['items']),
                'sha256':sha256(archive.read_bytes()).hexdigest()}
    finally:
        tmp.unlink(missing_ok=True)


def restore(archive_path:str,new_directory:str)->dict:
    target=Path(new_directory).resolve()
    if target.exists() and any(target.iterdir()):
        raise FileExistsError('Refusing to overwrite an existing restore directory')
    with zipfile.ZipFile(archive_path,'r') as z:
        manifest=json.loads(z.read('manifest.json'))
        if manifest.get('format')!='aiceo-sqlite-backup-v1':raise ValueError('Unknown backup format')
        paths=set(z.namelist())-{'manifest.json'}
        if paths!=set(manifest['items']):raise ValueError('Backup manifest entries mismatch')
        data={}
        for name,digest in manifest['items'].items():
            p=Path(name)
            if p.is_absolute() or '..' in p.parts or name not in paths or (name!='database.sqlite' and p.parts[0]!='artifacts'):
                raise ValueError('Unsafe archive entry')
            if p.parts[0]=='artifacts' and p.name!=digest:
                raise ValueError('Artifact pathname does not match content hash')
            raw=z.read(name)
            if sha256(raw).hexdigest()!=digest:
                raise ValueError('Backup failed integrity verification')
            data[name]=raw
    target.mkdir(parents=True,exist_ok=True)
    for name,raw in data.items():
        dest=target/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(raw)
    return {'database_url':f'sqlite:///{target/"database.sqlite"}',
            'artifact_root':str(target/'artifacts'),'verified_items':len(data)}


def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='operation',required=True)
    make=sub.add_parser('create')
    make.add_argument('--database-url',required=True);make.add_argument('--artifact-root',required=True)
    make.add_argument('--archive',required=True)
    retrieve=sub.add_parser('restore');retrieve.add_argument('--archive',required=True)
    retrieve.add_argument('--into',required=True)
    a=parser.parse_args()
    result=backup(a.database_url,a.artifact_root,a.archive) if a.operation=='create' else restore(a.archive,a.into)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
