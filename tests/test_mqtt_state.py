import unittest

from mqtt_state import MotionState, DirectionalMotion


TARGET = {"slot": 1, "x_mm": 50, "y_mm": 1000, "speed_cm_s": 5,
          "distance_mm": 1001, "resolution_mm": 50}


def live(frame, motion=False, age=0.1):
    return {"live": True, "age_s": age, "frames": frame,
            "targets": [TARGET.copy()] if motion else []}


def dual(front, rear, enabled=True):
    return {"dual_enabled": enabled, "front": front, "rear": rear}


class MotionStateTests(unittest.TestCase):
    def setUp(self):
        self.state = MotionState()

    def test_first_frame_is_baseline_and_advancing_motion_is_on(self):
        self.assertIsNone(self.state.update(live(5, True), 0))
        self.assertEqual(self.state.update(live(8, True), 1), "ON")

    def test_quiet_requires_five_seconds_of_fresh_advancing_frames(self):
        self.state.update(live(1), 0)
        for t in range(1, 6):
            self.assertIsNone(self.state.update(live(t + 1), t))
        self.assertEqual(self.state.update(live(7), 6), "OFF")

    def test_motion_holds_on_while_fresh_quiet_is_established(self):
        self.state.update(live(1), 0)
        self.assertEqual(self.state.update(live(2, True), 1), "ON")
        for t in range(2, 7):
            self.assertEqual(self.state.update(live(t + 1), t), "ON")
        self.assertEqual(self.state.update(live(8), 7), "OFF")

    def test_frozen_motion_or_counter_reset_is_immediately_unavailable(self):
        self.state.update(live(10), 0)
        self.assertEqual(self.state.update(live(11, True), 1), "ON")
        self.assertIsNone(self.state.update(live(11, True), 2))
        self.assertIsNone(self.state.update(live(1, True), 3))
        self.assertEqual(self.state.update(live(4, True), 4), "ON")

    def test_long_gap_does_not_complete_quiet(self):
        self.state.update(live(1), 0)
        self.state.update(live(2), 1)
        self.assertIsNone(self.state.update(live(30), 10))

    def test_outage_discards_dwell_and_previous_motion(self):
        self.state.update(live(1), 0)
        self.assertEqual(self.state.update(live(2, True), 1), "ON")
        self.assertIsNone(self.state.update(None, 2))
        self.assertIsNone(self.state.update(live(4), 3))
        for t in range(4, 9):
            self.assertIsNone(self.state.update(live(t + 1), t))
        self.assertEqual(self.state.update(live(22), 9), "OFF")

    def test_dual_requires_valid_advancement_from_each_enabled_source(self):
        self.assertIsNone(self.state.update(dual(live(1), live(8)), 0))
        self.assertEqual(self.state.update(dual(live(2), live(9, True)), 1), "ON")
        self.assertIsNone(self.state.update(dual(live(3, True), live(9)), 2))
        self.assertIsNone(self.state.update(dual(live(4, True), None), 3))

    def test_mode_change_requires_new_baseline_and_disabled_rear_is_ignored(self):
        self.state.update(dual(live(1), live(8)), 0)
        self.assertEqual(self.state.update(dual(live(2), live(9, True)), 1), "ON")
        self.assertIsNone(self.state.update(dual(live(3, True), None, False), 2))
        self.assertEqual(self.state.update(dual(live(4, True), {}, False), 3), "ON")
        self.assertIsNone(self.state.update(live(5, True), 4))

    def test_invalid_payloads_fail_closed(self):
        for invalid in ([], {}, live(2, age=2), live(2, age=-1),
                        live(2, age=float("nan")), live(2, age=True),
                        live(True), live(-1), live(0), live(2) | {"live": 1},
                        live(2) | {"targets": {}}, live(2) | {"targets": [{}]},
                        live(2) | {"targets": [TARGET] * 4},
                        live(2) | {"targets": [TARGET, TARGET.copy()]},
                        live(2) | {"targets": [TARGET | {"y_mm": 100000}]},
                        dual(live(2), live(3), "false")):
            with self.subTest(payload=invalid):
                state = MotionState()
                state.update(live(1), 0)
                self.assertIsNone(state.update(invalid, 1))

    def test_invalid_clock_fails_closed(self):
        self.state.update(live(1), 1)
        self.assertIsNone(self.state.update(live(2, True), 0))
        self.assertIsNone(self.state.update(live(3, True), float("inf")))


class DirectionalTests(unittest.TestCase):
    def test_rear_loss_and_mode_changes(self):
        state = DirectionalMotion()
        state.update(dual(live(1), live(1)), 0)
        both = state.update(dual(live(2, True), live(2, True)), 1)
        self.assertEqual(both, ("ON", {"front": "ON", "rear": "ON"}))
        lost = state.update(dual(live(3, True), None), 2)
        self.assertEqual(lost, (None, {"front": "ON", "rear": "unavailable"}))
        single = state.update(dual(live(4, True), live(4, True), False), 3)
        self.assertEqual(single[1]["rear"], "disabled")
        restored = state.update(dual(live(5, True), live(5, True)), 4)
        self.assertEqual(restored[1]["rear"], "unavailable")
        self.assertEqual(state.update(dual(live(6), live(6, True)), 5)[1]["rear"], "ON")
