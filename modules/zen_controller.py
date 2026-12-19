import time
from tools.non_blocking_timer import NonBlockingTimer


class ZenController:

    STATE_IDLE = "IDLE"
    STATE_SET_TIMER = "SET_TIMER"
    STATE_WAIT_INSERT = "WAIT_INSERT"
    STATE_CLOSING_CHECK = "CLOSING_CHECK"
    STATE_ACTIVE = "ACTIVE"
    STATE_CONFIRM_EARLY_OPEN = "CONFIRM_EARLY_OPEN"
    STATE_OVERTIME_WAIT = "OVERTIME_WAIT"
    STATE_ALERT = "ALERT"

    MIN_TIMER_MIN = 5
    MAX_TIMER_MIN = 240
    TIMER_STEP_MIN = 5

    def __init__(
        self, sportello, hall_sensor, ir_dock, ultrasonic,
        buzzer, led_manager, config_manager, stats_buffer, clock_sync=None,
    ):
        self._spr = sportello
        self._hall = hall_sensor
        self._ir = ir_dock
        self._us = ultrasonic
        self._buz = buzzer
        self._lm = led_manager
        self._cfg = config_manager
        self._buf = stats_buffer
        self._clk = clock_sync

        self._st = self.STATE_IDLE
        self._target = int(self._cfg.get("zen_default_min", 30))
        self._start_ts = 0
        self._start_ms = 0
        self._ot_ms = 0
        self._early_att = 0
        self._faults = 0
        self._alert = ""
        self._early_sel = False

        self._ir_t = NonBlockingTimer(180, periodic=False)
        self._sess_t = NonBlockingTimer(1000, periodic=False)
        self._conf_t = NonBlockingTimer(8000, periodic=False)
        self._alrt_t = NonBlockingTimer(3000, periodic=False)

    def _now_ts(self):
        return self._clk.get_epoch() if self._clk else int(time.time())

    def _log(self, outcome, actual_min=0, extra_s=0):
        if self._buf is None:
            return
        now = self._now_ts()
        self._buf.append(self._buf.TYPE_ZEN_SESSION, {
            "start_ts": self._start_ts or now,
            "target_min": int(self._target),
            "actual_min": int(actual_min),
            "extra_closed_s": int(max(0, extra_s)),
            "early_open_attempts": int(self._early_att),
            "outcome": str(outcome),
            "door_faults": int(self._faults),
            "ir_mode": str(self._cfg.get("ir_logic", "AND")),
        }, timestamp=now)

    def _elapsed_min(self):
        if not self._start_ms:
            return 0
        s = max(0, time.ticks_diff(time.ticks_ms(), self._start_ms) // 1000)
        return min(self._target, int(round(s / 60.0)))

    def _enter_alert(self, msg, beeps=2):
        self._alert = str(msg)
        self._st = self.STATE_ALERT
        self._alrt_t.start()
        self._sess_t.stop()
        self._conf_t.stop()
        self._ir_t.stop()
        if self._lm:
            self._lm.trigger_alert(cycles=3)
        if self._buz:
            self._buz.play_beep(140, count=beeps, pause_ms=80)

    def _enter_overtime(self):
        self._conf_t.stop()
        self._ot_ms = time.ticks_ms()
        self._st = self.STATE_OVERTIME_WAIT
        if self._buz:
            self._buz.play_melody("zen")

    def _on_fault(self, active):
        self._faults += 1
        ex = self.get_extra_closed_seconds() if self._st == self.STATE_OVERTIME_WAIT else 0
        self._spr.clear_fault()
        if self._spr.is_physically_closed() or not self._spr.is_aperto():
            self._spr.apri()
        self._log("door_fault", self._elapsed_min() if active else 0, ex)
        self._enter_alert("VANO APERTO!" if active else "VANO NON CHIUSO!", 3)

    def start_setup(self, default_minutes=None):
        if self._st not in (self.STATE_IDLE, self.STATE_ALERT):
            return False
        v = int(default_minutes) if default_minutes is not None else int(self._cfg.get("zen_default_min", 30))
        self._target = max(self.MIN_TIMER_MIN, min(self.MAX_TIMER_MIN, v))
        self._faults = 0
        self._early_att = 0
        self._alert = ""
        self._st = self.STATE_SET_TIMER
        return True

    def cancel_setup(self):
        if self._st == self.STATE_SET_TIMER:
            self._st = self.STATE_IDLE
            return True
        return False

    def adjust_timer(self, delta_steps):
        if self._st == self.STATE_SET_TIMER:
            self._target = max(self.MIN_TIMER_MIN, min(self.MAX_TIMER_MIN, self._target + int(delta_steps) * 5))
        return self._target

    def get_target_minutes(self):
        return self._target

    def confirm_timer_and_open(self):
        if self._st != self.STATE_SET_TIMER:
            return False
        self._spr.apri()
        self._st = self.STATE_WAIT_INSERT
        return True

    def handle_insert_clicks(self, click_count):
        if self._st != self.STATE_WAIT_INSERT:
            return False
        c = int(click_count)
        if c == 1:
            self._faults = 0
            self._early_att = 0
            self._ir_t.stop()
            self._spr.chiudi()
            self._st = self.STATE_CLOSING_CHECK
            return True
        if c >= 2:
            self._spr.chiudi()
            self._st = self.STATE_IDLE
            return True
        return False

    def toggle_early_open_selection(self, delta_steps=1):
        if self._st == self.STATE_CONFIRM_EARLY_OPEN and int(delta_steps) != 0:
            self._early_sel = not self._early_sel
            self._conf_t.start()
        return self._early_sel

    def get_early_open_selection(self):
        return self._early_sel

    def handle_early_open_decision(self, confirm_open):
        if self._st != self.STATE_CONFIRM_EARLY_OPEN:
            return False
        self._conf_t.stop()
        if confirm_open:
            self._sess_t.stop()
            self._spr.apri()
            self._log("early_opened", self._elapsed_min(), 0)
            self._st = self.STATE_IDLE
            if self._buz:
                self._buz.play_tone(120)
        else:
            self._st = self.STATE_ACTIVE
        return True

    def dismiss_alert(self):
        if self._st == self.STATE_ALERT:
            self._alrt_t.stop()
            self._alert = ""
            self._st = self.STATE_IDLE
            return True
        return False

    def start_remote(self, duration_minutes):
        self._target = max(self.MIN_TIMER_MIN, min(self.MAX_TIMER_MIN, int(duration_minutes)))
        self._faults = 0
        self._early_att = 0
        self._alert = ""
        self._ir_t.stop()
        self._spr.chiudi()
        self._st = self.STATE_CLOSING_CHECK
        return True

    def stop_remote(self):
        if self._st in (self.STATE_ACTIVE, self.STATE_CONFIRM_EARLY_OPEN):
            self._sess_t.stop()
            self._conf_t.stop()
            self._spr.apri()
            self._log("early_opened", self._elapsed_min(), 0)
            self._st = self.STATE_IDLE
            return True
        if self._st == self.STATE_OVERTIME_WAIT:
            ex = self.get_extra_closed_seconds()
            self._spr.apri()
            self._log("completed", self._target, ex)
            self._st = self.STATE_IDLE
            return True
        if self._st != self.STATE_IDLE:
            for t in (self._sess_t, self._conf_t, self._ir_t, self._alrt_t):
                t.stop()
            self._spr.apri()
            self._st = self.STATE_IDLE
            return True
        return False

    def update(self):
        if self._lm and self._ir:
            self._lm.set_phone_present(self._ir.is_phone_present())

        st = self._st
        if st == self.STATE_CLOSING_CHECK:
            if self._spr.has_fault():
                self._on_fault(False)
            elif self._spr.is_closed_confirmed():
                if self._ir.is_phone_present():
                    self._ir_t.stop()
                    self._start_ts = self._now_ts()
                    self._start_ms = time.ticks_ms()
                    self._ot_ms = 0
                    self._early_att = 0
                    self._early_sel = False
                    self._sess_t.set_interval(self._target * 60000)
                    self._sess_t.start()
                    self._st = self.STATE_ACTIVE
                    if self._buz:
                        self._buz.play_tone(120)
                elif not self._ir_t.is_running():
                    self._ir_t.start()
                elif self._ir_t.is_expired():
                    self._log("no_phone", 0, 0)
                    self._enter_alert("TELEFONO ASSENTE", 2)
        elif st in (self.STATE_ACTIVE, self.STATE_CONFIRM_EARLY_OPEN):
            if self._spr.has_fault():
                self._on_fault(True)
            elif self._sess_t.is_expired():
                self._enter_overtime()
            elif st == self.STATE_ACTIVE:
                if self._us and self._us.hand_triggered():
                    self._early_att += 1
                    self._early_sel = False
                    self._conf_t.start()
                    self._st = self.STATE_CONFIRM_EARLY_OPEN
            elif self._conf_t.is_expired():
                self._st = self.STATE_ACTIVE
        elif st == self.STATE_OVERTIME_WAIT:
            if self._spr.has_fault():
                self._on_fault(True)
            elif self._us and self._us.hand_triggered():
                ex = self.get_extra_closed_seconds()
                self._spr.apri()
                self._log("completed", self._target, ex)
                self._st = self.STATE_IDLE
                if self._buz:
                    self._buz.play_tone(120)
        elif st == self.STATE_ALERT and self._alrt_t.is_expired():
            self._alert = ""
            self._st = self.STATE_IDLE
        return self._st

    def get_state(self):
        return self._st

    def is_active(self):
        return self._st in (self.STATE_ACTIVE, self.STATE_CONFIRM_EARLY_OPEN, self.STATE_OVERTIME_WAIT)

    def get_remaining_seconds(self):
        if self._st not in (self.STATE_ACTIVE, self.STATE_CONFIRM_EARLY_OPEN):
            return 0
        return (self._sess_t.remaining_ms() + 999) // 1000

    def get_extra_closed_seconds(self):
        if self._st != self.STATE_OVERTIME_WAIT:
            return 0
        return max(0, time.ticks_diff(time.ticks_ms(), self._ot_ms) // 1000)

    def get_alert_message(self):
        return self._alert
