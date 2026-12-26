"""Tests for examples/03_pure_zig."""

import numpy as np
import pytest

from pure_zig import (
    CNormKind,
    PURE_DEFAULT_TOL,
    axpy_in_place,
    vec2_add,
    vector_norm,
)


def test_constants_and_struct() -> None:
    assert PURE_DEFAULT_TOL == pytest.approx(1e-9)
    assert vec2_add((1.5, -2.0), (2.5, 5.0)) == pytest.approx((4.0, 3.0))


def test_vector_norm_and_error() -> None:
    arr = np.array([3.0, -4.0], dtype=np.float64)
    assert vector_norm(arr, CNormKind.l1) == pytest.approx(7.0)
    assert vector_norm(arr, CNormKind.l2) == pytest.approx(5.0)
    assert vector_norm(arr, CNormKind.linf) == pytest.approx(4.0)

    with pytest.raises(ValueError, match="EmptyInput"):
        vector_norm(np.array([], dtype=np.float64), CNormKind.l2)


def test_axpy_in_place_and_error() -> None:
    x = np.array([1.0, 2.0, 3.0], dtype=np.float64)
    y = np.array([10.0, 20.0, 30.0], dtype=np.float64)
    out = axpy_in_place(2.0, x, y)
    assert out is y
    np.testing.assert_allclose(y, [12.0, 24.0, 36.0])

    with pytest.raises(ValueError, match="LengthMismatch"):
        axpy_in_place(1.0, x, np.array([1.0], dtype=np.float64))
