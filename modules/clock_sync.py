import time


class ClockSync:

    MINUTES_PER_12H = 720
    SECONDS_PER_DAY = 86400
    CHECKPOINT_DELTA_MIN = 15

    def __init__(self, clock, config_manager):
        self._clk = clock
        self._cfg = config_manager
        self._valid = False
        self._base_s = 0
        self._base_ms = time.ticks_ms()
        self._h = 0
        self._m = 0
        self._s = 0
        self._ep_ok = False
        self._ep_s = 0
        self._tz = 0
        self._mech = 0
        self._saved_m = 0
        self._last_m = None
        self._tgt_m = None
        self._pend = False

    def _refresh(self):
        now = time.ticks_ms()
        diff = time.ticks_diff(now, self._base_ms)
        if diff < 0:
            self._base_ms = now
            diff = 0
        el = diff // 1000
        if el >= 60:
            self._base_s = (self._base_s + el) % 86400
            if self._ep_ok:
                self._ep_s += el
            self._base_ms = now - (diff % 1000)
            el = 0
        sec = (self._base_s + el) % 86400
        self._h = sec // 3600
        self._m = (sec % 3600) // 60
        self._s = sec % 60

    def _persist(self):
        mm, rem = self._clk.get_mechanical_state()
        self._mech = self._saved_m = mm
        self._cfg.save_clock_state(mm, rem)
        self._pend = False

    def load_from_flash(self):
        st = self._cfg.get_clock_state()
        mm = int(st.get("mechanical_minutes", 0)) % 720
        rem = float(st.get("step_remainder", 0.0))
        self._clk.set_mechanical_state(mm, step_remainder=rem)
        self._mech = self._saved_m = self._tgt_m = mm
        self._pend = False
        if self._valid:
            self.align_if_needed()
        return (mm, rem)

    def set_logical_time(self, hours, minutes, seconds=0):
        h, m, s = int(hours), int(minutes), int(seconds)
        if not (0 <= h < 24 and 0 <= m < 60 and 0 <= s < 60):
            raise ValueError("time")
        self._base_s = h * 3600 + m * 60 + s
        self._base_ms = time.ticks_ms()
        self._h, self._m, self._s = h, m, s
        self._valid = True
        self._last_m = h * 60 + m
        self.align_if_needed()

    def set_epoch(self, epoch_s, tz_offset_s=0):
        ep, tz = int(epoch_s), int(tz_offset_s)
        sec = (ep + tz) % 86400
        self._ep_s, self._tz, self._ep_ok = ep, tz, True
        self.set_logical_time(sec // 3600, (sec % 3600) // 60, sec % 60)

    def apply_time_sync_payload(self, payload):
        if not isinstance(payload, dict):
            return False
        if payload.get("epoch") is not None:
            self.set_epoch(int(payload["epoch"]), int(payload.get("tz_offset_s", self._tz)))
            return True
        if "hours" in payload and "minutes" in payload:
            self.set_logical_time(int(payload["hours"]), int(payload["minutes"]), int(payload.get("seconds", 0)))
            return True
        return False

    def get_epoch(self):
        if not self._ep_ok:
            return int(time.time())
        self._refresh()
        return self._ep_s + max(0, time.ticks_diff(time.ticks_ms(), self._base_ms) // 1000)

    def set_mechanical_time(self, hours, minutes):
        h, m = int(hours), int(minutes)
        if not (0 <= m < 60):
            raise ValueError("min")
        self._clk.set_time(h, m, step_remainder=0.0)
        self._mech = self._tgt_m = (h % 12) * 60 + m
        self._persist()
        if self._valid:
            self.align_if_needed()

    def align_if_needed(self):
        if not self._valid:
            return False
        self._refresh()
        tgt = (self._h % 12) * 60 + self._m
        if self._clk.is_moving() and self._tgt_m == tgt:
            return False
        mm, _ = self._clk.get_mechanical_state()
        self._mech = mm
        if mm == tgt and not self._clk.is_moving():
            self._tgt_m = tgt
            return False
        self._tgt_m = tgt
        self._pend = True
        self._clk.smart_move_to(self._h % 12, self._m)
        return True

    def update(self):
        if self._valid:
            self._refresh()
            cm = self._h * 60 + self._m
            if cm != self._last_m:
                self._last_m = cm
                self.align_if_needed()
        mov = self._clk.update()
        mm, _ = self._clk.get_mechanical_state()
        self._mech = mm
        if mov and self._pend:
            d = abs(mm - self._saved_m)
            if min(d, 720 - d) >= self.CHECKPOINT_DELTA_MIN:
                self._persist()
                self._pend = True
        elif not mov and self._pend:
            self._persist()
        return mov

    def is_logical_valid(self):
        return self._valid

    def get_logical_time(self):
        if self._valid:
            self._refresh()
        return (self._h, self._m)

    def get_logical_time_hms(self):
        if self._valid:
            self._refresh()
        return (self._h, self._m, self._s)

    def get_formatted_logical_time(self):
        h, m = self.get_logical_time()
        return "%02d:%02d" % (h, m)

    def get_mechanical_time(self):
        return self._clk.get_time()

    def get_formatted_mechanical_time(self):
        return self._clk.get_formatted_time()

    def is_aligning(self):
        return self._clk.is_moving()

    def flush(self):
        self._persist()
