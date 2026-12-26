"""Cython pure-Python wrapper for auto-generated pure_zig C ABI."""

import cython
import numpy as np
from cython.cimports.pure_zig.cython import pure_zig as c_abi


def _last_error() -> str:
    return c_abi.pure_zig_last_error().decode("utf-8", errors="replace")


def vec2_add(
    first: tuple[float, float],
    second: tuple[float, float],
) -> tuple[float, float]:
    """Add two 2D vectors in pure Zig."""
    v1: c_abi.CVec2 = c_abi.CVec2(x=first[0], y=first[1])
    v2: c_abi.CVec2 = c_abi.CVec2(x=second[0], y=second[1])
    res: c_abi.CVec2 = c_abi.pure_zig_vec2Add(v1, v2)
    return (float(res.x), float(res.y))


def vector_norm(values: np.ndarray, kind: int) -> float:
    """Compute vector norm in pure Zig using caller-owned NumPy buffer."""
    arr = np.ascontiguousarray(values, dtype=np.float64)
    view: cython.double[:] = arr
    ptr: cython.p_double = cython.NULL
    if arr.size > 0:
        ptr = cython.address(view[0])
    out: cython.double = 0.0
    status = c_abi.pure_zig_vectorNorm(
        ptr,
        arr.size,
        cython.cast(c_abi.CNormKind, kind),
        cython.address(out),
    )
    if status != c_abi.PURE_OK:
        raise ValueError(_last_error())
    return float(out)


def axpy_in_place(alpha: float, x_vals: np.ndarray, y_vals: np.ndarray) -> np.ndarray:
    """Compute y = alpha * x + y in-place using caller-owned NumPy buffers."""
    if x_vals.dtype != np.float64 or y_vals.dtype != np.float64:
        raise TypeError("Expected float64 arrays")
    if not x_vals.flags["C_CONTIGUOUS"] or not y_vals.flags["C_CONTIGUOUS"]:
        raise ValueError("Expected C-contiguous arrays")
    x_view: cython.double[:] = x_vals
    y_view: cython.double[:] = y_vals
    x_ptr: cython.p_double = cython.address(x_view[0]) if x_vals.size > 0 else cython.NULL
    y_ptr: cython.p_double = cython.address(y_view[0]) if y_vals.size > 0 else cython.NULL
    status = c_abi.pure_zig_axpyInPlace(
        alpha, x_ptr, x_vals.size, y_ptr, y_vals.size
    )
    if status != c_abi.PURE_OK:
        raise ValueError(_last_error())
    return y_vals
