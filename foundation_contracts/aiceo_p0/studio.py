"""Safe Git proposal/diff spike. No model or command execution inside an untrusted repo."""
from __future__ import annotations
from pathlib import Path
import subprocess

class StudioDenied(RuntimeError): pass

def git_status(workspace: str):
    root=Path(workspace).resolve(strict=True)
    if not (root/'.git').exists():raise StudioDenied('Not a Git fixture workspace')
    cp=subprocess.run(['git','-C',str(root),'status','--porcelain'],capture_output=True,text=True,timeout=5)
    if cp.returncode:raise StudioDenied('Git status error')
    return cp.stdout

def propose_edit(workspace: str, rel_path: str, updated: str):
    root=Path(workspace).resolve(strict=True)
    if (root/'.git').is_symlink() or not (root/'.git').is_dir():raise StudioDenied('Expected isolated non-linked Git worktree')
    if git_status(str(root)).strip():raise StudioDenied('Must start from clean fixture repository')
    if not rel_path or Path(rel_path).is_absolute() or '..' in Path(rel_path).parts or rel_path.startswith('-'):
        raise StudioDenied('Dangerous path')
    file=root/rel_path
    if not file.is_file() or file.is_symlink() or not file.resolve().is_relative_to(root):
        raise StudioDenied('Outside workspace or missing file')
    before=file.read_text(encoding='utf-8')
    try:
        file.write_text(updated,encoding='utf-8')
        cp=subprocess.run(['git','-C',str(root),'--no-pager','diff','--no-ext-diff','--',rel_path],capture_output=True,text=True,timeout=5)
        if cp.returncode:raise StudioDenied('Unable to capture diff')
        return {'path':rel_path,'diff':cp.stdout,'base_unchanged':False,'proposal_only':True}
    finally:
        # Do not leave a modified repo when merely proposing an edit.
        file.write_text(before,encoding='utf-8')
