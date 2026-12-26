# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""Unit tests for lagobind Zig C-ABI parser."""

from lagobind.codegen import parse_zig_abi


def test_parse_constants_structs_unions_enums_and_functions() -> None:
    source = """
pub const MY_OK: c_int = 0;
pub const MY_SCALE: f64 = 2.5;
pub const OTHER_SKIP: u32 = 9;

/// Example enum doc
pub const CMode = enum(u32) {
    fast = 0, // inline comment
    accurate = 1,
};

pub const CUnion = extern union {
    as_f64: f64,
    as_u64: u64,
};

/// Example struct doc
pub const CItem = extern struct {
    mode: CMode = .fast, // default value + comment
    flags: u32 = 0,
    matrix: [2][3]f64,
};

pub export fn my_create(
    item: *const CItem, // trailing comment
    cb: ?*const fn (val: f64, ctx: ?*anyopaque) callconv(.c) f64,
) ?*anyopaque {
    return null;
}
"""
    parsed = parse_zig_abi(
        source,
        constant_prefix="MY_",
        type_prefix="C",
    )
    assert [c.name for c in parsed.constants] == ["MY_OK", "MY_SCALE"]
    assert [e.name for e in parsed.enums] == ["CMode"]
    assert [(m.name, m.value) for m in parsed.enums[0].members] == [
        ("fast", "0"),
        ("accurate", "1"),
    ]
    assert [c.name for c in parsed.composites] == ["CUnion", "CItem"]
    assert parsed.composites[1].fields[0].name == "mode"
    assert parsed.composites[1].fields[0].zig_type == "CMode"
    assert parsed.composites[1].fields[1].zig_type == "u32"
    assert len(parsed.functions) == 1
    assert parsed.functions[0].return_type == "?*anyopaque"
    assert len(parsed.functions[0].params) == 2
