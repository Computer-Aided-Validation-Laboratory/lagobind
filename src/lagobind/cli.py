# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""Command-line interface for lagobind."""

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from lagobind.codegen import CodegenError, check_abi, generate_abi
from lagobind.config import ConfigError, ELinkMode, load_config
from lagobind.init import init_project


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lagobind",
        description="Python bindings to Zig via Cython, for rabbits.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    init_p = sub.add_parser(
        "init",
        help="Scaffold a new Zig + Cython project from the quickstart template.",
    )
    init_p.add_argument(
        "project_dir",
        nargs="?",
        type=Path,
        default=None,
        help="Target directory (defaults to current directory).",
    )
    init_p.add_argument(
        "--name",
        type=str,
        default=None,
        help="Distribution/project name (defaults to directory name).",
    )
    init_p.add_argument(
        "--link-mode",
        type=str,
        choices=[m.value for m in ELinkMode],
        default=ELinkMode.DYNAMIC.value,
        help="Initial link mode in pyproject.toml (default: dynamic).",
    )
    init_p.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing files if present.",
    )

    gen_p = sub.add_parser(
        "gen",
        help="Generate C header, Cython .pxd, and optional ABI files.",
    )
    gen_p.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to pyproject.toml or custom TOML config.",
    )
    gen_p.add_argument(
        "--zig-file",
        type=Path,
        default=None,
        help="Override zig-abi-file from configuration.",
    )
    gen_p.add_argument(
        "--header-out",
        type=Path,
        default=None,
        help="Override header-out from configuration.",
    )
    gen_p.add_argument(
        "--pxd-out",
        type=Path,
        default=None,
        help="Override pxd-out from configuration.",
    )
    gen_p.add_argument(
        "--check",
        action="store_true",
        help="Fail with non-zero exit status if generated files are stale.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the `lagobind` CLI."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "init":
            target = init_project(
                args.project_dir,
                name=args.name,
                link_mode=ELinkMode(args.link_mode),
                force=args.force,
            )
            print(f"Initialized lagobind project in {target}")
            return 0

        if args.command == "gen":
            cfg = load_config(config_path=args.config)
            if args.zig_file is not None:
                cfg = replace(cfg, zig_abi_file=args.zig_file.resolve())
            if args.header_out is not None:
                cfg = replace(cfg, header_out=args.header_out.resolve())
            if args.pxd_out is not None:
                cfg = replace(cfg, pxd_out=args.pxd_out.resolve())

            if args.check:
                check_abi(cfg, raise_on_stale=True)
                print("All generated ABI files are up to date.")
            else:
                outputs = generate_abi(cfg)
                for path in outputs:
                    print(f"Wrote {path}")
            return 0
    except (ConfigError, CodegenError, FileExistsError, FileNotFoundError) as exc:
        print(f"lagobind error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
