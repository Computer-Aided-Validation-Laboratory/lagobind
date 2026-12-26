# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""Edge-case and unsupported-construct error tests for pure-Zig reflection."""

from pathlib import Path

import pytest

from lagobind.codegen import CodegenError, check_abi, generate_abi, render_abi
from lagobind.config import load_config
from lagobind.reflect import ReflectError


def _make_pure_zig_project(tmp_path: Path, zig_source: str) -> Path:
    api_path = tmp_path / "api.zig"
    api_path.write_text(zig_source, encoding="utf-8", newline="\n")
    toml_path = tmp_path / "pyproject.toml"
    toml_path.write_text(
        "[tool.lagobind]\n"
        'zig-api-file = "api.zig"\n'
        'zig-abi-file = "c_api.zig"\n'
        'header-out = "out/api.h"\n'
        'pxd-out = "out/api.pxd"\n',
        encoding="utf-8",
        newline="\n",
    )
    return toml_path


@pytest.mark.integration
def test_rejects_slice_return_type(tmp_path: Path) -> None:
    toml = _make_pure_zig_project(
        tmp_path,
        "pub fn badReturn() []const f64 {\n    return &.{};\n}\n",
    )
    cfg = load_config(config_path=toml)
    with pytest.raises(ReflectError, match="returns a slice"):
        render_abi(cfg)


@pytest.mark.integration
def test_rejects_unsupported_int_width(tmp_path: Path) -> None:
    toml = _make_pure_zig_project(
        tmp_path,
        "pub fn badInt(val: u128) void {\n    _ = val;\n}\n",
    )
    cfg = load_config(config_path=toml)
    with pytest.raises(ReflectError, match="Unsupported integer type"):
        render_abi(cfg)


@pytest.mark.integration
def test_rejects_unsupported_c_pointer_in_pure_api(tmp_path: Path) -> None:
    toml = _make_pure_zig_project(
        tmp_path,
        "pub fn badPtr(ptr: [*c]f64) void {\n    _ = ptr;\n}\n",
    )
    cfg = load_config(config_path=toml)
    with pytest.raises(ReflectError, match="Unsupported pointer type"):
        render_abi(cfg)


@pytest.mark.integration
def test_rejects_missing_api_file(tmp_path: Path) -> None:
    toml_path = tmp_path / "pyproject.toml"
    toml_path.write_text(
        "[tool.lagobind]\n"
        'zig-api-file = "does_not_exist.zig"\n'
        'zig-abi-file = "c_api.zig"\n'
        'header-out = "out/api.h"\n'
        'pxd-out = "out/api.pxd"\n',
        encoding="utf-8",
        newline="\n",
    )
    cfg = load_config(config_path=toml_path)
    with pytest.raises(ReflectError, match="not found"):
        render_abi(cfg)


@pytest.mark.integration
def test_rejects_zig_syntax_error(tmp_path: Path) -> None:
    toml = _make_pure_zig_project(
        tmp_path,
        "pub fn broken(x: f64 { return x; }\n",
    )
    cfg = load_config(config_path=toml)
    with pytest.raises(ReflectError, match="Failed to reflect Zig API"):
        render_abi(cfg)


@pytest.mark.integration
def test_check_abi_detects_stale_generated_c_zig(tmp_path: Path) -> None:
    toml = _make_pure_zig_project(
        tmp_path,
        "pub fn add(a: f64, b: f64) f64 {\n    return a + b;\n}\n",
    )
    cfg = load_config(config_path=toml)
    generate_abi(cfg)
    assert check_abi(cfg) == []

    # Tamper with generated c_api.zig and verify --check catches it
    cfg.zig_abi_file.write_text("// stale\n", encoding="utf-8")
    with pytest.raises(CodegenError, match="Stale or missing"):
        check_abi(cfg, raise_on_stale=True)
