"""Versioned clock arithmetic for the Founding Lines Studio scheduler."""
from __future__ import annotations
from dataclasses import dataclass
import subprocess
import time

S = 1_000_000_000
PRESETS = {30: 55, 60: 55, 90: 55}


class StudioClock:
    def __init__(self):
        self.boot = subprocess.check_output(
            ['sysctl', '-n', 'kern.boottime'], text=True).split('}')[0] + '}'

    def sample(self):
        # On the Studio's Python 3.9, time.monotonic_ns() is process-relative.
        # CLOCK_MONOTONIC retains a common epoch across processes on the same boot.
        return {'boot': self.boot, 'mono': time.clock_gettime_ns(time.CLOCK_MONOTONIC),
                'wall': time.time_ns(), 'clock_source':'CLOCK_MONOTONIC'}

    def adapter_now(self):
        # The native local adapter still uses Python's process-relative time.monotonic().
        return time.monotonic_ns()

    def wait(self, seconds):
        time.sleep(seconds)


@dataclass(frozen=True)
class Schedule:
    duration_ns: int
    cadence_ns: int
    resolution_ns: int
    policy: str = 'automatic'
    preset_minutes: int | None = None

    def __post_init__(self):
        if any(type(v) is not int for v in (self.duration_ns, self.cadence_ns, self.resolution_ns)):
            raise ValueError('Clock units must be integer nanoseconds')
        if not 0 < self.resolution_ns < self.cadence_ns <= self.duration_ns:
            raise ValueError('Require 0 < resolution < cadence <= duration')
        if self.policy not in ('automatic', 'assisted', 'strict-manual'):
            raise ValueError('Unknown clock policy')
        if self.preset_minutes is not None:
            if self.preset_minutes not in PRESETS or self.duration_ns != 60*S*self.preset_minutes:
                raise ValueError('Invalid duration preset')
            if self.preset_minutes == 30 and self.count <= 30:
                raise ValueError('30-minute reference cadence must fit more than 30 windows')
        if self.count > 100:
            raise ValueError('Engine supports at most 100 seasons; increase cadence')

    @property
    def count(self):
        return self.duration_ns // self.cadence_ns

    def window(self, index):
        if not 0 <= index < self.count:
            raise ValueError('Window is out of schedule')
        start=index*self.cadence_ns
        return {'index':index,'open_ns':start,'deadline_ns':start+self.cadence_ns-self.resolution_ns,
                'close_ns':start+self.cadence_ns}

    @classmethod
    def preset(cls, minutes, cadence=None, resolution=5, policy='automatic'):
        return cls(minutes*60*S, (PRESETS[minutes] if cadence is None else cadence)*S, resolution*S, policy, minutes)


def elapsed(a, b):
    """Same boot never uses wall-clock adjustment. Cross-boot estimate is explicit."""
    same = a['boot'] == b['boot']
    delta = (b['mono']-a['mono']) if same else (b['wall']-a['wall'])
    if same and delta < 0:
        raise ValueError('Monotonic clock moved backwards')
    return max(0,delta)
