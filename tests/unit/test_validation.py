# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""Dedicated input-validation and error-handling test suite."""

from pathlib import Path

import pytest

from lagobind.cli import main as cli_main
from lagobind.codegen import CodegenError, check_abi, parse_zig_abi, render_abi
from lagobind.config import ConfigError, load_config
from lagobind.init import (
    format_zig_zon_name,
    init_project,
    normalize_package_name,
)


def test_missing_config_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(config_path=tmp_path / "missing.toml")


def test_missing_lagobind_table(tmp_path: Path) -> None:
    toml = tmp_path / "pyproject.toml"
    toml.write_text("[project]\nname = 'foo'\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="Missing \\[tool.lagobind\\]"):
        load_config(config_path=toml)


def test_missing_required_keys(tmp_path: Path) -> None:
    toml = tmp_path / "pyproject.toml"
    toml.write_text("[tool.lagobind]\nheader-out = 'a.h'\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="zig-abi-file"):
        load_config(config_path=toml)


def test_unknown_config_key(tmp_path: Path) -> None:
    toml = tmp_path / "pyproject.toml"
    toml.write_text(
        "[tool.lagobind]\n"
        "zig-abi-file = 'a.zig'\n"
        "header-out = 'a.h'\n"
        "pxd-out = 'a.pxd'\n"
        "bogus-key = 123\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="Unknown keys"):
        load_config(config_path=toml)


def test_invalid_link_mode(tmp_path: Path) -> None:
    toml = tmp_path / "pyproject.toml"
    toml.write_text(
        "[tool.lagobind]\n"
        "zig-abi-file = 'a.zig'\n"
        "header-out = 'a.h'\n"
        "pxd-out = 'a.pxd'\n"
        "link-mode = 'shared'\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="link-mode"):
        load_config(config_path=toml)


def test_malformed_type_aliases(tmp_path: Path) -> None:
    toml = tmp_path / "pyproject.toml"
    toml.write_text(
        "[tool.lagobind]\n"
        "zig-abi-file = 'a.zig'\n"
        "header-out = 'a.h'\n"
        "pxd-out = 'a.pxd'\n"
        "type-aliases = { '123bad' = 'double' }\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="Invalid Zig alias"):
        load_config(config_path=toml)


def test_missing_zig_abi_file(tmp_path: Path) -> None:
    toml = tmp_path / "pyproject.toml"
    toml.write_text(
        "[tool.lagobind]\n"
        "zig-abi-file = 'does_not_exist.zig'\n"
        "header-out = 'a.h'\n"
        "pxd-out = 'a.pxd'\n",
        encoding="utf-8",
    )
    cfg = load_config(config_path=toml)
    with pytest.raises(CodegenError, match="not found"):
        render_abi(cfg)


def test_unsupported_constant_value() -> None:
    with pytest.raises(CodegenError, match="Unsupported ABI constant value"):
        parse_zig_abi('pub const X: u32 = compute();')


def test_unsupported_type_in_codegen(tmp_path: Path) -> None:
    (tmp_path / "a.zig").write_text(
        "pub export fn f(x: UnknownType) void {}\n", encoding="utf-8"
    )
    toml = tmp_path / "pyproject.toml"
    toml.write_text(
        "[tool.lagobind]\n"
        "zig-abi-file = 'a.zig'\n"
        "header-out = 'a.h'\n"
        "pxd-out = 'a.pxd'\n",
        encoding="utf-8",
    )
    cfg = load_config(config_path=toml)
    with pytest.raises(CodegenError, match="Unsupported Zig ABI type"):
        render_abi(cfg)


def test_stale_check_cli_fails(tmp_path: Path) -> None:
    (tmp_path / "a.zig").write_text(
        "pub export fn f() void {}\n", encoding="utf-8"
    )
    toml = tmp_path / "pyproject.toml"
    toml.write_text(
        "[tool.lagobind]\n"
        "zig-abi-file = 'a.zig'\n"
        "header-out = 'a.h'\n"
        "pxd-out = 'a.pxd'\n",
        encoding="utf-8",
    )
    cfg = load_config(config_path=toml)
    with pytest.raises(CodegenError, match="Stale or missing"):
        check_abi(cfg, raise_on_stale=True)
    rc = cli_main(["gen", "--config", str(toml), "--check"])
    assert rc == 1


def test_init_naming_and_overwrite_guard(tmp_path: Path) -> None:
    assert normalize_package_name("my-solver") == "my_solver"
    assert format_zig_zon_name("fn") == '@"fn"'
    assert format_zig_zon_name("my_solver") == "my_solver"
    with pytest.raises(ConfigError, match="Invalid project name"):
        normalize_package_name("123-bad")
    with pytest.raises(ConfigError, match="Invalid project name"):
        normalize_package_name("class")

    proj = tmp_path / "demo_proj"
    proj.mkdir()
    (proj / "pyproject.toml").write_text("existing", encoding="utf-8")
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        init_project(proj, name="demo_proj", force=False, run_gen=False)
