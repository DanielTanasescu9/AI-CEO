"""Milestone 61: owner-configured, fail-closed local model selection and resource checks.

This policy protects *model inference*. AI-CEO is not a network-isolated sandbox:
research, integrations, update/install and other tooling have separate permissions.
Hardware observations are admission hints, not global GPU/resource reservations.
"""
from __future__ import annotations

import os
import platform
import re
import subprocess
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from .gateway import PreflightError
from .models import LocalExecutionPolicy, LocalModelResourceProfile, Provider, Run, now


MODES = ('standard', 'prefer_local', 'offline_only')
DEVICES = ('cpu', 'cuda', 'metal')


def policy(db: Session, workspace_id: str) -> LocalExecutionPolicy | None:
    """No writes on GET. A missing policy preserves all Milestone 60 defaults."""
    return db.get(LocalExecutionPolicy, workspace_id)


def summary(p: LocalExecutionPolicy | None):
    return {'revision': p.revision if p else 0,
            'mode': p.mode if p else 'standard',
            'allow_remote_fallback': bool(p.allow_remote_fallback) if p else False,
            'memory_reserve_mb': p.memory_reserve_mb if p else 512,
            'max_parallel_local': p.max_parallel_local if p else 1}


def profile_view(profile: LocalModelResourceProfile):
    return {'provider_id': profile.provider_id, 'revision': profile.revision,
            'device': profile.device, 'ram_required_mb': profile.ram_required_mb,
            'vram_required_mb': profile.vram_required_mb,
            'minimum_logical_cores': profile.minimum_logical_cores,
            'max_parallel': profile.max_parallel,
            'operator_confirmed': bool(profile.operator_confirmed)}


def _linux_memory_available():
    try:
        data = open('/proc/meminfo', 'r', encoding='ascii').read(4096)
        match = re.search(r'^MemAvailable:\s*(\d+)\s+kB', data, flags=re.MULTILINE)
        return int(match.group(1)) // 1024 if match else None
    except (OSError, ValueError):
        return None


def _cgroup_memory_headroom_mb():
    # Prefer the OS-visible cgroup headroom when a container has a smaller
    # memory ceiling than /proc/meminfo; do not treat 'max' as infinite RAM.
    candidates=(('/sys/fs/cgroup/memory.max','/sys/fs/cgroup/memory.current'),
                ('/sys/fs/cgroup/memory/memory.limit_in_bytes',
                 '/sys/fs/cgroup/memory/memory.usage_in_bytes'))
    for limit_path,used_path in candidates:
        try:
            limit=open(limit_path,encoding='ascii').read(64).strip()
            if limit=='max':continue
            maximum=int(limit);usage=int(open(used_path,encoding='ascii').read(64).strip())
            if 0 < maximum < 2**59 and usage >= 0:
                return max(0,(maximum-usage)//(1024*1024))
        except (OSError,ValueError):pass
    return None


def _macos_memory_available():
    if platform.system()!='Darwin':return None
    try:
        res=subprocess.run(['vm_stat'],capture_output=True,text=True,timeout=1.5,check=False)
        if res.returncode!=0:return None
        size=re.search(r'page size of (\d+) bytes',res.stdout)
        if not size:return None
        pages=0
        for key in ('Pages free','Pages inactive','Pages speculative'):
            match=re.search(r'^'+key+r':\s*(\d+)\.',res.stdout,re.MULTILINE)
            if match:pages+=int(match.group(1))
        return pages*int(size.group(1))//(1024*1024) if pages else None
    except (OSError,ValueError,subprocess.TimeoutExpired):return None


def _visible_cores():
    total=os.cpu_count()
    if platform.system()!='Linux':return total
    try:
        if hasattr(os,'sched_getaffinity'):
            total=min(total or 10**9,len(os.sched_getaffinity(0)))
        line=open('/sys/fs/cgroup/cpu.max',encoding='ascii').read(100).strip().split()
        if len(line)==2 and line[0]!='max':
            quota,period=int(line[0]),int(line[1])
            if quota>0 and period>0:
                total=min(total or 10**9,max(1,quota//period))
    except (OSError,ValueError):pass
    return total if total is None else int(total)


def _windows_memory_available():
    if os.name != 'nt':
        return None
    try:
        import ctypes
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                        ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                        ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                        ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                        ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
        m=MEMORYSTATUSEX();m.dwLength=ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return int(m.ullAvailPhys)//(1024*1024)
    except (OSError, ValueError, AttributeError):
        pass
    return None


def _cuda_free_mb():
    """NVIDIA only. No shell, no model probes, no detection of other GPUs."""
    try:
        completed=subprocess.run(
            ['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],
            capture_output=True, text=True, timeout=1.5, check=False)
        if completed.returncode != 0:return None
        rows=[int(line.strip()) for line in completed.stdout.splitlines()
              if re.fullmatch(r'\s*\d+\s*',line)]
        if not rows or len(rows) != len([line for line in completed.stdout.splitlines() if line.strip()]):
            return None
        return max(rows)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def host_resources():
    memory=(_linux_memory_available() if platform.system() == 'Linux' else
            _windows_memory_available() if os.name == 'nt' else
            _macos_memory_available())
    if platform.system()=='Linux':
        limit=_cgroup_memory_headroom_mb()
        if limit is not None:memory=min(memory,limit) if memory is not None else limit
    return {'logical_cpu_cores': _visible_cores(),
            'available_ram_mb': memory,
            'nvidia_max_free_vram_mb': _cuda_free_mb(),
            'metal_free_vram_mb': None,
            'snapshot_type': 'host_observation_not_guaranteed_reservation',
            'limitations': ['NVIDIA free VRAM via nvidia-smi only, if installed',
                            'macOS Metal available unified memory not independently measurable',
                            'container cgroup limits are applied when observable but are not global reservations',
                            'does not probe whether configured model weights are actually loaded']}


def check(db: Session, provider: Provider, *, automatic: bool, resources=None):
    """Purely selects and checks. No outbound traffic or hidden remote switch."""
    p=policy(db,provider.workspace_id)
    cfg=summary(p)
    mode=cfg['mode']
    if mode not in MODES:
        return False,'Invalid local-first routing policy',409
    if provider.category!='local':
        if mode=='offline_only':
            return False,'Offline-only policy forbids every remote model route',409
        if mode=='prefer_local' and automatic and not cfg['allow_remote_fallback']:
            return False,'Automatic remote fallback is not authorized by owner',409
        return True,'remote explicitly permitted by current company policy',200
    profile=db.get(LocalModelResourceProfile,provider.id)
    if profile is None:
        if mode=='standard':return True,'Legacy local route; resource profile not configured',200
        return False,'Local model resource profile must be owner-reviewed before local-first routing',409
    if profile.workspace_id!=provider.workspace_id or profile.device not in DEVICES:
        return False,'Local model resource profile has incorrect company/device',409
    if not profile.operator_confirmed:
        return False,'Local model resource profile has not been operator-confirmed',409
    hw=resources if resources is not None else host_resources()
    ram=hw.get('available_ram_mb')
    cores=hw.get('logical_cpu_cores')
    if type(ram) is not int:
        return False,'Available RAM could not be measured; local admission denied',503
    if ram < profile.ram_required_mb+cfg['memory_reserve_mb']:
        return False,'Insufficient available RAM for local model and safety reserve',503
    if type(cores) is not int or cores < profile.minimum_logical_cores:
        return False,'Insufficient CPU cores for declared local model requirement',503
    if profile.device=='cuda':
        free=hw.get('nvidia_max_free_vram_mb')
        if profile.vram_required_mb < 128:
            return False,'CUDA profile requires a positive declared VRAM requirement',409
        if type(free) is not int or free < profile.vram_required_mb:
            return False,'CUDA free VRAM unavailable or below declared requirement',503
    if profile.device=='metal':
        # Do not silently assume total unified memory == available memory.
        return False,'Metal free memory cannot be safely measured by this adapter; use reviewed CPU profile',503
    return True,'local resource requirements currently met',200


def capacity(db: Session, provider: Provider, *, current_run_id: str | None=None):
    """Check company-scoped local running slots under canonical workspace lock."""
    if provider.category!='local':return True
    p=policy(db,provider.workspace_id)
    prof=db.get(LocalModelResourceProfile,provider.id)
    if prof is None and (p is None or p.mode=='standard'):
        return True
    if prof is None:return False
    cap_provider=prof.max_parallel
    cap_company=p.max_parallel_local if p else 1
    running=db.scalar(select(func.count()).select_from(Run).where(
        Run.workspace_id==provider.workspace_id, Run.provider_id==provider.id,
        Run.status=='running',Run.id!=current_run_id))
    company_running=db.scalar(select(func.count()).select_from(Run).join(Provider,Provider.id==Run.provider_id).where(
        Run.workspace_id==provider.workspace_id, Run.status=='running',Provider.category=='local',
        Run.id!=current_run_id))
    return running < cap_provider and company_running < cap_company


def settings_compatible(db: Session, provider: Provider, *, automatic=False, resources=None):
    allowed, reason, status=check(db,provider,automatic=automatic,resources=resources)
    if not allowed:
        raise PreflightError(reason)
    return reason
