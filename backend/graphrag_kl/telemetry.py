"""Host physical memory, MPS driver telemetry, and structured JSON logging."""

from __future__ import annotations

import ctypes
import ctypes.util
import json
import logging
import os
import resource
import sys
from datetime import datetime, timezone
from typing import Any

_RUSAGE_INFO_V2 = 2


class _RUsageInfoV2(ctypes.Structure):
    _fields_ = [
        ("ri_uuid", ctypes.c_uint8 * 16),
        ("ri_user_time", ctypes.c_uint64),
        ("ri_system_time", ctypes.c_uint64),
        ("ri_pkg_idle_wkups", ctypes.c_uint64),
        ("ri_interrupt_wkups", ctypes.c_uint64),
        ("ri_pageins", ctypes.c_uint64),
        ("ri_wired_size", ctypes.c_uint64),
        ("ri_resident_size", ctypes.c_uint64),
        ("ri_phys_footprint", ctypes.c_uint64),
        ("ri_proc_start_abstime", ctypes.c_uint64),
        ("ri_proc_exit_abstime", ctypes.c_uint64),
        ("ri_child_user_time", ctypes.c_uint64),
        ("ri_child_system_time", ctypes.c_uint64),
        ("ri_child_pkg_idle_wkups", ctypes.c_uint64),
        ("ri_child_interrupt_wkups", ctypes.c_uint64),
        ("ri_child_pageins", ctypes.c_uint64),
        ("ri_child_elapsed_abstime", ctypes.c_uint64),
        ("ri_diskio_bytesread", ctypes.c_uint64),
        ("ri_diskio_byteswritten", ctypes.c_uint64),
    ]


_LIBPROC: ctypes.CDLL | None = None
if sys.platform == "darwin":
    _lib_path = ctypes.util.find_library("proc") or "/usr/lib/libSystem.B.dylib"
    try:
        _LIBPROC = ctypes.CDLL(_lib_path)
        _LIBPROC.proc_pid_rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
        _LIBPROC.proc_pid_rusage.restype = ctypes.c_int
    except Exception:
        _LIBPROC = None


def _read_darwin_rusage() -> tuple[float, float] | None:
    if _LIBPROC is None:
        return None
    info = _RUsageInfoV2()
    rc = _LIBPROC.proc_pid_rusage(os.getpid(), _RUSAGE_INFO_V2, ctypes.byref(info))
    if rc != 0:
        return None
    mib = 1024.0 * 1024.0
    return (info.ri_resident_size / mib, info.ri_phys_footprint / mib)


def read_memory_telemetry(
    budget_mb: int = 2560,
    mps_driver_budget_mb: int = 1792,
) -> dict[str, Any]:
    """Read current process RSS, macOS physical footprint, and MPS driver allocations."""
    darwin_mem = _read_darwin_rusage()
    if darwin_mem is not None:
        rss_mb, phys_footprint_mb = darwin_mem
    else:
        raw_maxrss = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        rss_mb = raw_maxrss / (1024.0 * 1024.0) if sys.platform == "darwin" else raw_maxrss / 1024.0
        phys_footprint_mb = rss_mb

    mps_allocated_mb: float | None = None
    mps_driver_mb: float | None = None
    try:
        import torch

        if hasattr(torch, "mps") and torch.backends.mps.is_available():
            mib = 1024.0 * 1024.0
            mps_allocated_mb = round(float(torch.mps.current_allocated_memory()) / mib, 1)
            mps_driver_mb = round(float(torch.mps.driver_allocated_memory()) / mib, 1)
    except Exception:
        pass

    rss_rounded = round(rss_mb, 1)
    phys_rounded = round(phys_footprint_mb, 1)
    within_budget = phys_rounded <= float(budget_mb) and (
        mps_driver_mb is None or mps_driver_mb <= float(mps_driver_budget_mb)
    )
    return {
        "rss_mb": rss_rounded,
        "phys_footprint_mb": phys_rounded,
        "mps_allocated_mb": mps_allocated_mb,
        "mps_driver_mb": mps_driver_mb,
        "budget_mb": budget_mb,
        "mps_driver_budget_mb": mps_driver_budget_mb,
        "within_budget": within_budget,
    }


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def log_event(logger: logging.Logger, level: int, msg: str, **fields: Any) -> None:
    payload = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "level": logging.getLevelName(level),
        "msg": msg,
        **fields,
    }
    logger.log(level, json.dumps(payload, default=str))
