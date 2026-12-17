from tools import NonBlockingTimer


class AlarmController:

    STATE_IDLE = "IDLE"
    STATE_RINGING = "RINGING"

    # Inizializza la gestione multi-sveglia sincronizzata con Node-RED (coesiste con ZenDock)
    def __init__(
        self,
        clock_sync,
        mpu6050,
        buzzer,
        led_manager,
        config_manager,
        stats_buffer,
    ):
        self._clock_sync = clock_sync
        self._mpu6050 = mpu6050
        self._buzzer = buzzer
        self._led_manager = led_manager
        self._config_manager = config_manager
        self._stats_buffer = stats_buffer

        self._state = self.STATE_IDLE
        self._alarms = []
        self._global_enabled = True
        self._active_alarm = None
        self._ring_start_ts = 0
        self._blink_timer = NonBlockingTimer(400, periodic=True)
        self._oled_blink_phase = False
        self._dirty_sync = False

    # Carica le sveglie salvate in config.json
    def load_alarms(self):
        raise NotImplementedError

    # Aggiunge o aggiorna una sveglia (restituisce l'ID assegnato)
    def upsert_alarm(self, hour, minute, enabled=True, alarm_id=None, one_shot=False, is_sleep_alarm=False):
        raise NotImplementedError

    # Rimuove una sveglia per ID
    def remove_alarm(self, alarm_id):
        raise NotImplementedError

    # Abilita o disabilita una singola sveglia per ID
    def toggle_alarm(self, alarm_id, enabled=None):
        raise NotImplementedError

    # Abilita o disabilita globalmente tutte le sveglie (Modalita Sveglia ON/OFF)
    def set_global_enabled(self, enabled):
        raise NotImplementedError

    # Sostituisce/sincronizza la lista sveglie ricevuta dalla dashboard Node-RED
    def sync_from_remote(self, alarms_payload):
        raise NotImplementedError

    # Esporta lo stato completo delle sveglie per la sincronizzazione verso Node-RED
    def get_sync_payload(self):
        raise NotImplementedError

    # Restituisce True se ci sono modifiche locali da pubblicare su zendock/alarms/state
    def consume_sync_dirty(self):
        raise NotImplementedError

    # Restituisce True se almeno una sveglia e abilitata (per icona schermata Home)
    def has_active_alarm(self):
        raise NotImplementedError

    # Restituisce True se una sveglia sta attualmente suonando
    def is_ringing(self):
        raise NotImplementedError

    # Restituisce la fase corrente di lampeggiamento OLED durante la sveglia
    def get_oled_blink_phase(self):
        raise NotImplementedError

    # Ferma la sveglia attiva (es. Shake-to-Stop via MPU-6050 o comando remoto)
    def stop_ringing(self, stop_method="shake"):
        raise NotImplementedError

    # Aggiorna il controllo orario sveglie, la suoneria e lo spegnimento via accelerometro
    def update(self):
        raise NotImplementedError
