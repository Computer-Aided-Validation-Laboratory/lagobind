# `lagobind` Developer Guide

## Local Environment Setup

```shell
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
```

## Test Tiers

- **Fast unit & validation tests (no Zig compiler required):**
  ```shell
  .venv/bin/pytest -m "not integration"
  ```
- **Full integration tests (compiles Zig + Cython in dynamic & static modes, plus wheel-from-sdist and `lagobind init`):**
  ```shell
  .venv/bin/pytest -m integration
  ```
- **Linting and type checking:**
  ```shell
  .venv/bin/ruff check src tests
  .venv/bin/pyright
  ```

## Dual-Mode & Debug Overrides

```shell
LAGOBIND_LINK_MODE=static pip install --no-build-isolation ./examples/01_quickstart
LAGOBIND_OPTIMIZE=Debug pip install --no-build-isolation -e ./examples/02_feature_zoo
```

## Release Checklist

1. Bump `version` in `pyproject.toml`.
2. Ensure `pytest`, `ruff check`, and `pyright` pass cleanly.
3. Tag the release (`git tag vX.Y.Z && git push origin vX.Y.Z`).
4. The `.github/workflows/publish.yml` workflow builds the sdist + wheel and publishes to PyPI via Trusted Publishing.
