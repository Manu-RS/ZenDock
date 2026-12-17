class ClockSync:

    MINUTES_PER_12H = 720

    # Gestisce sincronizzazione tra orario logico (RTC/Wi-Fi) e lancette meccaniche salvate in flash
    def __init__(self, clock, config_manager):
        self._clock = clock
        self._config_manager = config_manager
        self._logical_valid = False
        self._logical_hours = 0
        self._logical_minutes = 0
        self._mechanical_minutes = 0
        self._last_synced_minute = None
        self._pending_save = False

    # Carica da flash la posizione meccanica salvata prima dello spegnimento
    def load_from_flash(self):
        raise NotImplementedError

    # Imposta manualmente o da Wi-Fi l'orario logico (24h) e avvia il riallineamento se necessario
    def set_logical_time(self, hours, minutes, seconds=0):
        raise NotImplementedError

    # Imposta dalla schermata Recovery l'orario fisico attualmente indicato dalle lancette (12h)
    def set_mechanical_time(self, hours, minutes):
        raise NotImplementedError

    # Confronta orario logico e meccanico e comanda lo StepMotor sul percorso piu breve
    def align_if_needed(self):
        raise NotImplementedError

    # Aggiorna il movimento non bloccante delle lancette, avanza ogni minuto e salva in flash
    def update(self):
        raise NotImplementedError

    # Restituisce l'orario logico corrente come tupla (ore_24h, minuti)
    def get_logical_time(self):
        raise NotImplementedError

    # Restituisce l'orario meccanico stimato delle lancette come tupla (ore_12h, minuti)
    def get_mechanical_time(self):
        raise NotImplementedError

    # Restituisce True se le lancette sono attualmente in movimento verso il target
    def is_aligning(self):
        raise NotImplementedError

    # Forza il salvataggio immediato su flash dello stato meccanico (es. prima del Soft Reset)
    def flush(self):
        raise NotImplementedError
