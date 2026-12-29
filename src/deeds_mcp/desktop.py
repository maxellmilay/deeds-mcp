"""Tools that need the DEEDS program on Windows."""
from __future__ import annotations

from pathlib import Path
import contextlib
import itertools
import os
import shutil
import subprocess
import sys
import tempfile

from .app import RUNS_DEEDS, mcp

_COUNT = itertools.count(1)


def deeds_exe() -> str:
    if sys.platform != "win32":
        raise ValueError("This tool needs Windows with DEEDS installed.")
    exe = os.environ.get("DEEDS_EXE", r"C:\Program Files (x86)\DeedsSuite\DeedsDCS.exe")
    if not Path(exe).is_file():
        raise ValueError(f"DeedsDCS.exe not found at {exe}. Set the DEEDS_EXE environment variable.")
    return exe


def circuit_file(path: str) -> str:
    p = Path(path).expanduser().resolve()
    if p.suffix.lower() not in (".pbs", ".cbe") or not p.is_file():
        raise ValueError("Expected an existing .pbs or .cbe file")
    return str(p)


@mcp.tool(title="Open in DEEDS", annotations=RUNS_DEEDS)
def open_in_deeds(path: str) -> str:
    """Open a circuit in the DEEDS window on this computer (Windows)."""
    exe, target = deeds_exe(), circuit_file(path)
    subprocess.Popen([exe, target], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"Asked DEEDS to open {target}"


@contextlib.contextmanager
def hidden_process(command: str):
    """Start a program on its own invisible Windows desktop, so that neither its window nor an error box can appear on the
    user's screen. Gives (desktop, process id, wait), where wait(seconds) says whether it ended. It is stopped at the end."""
    import ctypes as C
    from ctypes import wintypes as W

    class Startup(C.Structure):
        _fields_ = [("size", W.DWORD), ("reserved", W.LPWSTR), ("desktop", W.LPWSTR), ("title", W.LPWSTR), ("numbers", W.DWORD * 8),
                    ("show", W.WORD), ("size2", W.WORD), ("reserved2", C.c_void_p), ("handles", W.HANDLE * 3)]

    class Process(C.Structure):
        _fields_ = [("process", W.HANDLE), ("thread", W.HANDLE), ("pid", W.DWORD), ("tid", W.DWORD)]

    user, kernel = C.WinDLL("user32", use_last_error=True), C.WinDLL("kernel32", use_last_error=True)
    user.CreateDesktopW.restype = W.HANDLE
    user.CreateDesktopW.argtypes = [W.LPCWSTR, C.c_void_p, C.c_void_p, W.DWORD, W.DWORD, C.c_void_p]
    user.CloseDesktop.argtypes = kernel.CloseHandle.argtypes = [W.HANDLE]
    kernel.WaitForSingleObject.argtypes = kernel.TerminateProcess.argtypes = [W.HANDLE, W.DWORD]
    name = f"deeds-mcp-{os.getpid()}-{next(_COUNT)}"
    desktop = user.CreateDesktopW(name, None, None, 0, 0x10000000, None)  # GENERIC_ALL
    if not desktop:
        raise C.WinError(C.get_last_error())
    try:
        startup, made = Startup(size=C.sizeof(Startup), desktop=name), Process()
        if not kernel.CreateProcessW(None, C.create_unicode_buffer(command), None, None, False, 0, None, None, C.byref(startup), C.byref(made)):
            raise C.WinError(C.get_last_error())
        wait = lambda seconds: kernel.WaitForSingleObject(made.process, int(seconds * 1000)) == 0
        try:
            yield desktop, made.pid, wait
        finally:
            if not wait(0):
                kernel.TerminateProcess(made.process, 1)
                wait(5)
            kernel.CloseHandle(made.thread)
            kernel.CloseHandle(made.process)
    finally:
        user.CloseDesktop(desktop)


def run_hidden(command: str, seconds: float) -> bool:
    """Run a program out of sight. Returns whether it ended by itself in time; otherwise it is stopped."""
    with hidden_process(command) as (_, _, wait):
        return wait(seconds)


def batch_report(exe: str, target: str, seconds: float) -> str | None:
    """DEEDS's report on a circuit, or None if DEEDS could not load it (tried twice, as a busy computer can make it fail)."""
    for _ in range(2):
        text = _batch_report(exe, target, seconds)
        if text is not None:
            break
    return text


def _batch_report(exe: str, target: str, seconds: float) -> str | None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        # DEEDS writes <circuit name>.txt next to the circuit and rejects an output path, so give it a copy.
        copy = Path(shutil.copy(target, tmp))
        run_hidden(subprocess.list2cmdline([exe, "-r", str(copy)]), seconds)
        out = copy.with_suffix(".txt")
        return out.read_bytes().decode("utf-8", "replace") if out.is_file() else None


def opens_in_deeds(path: str) -> bool | str:
    """Whether DEEDS can load the file, or why that was not checked."""
    if os.environ.get("DEEDS_CHECK", "1") == "0":
        return "not checked: turned off by DEEDS_CHECK=0"
    try:
        return batch_report(deeds_exe(), circuit_file(path), 15) is not None
    except (OSError, ValueError) as e:
        return f"not checked: {e}"


@mcp.tool(title="DEEDS report", annotations=RUNS_DEEDS)
def deeds_report(path: str) -> str:
    """Run DEEDS's documented batch mode (-r), out of sight, and return its component/authorship report (Windows).

    An error means that DEEDS cannot open the circuit.
    """
    text = batch_report(deeds_exe(), circuit_file(path), 30)
    if text is None:
        raise ValueError("DEEDS did not produce a report: it could not load the circuit, or took longer than 30 seconds.")
    return text[:60000]
