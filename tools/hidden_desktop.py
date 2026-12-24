"""Run a program on a Windows desktop of its own, so that its windows never appear on the screen.

The program inherits the console and the output of the caller. It ends with the caller: closing the console or
Ctrl+C stops it too (a job object). Windows only, standard library only.
"""
from __future__ import annotations

import os
import subprocess
import sys

NAME = "FFArchitectTests"


def run(arguments: list[str]) -> int:
    """Exit code of ``arguments`` run on the hidden desktop; OSError when Windows refuses the desktop."""
    import ctypes
    import msvcrt
    from ctypes import wintypes as w

    kernel, user = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("user32", use_last_error=True)

    class StartupInfo(ctypes.Structure):
        _fields_ = [("cb", w.DWORD), ("lpReserved", w.LPWSTR), ("lpDesktop", w.LPWSTR), ("lpTitle", w.LPWSTR),
                    *((name, w.DWORD) for name in ("dwX", "dwY", "dwXSize", "dwYSize", "dwXCountChars", "dwYCountChars",
                                                   "dwFillAttribute", "dwFlags")),
                    ("wShowWindow", w.WORD), ("cbReserved2", w.WORD), ("lpReserved2", ctypes.c_void_p),
                    ("hStdInput", w.HANDLE), ("hStdOutput", w.HANDLE), ("hStdError", w.HANDLE)]

    class ProcessInformation(ctypes.Structure):
        _fields_ = [("hProcess", w.HANDLE), ("hThread", w.HANDLE), ("dwProcessId", w.DWORD), ("dwThreadId", w.DWORD)]

    class BasicLimits(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", w.LARGE_INTEGER), ("PerJobUserTimeLimit", w.LARGE_INTEGER),
                    ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", w.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", w.DWORD), ("SchedulingClass", w.DWORD)]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BasicLimits), ("IoInfo", ctypes.c_ulonglong * 6),
                    *((name, ctypes.c_size_t) for name in ("ProcessMemoryLimit", "JobMemoryLimit",
                                                           "PeakProcessMemoryUsed", "PeakJobMemoryUsed"))]

    user.CreateDesktopW.restype = w.HANDLE
    user.CreateDesktopW.argtypes = [w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p]
    user.CloseDesktop.argtypes = [w.HANDLE]
    kernel.CreateJobObjectW.restype = w.HANDLE
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    kernel.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    kernel.TerminateJobObject.argtypes = kernel.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
    kernel.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.BOOL, w.DWORD,
                                      ctypes.c_void_p, w.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p]
    kernel.ResumeThread.argtypes = kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    kernel.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    kernel.SetHandleInformation.argtypes = [w.HANDLE, w.DWORD, w.DWORD]

    def check(result):
        if not result:
            raise ctypes.WinError(ctypes.get_last_error())
        return result

    GENERIC_ALL, KILL_ON_JOB_CLOSE, EXTENDED_LIMITS, SUSPENDED = 0x10000000, 0x2000, 9, 0x4
    desktop = check(user.CreateDesktopW(NAME, None, None, 0, GENERIC_ALL, None))
    job = process = None
    nothing = open(os.devnull, "rb")
    sys.stdout.flush()
    try:
        job = check(kernel.CreateJobObjectW(None, None))
        limits = ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = KILL_ON_JOB_CLOSE
        check(kernel.SetInformationJobObject(job, EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)))
        start = StartupInfo(cb=ctypes.sizeof(StartupInfo), lpDesktop=NAME, dwFlags=0x100)       # USESTDHANDLES
        for name, stream in (("hStdInput", nothing), ("hStdOutput", sys.stdout), ("hStdError", sys.stderr)):
            handle = msvcrt.get_osfhandle(stream.fileno())
            check(kernel.SetHandleInformation(handle, 1, 1))                                    # inherit
            setattr(start, name, handle)
        process = ProcessInformation()
        command = ctypes.create_unicode_buffer(subprocess.list2cmdline(arguments))
        # Suspended until it is in the job, so that nothing it starts can outlive the job.
        check(kernel.CreateProcessW(None, command, None, None, True, SUSPENDED, None, None,
                                    ctypes.byref(start), ctypes.byref(process)))
        if not kernel.AssignProcessToJobObject(job, process.hProcess):
            error = ctypes.WinError(ctypes.get_last_error())
            kernel.TerminateProcess(process.hProcess, 1)
            raise error
        kernel.ResumeThread(process.hThread)
        while kernel.WaitForSingleObject(process.hProcess, 200) == 0x102:                       # so Ctrl+C is noticed
            pass
        code = w.DWORD()
        check(kernel.GetExitCodeProcess(process.hProcess, ctypes.byref(code)))
        return code.value
    finally:
        if job:
            kernel.TerminateJobObject(job, 1)
            kernel.CloseHandle(job)
        if process:
            kernel.CloseHandle(process.hThread)
            kernel.CloseHandle(process.hProcess)
        user.CloseDesktop(desktop)
        nothing.close()


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
