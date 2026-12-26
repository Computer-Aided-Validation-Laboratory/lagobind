<h1 align="center">Lagobind</h1>

<p align="center"><strong>Python bindings to Zig, for rabbits.</strong></p>

<p align="center">
  <a href="https://ziglang.org/download/"><img src="https://img.shields.io/badge/Zig-0.17.1-F7A41D?logo=zig&logoColor=white" alt="Zig version"></a>
  <a href="https://pypi.org/project/lagobind/"><img src="https://img.shields.io/badge/python-3.11+-3776AB?logo=python&logoColor=white" alt="Supported Python versions"></a>
  <a href="https://github.com/Computer-Aided-Validation-Laboratory/lagobind/blob/main/LICENSE"><img src="https://img.shields.io/github/license/Computer-Aided-Validation-Laboratory/lagobind" alt="MIT license"></a>
</p>

`lagobind` is a lightweight code-generation and build toolkit for exposing Zig C-ABI libraries to Python via Cython (pure-Python mode). It extracts and generalizes the Zig → C header → Cython `.pxd` → Cython `.py` binding pipeline pioneered in [`riley-raster`](https://github.com/Computer-Aided-Validation-Laboratory/riley-raster).

## Quickstart

Install `lagobind` (bundles `ziglang>=0.17.1` so no separate Zig install is required):

```shell
pip install lagobind
```

Scaffold a new Zig + Cython project:

```shell
lagobind init my-solver
cd my-solver
```

Build and test locally with a fast dev loop (no build isolation):

```shell
pip install --no-build-isolation -e .
pytest
```

Regenerate or verify C/Cython ABI files after editing your Zig ABI:

```shell
lagobind gen
lagobind gen --check
```

## Configuration (`pyproject.toml`)

All configuration lives in `[tool.lagobind]` inside `pyproject.toml`, shrinking `setup.py` to:

```python
from lagobind import setup

setup()
```

Environment variable overrides for local development and CI:

- `LAGOBIND_ZIG`: defaults to `sys.executable -m ziglang`; set to `system` or an explicit path.
- `LAGOBIND_OPTIMIZE`: override `optimize` (`Debug`, `ReleaseSafe`, `ReleaseFast`, `ReleaseSmall`).
- `LAGOBIND_LINK_MODE`: override `link-mode` (`dynamic` or `static`).
- `LAGOBIND_TARGET` / `LAGOBIND_CPU` / `ARCHFLAGS`: cross-compilation overrides.

## Examples & Production Showcase

- [`examples/01_quickstart/`](./examples/01_quickstart/): minimal project with scalars, `extern struct`, NumPy arrays, and error reporting.
- [`examples/02_feature_zoo/`](./examples/02_feature_zoo/): every supported ABI construct (`extern union`, `enum(u32)`, opaque handles, callbacks, type aliases, Python constants, and C layout parity tests).
- [`riley-raster`](https://github.com/Computer-Aided-Validation-Laboratory/riley-raster): production Zig + Python scientific software rasteriser.
