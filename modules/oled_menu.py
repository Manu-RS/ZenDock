from tools import NonBlockingTimer


class OledMenu:

    SCREEN_HOME = 0
    SCREEN_ZEN = 1
    SCREEN_ALARM = 2
    SCREEN_WIFI = 3
    SCREEN_CLOCK = 4
    SCREEN_COUNT = 5

    DEFAULT_SLEEP_MS = 60000
    DEFAULT_REFRESH_MS = 180
    RESET_OVERLAY_START_MS = 1500

    # Inizializza la UI OLED 128x64 (5 schermate, sleep 60s, PIR/Encoder wake, tema Day/Night, Soft Reset 7s)
    def __init__(
        self,
        oled,
        encoder,
        pir_sensor,
        gy2561,
        dht22,
        zen_controller,
        alarm_controller,
        sleep_controller,
        clock_sync,
        net_manager,
        config_manager,
    ):
        self._oled = oled
        self._encoder = encoder
        self._pir = pir_sensor
        self._gy2561 = gy2561
        self._dht22 = dht22
        self._zen = zen_controller
        self._alarm = alarm_controller
        self._sleep = sleep_controller
        self._clock_sync = clock_sync
        self._net = net_manager
        self._config = config_manager

        self._current_screen = self.SCREEN_HOME
        self._sub_state = None
        self._display_on = True
        self._night_mode = False
        self._dirty = True
        self._sleep_timer = NonBlockingTimer(self.DEFAULT_SLEEP_MS, periodic=False, auto_start=True)
        self._refresh_timer = NonBlockingTimer(self.DEFAULT_REFRESH_MS, periodic=True, auto_start=True)

    # Applica il tema OLED: Day = sfondo bianco/scritte nere (invert True), Night = nero/bianche (invert False)
    def set_night_mode(self, enabled):
        raise NotImplementedError

    # Accende lo schermo OLED e riavvia il timer di spegnimento automatico da 60 secondi
    def wake_display(self):
        raise NotImplementedError

    # Spegne fisicamente il pannello OLED dopo 60 secondi di inattivita
    def sleep_display(self):
        raise NotImplementedError

    # Gestisce input encoder, risveglio PIR, blocco Modalita Sonno, blink sveglia, overlay 7s e render
    def update(self):
        raise NotImplementedError

    # Disegna la schermata Home (ora digitale, Wi-Fi, stato sveglia, temperatura, umidita)
    def _render_home(self):
        raise NotImplementedError

    # Disegna la schermata Modalita ZenDock (timer, inserimento 1/2 click, countdown, conferme, avvisi)
    def _render_zen(self):
        raise NotImplementedError

    # Disegna la schermata Sveglia (multi-sveglia ON/OFF + sottomenu Modalita Sonno)
    def _render_alarm(self):
        raise NotImplementedError

    # Disegna la schermata Wi-Fi (rete attiva oppure lista reti conosciute disponibili)
    def _render_wifi(self):
        raise NotImplementedError

    # Disegna la schermata Orologio & Recovery Meccanico (impostazione orario logico e meccanico separati)
    def _render_clock_recovery(self):
        raise NotImplementedError

    # Disegna la schermata bloccata della Modalita Sonno (indica fine sonno e 3 click per uscire)
    def _render_sleep_locked(self):
        raise NotImplementedError

    # Disegna la schermata lampeggiante con orario quando suona la sveglia
    def _render_alarm_ringing(self):
        raise NotImplementedError

    # Disegna l'overlay di conto alla rovescia per il Soft Reset (pressione continua 7s)
    def _render_soft_reset_overlay(self, hold_ms):
        raise NotImplementedError
