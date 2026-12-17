class LedManager:

    PRIORITY_PHONE_PRESENT = 1
    PRIORITY_ALERT = 2
    PRIORITY_ALARM_RINGING = 3

    # Inizializza l'arbitro di priorita del LED PWM (Sveglia blink > Avvisi > Presenza telefono)
    def __init__(self, led):
        self._led = led
        self._phone_present = False
        self._alarm_ringing = False
        self._alert_active = False
        self._active_priority = 0

    # Aggiorna il flag di presenza telefono nel vano (priorita base: LED fisso)
    def set_phone_present(self, present):
        raise NotImplementedError

    # Attiva o disattiva il lampeggiamento sveglia (priorita massima su tutto)
    def set_alarm_ringing(self, ringing):
        raise NotImplementedError

    # Avvia un breve lampeggio di avviso (es. Hall fault o telefono non rilevato)
    def trigger_alert(self, cycles=3):
        raise NotImplementedError

    # Aggiorna lo stato e le animazioni non bloccanti del LED nel loop principale
    def update(self):
        raise NotImplementedError

    # Spegne il LED e rilascia la risorsa PWM
    def deinit(self):
        raise NotImplementedError
