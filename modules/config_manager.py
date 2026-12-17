class ConfigManager:

    CONFIG_PATH = "config.json"
    WIFI_PATH = "wifi.json"
    CLOCK_STATE_PATH = "clock_state.json"

    DEFAULT_CONFIG = {
        "zen_default_min": 30,
        "ir_logic": "AND",
        "ir_active_low": True,
        "hall_active_low": True,
        "door_closed_deg": 150,
        "door_open_deg": 10,
        "door_confirm_ms": 1500,
        "lux_night_threshold": 30.0,
        "lux_hysteresis": 10.0,
        "oled_sleep_sec": 60,
        "buzzer_duty": 512,
        "shake_threshold_g": 1.2,
        "tamper_enabled": False,
        "tamper_threshold_g": 0.45,
        "hand_distance_cm": 15.0,
        "env_sample_min": 15,
        "alarms_enabled": True,
        "alarms": [],
        "last_stat_id": 0,
    }

    DEFAULT_WIFI = {
        "networks": [],
        "mqtt_broker": "192.168.137.1",
        "mqtt_port": 1883,
        "mqtt_user": "",
        "mqtt_pass": "",
        "client_id": "zendock-esp32",
    }

    DEFAULT_CLOCK_STATE = {
        "mechanical_minutes": 0,
        "step_remainder": 0.0,
    }

    # Inizializza il gestore della persistenza atomica su flash ESP32
    def __init__(
        self,
        config_path=CONFIG_PATH,
        wifi_path=WIFI_PATH,
        clock_state_path=CLOCK_STATE_PATH,
    ):
        self._config_path = config_path
        self._wifi_path = wifi_path
        self._clock_state_path = clock_state_path
        self._config = dict(self.DEFAULT_CONFIG)
        self._wifi = dict(self.DEFAULT_WIFI)
        self._clock_state = dict(self.DEFAULT_CLOCK_STATE)

    # Scrive un dizionario JSON in modo atomico (.tmp + rename)
    def _atomic_write_json(self, path, data):
        raise NotImplementedError

    # Carica config.json, wifi.json e clock_state.json applicando fallback ai default
    def load_all(self):
        raise NotImplementedError

    # Restituisce un valore di configurazione applicativa
    def get(self, key, default=None):
        raise NotImplementedError

    # Aggiorna una chiave di configurazione in memoria (e salva opzionalmente)
    def set(self, key, value, save=True):
        raise NotImplementedError

    # Applica un aggiornamento parziale validato a config.json
    def update_config(self, patch):
        raise NotImplementedError

    # Salva config.json in modo atomico su flash
    def save_config(self):
        raise NotImplementedError

    # Restituisce una copia dell'intera configurazione applicativa
    def get_config_dict(self):
        raise NotImplementedError

    # Restituisce la lista dei profili Wi-Fi salvati e i parametri broker EMQX
    def get_wifi_config(self):
        raise NotImplementedError

    # Aggiorna e salva atomicamente wifi.json (profili SSID/password e broker)
    def update_wifi_config(self, wifi_patch):
        raise NotImplementedError

    # Restituisce elenco SSID salvati e broker senza esporre le password
    def get_public_wifi_info(self):
        raise NotImplementedError

    # Restituisce la posizione meccanica delle lancette salvata in flash
    def get_clock_state(self):
        raise NotImplementedError

    # Salva atomicamente la posizione meccanica delle lancette in clock_state.json
    def save_clock_state(self, mechanical_minutes, step_remainder=0.0):
        raise NotImplementedError

    # Genera e persiste il prossimo ID statistico univoco monotonico
    def next_stat_id(self):
        raise NotImplementedError
