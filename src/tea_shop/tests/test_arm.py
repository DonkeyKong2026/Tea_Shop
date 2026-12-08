"""The arm's geometry, checked without any hardware."""
import pytest

from hardware import arm

PICKUP = (300, -50, 50)
STAND = (300, 50, 50)


def test_angles_and_position_are_inverses():
    for angles in ([0, 40], [-20, 31], [15, 70]):
        assert arm.arm_angles(*arm.arm_position(angles)) == pytest.approx(angles, abs=1e-6)


def test_delivery_paths_are_all_reachable():
    paths = arm.plan_paths(PICKUP, STAND)
    assert set(paths) == {"to_pickup", "carry", "to_home"}
    assert all(len(points) == arm.POINTS + 1 for points in paths.values())


def test_carry_starts_at_pickup_and_ends_at_stand():
    paths = arm.plan_paths(PICKUP, STAND)
    start = arm.arm_position(paths["carry"][0])
    end = arm.arm_position(paths["carry"][-1])
    assert start == pytest.approx([PICKUP[0], PICKUP[1], PICKUP[2] + arm.CUP_H], abs=arm.REACH_TOLERANCE_MM)
    assert end == pytest.approx([STAND[0], STAND[1], STAND[2] + arm.CUP_H], abs=arm.REACH_TOLERANCE_MM)


def test_paths_start_and_end_at_home():
    paths = arm.plan_paths(PICKUP, STAND)
    assert paths["to_pickup"][0] == pytest.approx(arm.START)
    assert paths["to_home"][-1] == pytest.approx(arm.START)


def test_carry_lifts_the_cup_in_the_middle():
    carry = arm.plan_paths(PICKUP, STAND)["carry"]
    middle = carry[arm.POINTS // 2]
    assert middle[1] > carry[0][1] + arm.CARRY_LIFT_DEG / 2


def test_point_off_the_reach_distance_raises():
    with pytest.raises(ValueError, match="only reaches"):
        arm.arm_angles(200, 0, 125)
    with pytest.raises(ValueError):
        arm.arm_angles(900, 0, 125)
