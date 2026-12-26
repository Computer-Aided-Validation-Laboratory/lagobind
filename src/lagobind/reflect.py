# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""Comptime reflection of pure Zig API files and C-ABI shim generation."""

import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from lagobind.toolchain import select_zig_runner


class ReflectError(ValueError):
    """Raised when reflecting a pure Zig API file fails."""


@dataclass(slots=True)
class ReflectedConstant:
    """A pub const scalar reflected from pure Zig."""

    name: str
    zig_type: str
    value: str


@dataclass(slots=True)
class ReflectedEnum:
    """A pub enum reflected from pure Zig."""

    name: str
    members: tuple[tuple[str, int], ...]


@dataclass(slots=True)
class ReflectedStruct:
    """A pub struct reflected from pure Zig."""

    name: str
    fields: tuple[tuple[str, str], ...]


@dataclass(slots=True)
class ReflectedFunction:
    """A pub fn reflected from pure Zig."""

    name: str
    params: tuple[tuple[str, str], ...]
    return_type: str
    is_error_union: bool


@dataclass(slots=True)
class ReflectedApi:
    """All reflected declarations from a pure Zig API file."""

    constants: tuple[ReflectedConstant, ...]
    enums: tuple[ReflectedEnum, ...]
    structs: tuple[ReflectedStruct, ...]
    functions: tuple[ReflectedFunction, ...]


_REFLECTOR_ZIG = r"""const std = @import("std");
const api = @import("api");

fn writeAll(bytes: []const u8) void {
    if (bytes.len == 0) {
        return;
    }
    std.debug.print("{s}", .{bytes});
}

fn writeFmt(comptime fmt: []const u8, args: anytype) void {
    var buf: [4096]u8 = undefined;
    const out = std.fmt.bufPrint(&buf, fmt, args) catch @panic("fmt overflow");
    writeAll(out);
}

fn findNamedType(comptime T: type) ?[]const u8 {
    inline for (@typeInfo(api).@"struct".decl_names) |decl_name| {
        const val = @field(api, decl_name);
        if (@TypeOf(val) == type and val == T) {
            return decl_name;
        }
    }
    return null;
}

fn typeToString(comptime T: type) []const u8 {
    if (comptime findNamedType(T)) |named| {
        return named;
    }
    return switch (@typeInfo(T)) {
        .void => "void",
        .bool => "bool",
        .int => |info| switch (T) {
            u8 => "u8",
            u16 => "u16",
            u32 => "u32",
            u64 => "u64",
            i8 => "i8",
            i16 => "i16",
            i32 => "i32",
            i64 => "i64",
            usize => "usize",
            isize => "isize",
            c_int => "c_int",
            c_uint => "c_uint",
            else => @compileError(
                "Unsupported integer type: " ++ @typeName(T)
                    ++ " (signedness=" ++ @tagName(info.signedness) ++ ")"
            ),
        },
        .float => switch (T) {
            f32 => "f32",
            f64 => "f64",
            else => @compileError("Unsupported float type: " ++ @typeName(T)),
        },
        .array => |arr| std.fmt.comptimePrint(
            "[{d}]{s}",
            .{ arr.len, typeToString(arr.child) },
        ),
        .pointer => |ptr| switch (ptr.size) {
            .slice => if (ptr.attrs.@"const")
                "[]const " ++ comptime typeToString(ptr.child)
            else
                "[]" ++ comptime typeToString(ptr.child),
            .one => if (ptr.attrs.@"const")
                "*const " ++ comptime typeToString(ptr.child)
            else
                "*" ++ comptime typeToString(ptr.child),
            else => @compileError("Unsupported pointer type: " ++ @typeName(T)),
        },
        else => @compileError("Unsupported ABI type: " ++ @typeName(T)),
    };
}

pub fn main() void {
    const decl_names = @typeInfo(api).@"struct".decl_names;
    writeAll("{\"constants\":[");
    var first = true;
    inline for (decl_names) |decl_name| {
        const val = @field(api, decl_name);
        const T = @TypeOf(val);
        const ti = @typeInfo(T);
        if (ti == .int or ti == .float or ti == .bool) {
            if (!first) writeAll(",");
            first = false;
            const tstr = typeToString(T);
            writeFmt("{{\"name\":\"{s}\",\"type\":\"{s}\",\"value\":\"", .{
                decl_name,
                tstr,
            });
            if (ti == .bool) {
                writeAll(if (val) "true" else "false");
            } else {
                writeFmt("{any}", .{val});
            }
            writeAll("\"}");
        }
    }

    writeAll("],\"enums\":[");
    first = true;
    inline for (decl_names) |decl_name| {
        const val = @field(api, decl_name);
        if (@TypeOf(val) == type and @typeInfo(val) == .@"enum") {
            if (!first) writeAll(",");
            first = false;
            const einfo = @typeInfo(val).@"enum";
            writeFmt("{{\"name\":\"{s}\",\"members\":[", .{decl_name});
            inline for (einfo.field_names, einfo.field_values, 0..) |fname, fval, ii| {
                if (ii > 0) writeAll(",");
                writeFmt("{{\"name\":\"{s}\",\"value\":{d}}}", .{
                    fname,
                    fval,
                });
            }
            writeAll("]}");
        }
    }

    writeAll("],\"structs\":[");
    first = true;
    inline for (decl_names) |decl_name| {
        const val = @field(api, decl_name);
        if (@TypeOf(val) == type and @typeInfo(val) == .@"struct") {
            if (!first) writeAll(",");
            first = false;
            const sinfo = @typeInfo(val).@"struct";
            writeFmt("{{\"name\":\"{s}\",\"fields\":[", .{decl_name});
            inline for (sinfo.field_names, sinfo.field_types, 0..) |fname, ftype, ii| {
                if (ii > 0) writeAll(",");
                writeFmt("{{\"name\":\"{s}\",\"type\":\"{s}\"}}", .{
                    fname,
                    typeToString(ftype),
                });
            }
            writeAll("]}");
        }
    }

    writeAll("],\"functions\":[");
    first = true;
    inline for (decl_names) |decl_name| {
        const val = @field(api, decl_name);
        const T = @TypeOf(val);
        if (@typeInfo(T) == .@"fn") {
            const finfo = @typeInfo(T).@"fn";
            if (finfo.is_generic) continue;
            if (!first) writeAll(",");
            first = false;
            writeFmt("{{\"name\":\"{s}\",\"params\":[", .{decl_name});
            inline for (finfo.param_types, 0..) |maybe_pt, ii| {
                if (ii > 0) writeAll(",");
                const PT = maybe_pt orelse @compileError("generic param");
                writeFmt("\"{s}\"", .{typeToString(PT)});
            }
            const RetT = finfo.return_type orelse void;
            const is_err = @typeInfo(RetT) == .error_union;
            const payload_str = if (is_err)
                typeToString(@typeInfo(RetT).error_union.payload)
            else
                typeToString(RetT);
            writeFmt(
                "],\"ret\":\"{s}\",\"is_error_union\":{s}}}",
                .{ payload_str, if (is_err) "true" else "false" },
            );
        }
    }
    writeAll("]}\n");
}
"""


def _extract_param_names(source: str) -> dict[str, list[str]]:
    """Extract parameter names for `pub fn <name>(...)` from Zig source."""
    names_map: dict[str, list[str]] = {}
    fn_re = re.compile(r"pub\s+fn\s+([A-Za-z_]\w*)\s*\(", re.MULTILINE)
    for match in fn_re.finditer(source):
        fn_name = match.group(1)
        idx = match.end()
        depth = 1
        while idx < len(source) and depth > 0:
            if source[idx] == "(":
                depth += 1
            elif source[idx] == ")":
                depth -= 1
            idx += 1
        raw_params = source[match.end() : idx - 1]
        # Strip // comments
        cleaned = "\n".join(
            line.split("//", 1)[0] for line in raw_params.splitlines()
        )
        p_names: list[str] = []
        for entry in cleaned.split(","):
            entry = entry.strip()
            if ":" in entry:
                p_names.append(entry.split(":", 1)[0].strip())
        names_map[fn_name] = p_names
    return names_map


def reflect_zig_api(api_file: Path) -> ReflectedApi:
    """Reflect all pub declarations from a pure Zig API file via Zig comptime."""
    if not api_file.is_file():
        raise ReflectError(f"Zig API file not found: {api_file}")

    source = api_file.read_text(encoding="utf-8")
    param_names_map = _extract_param_names(source)

    with tempfile.TemporaryDirectory(prefix="lagobind_reflect_") as tmp:
        reflector_path = Path(tmp) / "reflect.zig"
        reflector_path.write_text(
            _REFLECTOR_ZIG, encoding="utf-8", newline="\n"
        )
        cmd = [
            *select_zig_runner(),
            "run",
            "-lc",
            "--dep",
            "api",
            f"-Mroot={reflector_path}",
            f"-Mapi={api_file.resolve()}",
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True,
                timeout=60,
            )
        except subprocess.CalledProcessError as exc:
            raise ReflectError(
                f"Failed to reflect Zig API {api_file}:\n{exc.stderr}"
            ) from exc
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ReflectError(
                f"Failed to run Zig reflector on {api_file}: {exc}"
            ) from exc

    try:
        data = json.loads(proc.stderr)
    except json.JSONDecodeError as exc:
        raise ReflectError(
            f"Invalid JSON from Zig reflector: {exc}\nOutput: {proc.stderr}"
        ) from exc

    constants = tuple(
        ReflectedConstant(
            name=c["name"], zig_type=c["type"], value=c["value"]
        )
        for c in data.get("constants", [])
    )
    enums = tuple(
        ReflectedEnum(
            name=e["name"],
            members=tuple((m["name"], int(m["value"])) for m in e["members"]),
        )
        for e in data.get("enums", [])
    )
    structs = tuple(
        ReflectedStruct(
            name=s["name"],
            fields=tuple((f["name"], f["type"]) for f in s["fields"]),
        )
        for s in data.get("structs", [])
    )

    functions: list[ReflectedFunction] = []
    for fn in data.get("functions", []):
        fn_name = fn["name"]
        p_types: list[str] = fn["params"]
        src_names = param_names_map.get(fn_name, [])
        params: list[tuple[str, str]] = []
        for idx, p_type in enumerate(p_types):
            p_name = src_names[idx] if idx < len(src_names) else f"arg{idx}"
            params.append((p_name, p_type))
        functions.append(
            ReflectedFunction(
                name=fn_name,
                params=tuple(params),
                return_type=fn["ret"],
                is_error_union=bool(fn["is_error_union"]),
            )
        )

    return ReflectedApi(
        constants=constants,
        enums=enums,
        structs=structs,
        functions=tuple(functions),
    )


def _c_type_name(
    zig_type: str,
    *,
    type_prefix: str,
    named_types: set[str],
) -> str:
    if zig_type in named_types:
        return f"{type_prefix}{zig_type}"
    if zig_type.startswith("["):
        end = zig_type.index("]")
        return zig_type[: end + 1] + _c_type_name(
            zig_type[end + 1 :],
            type_prefix=type_prefix,
            named_types=named_types,
        )
    if zig_type.startswith("*const "):
        inner = _c_type_name(
            zig_type[7:], type_prefix=type_prefix, named_types=named_types
        )
        return f"*const {inner}"
    if zig_type.startswith("*"):
        inner = _c_type_name(
            zig_type[1:], type_prefix=type_prefix, named_types=named_types
        )
        return f"*{inner}"
    return zig_type


def generate_c_abi_zig(
    reflected: ReflectedApi,
    *,
    api_file: Path,
    abi_file: Path,
    type_prefix: str = "C",
    fn_prefix: str = "",
    constant_prefix: str = "",
) -> str:
    """Render a C-ABI shim `c_<pkg>.zig` from a ReflectedApi."""
    rel_import = os.path.relpath(
        api_file.resolve(), abi_file.resolve().parent
    ).replace("\\", "/")

    enum_names = {e.name for e in reflected.enums}
    struct_names = {s.name for s in reflected.structs}
    named_types = enum_names | struct_names

    needs_errors = any(
        fn.is_error_union
        or any(pt.startswith("[]") for _, pt in fn.params)
        for fn in reflected.functions
    )

    lines: list[str] = [
        f"// Generated by lagobind from {api_file.name}; do not edit.\n",
        'const std = @import("std");\n',
        f'const api = @import("{rel_import}");\n\n',
    ]

    if needs_errors:
        ok_name = f"{constant_prefix}OK" if constant_prefix else "LAGOBIND_OK"
        err_name = (
            f"{constant_prefix}ERR" if constant_prefix else "LAGOBIND_ERR"
        )
        lines.append(f"pub const {ok_name}: c_int = 0;\n")
        lines.append(f"pub const {err_name}: c_int = 1;\n")

    for const in reflected.constants:
        if constant_prefix and not const.name.startswith(constant_prefix):
            continue
        lines.append(
            f"pub const {const.name}: {const.zig_type} = {const.value};\n"
        )

    if needs_errors or reflected.constants:
        lines.append("\n")

    if needs_errors:
        lines.extend(
            [
                (
                    "threadlocal var last_error_msg: [256:0]u8 = "
                    "std.mem.zeroes([256:0]u8);\n\n"
                ),
                "fn setLastError(msg: []const u8) void {\n",
                "    const copy_len = @min(msg.len, last_error_msg.len - 1);\n",
                "    @memcpy(last_error_msg[0..copy_len], msg[0..copy_len]);\n",
                "    last_error_msg[copy_len] = 0;\n",
                "}\n\n",
                f"pub export fn {fn_prefix}last_error() [*:0]const u8 {{\n",
                "    return &last_error_msg;\n",
                "}\n\n",
            ]
        )

    for enum_def in reflected.enums:
        c_name = f"{type_prefix}{enum_def.name}"
        lines.append(f"pub const {c_name} = enum(u32) {{\n")
        for m_name, m_val in enum_def.members:
            lines.append(f"    {m_name} = {m_val},\n")
        lines.append("};\n\n")

    for struct_def in reflected.structs:
        c_name = f"{type_prefix}{struct_def.name}"
        lines.append(f"pub const {c_name} = extern struct {{\n")
        for f_name, f_type in struct_def.fields:
            c_ftype = _c_type_name(
                f_type, type_prefix=type_prefix, named_types=named_types
            )
            lines.append(f"    {f_name}: {c_ftype},\n")
        lines.append("};\n\n")

        # Conversion helpers
        lines.append(
            f"fn toZig_{struct_def.name}(val: {c_name}) api.{struct_def.name} {{\n"
        )
        lines.append("    return .{\n")
        for f_name, f_type in struct_def.fields:
            if f_type in enum_names:
                lines.append(
                    f"        .{f_name} = @enumFromInt(@intFromEnum(val.{f_name})),\n"
                )
            elif f_type in struct_names:
                lines.append(
                    f"        .{f_name} = toZig_{f_type}(val.{f_name}),\n"
                )
            else:
                lines.append(f"        .{f_name} = val.{f_name},\n")
        lines.append("    };\n}\n\n")

        lines.append(
            f"fn fromZig_{struct_def.name}(val: api.{struct_def.name}) {c_name} {{\n"
        )
        lines.append("    return .{\n")
        for f_name, f_type in struct_def.fields:
            if f_type in enum_names:
                lines.append(
                    f"        .{f_name} = @enumFromInt(@intFromEnum(val.{f_name})),\n"
                )
            elif f_type in struct_names:
                lines.append(
                    f"        .{f_name} = fromZig_{f_type}(val.{f_name}),\n"
                )
            else:
                lines.append(f"        .{f_name} = val.{f_name},\n")
        lines.append("    };\n}\n\n")

    for fn in reflected.functions:
        if fn.return_type.startswith("[]"):
            raise ReflectError(
                f"Function '{fn.name}' returns a slice ({fn.return_type}); "
                "caller-owned output buffers must be passed as parameters."
            )

        c_params: list[str] = []
        prep_lines: list[str] = []
        call_args: list[str] = []

        for p_name, p_type in fn.params:
            if p_type.startswith("[]const "):
                elem = p_type[8:]
                c_elem = _c_type_name(
                    elem, type_prefix=type_prefix, named_types=named_types
                )
                c_params.append(f"{p_name}_ptr: [*c]const {c_elem}")
                c_params.append(f"{p_name}_len: usize")
                prep_lines.append(
                    f"    const {p_name}_slice: []const {c_elem} = "
                    f"if ({p_name}_len == 0) &.{{}} "
                    f"else {p_name}_ptr[0..{p_name}_len];\n"
                )
                call_args.append(f"{p_name}_slice")
            elif p_type.startswith("[]"):
                elem = p_type[2:]
                c_elem = _c_type_name(
                    elem, type_prefix=type_prefix, named_types=named_types
                )
                c_params.append(f"{p_name}_ptr: [*c]{c_elem}")
                c_params.append(f"{p_name}_len: usize")
                prep_lines.append(
                    f"    const {p_name}_slice: []{c_elem} = "
                    f"if ({p_name}_len == 0) &.{{}} "
                    f"else {p_name}_ptr[0..{p_name}_len];\n"
                )
                call_args.append(f"{p_name}_slice")
            elif p_type in enum_names:
                c_t = f"{type_prefix}{p_type}"
                c_params.append(f"{p_name}: {c_t}")
                call_args.append(
                    f"@enumFromInt(@intFromEnum({p_name}))"
                )
            elif p_type in struct_names:
                c_t = f"{type_prefix}{p_type}"
                c_params.append(f"{p_name}: {c_t}")
                call_args.append(f"toZig_{p_type}({p_name})")
            elif p_type.startswith("*const ") and p_type[7:] in struct_names:
                inner = p_type[7:]
                c_t = f"{type_prefix}{inner}"
                c_params.append(f"{p_name}: *const {c_t}")
                prep_lines.append(
                    f"    const {p_name}_zig = toZig_{inner}({p_name}.*);\n"
                )
                call_args.append(f"&{p_name}_zig")
            else:
                c_t = _c_type_name(
                    p_type, type_prefix=type_prefix, named_types=named_types
                )
                c_params.append(f"{p_name}: {c_t}")
                call_args.append(p_name)

        c_ret = _c_type_name(
            fn.return_type, type_prefix=type_prefix, named_types=named_types
        )
        if fn.is_error_union:
            if fn.return_type != "void":
                c_params.append(f"out_result: *{c_ret}")
            export_ret = "c_int"
        else:
            export_ret = c_ret

        params_str = ", ".join(c_params)
        lines.append(
            f"pub export fn {fn_prefix}{fn.name}({params_str}) {export_ret} {{\n"
        )
        lines.extend(prep_lines)
        call_expr = f"api.{fn.name}({', '.join(call_args)})"

        if fn.is_error_union:
            lines.append(f"    const res = {call_expr} catch |err| {{\n")
            lines.append("        setLastError(@errorName(err));\n")
            lines.append("        return 1;\n")
            lines.append("    };\n")
            if fn.return_type != "void":
                if fn.return_type in struct_names:
                    lines.append(
                        f"    out_result.* = fromZig_{fn.return_type}(res);\n"
                    )
                elif fn.return_type in enum_names:
                    lines.append(
                        "    out_result.* = @enumFromInt(@intFromEnum(res));\n"
                    )
                else:
                    lines.append("    out_result.* = res;\n")
            else:
                lines.append("    _ = res;\n")
            lines.append("    return 0;\n")
        else:
            if fn.return_type == "void":
                lines.append(f"    {call_expr};\n")
            elif fn.return_type in struct_names:
                lines.append(
                    f"    return fromZig_{fn.return_type}({call_expr});\n"
                )
            elif fn.return_type in enum_names:
                lines.append(
                    f"    return @enumFromInt(@intFromEnum({call_expr}));\n"
                )
            else:
                lines.append(f"    return {call_expr};\n")
        lines.append("}\n\n")

    return "".join(lines)
