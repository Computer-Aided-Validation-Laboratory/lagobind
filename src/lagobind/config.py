# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""Configuration loading and validation for lagobind."""

import re
import tomllib
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class ConfigError(ValueError):
    """Raised when lagobind configuration is missing or invalid."""


class ELinkMode(str, Enum):
    """Supported linking modes for the compiled Zig library."""

    DYNAMIC = "dynamic"
    STATIC = "static"


class EOptimizeMode(str, Enum):
    """Supported Zig optimization modes."""

    DEBUG = "Debug"
    RELEASE_SAFE = "ReleaseSafe"
    RELEASE_FAST = "ReleaseFast"
    RELEASE_SMALL = "ReleaseSmall"


@dataclass(slots=True)
class ExtensionConfig:
    """Configuration for a single Cython extension module."""

    name: str
    sources: tuple[str, ...]
    include_dirs: tuple[str, ...]
    use_numpy: bool
    annotate: bool
    extra_compile_args_unix: tuple[str, ...]
    extra_compile_args_windows: tuple[str, ...]


@dataclass(slots=True)
class LagobindConfig:
    """Validated [tool.lagobind] configuration."""

    project_root: Path
    zig_abi_file: Path
    zig_api_file: Path | None
    fn_prefix: str
    header_out: Path
    pxd_out: Path
    header_guard: str
    header_include: str
    constant_prefix: str
    type_prefix: str
    type_aliases: dict[str, str]
    license_banner: tuple[str, ...]
    constants_out: Path | None
    constants_include: tuple[str, ...]
    layout_test_c_out: Path | None
    layout_test_fn: str
    zig_build_step: str
    zig_static_build_step: str
    lib_name: str
    link_mode: ELinkMode
    optimize: EOptimizeMode
    strip: bool
    package_lib_dir: Path | None
    forks_env_var: str | None
    cpu_x86_64: str | None
    macos_min_version: str
    extensions: tuple[ExtensionConfig, ...]


_ALLOWED_TOP_KEYS = frozenset(
    {
        "zig-abi-file",
        "zig-api-file",
        "fn-prefix",
        "header-out",
        "pxd-out",
        "header-guard",
        "header-include",
        "constant-prefix",
        "type-prefix",
        "type-aliases",
        "license-banner",
        "constants-out",
        "constants-include",
        "layout-test-c-out",
        "layout-test-fn",
        "zig-build-step",
        "zig-static-build-step",
        "lib-name",
        "link-mode",
        "optimize",
        "strip",
        "package-lib-dir",
        "forks-env-var",
        "cpu-x86-64",
        "macos-min-version",
        "extensions",
    }
)

_ALLOWED_EXT_KEYS = frozenset(
    {
        "name",
        "sources",
        "include-dirs",
        "use-numpy",
        "annotate",
        "extra-compile-args-unix",
        "extra-compile-args-windows",
    }
)

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_C_TYPE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_\s\*]*$")


def _derive_header_guard(header_out: Path) -> str:
    stem = re.sub(r"[^A-Za-z0-9]+", "_", header_out.name).strip("_").upper()
    if not stem or stem[0].isdigit():
        stem = f"H_{stem}"
    return stem


def _require_str(
    table: dict[str, object],
    key: str,
    *,
    allow_empty: bool = False,
) -> str:
    if key not in table:
        raise ConfigError(f"Missing required [tool.lagobind] key: '{key}'")
    value = table[key]
    if not isinstance(value, str):
        raise ConfigError(
            f"[tool.lagobind].{key} must be a string, got "
            f"{type(value).__name__}"
        )
    if not allow_empty and not value.strip():
        raise ConfigError(f"[tool.lagobind].{key} must not be empty")
    return value


def _optional_str(
    table: dict[str, object],
    key: str,
    default: str | None = None,
    *,
    allow_empty: bool = False,
) -> str | None:
    if key not in table:
        return default
    value = table[key]
    if not isinstance(value, str):
        raise ConfigError(
            f"[tool.lagobind].{key} must be a string, got "
            f"{type(value).__name__}"
        )
    if not allow_empty and not value.strip():
        raise ConfigError(f"[tool.lagobind].{key} must not be empty")
    return value


def _optional_bool(
    table: dict[str, object],
    key: str,
    default: bool,
    *,
    section: str = "[tool.lagobind]",
) -> bool:
    if key not in table:
        return default
    value = table[key]
    if not isinstance(value, bool):
        raise ConfigError(
            f"{section}.{key} must be a boolean, got {type(value).__name__}"
        )
    return value


def _optional_str_list(
    table: dict[str, object],
    key: str,
    *,
    section: str = "[tool.lagobind]",
) -> tuple[str, ...]:
    if key not in table:
        return ()
    value = table[key]
    if not isinstance(value, list):
        raise ConfigError(
            f"{section}.{key} must be a list of strings, got "
            f"{type(value).__name__}"
        )
    result: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ConfigError(
                f"{section}.{key} elements must be strings, got "
                f"{type(item).__name__}"
            )
        result.append(item)
    return tuple(result)


def _parse_type_aliases(table: dict[str, object]) -> dict[str, str]:
    if "type-aliases" not in table:
        return {}
    raw = table["type-aliases"]
    if not isinstance(raw, dict):
        raise ConfigError(
            "[tool.lagobind].type-aliases must be a table of Zig->C type names"
        )
    aliases: dict[str, str] = {}
    for zig_name, c_name in raw.items():
        if not isinstance(zig_name, str) or not _IDENT_RE.match(zig_name):
            raise ConfigError(
                f"Invalid Zig alias name in type-aliases: {zig_name!r}"
            )
        if (
            not isinstance(c_name, str)
            or not c_name.strip()
            or not _C_TYPE_RE.match(c_name.strip())
        ):
            raise ConfigError(
                f"Invalid C type target in type-aliases for {zig_name!r}: "
                f"{c_name!r}"
            )
        aliases[zig_name] = c_name.strip()
    return aliases


def _parse_extensions(table: dict[str, object]) -> tuple[ExtensionConfig, ...]:
    if "extensions" not in table:
        return ()
    raw = table["extensions"]
    if not isinstance(raw, list):
        raise ConfigError(
            "[tool.lagobind].extensions must be an array of tables"
        )
    extensions: list[ExtensionConfig] = []
    for idx, entry in enumerate(raw):
        section = f"[tool.lagobind.extensions[{idx}]]"
        if not isinstance(entry, dict):
            raise ConfigError(f"{section} must be a table")
        unknown = set(entry.keys()) - _ALLOWED_EXT_KEYS
        if unknown:
            unknown_str = ", ".join(sorted(unknown))
            raise ConfigError(f"Unknown keys in {section}: {unknown_str}")
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ConfigError(f"{section}.name must be a non-empty string")
        sources = _optional_str_list(entry, "sources", section=section)
        if not sources:
            raise ConfigError(
                f"{section}.sources must be a non-empty list of strings"
            )
        include_dirs = _optional_str_list(
            entry, "include-dirs", section=section
        )
        use_numpy = _optional_bool(
            entry, "use-numpy", False, section=section
        )
        annotate = _optional_bool(entry, "annotate", False, section=section)
        compile_unix = _optional_str_list(
            entry, "extra-compile-args-unix", section=section
        )
        compile_win = _optional_str_list(
            entry, "extra-compile-args-windows", section=section
        )
        extensions.append(
            ExtensionConfig(
                name=name.strip(),
                sources=sources,
                include_dirs=include_dirs,
                use_numpy=use_numpy,
                annotate=annotate,
                extra_compile_args_unix=compile_unix,
                extra_compile_args_windows=compile_win,
            )
        )
    return tuple(extensions)


def _resolve_path(root: Path, rel_or_abs: str) -> Path:
    path = Path(rel_or_abs)
    if path.is_absolute():
        return path
    return root / path


def load_config(
    config_path: Path | None = None,
    project_root: Path | None = None,
) -> LagobindConfig:
    """Load and validate [tool.lagobind] from pyproject.toml or a TOML file."""
    if config_path is None:
        root = (project_root or Path.cwd()).resolve()
        toml_path = root / "pyproject.toml"
    else:
        toml_path = config_path.resolve()
        root = (project_root or toml_path.parent).resolve()

    if not toml_path.is_file():
        raise ConfigError(f"Configuration file not found: {toml_path}")

    try:
        raw_text = toml_path.read_text(encoding="utf-8")
        parsed = tomllib.loads(raw_text)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(
            f"Failed to parse TOML configuration {toml_path}: {exc}"
        ) from exc

    tool_table = parsed.get("tool")
    if isinstance(tool_table, dict) and "lagobind" in tool_table:
        cfg = tool_table["lagobind"]
    elif "lagobind" in parsed:
        cfg = parsed["lagobind"]
    else:
        raise ConfigError(
            f"Missing [tool.lagobind] table in {toml_path}"
        )

    if not isinstance(cfg, dict):
        raise ConfigError(
            f"[tool.lagobind] in {toml_path} must be a TOML table"
        )

    unknown = set(cfg.keys()) - _ALLOWED_TOP_KEYS
    if unknown:
        unknown_str = ", ".join(sorted(unknown))
        raise ConfigError(
            f"Unknown keys in [tool.lagobind]: {unknown_str}"
        )

    zig_abi_rel = _require_str(cfg, "zig-abi-file")
    header_rel = _require_str(cfg, "header-out")
    pxd_rel = _require_str(cfg, "pxd-out")

    header_out = _resolve_path(root, header_rel)
    pxd_out = _resolve_path(root, pxd_rel)
    zig_abi_file = _resolve_path(root, zig_abi_rel)

    zig_api_rel = _optional_str(cfg, "zig-api-file")
    zig_api_file = _resolve_path(root, zig_api_rel) if zig_api_rel else None

    default_fn_prefix = f"{header_out.stem}_" if zig_api_file else ""
    fn_prefix = (
        _optional_str(
            cfg, "fn-prefix", default_fn_prefix, allow_empty=True
        )
        or ""
    )

    header_guard = (
        _optional_str(cfg, "header-guard")
        or _derive_header_guard(header_out)
    )
    if not _IDENT_RE.match(header_guard):
        raise ConfigError(
            f"[tool.lagobind].header-guard must be a valid C identifier: "
            f"{header_guard!r}"
        )

    header_include = (
        _optional_str(cfg, "header-include") or header_out.name
    )
    constant_prefix = (
        _optional_str(cfg, "constant-prefix", "", allow_empty=True) or ""
    )
    type_prefix = (
        _optional_str(cfg, "type-prefix", "", allow_empty=True) or ""
    )
    type_aliases = _parse_type_aliases(cfg)
    license_banner = _optional_str_list(cfg, "license-banner")

    constants_rel = _optional_str(cfg, "constants-out")
    constants_out = (
        _resolve_path(root, constants_rel) if constants_rel else None
    )
    constants_include = _optional_str_list(cfg, "constants-include")

    layout_rel = _optional_str(cfg, "layout-test-c-out")
    layout_test_c_out = (
        _resolve_path(root, layout_rel) if layout_rel else None
    )
    layout_test_fn = (
        _optional_str(cfg, "layout-test-fn") or "lagobindTestAbiLayout"
    )
    if not _IDENT_RE.match(layout_test_fn):
        raise ConfigError(
            f"[tool.lagobind].layout-test-fn must be a valid C identifier: "
            f"{layout_test_fn!r}"
        )

    zig_build_step = (
        _optional_str(cfg, "zig-build-step") or "python-library"
    )
    zig_static_build_step = (
        _optional_str(cfg, "zig-static-build-step")
        or "python-static-library"
    )
    lib_name = _optional_str(cfg, "lib-name") or ""

    link_mode_str = _optional_str(cfg, "link-mode") or ELinkMode.DYNAMIC.value
    try:
        link_mode = ELinkMode(link_mode_str)
    except ValueError as exc:
        valid = ", ".join(mode.value for mode in ELinkMode)
        raise ConfigError(
            f"[tool.lagobind].link-mode must be one of ({valid}), "
            f"got {link_mode_str!r}"
        ) from exc

    optimize_str = (
        _optional_str(cfg, "optimize") or EOptimizeMode.RELEASE_FAST.value
    )
    try:
        optimize = EOptimizeMode(optimize_str)
    except ValueError as exc:
        valid = ", ".join(mode.value for mode in EOptimizeMode)
        raise ConfigError(
            f"[tool.lagobind].optimize must be one of ({valid}), "
            f"got {optimize_str!r}"
        ) from exc

    strip = _optional_bool(cfg, "strip", True)

    pkg_lib_rel = _optional_str(cfg, "package-lib-dir")
    package_lib_dir = (
        _resolve_path(root, pkg_lib_rel) if pkg_lib_rel else None
    )
    forks_env_var = _optional_str(cfg, "forks-env-var")
    cpu_x86_64 = _optional_str(cfg, "cpu-x86-64")
    macos_min_version = _optional_str(cfg, "macos-min-version") or "11.0"
    extensions = _parse_extensions(cfg)

    return LagobindConfig(
        project_root=root,
        zig_abi_file=zig_abi_file,
        zig_api_file=zig_api_file,
        fn_prefix=fn_prefix,
        header_out=header_out,
        pxd_out=pxd_out,
        header_guard=header_guard,
        header_include=header_include,
        constant_prefix=constant_prefix,
        type_prefix=type_prefix,
        type_aliases=type_aliases,
        license_banner=license_banner,
        constants_out=constants_out,
        constants_include=constants_include,
        layout_test_c_out=layout_test_c_out,
        layout_test_fn=layout_test_fn,
        zig_build_step=zig_build_step,
        zig_static_build_step=zig_static_build_step,
        lib_name=lib_name,
        link_mode=link_mode,
        optimize=optimize,
        strip=strip,
        package_lib_dir=package_lib_dir,
        forks_env_var=forks_env_var,
        cpu_x86_64=cpu_x86_64,
        macos_min_version=macos_min_version,
        extensions=extensions,
    )
