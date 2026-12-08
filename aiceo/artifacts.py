"""Immutable, content-addressed artifact blobs; authorization stays in API/DB.

Writing a blob before DB commit can leave an unreachable file on failure, which is
safe to garbage-collect. A DB record must never refer to a blob not on disk.
"""
from hashlib import sha256
from pathlib import Path
import os
import tempfile


class ArtifactStore:
    def __init__(self, root: str):
        self.root=Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, digest: str):
        if len(digest)!=64 or any(x not in '0123456789abcdef' for x in digest):
            raise ValueError('Invalid artifact digest')
        return self.root/digest[:2]/digest[2:4]/digest

    def save(self, data: bytes) -> str:
        digest=sha256(data).hexdigest()
        dest=self._path(digest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            fd,tmp=tempfile.mkstemp(prefix='.artifact-',dir=str(dest.parent))
            try:
                with os.fdopen(fd,'wb') as f:
                    f.write(data);f.flush();os.fsync(f.fileno())
                os.chmod(tmp,0o600)
                try:
                    os.link(tmp,dest)  # never overwrite a previously published blob
                except FileExistsError:
                    pass
            finally:
                if os.path.exists(tmp):os.unlink(tmp)
        return digest

    def read(self, digest: str) -> bytes:
        data=self._path(digest).read_bytes()
        if sha256(data).hexdigest()!=digest:
            raise ValueError('Artifact checksum mismatch: corruption or tampering detected')
        return data

