from machine import Pin, PWM
from tools.non_blocking_timer import NonBlockingTimer


class Led:

    MIN_FREQUENCY = 1000
    MAX_FREQUENCY = 5000
    DEFAULT_FREQUENCY = 1000
    MIN_DUTY = 0
    MAX_DUTY = 1023

    # Inizializza il LED sul pin PWM specificato con animazioni basate su NonBlockingTimer
    def __init__(self, pin, frequency=DEFAULT_FREQUENCY):
        if not (self.MIN_FREQUENCY <= frequency <= self.MAX_FREQUENCY):
            raise ValueError(
                f"Frequency must be in range [{self.MIN_FREQUENCY}; {self.MAX_FREQUENCY}]."
            )

        self._pin = pin if isinstance(pin, Pin) else Pin(pin, Pin.OUT)
        self._current_duty = self.MIN_DUTY
        self._pwm = PWM(self._pin, freq=frequency, duty=self._current_duty)

        # Stato interno per animazioni non bloccanti (idle, fade, blink)
        self._mode = "idle"
        self._anim_timer = NonBlockingTimer(0, periodic=False)
        self._fade_start_duty = self.MIN_DUTY
        self._fade_target_duty = self.MIN_DUTY
        self._fade_duration_ms = 0
        self._blink_on_ms = 0
        self._blink_off_ms = 0
        self._blink_on_duty = self.MAX_DUTY
        self._blink_off_duty = self.MIN_DUTY
        self._blink_remaining = None
        self._blink_state_on = False

    # Converte una percentuale (0 - 100) nel corrispondente duty cycle (0 - 1023)
    def _percentage_to_duty(self, percentage):
        if not (0 <= percentage <= 100):
            raise ValueError("Percentage must be in range [0; 100].")
        return int(percentage * self.MAX_DUTY / 100)

    # Applica il duty cycle hardware senza interrompere l'animazione attiva
    def _apply_duty(self, value):
        if not (self.MIN_DUTY <= value <= self.MAX_DUTY):
            raise ValueError(
                f"Duty cycle must be in range [{self.MIN_DUTY}; {self.MAX_DUTY}]."
            )
        self._current_duty = int(value)
        self._pwm.duty(self._current_duty)

    # Interrompe qualsiasi animazione non bloccante in corso
    def stop_animation(self):
        self._mode = "idle"
        self._blink_remaining = None
        self._anim_timer.stop()

    # Restituisce True se e in corso una dissolvenza o un lampeggio
    def is_animating(self):
        return self._mode != "idle"

    # Restituisce la modalita corrente dell'animazione ('idle', 'fade' o 'blink')
    def get_mode(self):
        return self._mode

    # Accende il LED alla massima luminosita interrompendo eventuali animazioni
    def on(self):
        self.set_value(self.MAX_DUTY)

    # Spegne il LED interrompendo eventuali animazioni
    def off(self):
        self.set_value(self.MIN_DUTY)

    # Inverte lo stato attuale del LED (acceso <-> spento)
    def toggle(self):
        if self.is_on():
            self.off()
        else:
            self.on()

    # Restituisce True se il LED e acceso (duty > 0)
    def is_on(self):
        return self._current_duty > self.MIN_DUTY

    # Imposta il duty cycle grezzo (0 - 1023) interrompendo eventuali animazioni
    def set_value(self, value):
        self.stop_animation()
        self._apply_duty(value)

    # Imposta la luminosita in percentuale (0 - 100) interrompendo eventuali animazioni
    def set_percentage(self, percentage):
        value = self._percentage_to_duty(percentage)
        self.set_value(value)

    # Restituisce la luminosita corrente in percentuale (0 - 100)
    def get_percentage(self):
        return round((self._current_duty * 100) / self.MAX_DUTY, 1)

    # Avvia una dissolvenza graduale non bloccante verso una percentuale target
    def fade_to(self, target_percentage, duration_ms=500):
        if duration_ms < 0:
            raise ValueError("Duration must be non-negative.")

        target_duty = self._percentage_to_duty(target_percentage)
        self.stop_animation()

        if duration_ms == 0 or target_duty == self._current_duty:
            self._apply_duty(target_duty)
            return

        self._fade_start_duty = self._current_duty
        self._fade_target_duty = target_duty
        self._fade_duration_ms = int(duration_ms)
        self._anim_timer.set_interval(self._fade_duration_ms)
        self._anim_timer.start()
        self._mode = "fade"

    # Avvia un lampeggio non bloccante con tempi, luminosita e numero cicli configurabili
    def blink(self, on_ms=500, off_ms=500, on_percentage=100, off_percentage=0, count=None):
        if on_ms <= 0 or off_ms <= 0:
            raise ValueError("Blink intervals must be positive.")
        if count is not None and count <= 0:
            raise ValueError("Blink count must be positive or None.")

        on_duty = self._percentage_to_duty(on_percentage)
        off_duty = self._percentage_to_duty(off_percentage)
        self.stop_animation()

        self._blink_on_ms = int(on_ms)
        self._blink_off_ms = int(off_ms)
        self._blink_on_duty = on_duty
        self._blink_off_duty = off_duty
        self._blink_remaining = int(count) if count is not None else None
        self._blink_state_on = True
        self._anim_timer.set_interval(self._blink_on_ms)
        self._anim_timer.start()
        self._mode = "blink"
        self._apply_duty(self._blink_on_duty)

    # Aggiorna lo stato delle animazioni non bloccanti nel loop principale
    def update(self):
        if self._mode == "idle":
            return

        if self._mode == "fade":
            if self._anim_timer.is_expired():
                self._apply_duty(self._fade_target_duty)
                self.stop_animation()
                return

            elapsed = self._anim_timer.elapsed_ms()
            delta = self._fade_target_duty - self._fade_start_duty
            new_duty = self._fade_start_duty + (delta * elapsed) // self._fade_duration_ms
            self._apply_duty(new_duty)

        elif self._mode == "blink":
            if not self._anim_timer.is_expired():
                return

            if self._blink_state_on:
                self._blink_state_on = False
                self._apply_duty(self._blink_off_duty)
                self._anim_timer.set_interval(self._blink_off_ms)
                self._anim_timer.start()
            else:
                if self._blink_remaining is not None:
                    self._blink_remaining -= 1
                    if self._blink_remaining <= 0:
                        self.stop_animation()
                        return

                self._blink_state_on = True
                self._apply_duty(self._blink_on_duty)
                self._anim_timer.set_interval(self._blink_on_ms)
                self._anim_timer.start()

    # Rilascia la risorsa PWM
    def deinit(self):
        self.off()
        self._pwm.deinit()
