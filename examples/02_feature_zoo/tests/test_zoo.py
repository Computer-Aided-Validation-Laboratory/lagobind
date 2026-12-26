"""Tests for the lagobind feature zoo example."""

import numpy as np
import pytest

from feature_zoo import (
    ZMode,
    ZOO_DEFAULT_GAIN,
    ZOO_MAX_CHANNELS,
    ZooHandle,
    apply_scale_callback,
    eval_config,
)


def test_generated_constants_and_enum() -> None:
    assert ZOO_MAX_CHANNELS == 4
    assert ZOO_DEFAULT_GAIN == pytest.approx(1.5)
    assert int(ZMode.linear) == 0
    assert int(ZMode.squared) == 1
    assert int(ZMode.clamped) == 2


def test_opaque_handle_lifecycle() -> None:
    handle = ZooHandle(10.0)
    handle.step(2.5)
    handle.step(-0.5)
    assert handle.value() == pytest.approx(12.0)


def test_eval_config_modes() -> None:
    mat = np.ones((2, 3), dtype=np.float64)
    assert eval_config(ZMode.linear, 2.0, True, mat, 3.0) == pytest.approx(
        12.0
    )
    assert eval_config(ZMode.squared, 2.0, True, mat, 3.0) == pytest.approx(
        144.0
    )
    assert eval_config(ZMode.clamped, 50.0, True, mat, 3.0) == pytest.approx(
        100.0
    )
    assert eval_config(ZMode.linear, 2.0, False, mat, 3.0) == pytest.approx(
        0.0
    )


def test_callback() -> None:
    arr = np.array([1.0, 2.0, 3.0], dtype=np.float64)
    out = apply_scale_callback(arr, 4.0)
    assert out is arr
    np.testing.assert_allclose(arr, [4.0, 8.0, 12.0])


def test_runtime_validation() -> None:
    mat = np.ones((2, 3), dtype=np.float64)
    with pytest.raises(ValueError, match="Invalid ZMode"):
        eval_config(99, 1.0, True, mat, 1.0)
    with pytest.raises(ValueError, match="shape"):
        eval_config(ZMode.linear, 1.0, True, np.ones((2, 2)), 1.0)
    with pytest.raises(TypeError, match="float64"):
        apply_scale_callback(np.array([1, 2], dtype=np.int32), 2.0)
    with pytest.raises(ValueError, match="1D"):
        apply_scale_callback(np.ones((2, 2), dtype=np.float64), 2.0)
