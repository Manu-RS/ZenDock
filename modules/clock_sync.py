import time


# Sincronizza l'orario logico (24h) con le lancette meccaniche (12h)
class ClockSync:

    MINUTES_PER_12H = 720
    SECONDS_PER_DAY = 86400
    CHECKPOINT_DELTA_MIN = 15

    def __init__(self, clock, config_manager):
        self._clock = clock
        self._config = config_manager
        self._valid = False
        self._base_sec = 0
        self._base_ms = time.ticks_ms()
        self._hour = 0
        self._minute = 0
        self._second = 0
        self._epoch_valid = False
        self._epoch_sec = 0
        self._tz_offset_s = 0
        self._saved_min = 0
        self._last_min = None
        self._target_min = None
        self._pending_save = False

    # Aggiorna ore, minuti e secondi correnti a partire da ticks_ms() senza blocchi
    def _refresh(self):
        now = time.ticks_ms()
        diff = time.ticks_diff(now, self._base_ms)
        if diff < 0:
            self._base_ms = now
            diff = 0
        elapsed_s = diff // 1000
        if elapsed_s >= 60:
            self._base_sec = (self._base_sec + elapsed_s) % self.SECONDS_PER_DAY
            if self._epoch_valid:
                self._epoch_sec += elapsed_s
            self._base_ms = now - (diff % 1000)
            elapsed_s = 0
        sec = (self._base_sec + elapsed_s) % self.SECONDS_PER_DAY
        self._hour = sec // 3600
        self._minute = (sec % 3600) // 60
        self._second = sec % 60

    def _persist(self):
        mech_min, rem = self._clock.get_mechanical_state()
        self._saved_min = mech_min
        self._config.save_clock_state(mech_min, rem)
        self._pending_save = False

    # Ripristina l'ultima posizione nota delle lancette dalla flash al boot
    def load_from_flash(self):
        state = self._config.get_clock_state()
        mech_min = int(state.get("mechanical_minutes", 0)) % self.MINUTES_PER_12H
        rem = float(state.get("step_remainder", 0.0))
        self._clock.set_mechanical_state(mech_min, step_remainder=rem)
        self._saved_min = mech_min
        self._target_min = mech_min
        self._pending_save = False
        if self._valid:
            self.align_if_needed()
        return (mech_min, rem)

    # Imposta l'orario logico 24h e avvia l'allineamento delle lancette meccaniche
    def set_logical_time(self, hours, minutes, seconds=0):
        hour, minute, sec = int(hours), int(minutes), int(seconds)
        if not (0 <= hour < 24 and 0 <= minute < 60 and 0 <= sec < 60):
            raise ValueError("time")
        self._base_sec = hour * 3600 + minute * 60 + sec
        self._base_ms = time.ticks_ms()
        self._hour, self._minute, self._second = hour, minute, sec
        self._valid = True
        self._last_min = hour * 60 + minute
        self.align_if_needed()

    def set_epoch(self, epoch_s, tz_offset_s=0):
        ep, tz = int(epoch_s), int(tz_offset_s)
        sec = (ep + tz) % self.SECONDS_PER_DAY
        self._epoch_sec = ep
        self._tz_offset_s = tz
        self._epoch_valid = True
        self.set_logical_time(sec // 3600, (sec % 3600) // 60, sec % 60)

    def apply_time_sync_payload(self, payload):
        if not isinstance(payload, dict):
            return False
        if payload.get("epoch") is not None:
            self.set_epoch(int(payload["epoch"]), int(payload.get("tz_offset_s", self._tz_offset_s)))
            return True
        if "hours" in payload and "minutes" in payload:
            self.set_logical_time(int(payload["hours"]), int(payload["minutes"]), int(payload.get("seconds", 0)))
            return True
        return False

    def get_epoch(self):
        if not self._epoch_valid:
            return int(time.time())
        self._refresh()
        return self._epoch_sec + max(0, time.ticks_diff(time.ticks_ms(), self._base_ms) // 1000)

    # Recovery manuale: salva la posizione reale attuale delle lancette e riallinea se serve
    def set_mechanical_time(self, hours, minutes):
        hour, minute = int(hours), int(minutes)
        if not (0 <= minute < 60):
            raise ValueError("min")
        self._clock.set_time(hour, minute, step_remainder=0.0)
        self._target_min = (hour % 12) * 60 + minute
        self._persist()
        if self._valid:
            self.align_if_needed()

    def align_if_needed(self):
        if not self._valid:
            return False
        self._refresh()
        target = (self._hour % 12) * 60 + self._minute
        if self._clock.is_moving() and self._target_min == target:
            return False
        mech_min, _ = self._clock.get_mechanical_state()
        if mech_min == target and not self._clock.is_moving():
            self._target_min = target
            return False
        self._target_min = target
        self._pending_save = True
        self._clock.smart_move_to(self._hour % 12, self._minute)
        return True

    # Avanza il motore passo-passo e salva checkpoint su flash ogni 15 minuti o a fine corsa
    def update(self):
        if self._valid:
            self._refresh()
            cur_min = self._hour * 60 + self._minute
            if cur_min != self._last_min:
                self._last_min = cur_min
                self.align_if_needed()
        moving = self._clock.update()
        mech_min, _ = self._clock.get_mechanical_state()
        if moving and self._pending_save:
            delta = abs(mech_min - self._saved_min)
            if min(delta, self.MINUTES_PER_12H - delta) >= self.CHECKPOINT_DELTA_MIN:
                self._persist()
                self._pending_save = True
        elif not moving and self._pending_save:
            self._persist()
        return moving

    def is_logical_valid(self):
        return self._valid

    def get_logical_time(self):
        if self._valid:
            self._refresh()
        return (self._hour, self._minute)

    def get_logical_time_hms(self):
        if self._valid:
            self._refresh()
        return (self._hour, self._minute, self._second)

    def get_formatted_logical_time(self):
        hour, minute = self.get_logical_time()
        return "%02d:%02d" % (hour, minute)

    def get_mechanical_time(self):
        return self._clock.get_time()

    def get_formatted_mechanical_time(self):
        return self._clock.get_formatted_time()

    def is_aligning(self):
        return self._clock.is_moving()

    def flush(self):
        self._persist()
