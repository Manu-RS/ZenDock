class StatsBuffer:

    DEFAULT_PATH = "stats_buffer.jsonl"
    MAX_RETENTION_SEC = 7 * 24 * 3600
    MAX_RECORDS = 1200

    TYPE_ZEN_SESSION = "zen_session"
    TYPE_ALARM_EVENT = "alarm_event"
    TYPE_SLEEP_SESSION = "sleep_session"
    TYPE_ENV_SAMPLE = "env_sample"

    # Inizializza la coda FIFO offline su flash (7 giorni) con rimozione vincolata ad ACK
    def __init__(self, config_manager, path=DEFAULT_PATH, max_records=MAX_RECORDS):
        self._config_manager = config_manager
        self._path = path
        self._max_records = int(max_records)
        self._count = 0

    # Accoda un nuovo record statistico tipizzato su stats_buffer.jsonl
    def append(self, record_type, payload, timestamp=None):
        raise NotImplementedError

    # Estrae fino a max_items record senza rimuoverli fino alla ricezione dell'ACK
    def peek_batch(self, max_items=10):
        raise NotImplementedError

    # Rimuove atomicamente dalla flash solo i record confermati da zendock/stats/ack
    def acknowledge(self, acked_ids):
        raise NotImplementedError

    # Applica la politica FIFO rimuovendo i record piu vecchi di 7 giorni o oltre max_records
    def trim(self, now_ts=None):
        raise NotImplementedError

    # Restituisce il numero di record attualmente in attesa di sincronizzazione
    def count(self):
        raise NotImplementedError

    # Garantisce la coerenza su flash prima di un Soft Reset
    def flush(self):
        raise NotImplementedError
