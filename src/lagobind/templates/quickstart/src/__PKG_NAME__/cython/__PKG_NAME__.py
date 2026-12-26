"""Cython pure-Python wrapper for __DIST_NAME__."""

import cython
from cython.cimports.__PKG_NAME__.cython import __PKG_NAME__ as c_abi
import numpy as np


def _last_error_text() -> str:
    raw = c_abi.__PKG_NAME___last_error()
    return raw.decode("utf-8", errors="replace")


def add_scaled(
    lhs: float,
    rhs: float,
    scale: float = 1.0,
    clamp_non_neg: bool = False,
) -> float:
    """Compute (lhs + rhs) * scale in Zig."""
    return float(c_abi.__PKG_NAME___add_scaled(lhs, rhs, scale, clamp_non_neg))


def point_distance(
    first: tuple[float, float],
    second: tuple[float, float],
) -> float:
    """Compute Euclidean distance between two 2D points in Zig."""
    p1: c_abi.CPoint = c_abi.CPoint(x=first[0], y=first[1])
    p2: c_abi.CPoint = c_abi.CPoint(x=second[0], y=second[1])
    return float(c_abi.__PKG_NAME___point_distance(p1, cython.address(p2)))


def scale_array(values: np.ndarray, factor: float) -> np.ndarray:
    """Scale a contiguous float64 NumPy array in-place via Zig."""
    if values.dtype != np.float64:
        raise TypeError(f"Expected float64 array, got {values.dtype}")
    if not values.flags["C_CONTIGUOUS"]:
        raise ValueError("Expected C-contiguous NumPy array")
    flat = values.reshape(-1)
    view: cython.double[:] = flat
    ptr: cython.p_double = cython.NULL
    if flat.size > 0:
        ptr = cython.address(view[0])
    status = c_abi.__PKG_NAME___scale_array(ptr, flat.size, factor)
    if status != c_abi.__UPPER_NAME___OK:
        raise ValueError(_last_error_text())
    return values
