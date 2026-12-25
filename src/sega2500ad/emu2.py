"""Thin wrapper around dmsc/emu2 for running 16-bit DOS CLI tools."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def find_emu2() -> str | None:
    found = shutil.which("emu2")
    if found:
        return found
    local = Path.home() / ".local" / "bin" / "emu2"
    return str(local) if local.is_file() and os.access(local, os.X_OK) else None


def _drive(letter: str) -> str:
    clean = letter.rstrip(":").upper()
    if len(clean) != 1 or not clean.isalpha():
        raise ValueError(f"invalid DOS drive letter: {letter!r}")
    return clean


def build_env(
    *,
    drives: dict[str, Path] | None = None,
    default_drive: str | None = None,
    dos_cwd: str | None = None,
    base_env: dict[str, str] | None = None,
) -> dict[str, str]:
    env = dict(os.environ if base_env is None else base_env)
    seen: set[str] = set()
    for letter, path in (drives or {}).items():
        key = _drive(letter)
        if key in seen:
            raise ValueError(f"duplicate DOS drive mapping: {key}:")
        seen.add(key)
        env[f"EMU2_DRIVE_{key}"] = str(Path(path).resolve())
    if default_drive is not None:
        env["EMU2_DEFAULT_DRIVE"] = _drive(default_drive)
    if dos_cwd is not None:
        env["EMU2_CWD"] = dos_cwd
    return env


def run(
    exe: str | Path,
    args: list[str] | None = None,
    *,
    cwd: str | Path | None = None,
    drives: dict[str, Path] | None = None,
    default_drive: str | None = None,
    dos_cwd: str | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    emu2_bin = find_emu2()
    if not emu2_bin:
        raise RuntimeError("emu2 not found on PATH or in ~/.local/bin/emu2")
    cmd = [emu2_bin, str(exe), *(args or [])]
    env = build_env(drives=drives, default_drive=default_drive, dos_cwd=dos_cwd)
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, errors="replace")
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"emu2 failed (rc={proc.returncode}): {' '.join(cmd[1:])}\n"
            f"{(proc.stdout + proc.stderr)[-1500:]}"
        )
    return proc
