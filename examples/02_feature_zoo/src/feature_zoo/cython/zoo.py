"""Cython pure-Python wrapper exercising all lagobind ABI features."""

import cython
from cython.cimports.feature_zoo.cython import zoo as c_abi
import numpy as np


@cython.cfunc
@cython.exceptval(check=False)
def _scale_cb(val: cython.double, user_data: cython.p_void) -> cython.double:
    factor_ptr: cython.p_double = cython.cast(cython.p_double, user_data)
    return val * factor_ptr[0]


@cython.cclass
class ZooHandle:
    """Managed opaque handle wrapping Zig's HandleState."""

    _ptr: cython.p_void

    def __cinit__(self, initial: float = 0.0) -> None:
        self._ptr = c_abi.zoo_create(initial)
        if self._ptr == cython.NULL:
            raise MemoryError("Failed to allocate Zig ZooHandle")

    def __dealloc__(self) -> None:
        if self._ptr != cython.NULL:
            c_abi.zoo_destroy(self._ptr)
            self._ptr = cython.NULL

    def step(self, delta: float) -> None:
        status = c_abi.zoo_step(self._ptr, delta)
        if status != c_abi.ZOO_OK:
            raise RuntimeError(f"zoo_step failed with status {status}")

    def value(self) -> float:
        out: cython.double = 0.0
        status = c_abi.zoo_value(self._ptr, cython.address(out))
        if status != c_abi.ZOO_OK:
            raise RuntimeError(f"zoo_value failed with status {status}")
        return float(out)


def eval_config(
    mode: int,
    gain: float,
    enabled: bool,
    matrix: np.ndarray,
    input_val: float,
) -> float:
    """Evaluate ZConfig in Zig."""
    if mode not in (0, 1, 2):
        raise ValueError(f"Invalid ZMode value: {mode}")
    if matrix.shape != (2, 3) or matrix.dtype != np.float64:
        raise ValueError("matrix must have shape (2, 3) and dtype float64")
    cfg: c_abi.ZConfig
    cfg.mode = cython.cast(c_abi.ZMode, mode)
    cfg.flags = 0
    cfg.gain = gain
    cfg.enabled = enabled
    for ii in range(2):
        for jj in range(3):
            cfg.matrix[ii][jj] = float(matrix[ii, jj])
    cfg.payload.as_f64 = input_val
    return float(c_abi.zoo_eval_config(cython.address(cfg), input_val))


def apply_scale_callback(values: np.ndarray, factor: float) -> np.ndarray:
    """Apply a C-ABI function pointer callback to a float64 array in Zig."""
    if values.dtype != np.float64:
        raise TypeError(f"Expected float64 array, got {values.dtype}")
    if values.ndim != 1 or not values.flags["C_CONTIGUOUS"]:
        raise ValueError("Expected 1D C-contiguous float64 array")
    view: cython.double[:] = values
    ptr: cython.p_double = cython.NULL
    if values.size > 0:
        ptr = cython.address(view[0])
    factor_c: cython.double = factor
    status = c_abi.zoo_apply_callback(
        ptr,
        values.size,
        _scale_cb,
        cython.address(factor_c),
    )
    if status != c_abi.ZOO_OK:
        raise ValueError(f"zoo_apply_callback failed with status {status}")
    return values
