"""Run Skyfall with ordinary (or lower) rights, never admin.

The exe is built with an "asInvoker" manifest, so Windows never shows a UAC prompt for it.
If someone starts it from an elevated (admin) context anyway, Skyfall restarts itself with a
Basic User token using the Windows SAFER API, the same mechanism as
`runas /trustlevel:0x20000`. This only ever REMOVES rights; it cannot add any.
"""
from __future__ import annotations

import logging
import os
import sys

log = logging.getLogger("skyfall.privileges")
MARK = "SKYFALL_RESTRICTED"


def is_elevated() -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_basic_user() -> bool:
    """Start a copy of this process with a Basic User token. Returns True if the copy started."""
    if sys.platform != "win32" or os.environ.get(MARK):
        return False
    import ctypes
    from ctypes import wintypes

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    SAFER_SCOPEID_USER = 2
    SAFER_LEVELID_NORMALUSER = 0x20000
    SAFER_LEVEL_OPEN = 1

    class STARTUPINFO(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
                    ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                    ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
                    ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
                    ("lpReserved2", ctypes.c_void_p), ("hStdInput", wintypes.HANDLE),
                    ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]

    class PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
                    ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]

    level = wintypes.HANDLE()
    token = wintypes.HANDLE()
    if not advapi32.SaferCreateLevel(SAFER_SCOPEID_USER, SAFER_LEVELID_NORMALUSER, SAFER_LEVEL_OPEN,
                                     ctypes.byref(level), None):
        log.warning("SaferCreateLevel failed: %s", ctypes.get_last_error())
        return False
    try:
        if not advapi32.SaferComputeTokenFromLevel(level, None, ctypes.byref(token), 0, None):
            log.warning("SaferComputeTokenFromLevel failed: %s", ctypes.get_last_error())
            return False
    finally:
        advapi32.SaferCloseLevel(level)

    exe = sys.executable
    args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
    cmdline = " ".join(f'"{a}"' for a in [exe, *args])
    os.environ[MARK] = "1"  # inherited by the child, so it never loops
    si = STARTUPINFO()
    si.cb = ctypes.sizeof(si)
    pi = PROCESS_INFORMATION()
    CREATE_UNICODE_ENVIRONMENT = 0x400
    ok = advapi32.CreateProcessAsUserW(token, exe, ctypes.create_unicode_buffer(cmdline), None, None, False,
                                       CREATE_UNICODE_ENVIRONMENT, None, os.getcwd(),
                                       ctypes.byref(si), ctypes.byref(pi))
    err = ctypes.get_last_error()
    kernel32.CloseHandle(token)
    if not ok:
        log.warning("CreateProcessAsUserW failed: %s", err)
        os.environ.pop(MARK, None)
        return False
    kernel32.CloseHandle(pi.hThread)
    kernel32.CloseHandle(pi.hProcess)
    return True


def ensure_not_admin() -> str:
    """Call first thing at startup. Returns 'ok', 'relaunched' (caller must exit) or 'elevated'."""
    if not is_elevated():
        return "ok"
    if relaunch_as_basic_user():
        return "relaunched"
    return "elevated"
