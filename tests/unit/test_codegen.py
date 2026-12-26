# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""Unit tests for lagobind code generation (.h, .pxd, .py, layout.c)."""

from pathlib import Path

from lagobind.codegen import check_abi, generate_abi, render_abi
from lagobind.config import load_config


def _write_sample_project(tmp_path: Path) -> Path:
    zig_src = """
pub const DEMO_OK: c_int = 0;
pub const DEMO_FLAG: bool = true;

pub const DKind = enum(u32) {
    alpha = 0,
    beta = 2,
};

/// Sample struct
pub const DVec = extern struct {
    x: F = 0.0,
    y: F = 0.0,
    kind: DKind = .alpha,
    tags: [2][2]u8,
};

pub export fn demo_make(
    v: *const DVec,
    cb: ?*const fn (a: F) callconv(.c) F,
) ?*anyopaque {
    return null;
}
"""
    (tmp_path / "c_demo.zig").write_text(zig_src, encoding="utf-8")
    toml_src = """
[tool.lagobind]
zig-abi-file = "c_demo.zig"
header-out = "out/demo.h"
pxd-out = "out/demo.pxd"
header-guard = "DEMO_H"
constant-prefix = "DEMO_"
type-prefix = "D"
type-aliases = { F = "double" }
license-banner = ["Demo Project", "MIT License"]
constants-out = "out/_consts.py"
layout-test-c-out = "out/layout.c"
layout-test-fn = "demoLayout"
"""
    toml_path = tmp_path / "pyproject.toml"
    toml_path.write_text(toml_src, encoding="utf-8")
    return toml_path


def test_render_and_check_abi(tmp_path: Path) -> None:
    toml_path = _write_sample_project(tmp_path)
    cfg = load_config(config_path=toml_path)
    outputs = render_abi(cfg)

    h_text = outputs[cfg.header_out]
    pxd_text = outputs[cfg.pxd_out]
    assert cfg.constants_out is not None
    assert cfg.layout_test_c_out is not None
    consts_text = outputs[cfg.constants_out]
    layout_text = outputs[cfg.layout_test_c_out]

    assert "// Demo Project\n// MIT License\n" in h_text
    assert "#ifndef DEMO_H\n#define DEMO_H\n" in h_text
    assert "#include <stdbool.h>\n" in h_text
    assert "#include <stdint.h>\n" in h_text
    assert "typedef enum DKind {" in h_text
    assert "uint8_t tags[2][2];" in h_text
    assert "void* demo_make(const DVec * v, double (*cb)(double a));" in h_text

    assert "from libcpp cimport bool" in pxd_text
    assert "from libc.stdint cimport uint8_t" in pxd_text
    assert "ctypedef enum DKind:" in pxd_text

    assert "DEMO_OK = 0" in consts_text
    assert "DEMO_FLAG = True" in consts_text
    assert "class DKind(IntEnum):" in consts_text

    assert "size_t demoLayout(size_t index)" in layout_text
    assert "offsetof(DVec, x)" in layout_text

    # Before writing, check_abi reports all 4 files as stale
    assert len(check_abi(cfg)) == 4
    generate_abi(cfg)
    assert check_abi(cfg) == []

    # Determinism check
    assert render_abi(cfg) == outputs
