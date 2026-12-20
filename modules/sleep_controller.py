import time


class SleepController:

    STATE_IDLE = "IDLE"
    STATE_SET_WAKE_TIME = "SET_WAKE_TIME"
    STATE_LOCKED = "LOCKED"

    UNLOCK_CLICKS_REQUIRED = 3
    TIME_STEP_MIN = 5

    # Inizializza la Modalita Sonno (sveglia automatica, blocco totale, sblocco 3 click, Qualita Sonno)
    def __init__(self, alarm_controller, clock_sync, stats_buffer):
        self._alarm_controller = alarm_controller
        self._clock_sync = clock_sync
        self._stats_buffer = stats_buffer

        self._state = self.STATE_IDLE
        self._wake_hour = 7
        self._wake_minute = 30
        self._sleep_alarm_id = None
        self._start_ts = 0
        self._start_ms = 0
        self._target_end_ts = 0
        self._target_minutes = 0

        if hasattr(self._alarm_controller, "set_sleep_alarm_finished_callback"):
            self._alarm_controller.set_sleep_alarm_finished_callback(self.on_sleep_alarm_finished)

    # Restituisce il timestamp Unix corrente da ClockSync o time.time
    def _now_ts(self):
        if self._clock_sync is not None:
            return self._clock_sync.get_epoch()
        return int(time.time())

    # Salva il record sleep_session per il Widget "Qualita del Sonno" su Node-RED
    def _log_sleep_session(self, interrupted_early):
        if self._stats_buffer is None:
            return
        now_ts = self._now_ts()
        actual_min = self.get_elapsed_minutes()
        self._stats_buffer.append(
            self._stats_buffer.TYPE_SLEEP_SESSION,
            {
                "start_ts": self._start_ts,
                "target_end_ts": self._target_end_ts,
                "actual_end_ts": now_ts,
                "target_min": int(self._target_minutes),
                "actual_min": int(actual_min),
                "interrupted_early": bool(interrupted_early),
            },
            timestamp=now_ts,
        )

    # Avvia la schermata di impostazione orario fine Modalita Sonno
    def start_setup(self):
        if self._state != self.STATE_IDLE:
            return False
        self._state = self.STATE_SET_WAKE_TIME
        return True

    # Annulla la schermata di impostazione tornando in IDLE
    def cancel_setup(self):
        if self._state == self.STATE_SET_WAKE_TIME:
            self._state = self.STATE_IDLE
            return True
        return False

    # Regola l'orario di fine Modalita Sonno tramite encoder (step 5 minuti su 24 ore)
    def adjust_wake_time(self, delta_steps):
        if self._state != self.STATE_SET_WAKE_TIME:
            return (self._wake_hour, self._wake_minute)
        total_min = (self._wake_hour * 60) + self._wake_minute + (int(delta_steps) * self.TIME_STEP_MIN)
        total_min %= 1440
        self._wake_hour = total_min // 60
        self._wake_minute = total_min % 60
        return (self._wake_hour, self._wake_minute)

    # Imposta esplicitamente l'orario di fine Modalita Sonno (ore 0..23, minuti 0..59)
    def set_wake_time(self, hour, minute):
        if self._state != self.STATE_SET_WAKE_TIME:
            return (self._wake_hour, self._wake_minute)
        self._wake_hour = int(hour) % 24
        self._wake_minute = int(minute) % 60
        return (self._wake_hour, self._wake_minute)

    # Conferma l'orario: imposta sveglia automatica, blocca il sistema e avvia la registrazione
    def confirm_and_lock(self):
        if self._state != self.STATE_SET_WAKE_TIME:
            return False

        now_h, now_m = self._clock_sync.get_logical_time() if self._clock_sync is not None else (0, 0)
        now_total = (now_h * 60) + now_m
        wake_total = (self._wake_hour * 60) + self._wake_minute
        delta_min = (wake_total - now_total) % 1440
        if delta_min == 0:
            delta_min = 1440

        self._start_ts = self._now_ts()
        self._start_ms = time.ticks_ms()
        self._target_minutes = delta_min
        self._target_end_ts = self._start_ts + (delta_min * 60)

        # Assicura sveglie globali abilitate e crea la sveglia automatica one-shot del sonno
        if not self._alarm_controller.is_global_enabled():
            self._alarm_controller.set_global_enabled(True)
        self._sleep_alarm_id = self._alarm_controller.upsert_alarm(
            self._wake_hour,
            self._wake_minute,
            enabled=True,
            one_shot=True,
            is_sleep_alarm=True,
        )
        self._state = self.STATE_LOCKED
        return True

    # Gestisce i click encoder in stato LOCKED: 3 click interrompono e salvano il tempo trascorso
    def handle_locked_clicks(self, click_count):
        if self._state != self.STATE_LOCKED:
            return False
        if int(click_count) < self.UNLOCK_CLICKS_REQUIRED:
            return False

        if self._sleep_alarm_id is not None:
            self._alarm_controller.remove_alarm(self._sleep_alarm_id)
            self._sleep_alarm_id = None

        self._log_sleep_session(interrupted_early=True)
        self._state = self.STATE_IDLE
        return True

    # Chiude regolarmente la Modalita Sonno allo spegnimento della sveglia automatica
    def on_sleep_alarm_finished(self):
        if self._state != self.STATE_LOCKED:
            return False

        self._sleep_alarm_id = None
        self._log_sleep_session(interrupted_early=False)
        self._state = self.STATE_IDLE
        return True

    # Aggiorna lo stato della Modalita Sonno nel loop principale
    def update(self):
        return self._state

    # Restituisce True se il sistema e attualmente bloccato in Modalita Sonno
    def is_locked(self):
        return self._state == self.STATE_LOCKED

    # Restituisce lo stato corrente della Modalita Sonno
    def get_state(self):
        return self._state

    # Restituisce l'orario di risveglio impostato come tupla (ore, minuti)
    def get_wake_time(self):
        return (self._wake_hour, self._wake_minute)

    # Restituisce i minuti effettivamente trascorsi dall'avvio della Modalita Sonno
    def get_elapsed_minutes(self):
        if self._state != self.STATE_LOCKED:
            return 0
        elapsed_ms = time.ticks_diff(time.ticks_ms(), self._start_ms)
        return max(0, elapsed_ms // 60000)
