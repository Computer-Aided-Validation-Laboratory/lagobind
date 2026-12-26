# ------------------------------------------------------------------------------
# Lagobind: Python bindings to Zig, for rabbits.
#
# Copyright (c) 2026 scepticalrabbit (Lloyd Fletcher)
# Licensed under the MIT License (see LICENSE file for details)
#
# Authors: scepticalrabbit (Lloyd Fletcher)
# ------------------------------------------------------------------------------
"""Setuptools build orchestration for Zig + Cython extensions."""

import os
import platform
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from Cython.Build import cythonize
from setuptools import Extension
from setuptools import setup as setuptools_setup
from setuptools.command.build_ext import build_ext
from setuptools.command.build_py import build_py
from setuptools.command.egg_info import egg_info

from lagobind.codegen import check_abi
from lagobind.config import (
    ConfigError,
    ELinkMode,
    EOptimizeMode,
    LagobindConfig,
    load_config,
)
from lagobind.toolchain import get_zig_target_args, select_zig_runner


@dataclass(slots=True)
class PlatformInfo:
    """Platform-specific shared/static library naming and RPATH settings."""

    system: str
    shared_ext: str
    shared_prefix: str
    static_ext: str
    static_prefix: str
    runtime_lib_dir: str


def get_platform_info() -> PlatformInfo:
    """Return platform-specific library naming and RPATH conventions."""
    system = platform.system().lower()
    if system == "windows":
        return PlatformInfo(
            system=system,
            shared_ext=".dll",
            shared_prefix="",
            static_ext=".lib",
            static_prefix="",
            runtime_lib_dir="",
        )
    if system == "darwin":
        return PlatformInfo(
            system=system,
            shared_ext=".dylib",
            shared_prefix="lib",
            static_ext=".a",
            static_prefix="lib",
            runtime_lib_dir="@loader_path",
        )
    return PlatformInfo(
        system=system,
        shared_ext=".so",
        shared_prefix="lib",
        static_ext=".a",
        static_prefix="lib",
        runtime_lib_dir="$ORIGIN",
    )


def shared_lib_filename(lib_name: str, info: PlatformInfo) -> str:
    """Return platform shared library filename (e.g. libc_foo.so)."""
    return f"{info.shared_prefix}{lib_name}{info.shared_ext}"


def static_lib_filename(lib_name: str, info: PlatformInfo) -> str:
    """Return platform static library filename (e.g. libc_foo.a)."""
    return f"{info.static_prefix}{lib_name}{info.static_ext}"


def _resolve_link_mode(config: LagobindConfig) -> ELinkMode:
    env_mode = os.environ.get("LAGOBIND_LINK_MODE", "").strip()
    if not env_mode:
        return config.link_mode
    try:
        return ELinkMode(env_mode)
    except ValueError as exc:
        valid = ", ".join(m.value for m in ELinkMode)
        raise ConfigError(
            f"Invalid LAGOBIND_LINK_MODE={env_mode!r}; expected one of: "
            f"{valid}"
        ) from exc


def _resolve_optimize_mode(config: LagobindConfig) -> EOptimizeMode:
    env_opt = os.environ.get("LAGOBIND_OPTIMIZE", "").strip()
    if not env_opt:
        return config.optimize
    try:
        return EOptimizeMode(env_opt)
    except ValueError as exc:
        valid = ", ".join(m.value for m in EOptimizeMode)
        raise ConfigError(
            f"Invalid LAGOBIND_OPTIMIZE={env_opt!r}; expected one of: "
            f"{valid}"
        ) from exc


def _package_name_from_dir(
    project_root: Path, package_lib_dir: Path
) -> tuple[str, Path]:
    """Return (dotted_package_name, relative_package_path) for package_lib_dir."""
    rel = package_lib_dir.resolve().relative_to(project_root.resolve())
    parts = rel.parts
    if parts and parts[0] == "src":
        parts = parts[1:]
    if not parts:
        raise ConfigError(
            f"package-lib-dir must point inside a Python package: "
            f"{package_lib_dir}"
        )
    return ".".join(parts), Path(*parts)


def _find_built_artifact(out_dir: Path, filename: str) -> Path:
    """Locate a built library inside out_dir or out_dir/lib or out_dir/bin."""
    candidates = [
        out_dir / filename,
        out_dir / "lib" / filename,
        out_dir / "bin" / filename,
    ]
    for path in candidates:
        if path.is_file():
            return path
    raise RuntimeError(
        f"Expected Zig build output '{filename}' not found in {out_dir} "
        f"(checked root, lib/, bin/)."
    )


def build_zig_library(
    config: LagobindConfig,
    out_dir: Path,
    *,
    link_mode: ELinkMode,
    optimize: EOptimizeMode,
) -> None:
    """Compile the Zig library for the selected link_mode into out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    step = (
        config.zig_static_build_step
        if link_mode == ELinkMode.STATIC
        else config.zig_build_step
    )
    target_args = get_zig_target_args(
        cpu_x86_64=config.cpu_x86_64,
        macos_min_version=config.macos_min_version,
    )
    fork_args: list[str] = []
    if config.forks_env_var:
        raw_forks = os.environ.get(config.forks_env_var, "")
        for fork_path in raw_forks.split(os.pathsep):
            if fork_path:
                fork_args.append(f"--fork={fork_path}")

    zig_args = [
        "build",
        step,
        f"-Doptimize={optimize.value}",
        f"-Dstrip={'true' if config.strip else 'false'}",
        "--prefix",
        str(out_dir.resolve()),
        *target_args,
        *fork_args,
    ]
    subprocess.check_call(
        select_zig_runner() + zig_args,
        cwd=config.project_root,
    )


def _build_extensions(
    config: LagobindConfig,
    *,
    link_mode: ELinkMode,
    pinfo: PlatformInfo,
) -> list[Extension]:
    is_windows = pinfo.system == "windows"
    is_darwin = pinfo.system == "darwin"

    ext_modules: list[Extension] = []
    for ext_cfg in config.extensions:
        include_dirs: list[str] = []
        if ext_cfg.use_numpy:
            import numpy

            include_dirs.append(numpy.get_include())
        for inc in ext_cfg.include_dirs:
            inc_path = Path(inc)
            if not inc_path.is_absolute():
                inc_path = config.project_root / inc_path
            include_dirs.append(str(inc_path))

        if is_windows:
            compile_args = list(ext_cfg.extra_compile_args_windows)
            link_args = [
                "msvcrt.lib",
                "ucrt.lib",
                "vcruntime.lib",
                "kernel32.lib",
            ]
            runtime_lib_dirs: list[str] = []
        elif is_darwin:
            compile_args = list(ext_cfg.extra_compile_args_unix)
            link_args = (
                ["-Wl,-rpath,@loader_path"]
                if link_mode == ELinkMode.DYNAMIC
                else []
            )
            runtime_lib_dirs = (
                [pinfo.runtime_lib_dir]
                if link_mode == ELinkMode.DYNAMIC
                else []
            )
        else:
            compile_args = list(ext_cfg.extra_compile_args_unix)
            link_args = []
            runtime_lib_dirs = (
                [pinfo.runtime_lib_dir]
                if link_mode == ELinkMode.DYNAMIC
                else []
            )

        libraries = (
            [config.lib_name]
            if (link_mode == ELinkMode.DYNAMIC and config.lib_name)
            else []
        )

        ext = Extension(
            name=ext_cfg.name,
            sources=list(ext_cfg.sources),
            include_dirs=include_dirs,
            libraries=libraries,
            library_dirs=[],
            runtime_library_dirs=runtime_lib_dirs,
            extra_compile_args=compile_args,
            extra_link_args=link_args,
        )
        ext_modules.extend(cythonize(ext, annotate=ext_cfg.annotate))
    return ext_modules


def setup(
    *,
    config_path: Path | None = None,
    project_root: Path | None = None,
    pre_build: Callable[[], None] | None = None,
    **kwargs: object,
) -> None:
    """Run setuptools.setup() configured from [tool.lagobind]."""
    config = load_config(config_path=config_path, project_root=project_root)
    if not config.lib_name:
        raise ConfigError(
            "[tool.lagobind].lib-name is required for building extensions"
        )
    if not config.extensions:
        raise ConfigError(
            "At least one [[tool.lagobind.extensions]] entry is required "
            "for building extensions"
        )

    link_mode = _resolve_link_mode(config)
    optimize = _resolve_optimize_mode(config)
    pinfo = get_platform_info()

    pkg_name: str | None = None
    pkg_rel_path: Path | None = None
    if link_mode == ELinkMode.DYNAMIC:
        if config.package_lib_dir is None:
            raise ConfigError(
                "[tool.lagobind].package-lib-dir is required when "
                "link-mode = 'dynamic'"
            )
        pkg_name, pkg_rel_path = _package_name_from_dir(
            config.project_root, config.package_lib_dir
        )

    class LagobindEggInfo(egg_info):
        def run(self) -> None:
            if pre_build is not None:
                pre_build()
            super().run()

    class LagobindBuildPy(build_py):
        def run(self) -> None:
            if pre_build is not None:
                pre_build()
            if link_mode == ELinkMode.DYNAMIC:
                self.run_command("build_ext")
                assert config.package_lib_dir is not None
                assert pkg_rel_path is not None
                lib_file = shared_lib_filename(config.lib_name, pinfo)
                generated = Path(self.build_lib) / pkg_rel_path / lib_file
                source_dst = config.package_lib_dir / lib_file
                if generated.is_file():
                    source_dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(generated, source_dst)
            super().run()

        def _get_data_files(self) -> list[tuple[str, str, str, list[str]]]:
            data_files: list[tuple[str, str, str, list[str]]] = (
                super()._get_data_files()  # type: ignore[attr-defined]
            )
            if (
                link_mode == ELinkMode.DYNAMIC
                and pkg_name is not None
                and pkg_rel_path is not None
                and config.package_lib_dir is not None
            ):
                lib_file = shared_lib_filename(config.lib_name, pinfo)
                generated = Path(self.build_lib) / pkg_rel_path / lib_file
                if generated.is_file():
                    data_files.append(
                        (
                            pkg_name,
                            str(config.package_lib_dir),
                            str(Path(self.build_lib) / pkg_rel_path),
                            [generated.name],
                        )
                    )
            return data_files

    class LagobindBuildExt(build_ext):
        def run(self) -> None:
            if pre_build is not None:
                pre_build()
            check_abi(config, raise_on_stale=True)

            build_temp_path = Path(self.build_temp)
            build_temp_path.mkdir(parents=True, exist_ok=True)

            if link_mode == ELinkMode.STATIC:
                zig_out_dir = build_temp_path / "zig_static"
                build_zig_library(
                    config,
                    zig_out_dir,
                    link_mode=link_mode,
                    optimize=optimize,
                )
                static_name = static_lib_filename(config.lib_name, pinfo)
                static_path = _find_built_artifact(zig_out_dir, static_name)
                static_str = str(static_path.resolve())
                for ext in self.extensions:
                    if static_str not in ext.extra_objects:
                        ext.extra_objects.append(static_str)
            else:
                assert config.package_lib_dir is not None
                assert pkg_rel_path is not None
                if self.inplace:
                    zig_out_dir = config.package_lib_dir
                else:
                    build_lib_path = Path(self.build_lib)
                    build_lib_path.mkdir(parents=True, exist_ok=True)
                    zig_out_dir = build_lib_path / pkg_rel_path

                build_zig_library(
                    config,
                    zig_out_dir,
                    link_mode=link_mode,
                    optimize=optimize,
                )
                lib_file = shared_lib_filename(config.lib_name, pinfo)
                built_lib = _find_built_artifact(zig_out_dir, lib_file)
                if built_lib.parent != zig_out_dir:
                    shutil.copy2(built_lib, zig_out_dir / lib_file)
                    built_lib = zig_out_dir / lib_file

                src_lib = config.package_lib_dir / lib_file
                if (
                    built_lib.is_file()
                    and built_lib.resolve() != src_lib.resolve()
                    and getattr(self, "editable_mode", False)
                ):
                    src_lib.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(built_lib, src_lib)

                is_windows = pinfo.system == "windows"
                is_darwin = pinfo.system == "darwin"
                if not is_windows and pinfo.runtime_lib_dir not in self.rpath:
                    self.rpath.append(pinfo.runtime_lib_dir)

                zig_dir_str = str(zig_out_dir.resolve())
                if zig_dir_str not in self.library_dirs:
                    self.library_dirs.append(zig_dir_str)

                for ext in self.extensions:
                    if zig_dir_str not in ext.library_dirs:
                        ext.library_dirs.append(zig_dir_str)
                    if (
                        not is_windows
                        and pinfo.runtime_lib_dir
                        not in ext.runtime_library_dirs
                    ):
                        ext.runtime_library_dirs.append(pinfo.runtime_lib_dir)
                    if (
                        is_darwin
                        and "-Wl,-rpath,@loader_path"
                        not in ext.extra_link_args
                    ):
                        ext.extra_link_args.append("-Wl,-rpath,@loader_path")

            super().run()

    ext_modules = _build_extensions(
        config, link_mode=link_mode, pinfo=pinfo
    )

    cmdclass: dict[str, type] = {
        "build_ext": LagobindBuildExt,
        "build_py": LagobindBuildPy,
        "egg_info": LagobindEggInfo,
    }
    if "cmdclass" in kwargs and isinstance(kwargs["cmdclass"], dict):
        merged_cmdclass = dict(cmdclass)
        merged_cmdclass.update(kwargs.pop("cmdclass"))  # type: ignore[arg-type]
        cmdclass = merged_cmdclass

    package_data: dict[str, list[str]] = {}
    if link_mode == ELinkMode.DYNAMIC and pkg_name is not None:
        package_data[pkg_name] = [f"*{pinfo.shared_ext}"]
    if "package_data" in kwargs and isinstance(kwargs["package_data"], dict):
        merged_pd = dict(package_data)
        merged_pd.update(kwargs.pop("package_data"))  # type: ignore[arg-type]
        package_data = merged_pd

    setuptools_setup(
        ext_modules=ext_modules,
        cmdclass=cmdclass,
        zip_safe=False,
        package_data=package_data,
        include_package_data=True,
        **kwargs,  # type: ignore[arg-type]
    )
