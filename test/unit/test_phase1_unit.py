import unittest

from mocks import CLOCK, FakeI2C, FakePin, install_micropython_shims

install_micropython_shims()


from tools import Debouncer, NonBlockingTimer  # noqa: E402
from sensors import Buzzer, Gy2561, HallSensor, Led, Servo, StepMotor  # noqa: E402
from modules import Clock, LedManager, Sportello  # noqa: E402


class TestTools(unittest.TestCase):

    def setUp(self):
        CLOCK.reset(1000)

    def test_non_blocking_timer_oneshot_and_periodic(self):
        t_once = NonBlockingTimer(100, periodic=False)
        self.assertFalse(t_once.is_running())
        t_once.start()
        CLOCK.advance(99)
        self.assertFalse(t_once.is_expired())
        self.assertEqual(t_once.elapsed_ms(), 99)
        self.assertEqual(t_once.remaining_ms(), 1)
        CLOCK.advance(1)
        self.assertTrue(t_once.is_expired())
        self.assertFalse(t_once.is_running())
        self.assertFalse(t_once.is_expired())

        t_per = NonBlockingTimer(50, periodic=True, auto_start=True)
        CLOCK.advance(50)
        self.assertTrue(t_per.is_expired())
        self.assertTrue(t_per.is_running())
        CLOCK.advance(49)
        self.assertFalse(t_per.is_expired())
        CLOCK.advance(1)
        self.assertTrue(t_per.is_expired())

    def test_debouncer_filters_glitches_and_reports_edges(self):
        deb = Debouncer(debounce_ms=80, initial_state=False)
        self.assertFalse(deb.update(True))
        CLOCK.advance(40)
        self.assertFalse(deb.update(False))  # Glitch rientrato prima di 80ms
        CLOCK.advance(100)
        self.assertFalse(deb.update(False))
        self.assertFalse(deb.get_state())

        deb.update(True)
        CLOCK.advance(79)
        self.assertFalse(deb.update(True))
        CLOCK.advance(1)
        self.assertTrue(deb.update(True))
        self.assertTrue(deb.changed())
        self.assertTrue(deb.rose())
        self.assertFalse(deb.fell())

        # Fronte di discesa
        deb.update(False)
        CLOCK.advance(80)
        self.assertFalse(deb.update(False))
        self.assertTrue(deb.fell())


class TestGy2561(unittest.TestCase):

    def setUp(self):
        CLOCK.reset(1000)

    def _set_raw(self, i2c, ch0, ch1=0):
        i2c.memory[(Gy2561.DEFAULT_ADDR, Gy2561.CMD_BIT | Gy2561.REG_DATA0LOW)] = bytes(
            [ch0 & 0xFF, (ch0 >> 8) & 0xFF]
        )
        i2c.memory[(Gy2561.DEFAULT_ADDR, Gy2561.CMD_BIT | Gy2561.REG_DATA1LOW)] = bytes(
            [ch1 & 0xFF, (ch1 >> 8) & 0xFF]
        )

    def test_day_night_hysteresis_and_thresholds(self):
        i2c = FakeI2C()
        sensor = Gy2561(
            i2c,
            read_interval_ms=500,
            lux_night_threshold=15.0,
            lux_hysteresis=5.0,
        )
        self.assertTrue(sensor.init_sensor())

        # ~17.42 lux: resta in modalita Giorno (sotto soglia uscita, sopra soglia ingresso)
        self._set_raw(i2c, 9)
        self.assertTrue(sensor.update())
        self.assertFalse(sensor.is_night_mode())
        self.assertFalse(sensor.mode_changed())

        # ~13.55 lux <= 15.0: entra in modalita Notte
        CLOCK.advance(500)
        self._set_raw(i2c, 7)
        self.assertTrue(sensor.update())
        self.assertTrue(sensor.is_night_mode())
        self.assertTrue(sensor.mode_changed())

        # ~19.36 lux nella banda morta (15.0 < lux < 20.0): resta Notte
        CLOCK.advance(500)
        self._set_raw(i2c, 10)
        self.assertTrue(sensor.update())
        self.assertTrue(sensor.is_night_mode())
        self.assertFalse(sensor.mode_changed())

        # ~21.30 lux >= 20.0: torna in modalita Giorno
        CLOCK.advance(500)
        self._set_raw(i2c, 11)
        self.assertTrue(sensor.update())
        self.assertFalse(sensor.is_night_mode())
        self.assertTrue(sensor.mode_changed())

        # Aggiornamento soglie a runtime e validazione isteresi negativa
        sensor.set_thresholds(25.0, 10.0)
        CLOCK.advance(500)
        self.assertTrue(sensor.update())
        self.assertTrue(sensor.is_night_mode())
        self.assertTrue(sensor.mode_changed())

        with self.assertRaises(ValueError):
            sensor.set_thresholds(15.0, -1.0)


class TestServo(unittest.TestCase):

    def setUp(self):
        CLOCK.reset(0)

    def test_auto_release_pwm_and_hold(self):
        servo = Servo(13, initial_degree=10, auto_release_ms=600)
        self.assertEqual(servo.get_degree(), 10)
        self.assertTrue(servo.is_energized())
        self.assertTrue(servo.is_moving())

        CLOCK.advance(599)
        self.assertFalse(servo.update())
        self.assertTrue(servo.is_energized())

        CLOCK.advance(1)
        self.assertTrue(servo.update())
        self.assertFalse(servo.is_energized())
        self.assertEqual(servo._pwm.duty(), 0)

        # hold=True non rilascia automaticamente il PWM
        servo.set_angle(180, hold=True)
        self.assertEqual(servo.get_degree(), 180)
        CLOCK.advance(2000)
        self.assertFalse(servo.update())
        self.assertTrue(servo.is_energized())

        servo.deinit()
        self.assertFalse(servo.is_energized())
        self.assertTrue(servo._pwm.deinited)


class TestLed(unittest.TestCase):

    def setUp(self):
        CLOCK.reset(0)

    def test_fade_and_blink_with_non_blocking_timer(self):
        led = Led(17)
        led.fade_to(100, duration_ms=400)
        self.assertEqual(led.get_mode(), "fade")
        CLOCK.advance(200)
        led.update()
        self.assertAlmostEqual(led.get_percentage(), 50.0, delta=0.5)
        CLOCK.advance(200)
        led.update()
        self.assertFalse(led.is_animating())
        self.assertEqual(led._pwm.duty(), Led.MAX_DUTY)

        # Blink finito di 2 cicli
        led.blink(on_ms=100, off_ms=100, count=2)
        self.assertTrue(led.is_on())
        CLOCK.advance(100)
        led.update()
        self.assertFalse(led.is_on())  # Fine ON ciclo 1
        CLOCK.advance(100)
        led.update()
        self.assertTrue(led.is_on())   # Inizio ON ciclo 2
        CLOCK.advance(100)
        led.update()
        self.assertFalse(led.is_on())  # Fine ON ciclo 2
        CLOCK.advance(100)
        led.update()
        self.assertFalse(led.is_animating())
        self.assertFalse(led.is_on())


class TestBuzzer(unittest.TestCase):

    def setUp(self):
        CLOCK.reset(0)

    def test_non_blocking_tone_and_frequency_validation(self):
        buz = Buzzer(16)
        self.assertEqual(buz.get_default_frequency(), 880)
        with self.assertRaises(ValueError):
            buz.set_default_frequency(599)
        with self.assertRaises(ValueError):
            buz.set_default_frequency(2401)

        buz.set_default_frequency(1200)
        buz.play_tone(200)
        self.assertTrue(buz.is_playing())
        self.assertEqual(buz._pwm.freq(), 1200)
        self.assertEqual(buz._pwm.duty(), Buzzer.DEFAULT_DUTY)

        CLOCK.advance(199)
        self.assertTrue(buz.update())
        CLOCK.advance(1)
        self.assertFalse(buz.update())
        self.assertFalse(buz.is_playing())
        self.assertEqual(buz._pwm.duty(), 0)

    def test_melody_keeps_exact_notes_and_handles_rest_without_freq_zero(self):
        buz = Buzzer(16)
        # Anche modificando default_freq, le note delle MELODIES restano esatte (A5 = 880Hz)
        buz.set_default_frequency(1600)
        buz.play_melody("classic", pause_ms=0)
        self.assertTrue(buz.is_playing())
        self.assertEqual(buz._pwm.freq(), 880)

        # Avanza fino a REST:80 -> duty=0 senza chiamare pwm.freq(0)
        CLOCK.advance(180)
        buz.update()
        self.assertEqual(buz._pwm.duty(), 0)

        # Completa tutta la melodia
        for _ in range(10):
            CLOCK.advance(100)
            buz.update()
        self.assertFalse(buz.is_playing())
        self.assertEqual(buz._pwm.duty(), 0)

    def test_melody_loop_and_mute(self):
        buz = Buzzer(16)
        buz.play_melody("chime", pause_ms=0, loop=True, loop_pause_ms=100)
        # Durata chime: 160 + 160 + 280 + loop_pause 100 = 700 ms
        for _ in range(25):
            CLOCK.advance(50)
            buz.update()
        self.assertTrue(buz.is_playing())

        buz.set_muted(True)
        self.assertFalse(buz.is_playing())
        self.assertEqual(buz._pwm.duty(), 0)
        buz.play_tone(200)
        self.assertFalse(buz.is_playing())


class TestLedManager(unittest.TestCase):

    def setUp(self):
        CLOCK.reset(0)
        self.led = Led(17)
        self.mgr = LedManager(self.led)

    def test_priority_hierarchy_and_restoration(self):
        # Stato base: spento
        self.assertEqual(self.mgr.get_active_priority(), LedManager.PRIORITY_NONE)
        self.assertFalse(self.led.is_on())

        # Telefono inserito -> LED fisso
        self.mgr.set_phone_present(True)
        self.assertEqual(self.mgr.get_active_priority(), LedManager.PRIORITY_PHONE_PRESENT)
        self.assertTrue(self.led.is_on())
        self.assertFalse(self.led.is_animating())

        # Avviso breve -> sovrascrive temporaneamente, poi ripristina LED fisso
        self.assertTrue(self.mgr.trigger_alert(cycles=2))
        self.assertEqual(self.mgr.get_active_priority(), LedManager.PRIORITY_ALERT)
        self.assertTrue(self.led.is_animating())

        for _ in range(4):
            CLOCK.advance(LedManager.ALERT_ON_MS)
            self.mgr.update()
        self.assertEqual(self.mgr.get_active_priority(), LedManager.PRIORITY_PHONE_PRESENT)
        self.assertTrue(self.led.is_on())
        self.assertFalse(self.led.is_animating())

        # Sveglia -> priorita massima, ignora nuovi avvisi
        self.mgr.set_alarm_ringing(True)
        self.assertEqual(self.mgr.get_active_priority(), LedManager.PRIORITY_ALARM_RINGING)
        self.assertFalse(self.mgr.trigger_alert(cycles=3))
        self.assertEqual(self.mgr.get_active_priority(), LedManager.PRIORITY_ALARM_RINGING)

        # Rimozione telefono durante la sveglia -> la sveglia continua, poi allo stop LED si spegne
        self.mgr.set_phone_present(False)
        self.assertEqual(self.mgr.get_active_priority(), LedManager.PRIORITY_ALARM_RINGING)
        self.mgr.set_alarm_ringing(False)
        self.assertEqual(self.mgr.get_active_priority(), LedManager.PRIORITY_NONE)
        self.assertFalse(self.led.is_on())


class TestStepMotorAndClock(unittest.TestCase):

    def setUp(self):
        CLOCK.reset(0)

    def test_step_motor_non_blocking_and_last_step_hold(self):
        pins = [FakePin(25), FakePin(26), FakePin(27), FakePin(14)]
        motor = StepMotor(pins, delay=0.005, half_step=False)
        motor.step(3, direction=StepMotor.CW, auto_off=True)
        self.assertTrue(motor.is_moving())
        self.assertEqual(motor.remaining_steps(), 3)

        # Passo 1 immediato al primo update()
        self.assertTrue(motor.update())
        self.assertEqual(motor.get_position_steps(), 1)
        self.assertTrue(any(p.value() for p in pins))

        # Troppo presto (4ms < 5ms)
        CLOCK.advance(4)
        self.assertFalse(motor.update())
        self.assertEqual(motor.get_position_steps(), 1)

        # Passo 2 (a 5ms) e Passo 3 (a 10ms)
        CLOCK.advance(1)
        self.assertTrue(motor.update())
        self.assertEqual(motor.get_position_steps(), 2)
        CLOCK.advance(5)
        self.assertTrue(motor.update())
        self.assertEqual(motor.get_position_steps(), 3)
        # L'ultimo passo resta eccitato per 5ms prima di auto_off
        self.assertTrue(motor.is_moving())
        self.assertTrue(any(p.value() for p in pins))

        CLOCK.advance(5)
        self.assertTrue(motor.update())
        self.assertFalse(motor.is_moving())
        self.assertTrue(all(p.value() == 0 for p in pins))

    def test_clock_smart_move_shortest_path_and_live_position(self):
        pins = [FakePin(25), FakePin(26), FakePin(27), FakePin(14)]
        clk = Clock(pins, delay=0.005, half_step=False)
        clk.set_time(12, 0)
        self.assertEqual(clk.get_time(), (12, 0))

        # Da 12:00 a 11:55 -> percorso piu breve e -5 minuti (con rotazione invertita: +640 passi motor CW)
        clk.smart_move_to(11, 55)
        self.assertEqual(clk._motor.get_signed_remaining_steps(), 640)

        # Avanza a meta movimento (320 passi) -> verifica posizione live intermedia
        for _ in range(320):
            clk.update()
            CLOCK.advance(5)
        self.assertAlmostEqual(clk.get_total_minutes(), 717.5, delta=0.05)

        # Completa il movimento
        while clk.is_moving():
            clk.update()
            CLOCK.advance(5)
        self.assertEqual(clk.get_time(), (11, 55))
        self.assertEqual(clk.get_formatted_time(), "11:55")

        # Da 11:55 a 12:00 -> +5 minuti (con rotazione invertita: -640 passi motor CCW)
        clk.smart_move_to(12, 0)
        self.assertEqual(clk._motor.get_signed_remaining_steps(), -640)
        while clk.is_moving():
            clk.update()
            CLOCK.advance(5)
        self.assertEqual(clk.get_time(), (12, 0))

        # Verifica anche flag invert_direction=False
        clk_raw = Clock([FakePin(25), FakePin(26), FakePin(27), FakePin(14)], delay=0.005, invert_direction=False)
        clk_raw.set_time(12, 0)
        clk_raw.smart_move_to(11, 55)
        self.assertEqual(clk_raw._motor.get_signed_remaining_steps(), -640)

    def test_clock_non_blocking_test_mode_returns_to_origin(self):
        pins = [FakePin(25), FakePin(26), FakePin(27), FakePin(14)]
        clk = Clock(pins, delay=0.01, half_step=False)
        clk.set_time(3, 15)
        start_pos = clk._motor.get_position_steps()

        clk.test_mode(0.1)  # 100ms in avanti, poi rewind
        self.assertTrue(clk.is_moving())

        guard = 0
        while clk.is_moving() and guard < 1000:
            clk.update()
            CLOCK.advance(2)
            guard += 1

        self.assertFalse(clk.is_moving())
        self.assertEqual(clk._motor.get_position_steps(), start_pos)
        self.assertEqual(clk.get_time(), (3, 15))
        self.assertAlmostEqual(clk._motor.get_speed(), 0.01)


class TestSportelloWithHall(unittest.TestCase):

    def setUp(self):
        CLOCK.reset(0)

    def _run_ticks(self, sportello, total_ms, step_ms=20):
        for _ in range(total_ms // step_ms):
            sportello.update()
            CLOCK.advance(step_ms)
        sportello.update()

    def test_close_confirmed_and_unexpected_open_reopens(self):
        hall_pin = FakePin(23, FakePin.IN)
        hall_pin.value(0)  # Aperto (1=chiuso, 0=aperto)
        hall = HallSensor(hall_pin, active_low=False, debounce_ms=80)
        sp = Sportello(13, inizia_aperto=True, hall_sensor=hall, confirm_ms=1500)

        self.assertEqual(sp.get_state(), Sportello.STATE_OPEN)
        self.assertEqual(sp.get_angolo(), 10)

        # Comanda chiusura e simula magnete rilevato dopo 200ms
        sp.chiudi()
        self.assertEqual(sp.get_state(), Sportello.STATE_CLOSING)
        self.assertEqual(sp.get_angolo(), 180)
        self._run_ticks(sp, 200)
        hall_pin.value(1)
        self._run_ticks(sp, 100)  # > 80ms debounce
        self.assertEqual(sp.get_state(), Sportello.STATE_CLOSED)
        self.assertTrue(sp.is_closed_confirmed())
        self.assertTrue(sp.is_physically_closed())
        self.assertFalse(sp.has_fault())

        # Verifica auto-release PWM del servo dopo 600ms
        self._run_ticks(sp, 600)
        self.assertFalse(sp._servo.is_energized())

        # Apertura imprevista mentre e chiuso -> FAULT + riapertura forzata a 10°
        hall_pin.value(0)
        self._run_ticks(sp, 100)
        self.assertEqual(sp.get_state(), Sportello.STATE_FAULT)
        self.assertTrue(sp.has_fault())
        self.assertEqual(sp.get_fault_reason(), Sportello.FAULT_UNEXPECTED_OPEN)
        self.assertEqual(sp.get_angolo(), 10)
        self.assertTrue(sp.is_aperto())

    def test_close_timeout_triggers_fault_and_forces_reopen(self):
        hall_pin = FakePin(23, FakePin.IN)
        hall_pin.value(0)  # Sportello bloccato aperto
        hall = HallSensor(hall_pin, active_low=False, debounce_ms=80)
        sp = Sportello(13, inizia_aperto=True, hall_sensor=hall, confirm_ms=1500)

        sp.chiudi()
        self._run_ticks(sp, 1480)
        self.assertEqual(sp.get_state(), Sportello.STATE_CLOSING)

        self._run_ticks(sp, 40)  # Supera 1500ms
        self.assertEqual(sp.get_state(), Sportello.STATE_FAULT)
        self.assertTrue(sp.has_fault())
        self.assertEqual(sp.get_fault_reason(), Sportello.FAULT_CLOSE_TIMEOUT)
        self.assertEqual(sp.get_angolo(), 10)
        self.assertTrue(sp.is_aperto())

        sp.clear_fault()
        self.assertFalse(sp.has_fault())
        self.assertEqual(sp.get_state(), Sportello.STATE_OPEN)

    def test_sportello_without_hall_backward_compatible(self):
        sp = Sportello(13)
        self.assertEqual(sp.get_state(), Sportello.STATE_CLOSED)
        self.assertEqual(sp.get_angolo(), 180)
        sp.toggle()
        self.assertEqual(sp.get_state(), Sportello.STATE_OPEN)
        self.assertEqual(sp.get_angolo(), 10)


if __name__ == "__main__":
    unittest.main()
