
import pytest

from domain.entities.junction import Junction
from domain.enums.traffic_enums import JunctionMode
from domain.services.manual_control import ManualControl


def test_enable_manual_mode():
    junction = Junction("JUNCTION-001")

    ManualControl.enable_manual_mode(junction)

    assert junction.mode == JunctionMode.MANUAL


def test_enable_automatic_mode():
    junction = Junction("JUNCTION-001")
    junction.mode = JunctionMode.MANUAL

    ManualControl.enable_automatic_mode(junction)

    assert junction.mode == JunctionMode.AUTOMATIC


def test_enable_fail_safe_mode():
    junction = Junction("JUNCTION-001")

    ManualControl.enable_fail_safe_mode(junction)

    assert junction.mode == JunctionMode.FAIL_SAFE


def test_cannot_enable_manual_from_fail_safe():
    junction = Junction("JUNCTION-001")
    junction.mode = JunctionMode.FAIL_SAFE

    with pytest.raises(RuntimeError):
        ManualControl.enable_manual_mode(junction)


def test_cannot_enable_automatic_from_fail_safe():
    junction = Junction("JUNCTION-001")
    junction.mode = JunctionMode.FAIL_SAFE

    with pytest.raises(RuntimeError):
        ManualControl.enable_automatic_mode(junction)
