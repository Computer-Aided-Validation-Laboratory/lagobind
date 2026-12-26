# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""Integration tests for examples/01_quickstart and examples/02_feature_zoo."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLES_DIR = REPO_ROOT / "examples"


def _run(
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
) -> None:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    subprocess.check_call(cmd, cwd=cwd, env=merged_env)


@pytest.mark.integration
@pytest.mark.parametrize(
    "example", ["01_quickstart", "02_feature_zoo", "03_pure_zig"]
)
@pytest.mark.parametrize("link_mode", ["dynamic", "static"])
def test_example_build_and_pytest(
    example: str,
    link_mode: str,
    tmp_path: Path,
) -> None:
    example_dir = EXAMPLES_DIR / example
    # Build wheel directly without build isolation (uses current env's lagobind)
    wheel_dir = tmp_path / f"wheel_{example}_{link_mode}"
    wheel_dir.mkdir()
    _run(
        [
            sys.executable,
            "-m",
            "build",
            "--wheel",
            "--no-isolation",
            "--outdir",
            str(wheel_dir),
            str(example_dir),
        ],
        cwd=REPO_ROOT,
        env={"LAGOBIND_LINK_MODE": link_mode},
    )
    wheels = list(wheel_dir.glob("*.whl"))
    assert len(wheels) == 1


@pytest.mark.integration
def test_feature_zoo_zig_layout_tests() -> None:
    zoo_dir = EXAMPLES_DIR / "02_feature_zoo"
    _run(
        [sys.executable, "-m", "ziglang", "build", "test"],
        cwd=zoo_dir,
    )


@pytest.mark.integration
def test_quickstart_wheel_from_sdist(tmp_path: Path) -> None:
    example_dir = EXAMPLES_DIR / "01_quickstart"
    sdist_dir = tmp_path / "sdist"
    wheel_dir = tmp_path / "wheel"
    sdist_dir.mkdir()
    wheel_dir.mkdir()

    _run(
        [
            sys.executable,
            "-m",
            "build",
            "--sdist",
            "--no-isolation",
            "--outdir",
            str(sdist_dir),
            str(example_dir),
        ],
        cwd=REPO_ROOT,
    )
    sdists = list(sdist_dir.glob("*.tar.gz"))
    assert len(sdists) == 1

    # Extract sdist and build wheel from it to verify MANIFEST.in completeness
    unpack_dir = tmp_path / "unpacked"
    unpack_dir.mkdir()
    _run(
        ["tar", "-xzf", str(sdists[0]), "-C", str(unpack_dir)],
        cwd=tmp_path,
    )
    extracted_dirs = [p for p in unpack_dir.iterdir() if p.is_dir()]
    assert len(extracted_dirs) == 1

    _run(
        [
            sys.executable,
            "-m",
            "build",
            "--wheel",
            "--no-isolation",
            "--outdir",
            str(wheel_dir),
            str(extracted_dirs[0]),
        ],
        cwd=tmp_path,
    )
    wheels = list(wheel_dir.glob("*.whl"))
    assert len(wheels) == 1
