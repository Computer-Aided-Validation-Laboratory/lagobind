# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""lagobind: Python bindings to Zig via Cython, for rabbits."""

from lagobind.build import setup
from lagobind.codegen import CodegenError, check_abi, generate_abi, render_abi
from lagobind.config import (
    ConfigError,
    ELinkMode,
    EOptimizeMode,
    ExtensionConfig,
    LagobindConfig,
    load_config,
)

__all__ = [
    "CodegenError",
    "ConfigError",
    "ELinkMode",
    "EOptimizeMode",
    "ExtensionConfig",
    "LagobindConfig",
    "check_abi",
    "generate_abi",
    "load_config",
    "render_abi",
    "setup",
]
