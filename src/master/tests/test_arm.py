"""The arm's geometry, checked without any hardware."""
import pytest

from hardware import arm


def test_angles_and_position_are_inverses():
    for point in ([300, -50, 125], [300, 50, 125], [250, 0, 150]):
        assert arm.arm_position(arm.arm_angles(*point)) == pytest.approx(point, abs=1e-6)


PICKUP = (300, -50, 50)
STAND = (300, 50, 50)


def test_delivery_paths_are_all_reachable():
    paths = arm.plan_paths(PICKUP, STAND)
    assert set(paths) == {"to_pickup", "carry", "to_home"}
    assert all(len(points) == arm.POINTS + 1 for points in paths.values())


def test_carry_starts_at_pickup_and_ends_at_stand():
    paths = arm.plan_paths(PICKUP, STAND)
    start = arm.arm_position(paths["carry"][0])
    end = arm.arm_position(paths["carry"][-1])
    assert start == pytest.approx([PICKUP[0], PICKUP[1], PICKUP[2] + arm.CUP_H], abs=1e-6)
    assert end == pytest.approx([STAND[0], STAND[1], STAND[2] + arm.CUP_H], abs=1e-6)


def test_out_of_reach_raises():
    with pytest.raises(ValueError):
        arm.arm_angles(900, 0, 125)
