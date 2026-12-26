"""Tests for __DIST_NAME__."""

import numpy as np
import pytest

from __PKG_NAME__ import add_scaled, point_distance, scale_array


def test_add_scaled() -> None:
    assert add_scaled(1.5, 2.5, 3.0) == pytest.approx(12.0)
    assert add_scaled(-5.0, 1.0, 2.0, clamp_non_neg=True) == pytest.approx(0.0)


def test_point_distance() -> None:
    assert point_distance((0.0, 0.0), (3.0, 4.0)) == pytest.approx(5.0)


def test_scale_array() -> None:
    arr = np.array([[1.0, 2.0], [3.0, 4.0]], dtype=np.float64)
    out = scale_array(arr, 2.5)
    assert out is arr
    np.testing.assert_allclose(arr, [[2.5, 5.0], [7.5, 10.0]])


def test_scale_array_validation() -> None:
    with pytest.raises(TypeError):
        scale_array(np.array([1, 2, 3], dtype=np.int32), 2.0)
