import os
import tempfile
import unittest

from mocks import CLOCK, FakeOLED, FakePin, install_micropython_shims

install_micropython_shims()

from sensors import Buzzer, HallSensor, IrDock, Led, Servo  # noqa: E402
from modules import (  # noqa: E402
    AlarmController,
    Clock,
    ClockSync,
    ConfigManager,
    LedManager,
    OledMenu,
    SleepController,
    Sportello,
    StatsBuffer,
    ZenController,
)


class StubUltrasonic:

    def __init__(self):
        self._triggered = False

    def trigger_hand(self):
        self._triggered = True

    def hand_triggered(self):
        val = self._triggered
        self._triggered = False
        return val


class StubMpu:

    def __init__(self):
        self._shaken = False

    def shake(self):
        self._shaken = True

    def is_shaken(self):
        return self._shaken

    def reset_events(self):
        self._shaken = False


class StubEncoder:

    def __init__(self):
        self._delta = 0
        self._clicks = 0
        self._hold_ms = 0

    def push_delta(self, d):
        self._delta += d

    def push_clicks(self, c):
        self._clicks += c

    def set_hold_ms(self, ms):
        self._hold_ms = ms

    def consume_delta(self):
        d = self._delta
        self._delta = 0
        return d

    def consume_clicks(self):
        c = self._clicks
        self._clicks = 0
        return c

    def get_hold_ms(self):
        return self._hold_ms


class StubPir:

    def __init__(self):
        self._triggered = False

    def trigger(self):
        self._triggered = True

    def motion_triggered(self):
        val = self._triggered
        self._triggered = False
        return val


class StubGy:

    def __init__(self):
        self._night = False

    def set_night(self, night):
        self._night = bool(night)

    def is_night_mode(self):
        return self._night


class StubDht:

    def get_temperature(self):
        return 22.4

    def get_humidity(self):
        return 49.0


class StubNet:

    def __init__(self):
        self.connected = False
        self.mqtt_connected = False
        self.active_ssid = None
        self.ip = None
        self.known = [{"ssid": "HotspotPC", "rssi": -48}]
        self.connect_requests = []

    def is_wifi_connected(self):
        return self.connected

    def is_mqtt_connected(self):
        return self.mqtt_connected

    def get_active_ssid(self):
        return self.active_ssid

    def get_ip(self):
        return self.ip

    def scan_known_networks(self):
        return list(self.known)

    def get_available_known_networks(self):
        return list(self.known)

    def connect_to_ssid(self, ssid):
        self.connect_requests.append(ssid)
        return True


class TestZenController(unittest.TestCase):

    def setUp(self):
        CLOCK.reset(0)
        self._tmp = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(
            os.path.join(self._tmp.name, "config.json"),
            os.path.join(self._tmp.name, "wifi.json"),
            os.path.join(self._tmp.name, "clock_state.json"),
        )
        self.buf = StatsBuffer(self.cm, path=os.path.join(self._tmp.name, "stats.jsonl"))

        self.hall_pin = FakePin(23, FakePin.IN)
        self.hall_pin.value(0)
        self.hall = HallSensor(self.hall_pin, active_low=False, debounce_ms=80)
        self.servo = Servo(13, initial_degree=180)
        self.sportello = Sportello(self.servo, inizia_aperto=False, hall_sensor=self.hall, confirm_ms=1500)

        self.ir1 = FakePin(35, FakePin.IN)
        self.ir2 = FakePin(36, FakePin.IN)
        self.ir1.value(1)  # active_low=True -> 1 = assente, 0 = presente
        self.ir2.value(1)
        self.ir_dock = IrDock(self.ir1, self.ir2, logic="AND", active_low=True, debounce_ms=100)

        self.us = StubUltrasonic()
        self.led = Led(17)
        self.led_mgr = LedManager(self.led)
        self.buzzer = Buzzer(16)

        self.zen = ZenController(
            self.sportello,
            self.hall,
            self.ir_dock,
            self.us,
            self.buzzer,
            self.led_mgr,
            self.cm,
            self.buf,
        )

    def tearDown(self):
        self._tmp.cleanup()

    def _tick(self, total_ms, step_ms=20):
        for _ in range(total_ms // step_ms):
            self.hall.update()
            self.ir_dock.update()
            self.sportello.update(update_hall=False)
            self.zen.update()
            self.led_mgr.update()
            self.buzzer.update()
            CLOCK.advance(step_ms)
        self.hall.update()
        self.ir_dock.update()
        self.sportello.update(update_hall=False)
        self.zen.update()

    def test_full_zen_session_with_overtime_extra_closed_seconds(self):
        # 1. Imposta timer a 10 min e apre vano (10°)
        self.zen.start_setup(default_minutes=5)
        self.zen.adjust_timer(1)
        self.assertEqual(self.zen.get_target_minutes(), 10)
        self.zen.confirm_timer_and_open()
        self.assertEqual(self.zen.get_state(), ZenController.STATE_WAIT_INSERT)
        self.assertEqual(self.sportello.get_angolo(), 10)

        # 2. Inserisce telefono (IR=0) e preme 1 click -> chiude vano e verifica Hall+IR
        self.ir1.value(0)
        self.ir2.value(0)
        self.zen.handle_insert_clicks(1)
        self.assertEqual(self.zen.get_state(), ZenController.STATE_CLOSING_CHECK)
        self.hall_pin.value(1)  # Vano fisicamente chiuso
        self._tick(160)

        self.assertEqual(self.zen.get_state(), ZenController.STATE_ACTIVE)
        self.assertTrue(self.zen.is_active())
        self.assertEqual(self.led_mgr.get_active_priority(), LedManager.PRIORITY_PHONE_PRESENT)

        # 3. Scade il timer (10 min = 600s) -> OVERTIME_WAIT con vano ancora CHIUSO
        CLOCK.advance(600000)
        self._tick(20)
        self.assertEqual(self.zen.get_state(), ZenController.STATE_OVERTIME_WAIT)
        self.assertFalse(self.sportello.is_aperto())

        # 4. Passano 120s extra a vano chiuso -> passaggio mano ultrasuoni apre e logga extra_closed_s
        CLOCK.advance(120000)
        self.assertEqual(self.zen.get_extra_closed_seconds(), 120)
        self.us.trigger_hand()
        self._tick(20)

        self.assertEqual(self.zen.get_state(), ZenController.STATE_IDLE)
        self.assertTrue(self.sportello.is_aperto())
        recs = self.buf.peek_batch(5)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["type"], "zen_session")
        self.assertEqual(recs[0]["outcome"], "completed")
        self.assertEqual(recs[0]["target_min"], 10)
        self.assertEqual(recs[0]["extra_closed_s"], 120)

    def test_double_click_cancels_cleanly_without_logging(self):
        self.zen.start_setup()
        self.zen.confirm_timer_and_open()
        self.zen.handle_insert_clicks(2)
        self.assertEqual(self.zen.get_state(), ZenController.STATE_IDLE)
        self.assertFalse(self.sportello.is_aperto())
        self.assertEqual(self.buf.count(), 0)

    def test_hall_fault_and_no_phone_exits_with_alert(self):
        # Caso A: Hall fault (vano bloccato aperto -> riapertura forzata a 10°)
        self.zen.start_setup()
        self.zen.confirm_timer_and_open()
        self.zen.handle_insert_clicks(1)
        self.hall_pin.value(0)
        self._tick(1560)
        self.assertEqual(self.zen.get_state(), ZenController.STATE_ALERT)
        self.assertEqual(self.sportello.get_angolo(), 10)
        self.assertEqual(self.buf.peek_batch(5)[-1]["outcome"], "door_fault")

        # Attende scadenza avviso
        CLOCK.advance(3100)
        self._tick(20)
        self.assertEqual(self.zen.get_state(), ZenController.STATE_IDLE)

        # Caso B: Vano chiuso correttamente, ma telefono assente (IR1=1, IR2=1)
        self.zen.start_setup()
        self.zen.confirm_timer_and_open()
        self.zen.handle_insert_clicks(1)
        self.hall_pin.value(1)
        self._tick(360)
        self.assertEqual(self.zen.get_state(), ZenController.STATE_ALERT)
        self.assertIn("TELEFONO", self.zen.get_alert_message())
        self.assertEqual(self.buf.peek_batch(5)[-1]["outcome"], "no_phone")

    def test_early_open_hand_confirmation_and_timeout(self):
        self.zen.start_setup(default_minutes=20)
        self.zen.confirm_timer_and_open()
        self.ir1.value(0)
        self.ir2.value(0)
        self.zen.handle_insert_clicks(1)
        self.hall_pin.value(1)
        self._tick(160)
        self.assertEqual(self.zen.get_state(), ZenController.STATE_ACTIVE)

        # Passaggio mano #1 -> richiesta conferma -> ignorata 8s -> rientro in ACTIVE
        self.us.trigger_hand()
        self._tick(20)
        self.assertEqual(self.zen.get_state(), ZenController.STATE_CONFIRM_EARLY_OPEN)
        self.assertFalse(self.zen.get_early_open_selection())
        CLOCK.advance(8100)
        self._tick(20)
        self.assertEqual(self.zen.get_state(), ZenController.STATE_ACTIVE)

        # Passaggio mano #2 -> utente seleziona SI e conferma -> apre e registra early_opened
        CLOCK.advance(300000)  # 5 min trascorsi
        self.us.trigger_hand()
        self._tick(20)
        self.zen.toggle_early_open_selection(1)
        self.assertTrue(self.zen.get_early_open_selection())
        self.zen.handle_early_open_decision(True)
        self.assertEqual(self.zen.get_state(), ZenController.STATE_IDLE)
        self.assertTrue(self.sportello.is_aperto())
        rec = self.buf.peek_batch(5)[-1]
        self.assertEqual(rec["outcome"], "early_opened")
        self.assertEqual(rec["early_open_attempts"], 2)


class TestAlarmAndSleepControllers(unittest.TestCase):

    def setUp(self):
        CLOCK.reset(0)
        self._tmp = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(
            os.path.join(self._tmp.name, "config.json"),
            os.path.join(self._tmp.name, "wifi.json"),
            os.path.join(self._tmp.name, "clock_state.json"),
        )
        self.buf = StatsBuffer(self.cm, path=os.path.join(self._tmp.name, "stats.jsonl"))
        self.pins = [FakePin(25), FakePin(26), FakePin(27), FakePin(14)]
        self.clk = Clock(self.pins, delay=0.005)
        self.csync = ClockSync(self.clk, self.cm)
        self.csync.set_logical_time(7, 29, 0)

        self.mpu = StubMpu()
        self.buzzer = Buzzer(16)
        self.led = Led(17)
        self.led_mgr = LedManager(self.led)
        self.alarm = AlarmController(self.csync, self.mpu, self.buzzer, self.led_mgr, self.cm, self.buf)
        self.sleep = SleepController(self.alarm, self.csync, self.buf)

    def tearDown(self):
        self._tmp.cleanup()

    def test_multi_alarm_ringing_priority_override_and_shake_to_stop(self):
        # Telefono presente -> LED fisso
        self.led_mgr.set_phone_present(True)
        self.alarm.upsert_alarm(7, 30, enabled=True)
        self.assertTrue(self.alarm.has_active_alarm())
        self.assertTrue(self.alarm.consume_sync_dirty())

        # Scatta le 07:30 -> sveglia suona con LED priorita massima
        CLOCK.advance(60000)
        self.alarm.update()
        self.assertTrue(self.alarm.is_ringing())
        self.assertEqual(self.led_mgr.get_active_priority(), LedManager.PRIORITY_ALARM_RINGING)
        self.assertTrue(self.buzzer.is_playing())

        # Blink OLED alterna ogni 400ms
        phase0 = self.alarm.get_oled_blink_phase()
        CLOCK.advance(400)
        self.alarm.update()
        self.assertNotEqual(self.alarm.get_oled_blink_phase(), phase0)

        # Shake MPU-6050 -> spegne sveglia, ripristina LED telefono fisso e logga alarm_event
        CLOCK.advance(5000)
        self.mpu.shake()
        self.alarm.update()
        self.assertFalse(self.alarm.is_ringing())
        self.assertFalse(self.buzzer.is_playing())
        self.assertEqual(self.led_mgr.get_active_priority(), LedManager.PRIORITY_PHONE_PRESENT)

        recs = self.buf.peek_batch(5)
        self.assertEqual(recs[0]["type"], "alarm_event")
        self.assertEqual(recs[0]["stop_method"], "shake")

    def test_sleep_mode_early_3_click_unlock_and_full_completion(self):
        # Parte alle 23:00, fine sonno impostata alle 07:00 (8 ore = 480 min)
        self.csync.set_logical_time(23, 0, 0)
        self.sleep.start_setup()
        self.sleep.adjust_wake_time(-6)  # da 07:30 a 07:00
        self.assertEqual(self.sleep.get_wake_time(), (7, 0))
        self.sleep.confirm_and_lock()
        self.assertTrue(self.sleep.is_locked())
        self.assertEqual(self.alarm.get_active_alarm_count(), 1)

        # 1 o 2 click NON sbloccano
        self.assertFalse(self.sleep.handle_locked_clicks(1))
        self.assertFalse(self.sleep.handle_locked_clicks(2))
        self.assertTrue(self.sleep.is_locked())

        # Dopo 90 min, 3 click sbloccano, rimuovono la sveglia e registrano sleep_session interrotta
        CLOCK.advance(90 * 60 * 1000)
        self.assertTrue(self.sleep.handle_locked_clicks(3))
        self.assertFalse(self.sleep.is_locked())
        self.assertEqual(self.alarm.get_active_alarm_count(), 0)
        rec = self.buf.peek_batch(5)[-1]
        self.assertEqual(rec["type"], "sleep_session")
        self.assertTrue(rec["interrupted_early"])
        self.assertEqual(rec["actual_min"], 90)
        self.assertEqual(rec["target_min"], 480)

        # Caso B: completamento regolare allo spegnimento della sveglia del sonno
        self.csync.set_logical_time(6, 55, 0)
        self.sleep.start_setup()
        self.sleep.confirm_and_lock()  # Sveglia automatica alle 07:00 (5 min)
        CLOCK.advance(5 * 60 * 1000)
        self.alarm.update()
        self.assertTrue(self.alarm.is_ringing())
        self.mpu.shake()
        self.alarm.update()
        self.assertFalse(self.sleep.is_locked())
        rec_done = self.buf.peek_batch(5)[-1]
        self.assertEqual(rec_done["type"], "sleep_session")
        self.assertFalse(rec_done["interrupted_early"])


class TestOledMenuAndAppIntegration(unittest.TestCase):

    def setUp(self):
        CLOCK.reset(0)
        self._tmp = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(
            os.path.join(self._tmp.name, "config.json"),
            os.path.join(self._tmp.name, "wifi.json"),
            os.path.join(self._tmp.name, "clock_state.json"),
        )
        self.buf = StatsBuffer(self.cm, path=os.path.join(self._tmp.name, "stats.jsonl"))
        self.oled = FakeOLED()
        self.enc = StubEncoder()
        self.pir = StubPir()
        self.gy = StubGy()
        self.dht = StubDht()
        self.net = StubNet()

        self.pins = [FakePin(25), FakePin(26), FakePin(27), FakePin(14)]
        self.clk = Clock(self.pins, delay=0.005)
        self.csync = ClockSync(self.clk, self.cm)
        self.csync.set_logical_time(14, 20, 0)

        self.led = Led(17)
        self.led_mgr = LedManager(self.led)
        self.buzzer = Buzzer(16)
        self.mpu = StubMpu()
        self.sportello = Sportello(13)
        self.ir_dock = IrDock(FakePin(35), FakePin(36))
        self.us = StubUltrasonic()

        self.zen = ZenController(
            self.sportello, None, self.ir_dock, self.us, self.buzzer, self.led_mgr, self.cm, self.buf, self.csync
        )
        self.alarm = AlarmController(self.csync, self.mpu, self.buzzer, self.led_mgr, self.cm, self.buf)
        self.sleep = SleepController(self.alarm, self.csync, self.buf)
        self.ui = OledMenu(
            self.oled,
            self.enc,
            self.pir,
            self.gy,
            self.dht,
            self.zen,
            self.alarm,
            self.sleep,
            self.csync,
            self.net,
            self.cm,
        )

    def tearDown(self):
        self._tmp.cleanup()

    def test_5_screens_sleep_wake_day_night_and_soft_reset_overlay(self):
        # Giorno -> invert(True); Notte -> invert(False)
        self.assertTrue(self.oled.inverted)
        self.gy.set_night(True)
        self.ui.update()
        self.assertFalse(self.oled.inverted)

        # Navigazione circolare tra le 5 schermate
        for expected in (1, 2, 3, 4, 0):
            self.enc.push_delta(1)
            self.ui.update()
            self.assertEqual(self.ui.get_current_screen(), expected)

        # Auto-sleep dopo 60 secondi di inattivita
        CLOCK.advance(60000)
        self.ui.update()
        self.assertFalse(self.ui.is_display_on())
        self.assertFalse(self.oled.powered)

        # Risveglio via PIR
        self.pir.trigger()
        self.ui.update()
        self.assertTrue(self.ui.is_display_on())
        self.assertTrue(self.oled.powered)

        # Schermata Wi-Fi (indice 3): scansione e connessione a rete conosciuta
        self.enc.push_delta(3)
        self.ui.update()
        self.enc.push_clicks(1)
        self.ui.update()
        self.assertEqual(self.ui.get_sub_state(), "wifi_select")
        self.enc.push_clicks(1)
        self.ui.update()
        self.assertEqual(self.net.connect_requests, ["HotspotPC"])

        # Modalita Sonno bloccata: ignora rotazioni, ma mostra overlay Soft Reset 7s
        self.sleep.start_setup()
        self.sleep.confirm_and_lock()
        self.enc.push_delta(2)
        self.ui.update()
        self.assertEqual(self.ui.get_current_screen(), OledMenu.SCREEN_WIFI)

        self.enc.set_hold_ms(3000)
        self.ui.update()
        rendered = " ".join(t[0] for t in self.oled.last_frame_texts)
        self.assertIn("SOFT RESET", rendered)

    def test_two_step_hh_mm_selectors_hours_then_minutes(self):
        # 1. Nuova Sveglia (SCREEN_ALARM = 2 -> alarm_menu -> "+ Nuova Sveglia" indice 2)
        self.enc.push_delta(2)
        self.ui.update()
        self.enc.push_clicks(1)  # entra in alarm_menu
        self.ui.update()
        self.enc.push_delta(2)  # seleziona "+ Nuova Sveglia"
        self.ui.update()
        self.enc.push_clicks(1)  # entra in alarm_add (parte da 14:25, campo ORE=0)
        self.ui.update()
        self.assertEqual(self.ui.get_sub_state(), "alarm_add")
        self.assertEqual(self.ui.get_edit_field(), 0)
        rendered_h = " ".join(t[0] for t in self.oled.last_frame_texts)
        self.assertIn("[14]: 25", rendered_h)

        # Modifica ore (+2 -> 16), 1x -> passa ai minuti
        self.enc.push_delta(2)
        self.ui.update()
        self.enc.push_clicks(1)
        self.ui.update()
        self.assertEqual(self.ui.get_edit_field(), 1)
        rendered_m = " ".join(t[0] for t in self.oled.last_frame_texts)
        self.assertIn("16 :[25]", rendered_m)

        # 2x click dai minuti torna alle ore senza uscire
        self.enc.push_clicks(2)
        self.ui.update()
        self.assertEqual(self.ui.get_sub_state(), "alarm_add")
        self.assertEqual(self.ui.get_edit_field(), 0)

        # Corregge ore (-1 -> 15), 1x -> minuti, +40 (wrap 60 senza cambiare ora -> 05), 1x -> salva 15:05
        self.enc.push_delta(-1)
        self.ui.update()
        self.enc.push_clicks(1)
        self.ui.update()
        self.enc.push_delta(40)
        self.ui.update()
        self.enc.push_clicks(1)
        self.ui.update()
        self.assertEqual(self.ui.get_sub_state(), "alarm_menu")
        alarms = self.alarm.get_alarms()
        self.assertEqual(len(alarms), 1)
        self.assertEqual((alarms[0]["hour"], alarms[0]["minute"]), (15, 5))

        # 2. Modalita Sonno (alarm_menu item indice 1 -> sleep_setup, default 07:30)
        self.enc.push_delta(-1)  # da indice 2 a indice 1 ("Modalita Sonno")
        self.ui.update()
        self.enc.push_clicks(1)
        self.ui.update()
        self.assertEqual(self.ui.get_sub_state(), "sleep_setup")
        self.assertEqual(self.ui.get_edit_field(), 0)
        self.enc.push_delta(1)  # ore 07 -> 08
        self.ui.update()
        self.enc.push_clicks(1)  # passa ai minuti
        self.ui.update()
        self.assertEqual(self.ui.get_edit_field(), 1)
        self.enc.push_delta(-15)  # minuti 30 -> 15
        self.ui.update()
        self.assertEqual(self.sleep.get_wake_time(), (8, 15))
        # 2x torna alle ore, altro 2x annulla sleep_setup
        self.enc.push_clicks(2)
        self.ui.update()
        self.assertEqual(self.ui.get_edit_field(), 0)
        self.enc.push_clicks(2)
        self.ui.update()
        self.assertEqual(self.ui.get_sub_state(), "alarm_menu")
        self.assertFalse(self.sleep.is_locked())

        # Rientra in Modalita Sonno (ha mantenuto 08:15), 1x (ore) + 1x (min) -> blocca
        self.enc.push_clicks(1)
        self.ui.update()
        self.enc.push_clicks(1)
        self.ui.update()
        self.enc.push_clicks(1)
        self.ui.update()
        self.assertTrue(self.sleep.is_locked())
        self.assertEqual(self.sleep.get_wake_time(), (8, 15))
        # Sblocca con 3 click
        self.enc.push_clicks(3)
        self.ui.update()
        self.assertFalse(self.sleep.is_locked())

        # 3. Orario Logico (SCREEN_CLOCK = 4 -> clock_menu[0] -> clock_set_logical)
        self.enc.push_delta(2)  # da SCREEN_ALARM (2) a SCREEN_CLOCK (4)
        self.ui.update()
        self.assertEqual(self.ui.get_current_screen(), OledMenu.SCREEN_CLOCK)
        self.enc.push_clicks(1)  # entra in clock_menu
        self.ui.update()
        self.enc.push_clicks(1)  # seleziona "Orario Logico" (parte da 14:20)
        self.ui.update()
        self.assertEqual(self.ui.get_sub_state(), "clock_set_logical")
        self.assertEqual(self.ui.get_edit_field(), 0)
        self.enc.push_delta(10)  # 14 + 10 = 24 % 24 = 00
        self.ui.update()
        self.enc.push_clicks(1)  # passa ai minuti
        self.ui.update()
        self.enc.push_delta(-25)  # 20 - 25 = 55 (ora resta 00)
        self.ui.update()
        self.enc.push_clicks(1)  # salva 00:55
        self.ui.update()
        self.assertIsNone(self.ui.get_sub_state())
        self.assertEqual(self.csync.get_logical_time(), (0, 55))

        # 4. Recovery Meccanico (clock_menu[1] -> clock_set_mechanical, formato 12h)
        self.clk.set_time(12, 10)
        self.enc.push_clicks(1)  # entra in clock_menu
        self.ui.update()
        self.enc.push_delta(1)  # seleziona "Recovery Mecc."
        self.ui.update()
        self.enc.push_clicks(1)
        self.ui.update()
        self.assertEqual(self.ui.get_sub_state(), "clock_set_mechanical")
        self.assertEqual(self.ui.get_edit_field(), 0)
        rendered_mech = " ".join(t[0] for t in self.oled.last_frame_texts)
        self.assertIn("[12]: 10", rendered_mech)
        self.enc.push_delta(-1)  # 12 -> 11
        self.ui.update()
        self.enc.push_clicks(1)  # passa ai minuti
        self.ui.update()
        self.enc.push_delta(5)  # 10 -> 15
        self.ui.update()
        self.enc.push_clicks(1)  # conferma 11:15
        self.ui.update()
        self.assertIsNone(self.ui.get_sub_state())
        self.assertEqual(self.csync.get_mechanical_time(), (11, 15))

    def test_main_module_imports_and_telemetry_schema(self):
        import main

        reset_called = [False]
        app = main.ZenDockApp(reset_fn=lambda: reset_called.__setitem__(0, True))
        try:
            telem = app._build_telemetry()
            expected_keys = {
                "ts", "temp", "hum", "lux", "night_mode", "zen_state", "zen_rem_s",
                "door_cmd", "door_phys_closed", "ir_phone", "alarm_active_count",
                "alarm_ringing", "sleep_locked", "clock_logical", "clock_mech",
                "buf_count", "ssid", "rssi",
            }
            self.assertTrue(expected_keys.issubset(set(telem.keys())))

            # Config hot-apply
            app._apply_runtime_config({
                "buzzer_freq_hz": 1200,
                "hand_distance_cm": 14.0,
                "oled_sleep_sec": 120,
            })
            self.assertEqual(app.buzzer.get_default_frequency(), 1200)

            # Comando remoto soft_reset -> esegue sequenza sicura e chiama reset_fn
            app._handle_remote_cmd({"cmd": "soft_reset"})
            app.step()
            self.assertTrue(reset_called[0])
        finally:
            # Pulizia eventuali file json creati nella cwd dal test di main
            for fname in ("config.json", "wifi.json", "clock_state.json", "stats_buffer.jsonl"):
                if os.path.exists(fname):
                    os.remove(fname)


if __name__ == "__main__":
    unittest.main()
