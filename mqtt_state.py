"""Translate decoded radar snapshots into aggregate motion without retaining tracks."""

_QUIET_SECONDS = 5.0
_FRESH_SECONDS = 2.0  # pi-radar's State.snapshot() marks age >= 2s non-live.
_FRAME_MAX = (1 << 63) - 1
_TARGET_FIELDS = {
    "slot": (1, 3),
    "x_mm": (-32767, 32767),
    "y_mm": (-32767, 32767),
    "speed_cm_s": (-32767, 32767),
    "distance_mm": (0, 46340),
    "resolution_mm": (0, 65535),
}


def _bounded_int(value, low, high):
    return type(value) is int and low <= value <= high


def _sensor(value):
    if not isinstance(value, dict) or value.get("live") is not True:
        return None
    age, frames, targets = value.get("age_s"), value.get("frames"), value.get("targets")
    if (type(age) not in (int, float) or not 0 <= age < _FRESH_SECONDS
            or not _bounded_int(frames, 1, _FRAME_MAX)
            or not isinstance(targets, list) or len(targets) > 3):
        return None
    slots = set()
    for target in targets:
        if not isinstance(target, dict) or not all(
            _bounded_int(target.get(key), low, high)
            for key, (low, high) in _TARGET_FIELDS.items()
        ):
            return None
        slots.add(target["slot"])
    if len(slots) != len(targets):
        return None
    return frames, bool(targets)


class MotionState:
    """Return ON, OFF, or None (unavailable) from each monotonic sample.

    A motion detection is reported immediately once each enabled source has
    proven frame advancement. A healthy quiet stream holds a preceding ON for
    five seconds; without a previous valid state, quiet remains unavailable
    until the dwell has elapsed. Bad, stale, frozen or reset samples clear dwell.
    No target records, locations or counts are retained.
    """

    def __init__(self):
        self._last_call = None
        self._mode = None
        self._counters = None
        self._last_sample = None
        self._quiet_start = None
        self._state = None

    def _reset(self):
        self._mode = None
        self._counters = None
        self._last_sample = None
        self._quiet_start = None
        self._state = None

    def update(self, snapshot, now):
        if (type(now) not in (float, int) or not 0 <= now <= _FRAME_MAX
                or (self._last_call is not None and now <= self._last_call)):
            self._reset()
            return None
        self._last_call = now

        if not isinstance(snapshot, dict):
            self._reset()
            return None
        if any(key in snapshot for key in ("dual_enabled", "front", "rear")):
            enabled = snapshot.get("dual_enabled")
            if type(enabled) is not bool:
                self._reset()
                return None
            mode = "dual" if enabled else "front"
            readings = [_sensor(snapshot.get("front"))]
            if enabled:
                readings.append(_sensor(snapshot.get("rear")))
        else:
            mode = "single"
            readings = [_sensor(snapshot)]

        if any(reading is None for reading in readings):
            self._reset()
            return None
        counters = tuple(reading[0] for reading in readings)
        baseline = (self._mode != mode or self._last_sample is None
                    or now - self._last_sample >= _FRESH_SECONDS
                    or any(new <= old for new, old in zip(counters, self._counters)))
        self._mode, self._counters, self._last_sample = mode, counters, now
        if baseline:
            self._quiet_start = self._state = None
        elif any(reading[1] for reading in readings):
            self._quiet_start = None
            self._state = "ON"
        else:
            if self._quiet_start is None:
                self._quiet_start = now
            if now - self._quiet_start >= _QUIET_SECONDS:
                self._state = "OFF"
        return self._state



class DirectionalMotion:
    """Evaluate one snapshot for aggregate and independent mounting directions."""

    def __init__(self):
        self.combined = MotionState()
        self.front = MotionState()
        self.rear = MotionState()

    def update(self, sample, now):
        combined = self.combined.update(sample, now)
        front = rear = None
        enabled = None
        if isinstance(sample, dict):
            if any(key in sample for key in ("dual_enabled", "front", "rear")):
                enabled = sample.get("dual_enabled")
                if type(enabled) is bool:
                    front = sample.get("front")
                    if enabled:
                        rear = sample.get("rear")
            else:
                front, enabled = sample, False
        front_state = self.front.update(front, now) or "unavailable"
        rear_state = self.rear.update(rear, now) or "unavailable"
        if enabled is False:
            rear_state = "disabled"
        return combined, {"front": front_state, "rear": rear_state}
