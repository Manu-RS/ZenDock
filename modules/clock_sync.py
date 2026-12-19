import time


class ClockSync:

    MINUTES_PER_12H = 720
    SECONDS_PER_DAY = 86400
    CHECKPOINT_DELTA_MIN = 15

    # Gestisce sincronizzazione tra orario logico (RTC/Wi-Fi) e lancette meccaniche salvate in flash
    def __init__(self, clock, config_manager):
        self._clock = clock
        self._config_manager = config_manager

        self._logical_valid = False
        self._logical_base_sec = 0
        self._logical_base_ticks_ms = time.ticks_ms()
        self._logical_hours = 0
        self._logical_minutes = 0
        self._logical_seconds = 0

        self._epoch_valid = False
        self._base_epoch_s = 0
        self._tz_offset_s = 0

        self._mechanical_minutes = 0
        self._last_saved_mech_minutes = 0
        self._last_synced_minute = None
        self._target_mech_minutes = None
        self._pending_save = False

    # Aggiorna il tempo logico a partire dai ticks_ms prevenendo il wrap-around a 30 bit
    def _refresh_logical_clock(self):
        now_ms = time.ticks_ms()
        diff_ms = time.ticks_diff(now_ms, self._logical_base_ticks_ms)
        if diff_ms < 0:
            self._logical_base_ticks_ms = now_ms
            diff_ms = 0

        elapsed_s = diff_ms // 1000
        if elapsed_s >= 60:
            self._logical_base_sec = (self._logical_base_sec + elapsed_s) % self.SECONDS_PER_DAY
            if self._epoch_valid:
                self._base_epoch_s += elapsed_s
            self._logical_base_ticks_ms = now_ms - (diff_ms % 1000)
            elapsed_s = 0

        sec_of_day = (self._logical_base_sec + elapsed_s) % self.SECONDS_PER_DAY
        self._logical_hours = sec_of_day // 3600
        self._logical_minutes = (sec_of_day % 3600) // 60
        self._logical_seconds = sec_of_day % 60

    # Salva atomicamente in flash lo stato meccanico corrente delle lancette
    def _persist_mechanical_state(self):
        mech_min, step_rem = self._clock.get_mechanical_state()
        self._mechanical_minutes = mech_min
        self._last_saved_mech_minutes = mech_min
        self._config_manager.save_clock_state(mech_min, step_rem)
        self._pending_save = False

    # Carica da flash la posizione meccanica salvata prima dello spegnimento
    def load_from_flash(self):
        state = self._config_manager.get_clock_state()
        mech_min = int(state.get("mechanical_minutes", 0)) % self.MINUTES_PER_12H
        step_rem = float(state.get("step_remainder", 0.0))

        self._clock.set_mechanical_state(mech_min, step_remainder=step_rem)
        self._mechanical_minutes = mech_min
        self._last_saved_mech_minutes = mech_min
        self._target_mech_minutes = mech_min
        self._pending_save = False

        if self._logical_valid:
            self.align_if_needed()

        return (mech_min, step_rem)

    # Imposta manualmente o da Wi-Fi l'orario logico (24h) e avvia il riallineamento se necessario
    def set_logical_time(self, hours, minutes, seconds=0):
        h = int(hours)
        m = int(minutes)
        s = int(seconds)
        if not (0 <= h < 24):
            raise ValueError("Hours must be in range [0; 23].")
        if not (0 <= m < 60):
            raise ValueError("Minutes must be in range [0; 59].")
        if not (0 <= s < 60):
            raise ValueError("Seconds must be in range [0; 59].")

        self._logical_base_sec = (h * 3600) + (m * 60) + s
        self._logical_base_ticks_ms = time.ticks_ms()
        self._logical_hours = h
        self._logical_minutes = m
        self._logical_seconds = s
        self._logical_valid = True
        self._last_synced_minute = (h * 60) + m

        self.align_if_needed()

    # Imposta l'orario logico da Unix epoch UTC + offset fuso orario (es. zendock/time/sync)
    def set_epoch(self, epoch_s, tz_offset_s=0):
        epoch_val = int(epoch_s)
        tz_val = int(tz_offset_s)
        local_sec = (epoch_val + tz_val) % self.SECONDS_PER_DAY
        hours = local_sec // 3600
        minutes = (local_sec % 3600) // 60
        seconds = local_sec % 60

        self._base_epoch_s = epoch_val
        self._tz_offset_s = tz_val
        self._epoch_valid = True
        self.set_logical_time(hours, minutes, seconds)

    # Applica un payload JSON ricevuto sul topic zendock/time/sync
    def apply_time_sync_payload(self, payload):
        if not isinstance(payload, dict):
            return False
        if "epoch" in payload and payload["epoch"] is not None:
            tz_offset = int(payload.get("tz_offset_s", self._tz_offset_s))
            self.set_epoch(int(payload["epoch"]), tz_offset_s=tz_offset)
            return True
        if "hours" in payload and "minutes" in payload:
            self.set_logical_time(
                int(payload["hours"]),
                int(payload["minutes"]),
                int(payload.get("seconds", 0)),
            )
            return True
        return False

    # Restituisce il timestamp Unix UTC corrente (o time.time() se non ancora sincronizzato)
    def get_epoch(self):
        if not self._epoch_valid:
            return int(time.time())
        self._refresh_logical_clock()
        elapsed_s = time.ticks_diff(time.ticks_ms(), self._logical_base_ticks_ms) // 1000
        return self._base_epoch_s + max(0, elapsed_s)

    # Imposta dalla schermata Recovery l'orario fisico attualmente indicato dalle lancette (12h)
    def set_mechanical_time(self, hours, minutes):
        h = int(hours)
        m = int(minutes)
        if not (0 <= m < 60):
            raise ValueError("Minutes must be in range [0; 59].")

        self._clock.set_time(h, m, step_remainder=0.0)
        mech_min = (h % 12) * 60 + m
        self._mechanical_minutes = mech_min
        self._target_mech_minutes = mech_min
        self._persist_mechanical_state()

        if self._logical_valid:
            self.align_if_needed()

    # Confronta orario logico e meccanico e comanda lo StepMotor sul percorso piu breve
    def align_if_needed(self):
        if not self._logical_valid:
            return False

        self._refresh_logical_clock()
        target_12h = (self._logical_hours % 12) * 60 + self._logical_minutes

        if self._clock.is_moving() and self._target_mech_minutes == target_12h:
            return False

        mech_min, _ = self._clock.get_mechanical_state()
        self._mechanical_minutes = mech_min
        if mech_min == target_12h and not self._clock.is_moving():
            self._target_mech_minutes = target_12h
            return False

        self._target_mech_minutes = target_12h
        self._pending_save = True
        self._clock.smart_move_to(self._logical_hours % 12, self._logical_minutes)
        return True

    # Aggiorna il movimento non bloccante delle lancette, avanza ogni minuto e salva in flash
    def update(self):
        if self._logical_valid:
            self._refresh_logical_clock()
            current_minute_id = (self._logical_hours * 60) + self._logical_minutes
            if current_minute_id != self._last_synced_minute:
                self._last_synced_minute = current_minute_id
                self.align_if_needed()

        moving = self._clock.update()
        mech_min, _ = self._clock.get_mechanical_state()
        self._mechanical_minutes = mech_min

        if moving and self._pending_save:
            # Salva un checkpoint periodico durante lunghi riallineamenti per resilienza a blackout
            delta = abs(mech_min - self._last_saved_mech_minutes)
            circular_delta = min(delta, self.MINUTES_PER_12H - delta)
            if circular_delta >= self.CHECKPOINT_DELTA_MIN:
                self._persist_mechanical_state()
                self._pending_save = True
        elif not moving and self._pending_save:
            self._persist_mechanical_state()

        return moving

    # Restituisce True se l'orario logico e stato impostato almeno una volta
    def is_logical_valid(self):
        return self._logical_valid

    # Restituisce l'orario logico corrente come tupla (ore_24h, minuti)
    def get_logical_time(self):
        if self._logical_valid:
            self._refresh_logical_clock()
        return (self._logical_hours, self._logical_minutes)

    # Restituisce l'orario logico corrente come tupla (ore_24h, minuti, secondi)
    def get_logical_time_hms(self):
        if self._logical_valid:
            self._refresh_logical_clock()
        return (self._logical_hours, self._logical_minutes, self._logical_seconds)

    # Restituisce l'orario logico formattato come stringa 'HH:MM' (24h)
    def get_formatted_logical_time(self):
        hours, minutes = self.get_logical_time()
        return f"{hours:02d}:{minutes:02d}"

    # Restituisce l'orario meccanico stimato delle lancette come tupla (ore_12h, minuti)
    def get_mechanical_time(self):
        return self._clock.get_time()

    # Restituisce l'orario meccanico formattato come stringa 'HH:MM' (12h)
    def get_formatted_mechanical_time(self):
        return self._clock.get_formatted_time()

    # Restituisce True se le lancette sono attualmente in movimento verso il target
    def is_aligning(self):
        return self._clock.is_moving()

    # Forza il salvataggio immediato su flash dello stato meccanico (es. prima del Soft Reset)
    def flush(self):
        self._persist_mechanical_state()
