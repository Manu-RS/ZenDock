class SleepController:

    STATE_IDLE = "IDLE"
    STATE_SET_WAKE_TIME = "SET_WAKE_TIME"
    STATE_LOCKED = "LOCKED"

    UNLOCK_CLICKS_REQUIRED = 3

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
        self._target_end_ts = 0

    # Avvia la schermata di impostazione orario fine Modalita Sonno
    def start_setup(self):
        raise NotImplementedError

    # Regola l'orario di fine Modalita Sonno tramite encoder
    def adjust_wake_time(self, delta_steps):
        raise NotImplementedError

    # Conferma l'orario: imposta sveglia automatica, blocca il sistema e avvia la registrazione
    def confirm_and_lock(self):
        raise NotImplementedError

    # Gestisce i click encoder in stato LOCKED: 3 click interrompono e salvano il tempo trascorso
    def handle_locked_clicks(self, click_count):
        raise NotImplementedError

    # Chiude regolarmente la Modalita Sonno allo spegnimento della sveglia automatica
    def on_sleep_alarm_finished(self):
        raise NotImplementedError

    # Aggiorna lo stato della Modalita Sonno nel loop principale
    def update(self):
        raise NotImplementedError

    # Restituisce True se il sistema e attualmente bloccato in Modalita Sonno
    def is_locked(self):
        raise NotImplementedError

    # Restituisce lo stato corrente della Modalita Sonno
    def get_state(self):
        raise NotImplementedError

    # Restituisce l'orario di risveglio impostato come tupla (ore, minuti)
    def get_wake_time(self):
        raise NotImplementedError

    # Restituisce i minuti effettivamente trascorsi dall'avvio della Modalita Sonno
    def get_elapsed_minutes(self):
        raise NotImplementedError
