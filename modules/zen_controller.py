from tools import NonBlockingTimer


class ZenController:

    STATE_IDLE = "IDLE"
    STATE_SET_TIMER = "SET_TIMER"
    STATE_WAIT_INSERT = "WAIT_INSERT"
    STATE_CLOSING_CHECK = "CLOSING_CHECK"
    STATE_ACTIVE = "ACTIVE"
    STATE_CONFIRM_EARLY_OPEN = "CONFIRM_EARLY_OPEN"
    STATE_OVERTIME_WAIT = "OVERTIME_WAIT"
    STATE_ALERT = "ALERT"

    # Inizializza la macchina a stati della Modalita ZenDock (vano, Hall, IR, ultrasuoni, stats)
    def __init__(
        self,
        sportello,
        hall_sensor,
        ir_dock,
        ultrasonic,
        buzzer,
        led_manager,
        config_manager,
        stats_buffer,
    ):
        self._sportello = sportello
        self._hall_sensor = hall_sensor
        self._ir_dock = ir_dock
        self._ultrasonic = ultrasonic
        self._buzzer = buzzer
        self._led_manager = led_manager
        self._config_manager = config_manager
        self._stats_buffer = stats_buffer

        self._state = self.STATE_IDLE
        self._target_minutes = 30
        self._session_start_ts = 0
        self._overtime_start_ts = 0
        self._early_open_attempts = 0
        self._door_faults = 0
        self._alert_message = ""
        self._door_confirm_timer = NonBlockingTimer(1500, periodic=False)
        self._session_timer = NonBlockingTimer(1000, periodic=False)
        self._confirm_prompt_timer = NonBlockingTimer(8000, periodic=False)

    # Apre il flusso di configurazione timer Zen dalla UI
    def start_setup(self, default_minutes=None):
        raise NotImplementedError

    # Regola la durata del timer Zen tramite scatti dell'encoder
    def adjust_timer(self, delta_steps):
        raise NotImplementedError

    # Conferma il timer impostato e apre il cassetto per l'inserimento del telefono
    def confirm_timer_and_open(self):
        raise NotImplementedError

    # Gestisce la pressione encoder in attesa inserimento: 1 click chiude+avvia, 2 click chiude+esce
    def handle_insert_clicks(self, click_count):
        raise NotImplementedError

    # Gestisce la conferma (True) o il rifiuto (False) dell'apertura anticipata via encoder
    def handle_early_open_decision(self, confirm_open):
        raise NotImplementedError

    # Avvia una sessione ZenMode da comando remoto MQTT
    def start_remote(self, duration_minutes):
        raise NotImplementedError

    # Interrompe la sessione ZenMode da comando remoto MQTT
    def stop_remote(self):
        raise NotImplementedError

    # Aggiorna controlli Hall, IR, timer, ultrasuoni pre/post fine tempo e stato LED nel loop
    def update(self):
        raise NotImplementedError

    # Restituisce lo stato corrente della macchina a stati ZenMode
    def get_state(self):
        raise NotImplementedError

    # Restituisce True se una sessione ZenMode e attiva o in overtime
    def is_active(self):
        raise NotImplementedError

    # Restituisce i secondi residui del timer Zen (0 in overtime o idle)
    def get_remaining_seconds(self):
        raise NotImplementedError

    # Restituisce i secondi extra in cui il vano e rimasto chiuso dopo la fine del timer Zen
    def get_extra_closed_seconds(self):
        raise NotImplementedError

    # Restituisce l'eventuale messaggio di avviso attivo (Hall fault / telefono assente)
    def get_alert_message(self):
        raise NotImplementedError
