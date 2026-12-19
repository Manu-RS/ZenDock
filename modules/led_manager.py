class LedManager:

    PRIORITY_NONE = 0
    PRIORITY_PHONE_PRESENT = 1
    PRIORITY_ALERT = 2
    PRIORITY_ALARM_RINGING = 3

    ALARM_ON_MS = 400
    ALARM_OFF_MS = 400
    ALERT_ON_MS = 150
    ALERT_OFF_MS = 150
    DEFAULT_ALERT_CYCLES = 3

    # Inizializza l'arbitro di priorita del LED PWM (Sveglia blink > Avvisi > Presenza telefono)
    def __init__(
        self,
        led,
        alarm_on_ms=ALARM_ON_MS,
        alarm_off_ms=ALARM_OFF_MS,
        alert_on_ms=ALERT_ON_MS,
        alert_off_ms=ALERT_OFF_MS,
    ):
        self._led = led
        self._alarm_on_ms = int(alarm_on_ms)
        self._alarm_off_ms = int(alarm_off_ms)
        self._alert_on_ms = int(alert_on_ms)
        self._alert_off_ms = int(alert_off_ms)

        self._phone_present = False
        self._alarm_ringing = False
        self._alert_active = False
        self._alert_cycles = self.DEFAULT_ALERT_CYCLES
        self._active_priority = self.PRIORITY_NONE
        self._led.off()

    # Determina la priorita massima attualmente attiva tra sveglia, avviso e presenza smartphone
    def _resolve_priority(self):
        if self._alarm_ringing:
            return self.PRIORITY_ALARM_RINGING
        if self._alert_active:
            return self.PRIORITY_ALERT
        if self._phone_present:
            return self.PRIORITY_PHONE_PRESENT
        return self.PRIORITY_NONE

    # Applica al driver LED lo stato corrispondente alla priorita piu alta attiva
    def _apply_highest_priority(self, force=False):
        target = self._resolve_priority()
        if target == self._active_priority and not force:
            return

        self._active_priority = target
        if target == self.PRIORITY_ALARM_RINGING:
            self._led.blink(
                on_ms=self._alarm_on_ms,
                off_ms=self._alarm_off_ms,
                count=None,
            )
        elif target == self.PRIORITY_ALERT:
            self._led.blink(
                on_ms=self._alert_on_ms,
                off_ms=self._alert_off_ms,
                count=self._alert_cycles,
            )
        elif target == self.PRIORITY_PHONE_PRESENT:
            self._led.on()
        else:
            self._led.off()

    # Aggiorna il flag di presenza telefono nel vano (priorita base: LED fisso)
    def set_phone_present(self, present):
        self._phone_present = bool(present)
        self._apply_highest_priority()

    # Attiva o disattiva il lampeggiamento sveglia (priorita massima su tutto)
    def set_alarm_ringing(self, ringing):
        is_ringing = bool(ringing)
        if is_ringing:
            # Un avviso effimero non deve ripartire al termine di una sveglia
            self._alert_active = False
        self._alarm_ringing = is_ringing
        self._apply_highest_priority()

    # Avvia un breve lampeggio di avviso (es. Hall fault o telefono non rilevato)
    def trigger_alert(self, cycles=DEFAULT_ALERT_CYCLES):
        count = int(cycles)
        if count <= 0:
            raise ValueError("Alert cycles must be strictly positive.")

        if self._alarm_ringing:
            return False

        self._alert_cycles = count
        self._alert_active = True
        self._apply_highest_priority(force=True)
        return True

    # Annulla anticipatamente un avviso in corso ripristinando lo stato sottostante
    def clear_alert(self):
        if not self._alert_active:
            return
        self._alert_active = False
        self._apply_highest_priority()

    # Restituisce il livello di priorita attualmente applicato al LED (0..3)
    def get_active_priority(self):
        return self._active_priority

    # Restituisce True se il flag presenza smartphone e attivo
    def is_phone_present(self):
        return self._phone_present

    # Restituisce True se la sveglia e in stato di lampeggiamento
    def is_alarm_ringing(self):
        return self._alarm_ringing

    # Restituisce True se e in corso un avviso temporaneo
    def is_alert_active(self):
        return self._alert_active

    # Aggiorna lo stato e le animazioni non bloccanti del LED nel loop principale
    def update(self):
        self._led.update()
        if self._active_priority == self.PRIORITY_ALERT and not self._led.is_animating():
            self._alert_active = False
            self._apply_highest_priority()
        return self._active_priority

    # Spegne il LED e rilascia la risorsa PWM
    def deinit(self):
        self._phone_present = False
        self._alarm_ringing = False
        self._alert_active = False
        self._active_priority = self.PRIORITY_NONE
        self._led.deinit()
