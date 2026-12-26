# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""Project scaffolding for `lagobind init`."""

import keyword
import re
import subprocess
import tempfile
from pathlib import Path

from lagobind.codegen import generate_abi
from lagobind.config import ConfigError, ELinkMode, load_config
from lagobind.toolchain import select_zig_runner

_ZIG_KEYWORDS = frozenset(
    {
        "addrspace",
        "align",
        "allowzero",
        "and",
        "anyframe",
        "anytype",
        "asm",
        "async",
        "await",
        "break",
        "callconv",
        "catch",
        "comptime",
        "const",
        "continue",
        "defer",
        "else",
        "enum",
        "errdefer",
        "error",
        "export",
        "extern",
        "fn",
        "for",
        "if",
        "inline",
        "linksection",
        "noalias",
        "noinline",
        "nosuspend",
        "opaque",
        "or",
        "orelse",
        "packed",
        "pub",
        "resume",
        "return",
        "struct",
        "suspend",
        "switch",
        "test",
        "threadlocal",
        "try",
        "union",
        "unreachable",
        "var",
        "volatile",
        "while",
    }
)


def normalize_package_name(dist_name: str) -> str:
    """Normalize a distribution name (e.g. 'my-solver') to a Python/Zig ident."""
    normalized = re.sub(r"[-.\s]+", "_", dist_name.strip()).lower()
    if (
        not normalized
        or not normalized.isidentifier()
        or keyword.iskeyword(normalized)
    ):
        raise ConfigError(
            f"Invalid project name {dist_name!r}: normalized identifier "
            f"{normalized!r} is not a valid Python identifier."
        )
    return normalized


def format_zig_zon_name(pkg_name: str) -> str:
    """Format a package name for build.zig.zon (.name = .foo or .@"fn")."""
    if pkg_name in _ZIG_KEYWORDS:
        return f'@"{pkg_name}"'
    return pkg_name


def probe_zig_zon_metadata(pkg_name: str) -> tuple[str, str]:
    """Run `zig init --minimal` in a temp dir named pkg_name for fingerprint."""
    with tempfile.TemporaryDirectory(prefix="lagobind_init_") as tmp:
        pkg_dir = Path(tmp) / pkg_name
        pkg_dir.mkdir(parents=True, exist_ok=True)
        runner = select_zig_runner()
        subprocess.check_call(
            runner + ["init", "--minimal"],
            cwd=pkg_dir,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        zon_text = (pkg_dir / "build.zig.zon").read_text(encoding="utf-8")

    fp_match = re.search(r"\.fingerprint\s*=\s*(0x[0-9a-fA-F]+)", zon_text)
    ver_match = re.search(
        r'\.minimum_zig_version\s*=\s*"([^"]+)"', zon_text
    )
    fingerprint = fp_match.group(1) if fp_match else "0x0"
    min_zig_version = ver_match.group(1) if ver_match else "0.17.1"
    return fingerprint, min_zig_version


def _template_root() -> Path:
    return Path(__file__).resolve().parent / "templates" / "quickstart"


def _render_template(text: str, replacements: dict[str, str]) -> str:
    result = text
    for key, val in replacements.items():
        result = result.replace(key, val)
    return result


def init_project(
    project_dir: Path | None = None,
    *,
    name: str | None = None,
    link_mode: ELinkMode = ELinkMode.DYNAMIC,
    force: bool = False,
    run_gen: bool = True,
) -> Path:
    """Scaffold a new lagobind project from the bundled quickstart template."""
    target_dir = (
        project_dir.resolve() if project_dir is not None else Path.cwd().resolve()
    )
    dist_name = (name or target_dir.name).strip()
    pkg_name = normalize_package_name(dist_name)
    zon_name = format_zig_zon_name(pkg_name)
    upper_name = pkg_name.upper()

    fingerprint, min_zig_version = probe_zig_zon_metadata(pkg_name)
    replacements = {
        "__DIST_NAME__": dist_name,
        "__PKG_NAME__": pkg_name,
        "__ZON_NAME__": zon_name,
        "__UPPER_NAME__": upper_name,
        "__LINK_MODE__": link_mode.value,
        "__ZIG_FINGERPRINT__": fingerprint,
        "__MIN_ZIG_VERSION__": min_zig_version,
    }

    template_root = _template_root()
    if not template_root.is_dir():
        raise FileNotFoundError(
            f"Bundled quickstart template not found: {template_root}"
        )

    planned_files: list[tuple[Path, str]] = []
    for src_file in sorted(template_root.rglob("*")):
        if not src_file.is_file():
            continue
        rel = src_file.relative_to(template_root)
        rel_str = _render_template(rel.as_posix(), replacements)
        dst_file = target_dir / rel_str
        content = _render_template(
            src_file.read_text(encoding="utf-8"), replacements
        )
        planned_files.append((dst_file, content))

    if not force:
        existing = [dst for dst, _ in planned_files if dst.exists()]
        if existing:
            paths_str = ", ".join(str(p) for p in existing[:5])
            raise FileExistsError(
                f"Refusing to overwrite existing file(s): {paths_str}. "
                "Pass --force to overwrite."
            )

    target_dir.mkdir(parents=True, exist_ok=True)
    for dst_file, content in planned_files:
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        dst_file.write_text(content, encoding="utf-8", newline="\n")

    if run_gen:
        cfg = load_config(project_root=target_dir)
        generate_abi(cfg)

    return target_dir
