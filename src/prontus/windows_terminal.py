"""Run opt-in shell steps in Git Bash. A Windows job contains child processes."""
from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path

import win32api
import win32job


def run(command, stopped, env, seconds, most):
    bash = Path(os.environ["PROGRAMFILES"]) / "Git/bin/bash.exe"
    if not bash.is_file():
        return False, "Install Git for Windows with Bash first."
    clean = {k: v for k, v in env.items() if k.upper() not in {"BASH_ENV", "ENV", "SHELLOPTS", "BASHOPTS"}}
    clean["PATH"] = str(bash.parents[1] / "usr/bin") + os.pathsep + clean.get("PATH", "")
    out = bytearray()

    def read(pipe):
        while chunk := pipe.read(16384):
            out.extend(chunk)
            if len(out) > 16 * most:
                del out[8 * most:-8 * most]

    job = win32job.CreateJobObject(None, "")
    try:
        info = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, info)
        with subprocess.Popen([str(bash), "--noprofile", "--norc", "-s"], cwd=Path.home(), env=clean,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW) as process:
            try:
                handle = win32api.OpenProcess(0x101, False, process.pid)  # terminate and set quota
                try:
                    win32job.AssignProcessToJobObject(job, handle)
                finally:
                    handle.Close()
                thread = threading.Thread(target=read, args=(process.stdout,), daemon=True)
                thread.start()
                if stopped():
                    return False, "Stopped"
                process.stdin.write((command + "\n").encode())
                process.stdin.close()
                end = time.monotonic() + seconds
                reason = ""
                while process.poll() is None:
                    if stopped() or time.monotonic() >= end:
                        reason = "Stopped" if time.monotonic() < end else "Time limit reached"
                        break
                    time.sleep(0.05)
            finally:
                win32job.TerminateJobObject(job, 1)
                if process.poll() is None:
                    process.kill()
            thread.join(2)
            if reason:
                return False, reason
            text = out.decode("utf-8", "replace").strip()
            if len(text) > most:
                text = f"{text[:most//2]}\n[…]\n{text[-most//2:]}"
            ok = process.returncode == 0
            return ok, text or ("Done." if ok else f"It ended with code {process.returncode}.")
    finally:
        job.Close()
