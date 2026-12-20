"""Turn progressive decoder blocks into a continuous stream with a causal startup gate."""

import math
import threading
from time import perf_counter as clock

import numpy as np

SR = 24000


def quiet_prefix(x):
    first = np.flatnonzero(np.abs(x) > 0.0005)
    return max(0, int(first[0]) - 8 * 24) if first.size else 0


def pcm(x):
    return (np.clip(x, -1, 0.99996) * 32768).astype("<i2")


class Gate:
    """One causal decision before playback, with no edits between words.
    The codec emits 1,2,4,8,8... frames. Keep enough of the initial quiet
    for the next block to arrive, measured using only already received data.
    """

    def __init__(self, send, stable=False, recent=0.0, timer=None):
        self.send = send
        self.stable = stable
        self.buf = []
        self.last = None
        self.skip = 0
        self.started = False
        self.max_peak_removed = 0.0
        self.recent = recent
        self.timer = timer
        self.pending = None
        self.schedule = "immediate"
        self.failure = None
        self.mutex = threading.Lock()

    def _emit(self, y, cut):
        self.skip = cut
        if cut:
            self.max_peak_removed = float(np.max(np.abs(y[:cut])))
        self.started = True
        self.buf.clear()
        self.send(y[cut:])

    def _cancel_pending(self):
        if self.pending is not None:
            self.pending.cancel()
            self.pending = None

    def abort(self):
        with self.mutex:
            self._cancel_pending()

    def push(self, x, stamp=None, done=False):
        with self.mutex:
            if self.pending is not None:
                self.schedule = "completed" if done else "refill"
            self._cancel_pending()
            if self.failure:
                raise self.failure
            self._push(x, stamp, done)

    def _push(self, x, stamp, done):
        if self.started:
            if len(x):
                self.send(x)
            return
        if len(x):
            stamp = clock() if stamp is None else stamp
            self.buf.append(x)
            gap = stamp - self.last if self.last is not None else 0.0
            self.last = stamp
        if not self.buf:
            return
        count = len(self.buf)
        if not done and count < 2:
            return
        y = np.concatenate(self.buf)
        if not done:
            if not np.any(np.abs(y) > 0.002) and len(y) < int(1.5 * SR):
                return
            # Keep extra guard for slow production or for concurrent high load.
            mult = 2 if count < 4 else 1
            reserve = max(0.099, gap * mult + 0.043)
            if count == 2:
                # A brief competition for the GPU can first appear at block 3.
                # Keep recent measured refill times while the device is busy.
                reserve = max(reserve, self.recent + 0.016)
                if gap > 0.036:
                    reserve = max(reserve, 2 * gap + 0.054)
            if self.stable:
                reserve = max(0.275, reserve + 0.085)
            need = math.ceil(reserve * SR)
            if len(y) < need:
                return
        else:
            need = 0
        lead = quiet_prefix(y)
        cut = min(lead, len(y) - need)
        # A single slow GPU submission can overestimate the next refill time.
        # Never commit a long leading pause while we can still improve it.
        # If the next chunk wins, push() cancels the timer and rechecks.
        # If the deadline wins, playback starts on the original timeline.
        extra = lead - cut
        if self.timer and not done and count == 2 and extra >= 0.055 * SR:
            pad = 4 * 24

            def release():
                with self.mutex:
                    if self.pending is not alarm:
                        return
                    self.pending = None
                    self.schedule = "deadline"
                    try:
                        self._emit(y, lead - pad)
                    except BaseException as e:
                        self.failure = e

            alarm = self.timer((extra - pad) / SR, release)
            self.pending = alarm
            alarm.start()
            return
        self._emit(y, cut)

    def flush(self):
        self.push([], done=True)
