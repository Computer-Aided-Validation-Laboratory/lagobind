# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""Zig toolchain selection and target-triple mapping for lagobind."""

import os
import platform
import shutil
import subprocess
import sys
import sysconfig
from importlib.util import find_spec


class ZigUnavailableError(RuntimeError):
    """Raised when no usable Zig compiler can be found."""


def select_zig_runner() -> list[str]:
    """Select the Zig command runner.

    Defaults to ``sys.executable -m ziglang``. Set ``LAGOBIND_ZIG=system`` to
    use ``zig`` from PATH, or set ``LAGOBIND_ZIG=/path/to/zig`` for an
    explicit binary.
    """
    override = os.environ.get("LAGOBIND_ZIG", "").strip()
    if override:
        if override.lower() == "system":
            path_zig = shutil.which("zig")
            if not path_zig:
                raise ZigUnavailableError(
                    "LAGOBIND_ZIG=system was set, but 'zig' was not found "
                    "on PATH."
                )
            return [path_zig]
        return [override]

    if find_spec("ziglang") is not None:
        return [sys.executable, "-m", "ziglang"]

    path_zig = shutil.which("zig")
    if path_zig:
        return [path_zig]

    raise ZigUnavailableError(
        "No Zig compiler found. Install 'ziglang' in the Python environment "
        "or put 'zig' on PATH (or set LAGOBIND_ZIG)."
    )


def probe_zig_version(runner: list[str] | None = None) -> str:
    """Return the version string reported by the selected Zig runner."""
    cmd = (runner or select_zig_runner()) + ["version"]
    try:
        output = subprocess.check_output(
            cmd,
            text=True,
            stderr=subprocess.STDOUT,
            timeout=15,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ZigUnavailableError(
            f"Failed to run {' '.join(cmd)}: {exc}"
        ) from exc
    return output.strip()


def get_windows_target_triple() -> str:
    """Return the Zig target triple matching the Windows Python interpreter."""
    platform_tag = sysconfig.get_platform().lower()
    if platform_tag == "win32":
        return "x86-windows-msvc"
    if platform_tag in ("win-amd64", "win_amd64"):
        return "x86_64-windows-msvc"
    if platform_tag in ("win-arm64", "win_arm64"):
        return "aarch64-windows-msvc"
    raise RuntimeError(
        f"Unsupported Windows Python platform for Zig build: {platform_tag}"
    )


def _macos_arch_from_env_or_host() -> str:
    archflags = os.environ.get("ARCHFLAGS", "")
    if "-arch arm64" in archflags:
        return "aarch64"
    if "-arch x86_64" in archflags:
        return "x86_64"
    arch = platform.machine().lower()
    if arch in ("arm64", "aarch64"):
        return "aarch64"
    if arch in ("x86_64", "amd64"):
        return "x86_64"
    raise RuntimeError(
        f"Unsupported macOS architecture for Zig build: {arch}"
    )


def get_zig_target_args(
    *,
    cpu_x86_64: str | None = None,
    macos_min_version: str = "11.0",
) -> list[str]:
    """Return ``-Dtarget=...`` / ``-Dcpu=...`` args for the current build."""
    env_target = os.environ.get("LAGOBIND_TARGET", "").strip()
    env_cpu = os.environ.get("LAGOBIND_CPU", "").strip()
    if env_target:
        args = [f"-Dtarget={env_target}"]
        if env_cpu:
            args.append(f"-Dcpu={env_cpu}")
        return args

    system = platform.system().lower()
    args: list[str] = []
    if system == "windows":
        triple = get_windows_target_triple()
        args.append(f"-Dtarget={triple}")
        if env_cpu:
            args.append(f"-Dcpu={env_cpu}")
        elif triple == "x86_64-windows-msvc" and cpu_x86_64:
            args.append(f"-Dcpu={cpu_x86_64}")
    elif system == "darwin":
        arch = _macos_arch_from_env_or_host()
        args.append(f"-Dtarget={arch}-macos.{macos_min_version}")
        if env_cpu:
            args.append(f"-Dcpu={env_cpu}")
    elif system == "linux":
        if env_cpu:
            args.append(f"-Dcpu={env_cpu}")
        else:
            arch = platform.machine().lower()
            if arch == "x86_64" and cpu_x86_64:
                args.append(f"-Dcpu={cpu_x86_64}")
            elif arch in ("aarch64", "arm64"):
                args.append("-Dcpu=baseline")
    return args
