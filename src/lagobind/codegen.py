# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""Zig C-ABI parser and C / Cython / Python / layout-test code generator."""

import re
from dataclasses import dataclass
from pathlib import Path

from lagobind.config import LagobindConfig
from lagobind.reflect import generate_c_abi_zig, reflect_zig_api


class CodegenError(ValueError):
    """Raised when Zig ABI parsing or code generation fails."""


SCALAR_C_TYPES: dict[str, str] = {
    "f32": "float",
    "f64": "double",
    "u8": "uint8_t",
    "u16": "uint16_t",
    "u32": "uint32_t",
    "u64": "uint64_t",
    "i8": "int8_t",
    "i16": "int16_t",
    "i32": "int32_t",
    "i64": "int64_t",
    "usize": "size_t",
    "isize": "ptrdiff_t",
    "bool": "bool",
    "c_int": "int",
    "c_uint": "unsigned int",
    "void": "void",
}

STDINT_TYPES = frozenset(
    {
        "uint8_t",
        "uint16_t",
        "uint32_t",
        "uint64_t",
        "int8_t",
        "int16_t",
        "int32_t",
        "int64_t",
    }
)
STDDEF_TYPES = frozenset({"size_t", "ptrdiff_t"})
STDBOOL_TYPES = frozenset({"bool"})

_CONST_VALUE_RE = re.compile(
    r"^(?:-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|0x[0-9a-fA-F_]+|true|false)$"
)
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_DIMS_RE = re.compile(r"^((?:\[\d+\])+)(.+)$")
_FN_PTR_RE = re.compile(
    r"^(?:\?)?\*(?:const\s+)?fn\s*\((.*)\)\s*callconv\(\.c\)\s*(.+)$",
    re.DOTALL,
)


@dataclass(slots=True)
class AbiConstant:
    """A pub const scalar exported from Zig."""

    name: str
    zig_type: str
    value: str


@dataclass(slots=True)
class AbiField:
    """A field in an extern struct/union or parameter in a function."""

    name: str
    zig_type: str


@dataclass(slots=True)
class AbiComposite:
    """An extern struct or extern union."""

    name: str
    kind: str  # "struct" or "union"
    fields: tuple[AbiField, ...]
    doc: str


@dataclass(slots=True)
class AbiEnumMember:
    """A single enumerator in a C-ABI backed enum."""

    name: str
    value: str | None


@dataclass(slots=True)
class AbiEnum:
    """A C-ABI backed enum (enum(u32), enum(c_int), etc.)."""

    name: str
    backing_type: str
    members: tuple[AbiEnumMember, ...]
    doc: str


@dataclass(slots=True)
class AbiFunction:
    """A pub export fn declaration."""

    name: str
    return_type: str
    params: tuple[AbiField, ...]


@dataclass(slots=True)
class ParsedAbi:
    """All parsed ABI declarations from a Zig source file."""

    constants: tuple[AbiConstant, ...]
    enums: tuple[AbiEnum, ...]
    composites: tuple[AbiComposite, ...]
    functions: tuple[AbiFunction, ...]


def _strip_line_comments(text: str) -> str:
    """Remove // comments while preserving newlines."""
    lines: list[str] = []
    for line in text.splitlines():
        idx = line.find("//")
        if idx >= 0:
            lines.append(line[:idx])
        else:
            lines.append(line)
    return "\n".join(lines)


def _split_top_level(text: str, sep: str = ",") -> list[str]:
    """Split text by sep, ignoring separators inside (), [], {}."""
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch in "([{":
            depth += 1
            buf.append(ch)
        elif ch in ")]}":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == sep and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if buf:
        parts.append("".join(buf))
    return parts


def _find_matching_brace(source: str, open_idx: int) -> int:
    """Return index of matching '}' for '{' at open_idx."""
    depth = 0
    idx = open_idx
    length = len(source)
    while idx < length:
        ch = source[idx]
        if ch == "/" and idx + 1 < length and source[idx + 1] == "/":
            nl = source.find("\n", idx)
            if nl == -1:
                break
            idx = nl + 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return idx
        idx += 1
    raise CodegenError("Unclosed '{' in Zig ABI source")


def _find_matching_paren(source: str, open_idx: int) -> int:
    """Return index of matching ')' for '(' at open_idx."""
    depth = 0
    idx = open_idx
    length = len(source)
    while idx < length:
        ch = source[idx]
        if ch == "/" and idx + 1 < length and source[idx + 1] == "/":
            nl = source.find("\n", idx)
            if nl == -1:
                break
            idx = nl + 1
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return idx
        idx += 1
    raise CodegenError("Unclosed '(' in Zig function signature")


def _parse_constants(
    source: str,
    *,
    constant_prefix: str,
    type_aliases: dict[str, str],
) -> tuple[AbiConstant, ...]:
    allowed_types = set(SCALAR_C_TYPES.keys()) | set(type_aliases.keys())
    allowed_types.discard("void")
    results: list[AbiConstant] = []
    pattern = re.compile(
        r"^pub const ([A-Za-z_]\w*)\s*:\s*([A-Za-z_]\w*)\s*=\s*([^;\n]+);",
        re.MULTILINE,
    )
    for match in pattern.finditer(source):
        name, zig_type, raw_value = match.groups()
        if constant_prefix and not name.startswith(constant_prefix):
            continue
        if zig_type not in allowed_types:
            raise CodegenError(
                f"Unsupported ABI constant type for {name}: '{zig_type}'"
            )
        value = raw_value.split("//", 1)[0].strip()
        if not _CONST_VALUE_RE.fullmatch(value):
            raise CodegenError(
                f"Unsupported ABI constant value for {name}: {value!r}"
            )
        results.append(
            AbiConstant(
                name=name,
                zig_type=zig_type,
                value=value.replace("_", ""),
            )
        )
    return tuple(results)


def _parse_struct_or_union_fields(
    type_name: str, body: str
) -> tuple[AbiField, ...]:
    cleaned = _strip_line_comments(body)
    fields: list[AbiField] = []
    for raw_entry in _split_top_level(cleaned, ","):
        entry = raw_entry.strip()
        if not entry:
            continue
        if ":" not in entry:
            raise CodegenError(
                f"Malformed field in {type_name}: {entry!r}"
            )
        name_part, rest = entry.split(":", 1)
        field_name = name_part.strip()
        if not _IDENT_RE.match(field_name):
            raise CodegenError(
                f"Invalid field name in {type_name}: {field_name!r}"
            )
        # Strip optional default value (e.g. `flags: u32 = 0`)
        type_part = _split_top_level(rest, "=")[0].strip()
        if not type_part:
            raise CodegenError(
                f"Missing field type for {type_name}.{field_name}"
            )
        fields.append(AbiField(name=field_name, zig_type=type_part))
    return tuple(fields)


def _parse_enum_members(
    enum_name: str, body: str
) -> tuple[AbiEnumMember, ...]:
    cleaned = _strip_line_comments(body)
    members: list[AbiEnumMember] = []
    for raw_entry in _split_top_level(cleaned, ","):
        entry = raw_entry.strip()
        if not entry:
            continue
        if "=" in entry:
            name_part, val_part = entry.split("=", 1)
            member_name = name_part.strip()
            val_str = val_part.strip().replace("_", "")
            if not re.fullmatch(r"-?\d+|0x[0-9a-fA-F]+", val_str):
                raise CodegenError(
                    f"Unsupported enum value for {enum_name}.{member_name}: "
                    f"{val_str!r}"
                )
            members.append(AbiEnumMember(name=member_name, value=val_str))
        else:
            member_name = entry
            members.append(AbiEnumMember(name=member_name, value=None))
        if not _IDENT_RE.match(member_name):
            raise CodegenError(
                f"Invalid enum member name in {enum_name}: {member_name!r}"
            )
    if not members:
        raise CodegenError(f"Enum {enum_name} has no members")
    return tuple(members)


def _parse_composites_and_enums(
    source: str,
    *,
    type_prefix: str,
) -> tuple[tuple[AbiEnum, ...], tuple[AbiComposite, ...]]:
    enums: list[AbiEnum] = []
    composites: list[AbiComposite] = []

    enum_re = re.compile(
        r"^((?:///[^\n]*\n)*)pub const ([A-Za-z_]\w*)\s*=\s*"
        r"enum\(([A-Za-z_]\w*)\)\s*\{",
        re.MULTILINE,
    )
    for match in enum_re.finditer(source):
        doc, name, backing = match.groups()
        if type_prefix and not name.startswith(type_prefix):
            continue
        if backing not in SCALAR_C_TYPES or backing in ("f32", "f64", "bool", "void"):
            raise CodegenError(
                f"Unsupported enum backing type for {name}: '{backing}'"
            )
        open_idx = match.end() - 1
        close_idx = _find_matching_brace(source, open_idx)
        body = source[open_idx + 1 : close_idx]
        members = _parse_enum_members(name, body)
        enums.append(
            AbiEnum(name=name, backing_type=backing, members=members, doc=doc)
        )

    comp_re = re.compile(
        r"^((?:///[^\n]*\n)*)pub const ([A-Za-z_]\w*)\s*=\s*"
        r"extern (struct|union)\s*\{",
        re.MULTILINE,
    )
    for match in comp_re.finditer(source):
        doc, name, kind = match.groups()
        if type_prefix and not name.startswith(type_prefix):
            continue
        open_idx = match.end() - 1
        close_idx = _find_matching_brace(source, open_idx)
        body = source[open_idx + 1 : close_idx]
        fields = _parse_struct_or_union_fields(name, body)
        composites.append(
            AbiComposite(name=name, kind=kind, fields=fields, doc=doc)
        )

    return tuple(enums), tuple(composites)


def _parse_functions(source: str) -> tuple[AbiFunction, ...]:
    functions: list[AbiFunction] = []
    fn_re = re.compile(r"^pub export fn ([A-Za-z_]\w*)\s*\(", re.MULTILINE)
    for match in fn_re.finditer(source):
        fn_name = match.group(1)
        open_paren = match.end() - 1
        close_paren = _find_matching_paren(source, open_paren)
        params_raw = _strip_line_comments(source[open_paren + 1 : close_paren])
        brace_idx = source.find("{", close_paren + 1)
        if brace_idx == -1:
            raise CodegenError(
                f"Missing function body '{{' for exported function {fn_name}"
            )
        ret_type = _strip_line_comments(
            source[close_paren + 1 : brace_idx]
        ).strip()
        if not ret_type:
            raise CodegenError(
                f"Missing return type for exported function {fn_name}"
            )
        params: list[AbiField] = []
        for raw_param in _split_top_level(params_raw, ","):
            entry = raw_param.strip()
            if not entry:
                continue
            if ":" not in entry:
                raise CodegenError(
                    f"Malformed parameter in {fn_name}: {entry!r}"
                )
            p_name, p_type = entry.split(":", 1)
            p_name = p_name.strip()
            p_type = p_type.strip()
            if not _IDENT_RE.match(p_name):
                raise CodegenError(
                    f"Invalid parameter name in {fn_name}: {p_name!r}"
                )
            if not p_type:
                raise CodegenError(
                    f"Missing parameter type for {fn_name}({p_name})"
                )
            params.append(AbiField(name=p_name, zig_type=p_type))
        functions.append(
            AbiFunction(
                name=fn_name,
                return_type=ret_type,
                params=tuple(params),
            )
        )
    return tuple(functions)


def parse_zig_abi(
    source: str,
    *,
    constant_prefix: str = "",
    type_prefix: str = "",
    type_aliases: dict[str, str] | None = None,
) -> ParsedAbi:
    """Parse a Zig C-ABI source string into structured declarations."""
    aliases = type_aliases or {}
    constants = _parse_constants(
        source,
        constant_prefix=constant_prefix,
        type_aliases=aliases,
    )
    enums, composites = _parse_composites_and_enums(
        source,
        type_prefix=type_prefix,
    )
    functions = _parse_functions(source)
    return ParsedAbi(
        constants=constants,
        enums=enums,
        composites=composites,
        functions=functions,
    )


def _format_c_decl(
    zig_type: str,
    name: str,
    *,
    type_aliases: dict[str, str],
    known_types: set[str],
    used_c_types: set[str],
) -> str:
    """Convert a Zig type and declarator name into a C declaration."""
    ztype = " ".join(zig_type.strip().split())
    if not ztype:
        raise CodegenError(f"Empty Zig type for '{name}'")

    # Function pointer / callback: ?*const fn (...) callconv(.c) Ret
    fn_match = _FN_PTR_RE.match(ztype)
    if fn_match:
        params_str, ret_zig = fn_match.groups()
        c_params: list[str] = []
        for raw_p in _split_top_level(params_str, ","):
            entry = raw_p.strip()
            if not entry:
                continue
            if ":" in entry:
                p_name, p_type = entry.split(":", 1)
                c_params.append(
                    _format_c_decl(
                        p_type.strip(),
                        p_name.strip(),
                        type_aliases=type_aliases,
                        known_types=known_types,
                        used_c_types=used_c_types,
                    )
                )
            else:
                c_params.append(
                    _format_c_decl(
                        entry,
                        "",
                        type_aliases=type_aliases,
                        known_types=known_types,
                        used_c_types=used_c_types,
                    )
                )
        args_rendered = ", ".join(c_params) if c_params else "void"
        ptr_decl = f"(*{name})({args_rendered})"
        return _format_c_decl(
            ret_zig.strip(),
            ptr_decl,
            type_aliases=type_aliases,
            known_types=known_types,
            used_c_types=used_c_types,
        )

    # Fixed-size arrays (possibly nested): [N][M]T
    dims_match = _DIMS_RE.match(ztype)
    if dims_match:
        dims, inner = dims_match.groups()
        return (
            _format_c_decl(
                inner.strip(),
                name,
                type_aliases=type_aliases,
                known_types=known_types,
                used_c_types=used_c_types,
            )
            + dims
        )

    # Optional pointer: ?T -> T
    if ztype.startswith("?"):
        return _format_c_decl(
            ztype[1:].strip(),
            name,
            type_aliases=type_aliases,
            known_types=known_types,
            used_c_types=used_c_types,
        )

    # Opaque pointers
    if ztype == "*const anyopaque":
        return f"const void* {name}".rstrip()
    if ztype == "*anyopaque":
        return f"void* {name}".rstrip()

    # Null-terminated C string pointers
    if ztype == "[*:0]const u8":
        return f"const char* {name}".rstrip()
    if ztype == "[*:0]u8":
        return f"char* {name}".rstrip()

    # C pointers and many-item pointers
    for prefix, is_const in (
        ("[*c]const ", True),
        ("[*]const ", True),
        ("*const ", True),
        ("[*c]", False),
        ("[*]", False),
        ("*", False),
    ):
        if ztype.startswith(prefix):
            inner = ztype[len(prefix) :].strip()
            ptr_name = f"* {name}" if name else "*"
            rendered = _format_c_decl(
                inner,
                ptr_name,
                type_aliases=type_aliases,
                known_types=known_types,
                used_c_types=used_c_types,
            )
            return f"const {rendered}" if is_const else rendered

    # Scalar or alias or known composite/enum
    if ztype in type_aliases:
        c_base = type_aliases[ztype]
        used_c_types.add(c_base)
        return f"{c_base} {name}".rstrip()
    if ztype in SCALAR_C_TYPES:
        c_base = SCALAR_C_TYPES[ztype]
        used_c_types.add(c_base)
        return f"{c_base} {name}".rstrip()
    if ztype in known_types:
        return f"{ztype} {name}".rstrip()

    raise CodegenError(
        f"Unsupported Zig ABI type {ztype!r} (for '{name}'). "
        "Add it to [tool.lagobind].type-aliases or export it as an "
        "extern struct/union/enum."
    )


def _render_banner(banner: tuple[str, ...], prefix: str) -> str:
    if not banner:
        return ""
    lines: list[str] = []
    for line in banner:
        if line:
            lines.append(f"{prefix} {line}\n")
        else:
            lines.append(f"{prefix}\n")
    return "".join(lines)


def _const_suffix(zig_type: str) -> str:
    if zig_type == "u32":
        return "u"
    if zig_type == "u64":
        return "ULL"
    if zig_type == "i64":
        return "LL"
    return ""


def _render_python_constants(
    parsed: ParsedAbi,
    *,
    constants_include: tuple[str, ...],
    banner: tuple[str, ...],
) -> str:
    lines: list[str] = []
    banner_str = _render_banner(banner, "#")
    if banner_str:
        lines.append(banner_str)
    lines.append("# Generated by lagobind from the Zig ABI.\n")

    if parsed.enums:
        lines.append("from enum import IntEnum\n")
    lines.append("\n")

    include_set = set(constants_include)
    if include_set:
        known_names = {c.name for c in parsed.constants}
        missing = sorted(include_set - known_names)
        if missing:
            raise CodegenError(
                "constants-include references unknown constants: "
                + ", ".join(missing)
            )

    for const in parsed.constants:
        if include_set and const.name not in include_set:
            continue
        py_val = const.value
        if const.zig_type == "bool":
            py_val = "True" if const.value == "true" else "False"
        lines.append(f"{const.name} = {py_val}\n")

    if parsed.constants and parsed.enums:
        lines.append("\n")

    for enum_def in parsed.enums:
        lines.append(f"\nclass {enum_def.name}(IntEnum):\n")
        next_val = 0
        for member in enum_def.members:
            if member.value is not None:
                int_val = int(member.value, 0)
                lines.append(f"    {member.name} = {member.value}\n")
                next_val = int_val + 1
            else:
                lines.append(f"    {member.name} = {next_val}\n")
                next_val += 1

    return "".join(lines)


def _render_layout_test_c(
    parsed: ParsedAbi,
    *,
    header_include: str,
    layout_test_fn: str,
) -> str:
    lines = [
        "/* Generated C compiler reference by lagobind. */\n",
        f'#include "{header_include}"\n\n',
        f"size_t {layout_test_fn}(size_t index) {{\n",
        "    static const size_t layout[] = {\n",
    ]
    for comp in parsed.composites:
        lines.append(f"        sizeof({comp.name}), _Alignof({comp.name}),\n")
        if comp.kind == "struct":
            for field in comp.fields:
                lines.append(
                    f"        offsetof({comp.name}, {field.name}),\n"
                )
    if not parsed.composites:
        lines.append("        0,\n")
    lines.append("    };\n")
    lines.append("    return layout[index];\n")
    lines.append("}\n")
    return "".join(lines)


def render_abi(config: LagobindConfig) -> dict[Path, str]:
    """Parse config.zig_abi_file (or reflect zig_api_file) and render outputs."""
    outputs: dict[Path, str] = {}
    if config.zig_api_file is not None:
        reflected = reflect_zig_api(config.zig_api_file)
        source = generate_c_abi_zig(
            reflected,
            api_file=config.zig_api_file,
            abi_file=config.zig_abi_file,
            type_prefix=config.type_prefix,
            fn_prefix=config.fn_prefix,
            constant_prefix=config.constant_prefix,
        )
        outputs[config.zig_abi_file] = source
    else:
        if not config.zig_abi_file.is_file():
            raise CodegenError(
                f"Zig ABI source file not found: {config.zig_abi_file}"
            )
        source = config.zig_abi_file.read_text(encoding="utf-8")
    parsed = parse_zig_abi(
        source,
        constant_prefix=config.constant_prefix,
        type_prefix=config.type_prefix,
        type_aliases=config.type_aliases,
    )

    known_types = {e.name for e in parsed.enums} | {
        c.name for c in parsed.composites
    }
    used_c_types: set[str] = set()

    # Pre-render body sections so we know which libc headers/cimports are needed
    h_body: list[str] = []
    pxd_body: list[str] = []

    py_only_consts = (
        set(config.constants_include) if config.constants_out else set()
    )

    for const in parsed.constants:
        suffix = _const_suffix(const.zig_type)
        h_body.append(f"#define {const.name} ({const.value}{suffix})\n")
        if const.name not in py_only_consts:
            decl = _format_c_decl(
                const.zig_type,
                const.name,
                type_aliases=config.type_aliases,
                known_types=known_types,
                used_c_types=used_c_types,
            )
            pxd_body.append(f"    const {decl}\n")

    if parsed.constants:
        h_body.append("\n")
        pxd_body.append("\n")

    for enum_def in parsed.enums:
        if enum_def.doc:
            h_body.append(enum_def.doc)
        h_body.append(f"typedef enum {enum_def.name} {{\n")
        pxd_body.append(f"    ctypedef enum {enum_def.name}:\n")
        for member in enum_def.members:
            if member.value is not None:
                h_body.append(f"    {member.name} = {member.value},\n")
                pxd_body.append(f"        {member.name} = {member.value}\n")
            else:
                h_body.append(f"    {member.name},\n")
                pxd_body.append(f"        {member.name}\n")
        h_body.append(f"}} {enum_def.name};\n\n")
        pxd_body.append("\n")

    for comp in parsed.composites:
        if comp.doc:
            h_body.append(comp.doc)
        h_body.append(f"typedef {comp.kind} {comp.name} {{\n")
        pxd_body.append(f"    ctypedef {comp.kind} {comp.name}:\n")
        for field in comp.fields:
            decl = _format_c_decl(
                field.zig_type,
                field.name,
                type_aliases=config.type_aliases,
                known_types=known_types,
                used_c_types=used_c_types,
            )
            h_body.append(f"    {decl};\n")
            pxd_body.append(f"        {decl}\n")
        h_body.append(f"}} {comp.name};\n\n")
        pxd_body.append("\n")

    for func in parsed.functions:
        arg_decls = [
            _format_c_decl(
                param.zig_type,
                param.name,
                type_aliases=config.type_aliases,
                known_types=known_types,
                used_c_types=used_c_types,
            )
            for param in func.params
        ]
        args_h = ", ".join(arg_decls) if arg_decls else "void"
        args_pxd = ", ".join(arg_decls)
        fn_decl_h = _format_c_decl(
            func.return_type,
            f"{func.name}({args_h})",
            type_aliases=config.type_aliases,
            known_types=known_types,
            used_c_types=used_c_types,
        )
        fn_decl_pxd = _format_c_decl(
            func.return_type,
            f"{func.name}({args_pxd})",
            type_aliases=config.type_aliases,
            known_types=known_types,
            used_c_types=used_c_types,
        )
        h_body.append(f"{fn_decl_h};\n")
        pxd_body.append(f"    {fn_decl_pxd}\n")

    # Assemble .h header
    zig_name = config.zig_abi_file.name
    h_parts: list[str] = [
        _render_banner(config.license_banner, "//"),
        f"/* Generated by lagobind; edit {zig_name}. */\n",
        f"#ifndef {config.header_guard}\n",
        f"#define {config.header_guard}\n",
    ]
    used_stddef = sorted(used_c_types & STDDEF_TYPES)
    used_stdint = sorted(used_c_types & STDINT_TYPES)
    used_stdbool = sorted(used_c_types & STDBOOL_TYPES)

    if used_stdbool:
        h_parts.append("#include <stdbool.h>\n")
    if used_stddef or config.layout_test_c_out is not None:
        h_parts.append("#include <stddef.h>\n")
    if used_stdint:
        h_parts.append("#include <stdint.h>\n")
    h_parts.append("#ifdef __cplusplus\nextern \"C\" {\n#endif\n\n")
    h_parts.extend(h_body)
    h_parts.append("\n#ifdef __cplusplus\n}\n#endif\n#endif\n")

    # Assemble .pxd header
    pxd_parts: list[str] = [
        _render_banner(config.license_banner, "#"),
        f"# Generated by lagobind; edit {zig_name}.\n",
    ]
    if used_stdbool:
        pxd_parts.append("from libcpp cimport bool\n")
    if used_stddef:
        pxd_parts.append(
            f"from libc.stddef cimport {', '.join(used_stddef)}\n"
        )
    if used_stdint:
        pxd_parts.append(
            f"from libc.stdint cimport {', '.join(used_stdint)}\n"
        )
    pxd_parts.append(f'\ncdef extern from "{config.header_include}":\n')
    if pxd_body:
        pxd_parts.extend(pxd_body)
    else:
        pxd_parts.append("    pass\n")

    outputs[config.header_out] = "".join(h_parts)
    outputs[config.pxd_out] = "".join(pxd_parts)

    if config.constants_out is not None:
        outputs[config.constants_out] = _render_python_constants(
            parsed,
            constants_include=config.constants_include,
            banner=config.license_banner,
        )

    if config.layout_test_c_out is not None:
        outputs[config.layout_test_c_out] = _render_layout_test_c(
            parsed,
            header_include=config.header_include,
            layout_test_fn=config.layout_test_fn,
        )

    return outputs


def generate_abi(config: LagobindConfig) -> dict[Path, str]:
    """Generate and write all ABI files configured in config."""
    outputs = render_abi(config)
    for path, content in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    return outputs


def check_abi(
    config: LagobindConfig,
    *,
    raise_on_stale: bool = False,
) -> list[Path]:
    """Check whether generated ABI files match the current Zig ABI source."""
    outputs = render_abi(config)
    stale: list[Path] = []
    for path, expected in outputs.items():
        if not path.is_file():
            stale.append(path)
            continue
        actual = path.read_text(encoding="utf-8")
        if actual != expected:
            stale.append(path)
    if stale and raise_on_stale:
        stale_list = ", ".join(str(p) for p in stale)
        raise CodegenError(
            f"Stale or missing generated ABI file(s): {stale_list}. "
            "Run 'lagobind gen' to regenerate."
        )
    return stale
