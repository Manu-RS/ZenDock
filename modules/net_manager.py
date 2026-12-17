from tools import NonBlockingTimer


class NetManager:

    STATE_WIFI_DISCONNECTED = "WIFI_DISCONNECTED"
    STATE_WIFI_CONNECTING = "WIFI_CONNECTING"
    STATE_MQTT_CONNECTING = "MQTT_CONNECTING"
    STATE_CONNECTED = "CONNECTED"
    STATE_BACKOFF = "BACKOFF"

    TOPIC_LWT = "zendock/status/lwt"
    TOPIC_TELEMETRY = "zendock/telemetry"
    TOPIC_CMD = "zendock/cmd"
    TOPIC_TIME_SYNC = "zendock/time/sync"
    TOPIC_ALARMS_SET = "zendock/alarms/set"
    TOPIC_ALARMS_STATE = "zendock/alarms/state"
    TOPIC_CONFIG_SET = "zendock/config/set"
    TOPIC_CONFIG_STATE = "zendock/config/state"
    TOPIC_WIFI_SET = "zendock/wifi/set"
    TOPIC_WIFI_LIST = "zendock/wifi/list"
    TOPIC_STATS_SYNC = "zendock/stats/sync"
    TOPIC_STATS_ACK = "zendock/stats/ack"

    # Inizializza la gestione multi-Wi-Fi e client umqtt.simple 100% non bloccante (zero reboot)
    def __init__(self, config_manager, stats_buffer, callbacks=None):
        self._config_manager = config_manager
        self._stats_buffer = stats_buffer
        self._callbacks = callbacks or {}
        self._state = self.STATE_WIFI_DISCONNECTED
        self._wlan = None
        self._mqtt = None
        self._active_ssid = None
        self._available_known_networks = []
        self._reconnect_timer = NonBlockingTimer(5000, periodic=False)
        self._telemetry_timer = NonBlockingTimer(15000, periodic=True)
        self._sync_timer = NonBlockingTimer(10000, periodic=True)

    # Avanza la macchina a stati Wi-Fi/MQTT e processa i messaggi in arrivo senza bloccare
    def update(self, telemetry_data=None):
        raise NotImplementedError

    # Scansiona le reti Wi-Fi vicine e filtra quelle conosciute presenti in wifi.json
    def scan_known_networks(self):
        raise NotImplementedError

    # Restituisce l'elenco delle reti conosciute attualmente rilevate (per schermata UI Wi-Fi)
    def get_available_known_networks(self):
        raise NotImplementedError

    # Avvia la connessione non bloccante verso uno specifico SSID conosciuto
    def connect_to_ssid(self, ssid):
        raise NotImplementedError

    # Restituisce True se il Wi-Fi e connesso con IP valido
    def is_wifi_connected(self):
        raise NotImplementedError

    # Restituisce True se la sessione MQTT verso EMQX e attiva
    def is_mqtt_connected(self):
        raise NotImplementedError

    # Restituisce lo SSID attualmente connesso (o None)
    def get_active_ssid(self):
        raise NotImplementedError

    # Restituisce l'indirizzo IP locale assegnato (o None)
    def get_ip(self):
        raise NotImplementedError

    # Pubblica lo stato corrente delle sveglie su zendock/alarms/state
    def publish_alarms_state(self, alarms_payload):
        raise NotImplementedError

    # Pubblica lo stato corrente di configurazione su zendock/config/state
    def publish_config_state(self):
        raise NotImplementedError

    # Pubblica la lista pubblica delle reti salvate su zendock/wifi/list
    def publish_wifi_list(self):
        raise NotImplementedError

    # Forza l'invio immediato del prossimo batch di statistiche verso EMQX
    def trigger_stats_sync(self):
        raise NotImplementedError

    # Disconnette pulitamente MQTT prima di un Soft Reset
    def deinit(self):
        raise NotImplementedError
