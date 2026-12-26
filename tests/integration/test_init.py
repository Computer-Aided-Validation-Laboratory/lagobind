# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""Integration test for `lagobind init` end-to-end."""

import subprocess
import sys
from pathlib import Path

import pytest

from lagobind.init import init_project


@pytest.mark.integration
def test_init_scaffolds_and_builds_wheel(tmp_path: Path) -> None:
    proj_dir = tmp_path / "my-rabbit"
    init_project(proj_dir, name="my-rabbit")

    assert (proj_dir / "pyproject.toml").is_file()
    assert (proj_dir / "build.zig").is_file()
    assert (proj_dir / "build.zig.zon").is_file()
    assert (proj_dir / "src/my_rabbit/cython/my_rabbit.h").is_file()
    assert (proj_dir / "src/my_rabbit/cython/my_rabbit.pxd").is_file()

    wheel_dir = tmp_path / "wheels"
    wheel_dir.mkdir()
    subprocess.check_call(
        [
            sys.executable,
            "-m",
            "build",
            "--wheel",
            "--no-isolation",
            "--outdir",
            str(wheel_dir),
            str(proj_dir),
        ],
        cwd=tmp_path,
    )
    wheels = list(wheel_dir.glob("*.whl"))
    assert len(wheels) == 1
