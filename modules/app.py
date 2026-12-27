import gc
import machine
import time
from machine import Pin, SoftI2C


class ZenDockApp:

    # Inizializza e collega tutti i driver hardware, sensori, controller, rete e OLED
    def __init__(self, wlan=None, reset_fn=None, initial_ssid=None):
        from driver.ssd1306 import SSD1306_I2C
        from modules.alarm_controller import AlarmController
        from modules.clock import Clock
        from modules.clock_sync import ClockSync
        from modules.config_manager import ConfigManager
        from modules.led_manager import LedManager
        from modules.net_manager import NetManager
        from modules.oled_menu import OledMenu
        from modules.sleep_controller import SleepController
        from modules.sportello import Sportello
        from modules.stats_buffer import StatsBuffer
        from modules.zen_controller import ZenController
        from sensors.buzzer import Buzzer
        from sensors.dht22 import Dht22Sensor
        from sensors.gy2561 import Gy2561
        from sensors.hall_sensor import HallSensor
        from sensors.ir_dock import IrDock
        from sensors.led import Led
        from sensors.mpu6050 import Mpu6050
        from sensors.pir_sensor import PirSensor
        from sensors.rotary_encoder import RotaryEncoder
        from sensors.servo import Servo
        from sensors.step_motor import StepMotor
        from sensors.ultrasonic import Ultrasonic
        from tools.non_blocking_timer import NonBlockingTimer

        self._reset_fn = reset_fn if reset_fn is not None else getattr(machine, "reset", None)
        self._rst_req = False

        # Configurazione persistente e buffer statistiche su flash
        cm = ConfigManager()
        cm.load_all()
        g = cm.get
        self.config_manager = cm
        self.stats_buffer = StatsBuffer(cm)

        # Bus I2C condiviso da OLED, sensore luce (GY-2561) e accelerometro (MPU-6050)
        self.i2c = SoftI2C(scl=Pin(22), sda=Pin(21), freq=400000)
        try:
            self.oled = SSD1306_I2C(128, 64, self.i2c, addr=0x3C)
        except Exception:
            self.oled = None

        self.gy2561 = Gy2561(self.i2c, lux_night_threshold=g("lux_night_threshold", 15.0), lux_hysteresis=g("lux_hysteresis", 5.0))
        self.gy2561.init_sensor()
        self.mpu6050 = Mpu6050(self.i2c, shake_threshold_g=g("shake_threshold_g", 0.8), tamper_threshold_g=g("tamper_threshold_g", 0.45))
        self.mpu6050.init_sensor()

        # Sensori digitali e ingressi utente
        self.dht22 = Dht22Sensor(4)
        self.hall_sensor = HallSensor(23, active_low=g("hall_active_low", False))
        self.ir_dock = IrDock(35, 36, logic=g("ir_logic", "AND"), active_low=g("ir_active_low", True))
        self.pir_sensor = PirSensor(39)
        self.ultrasonic = Ultrasonic(18, 34, hand_threshold_cm=g("hand_distance_cm", 10.0))
        self.encoder = RotaryEncoder(32, 33, 19)

        # Attuatori (LED, buzzer, servo sportello) e orologio meccanico
        self.led = Led(17)
        self.led_manager = LedManager(self.led)
        self.buzzer = Buzzer(16, default_duty=g("buzzer_duty", 512), default_freq=g("buzzer_freq_hz", 880), default_melody=g("buzzer_melody", "classic"))
        self.servo = Servo(13, initial_degree=g("door_closed_deg", 180))
        self.sportello = Sportello(self.servo, angolo_chiuso=g("door_closed_deg", 180), angolo_aperto=g("door_open_deg", 10), inizia_aperto=False, hall_sensor=self.hall_sensor, confirm_ms=g("door_confirm_ms", 1500))

        self.step_motor = StepMotor((25, 26, 27, 14), delay=0.005, half_step=False)
        self.clock = Clock(self.step_motor)
        self.clock_sync = ClockSync(self.clock, cm)
        self.clock_sync.load_from_flash()

        # Controller applicativi (Zen, Sveglia, Modalita Sonno)
        self.zen_controller = ZenController(self.sportello, self.hall_sensor, self.ir_dock, self.ultrasonic, self.buzzer, self.led_manager, cm, self.stats_buffer, clock_sync=self.clock_sync)
        self.alarm_controller = AlarmController(self.clock_sync, self.mpu6050, self.buzzer, self.led_manager, cm, self.stats_buffer)
        self.alarm_controller.load_alarms()
        self.sleep_controller = SleepController(self.alarm_controller, self.clock_sync, self.stats_buffer)

        # Rete Wi-Fi + MQTT con callback verso i controller locali
        gc.collect()
        self.net_manager = NetManager(cm, self.stats_buffer, callbacks={
            "on_wifi_connected": self._on_wifi_connected,
            "on_mqtt_connected": lambda: self.net_manager.publish_alarms_state(self.alarm_controller.get_sync_payload()),
            "on_time_sync": self.clock_sync.apply_time_sync_payload,
            "on_alarms_set": self.alarm_controller.sync_from_remote,
            "on_config_updated": self._apply_runtime_config,
            "on_cmd": self._handle_remote_cmd,
        }, wlan=wlan, initial_delay_ms=0 if initial_ssid else 500, initial_ssid=initial_ssid)

        # Interfaccia OLED, timer periodici (campionamento ambiente e GC) e tuple pre-allocate per step()
        gc.collect()
        self.oled_menu = OledMenu(self.oled, self.encoder, self.pir_sensor, self.gy2561, self.dht22, self.zen_controller, self.alarm_controller, self.sleep_controller, self.clock_sync, self.net_manager, cm)
        self._env_t = NonBlockingTimer(int(g("env_sample_min", 15)) * 60000, periodic=True, auto_start=True)
        self._gc_t = NonBlockingTimer(30000, periodic=True, auto_start=True)
        self._always_sensors = (self.encoder, self.hall_sensor, self.ir_dock, self.pir_sensor, self.gy2561, self.dht22)
        self._modules = (self.clock_sync, self.buzzer, self.led_manager, self.zen_controller, self.alarm_controller, self.sleep_controller, self.oled_menu)
        gc.collect()

    # Sincronizza l'orario via NTP alla prima connessione Wi-Fi se l'ora non è ancora valida
    def _on_wifi_connected(self):
        if not self.clock_sync.is_logical_valid():
            try:
                import ntptime
                self.clock_sync.set_epoch(ntptime.time() + 946684800, tz_offset_s=3600)
                print("[net] NTP:", self.clock_sync.get_formatted_logical_time())
            except Exception as e:
                print("[net] NTP err:", e)

    # Applica a caldo le modifiche di configurazione ricevute via MQTT
    def _apply_runtime_config(self, app):
        g = self.config_manager.get
        if "lux_night_threshold" in app or "lux_hysteresis" in app:
            self.gy2561.set_thresholds(g("lux_night_threshold", 15.0), g("lux_hysteresis", 5.0))
        if "hand_distance_cm" in app:
            self.ultrasonic.set_hand_threshold(app["hand_distance_cm"])
        if "buzzer_freq_hz" in app:
            self.buzzer.set_default_frequency(app["buzzer_freq_hz"])
        if "buzzer_melody" in app:
            self.buzzer.set_default_melody(app["buzzer_melody"])
        if "buzzer_duty" in app:
            self.buzzer.set_default_duty(app["buzzer_duty"])
        if "oled_sleep_sec" in app:
            self.oled_menu.set_sleep_timeout_sec(app["oled_sleep_sec"])
        if "ir_logic" in app:
            self.ir_dock.set_logic(app["ir_logic"])
        if "ir_active_low" in app:
            self.ir_dock.set_active_low(app["ir_active_low"])
        if "hall_active_low" in app:
            self.hall_sensor.set_active_low(app["hall_active_low"])
        if "door_closed_deg" in app or "door_open_deg" in app:
            self.sportello.set_angoli(g("door_closed_deg", 180), g("door_open_deg", 10))
        if "door_confirm_ms" in app:
            self.sportello.set_confirm_timeout(app["door_confirm_ms"])
        if "shake_threshold_g" in app or "tamper_threshold_g" in app:
            self.mpu6050.set_thresholds(g("shake_threshold_g", 0.8), g("tamper_threshold_g", 0.45))
        if "env_sample_min" in app:
            self._env_t.set_interval(int(app["env_sample_min"]) * 60000)

    # Esegue i comandi remoti ricevuti sul topic MQTT zendock/cmd
    def _handle_remote_cmd(self, p):
        if not isinstance(p, dict):
            return
        cmd = str(p.get("cmd", p.get("action", ""))).strip().lower()
        if cmd == "zen_start":
            self.zen_controller.start_remote(int(p.get("duration_min", p.get("minutes", self.config_manager.get("zen_default_min", 30)))))
        elif cmd == "zen_stop":
            self.zen_controller.stop_remote()
        elif cmd == "door_open":
            self.sportello.apri()
        elif cmd == "door_close":
            self.sportello.chiudi()
        elif cmd == "alarm_stop":
            self.alarm_controller.stop_ringing("remote")
        elif cmd == "clock_set_logical" and "hours" in p and "minutes" in p:
            self.clock_sync.set_logical_time(int(p["hours"]), int(p["minutes"]), int(p.get("seconds", 0)))
        elif cmd == "clock_set_mechanical" and "hours" in p and "minutes" in p:
            self.clock_sync.set_mechanical_time(int(p["hours"]), int(p["minutes"]))
        elif cmd == "sync_now":
            self.net_manager.trigger_stats_sync()
        elif cmd == "soft_reset":
            self._rst_req = True

    # Costruisce il dizionario di telemetria periodica da pubblicare su MQTT
    def _build_telemetry(self):
        return {
            "ts": self.clock_sync.get_epoch(),
            "temp": self.dht22.get_temperature(),
            "hum": self.dht22.get_humidity(),
            "lux": self.gy2561.get_lux(),
            "night_mode": self.gy2561.is_night_mode(),
            "zen_state": self.zen_controller.get_state(),
            "zen_rem_s": self.zen_controller.get_remaining_seconds(),
            "door_cmd": "open" if self.sportello.is_aperto() else "closed",
            "door_phys_closed": self.sportello.is_physically_closed(),
            "ir_phone": self.ir_dock.is_phone_present(),
            "alarm_active_count": self.alarm_controller.get_active_alarm_count(),
            "alarm_ringing": self.alarm_controller.is_ringing(),
            "sleep_locked": self.sleep_controller.is_locked(),
            "clock_logical": self.clock_sync.get_formatted_logical_time(),
            "clock_mech": self.clock_sync.get_formatted_mechanical_time(),
            "buf_count": self.stats_buffer.count(),
            "ssid": self.net_manager.get_active_ssid(),
            "rssi": self.net_manager.get_rssi(),
        }

    # Salva gli stati critici su flash, rilascia l'hardware e riavvia la scheda
    def perform_soft_reset(self):
        print("[sys] Soft Reset")
        for fn in (self.clock_sync.flush, self.stats_buffer.flush, self.net_manager.deinit):
            try:
                fn()
            except Exception:
                pass
        self.deinit()
        if callable(self._reset_fn):
            self._reset_fn()

    # Esegue un singolo ciclo non bloccante di aggiornamento sensori, controller e rete
    def step(self):
        for s in self._always_sensors:
            s.update()
        # Ultrasuoni e accelerometro vengono letti solo quando servono realmente
        if self.zen_controller.is_active():
            self.ultrasonic.update()
        if self.alarm_controller.is_ringing() or self.config_manager.get("tamper_enabled", False):
            self.mpu6050.update()
        if self._rst_req or self.encoder.is_soft_reset_triggered():
            self.perform_soft_reset()
            return False
        # Hall già aggiornato in _always_sensors, evita un doppio polling
        self.sportello.update(update_hall=False)
        for m in self._modules:
            m.update()
        self.net_manager.update(telemetry_data=self._build_telemetry)
        if self.net_manager.is_mqtt_connected() and self.alarm_controller.consume_sync_dirty():
            self.net_manager.publish_alarms_state(self.alarm_controller.get_sync_payload())
        if self._env_t.is_expired():
            self.stats_buffer.append(self.stats_buffer.TYPE_ENV_SAMPLE, {
                "temp_c": self.dht22.get_temperature(),
                "hum_pct": self.dht22.get_humidity(),
                "lux": self.gy2561.get_lux(),
                "night_mode": self.gy2561.is_night_mode(),
            }, timestamp=self.clock_sync.get_epoch())
        if self._gc_t.is_expired():
            gc.collect()
        return True

    # Loop principale dell'applicazione con pausa di 5 ms tra un ciclo e l'altro
    def run(self):
        slp = getattr(time, "sleep_ms", None)
        try:
            while True:
                if not self.step():
                    break
                if slp:
                    slp(5)
        except KeyboardInterrupt:
            self.clock_sync.flush()
            self.stats_buffer.flush()
            self.net_manager.deinit()
        finally:
            self.deinit()

    # Spegne e rilascia tutti gli attuatori, i sensori I2C e il display OLED
    def deinit(self):
        for c in (self.buzzer, self.led_manager, self.sportello, self.clock, self.encoder, self.gy2561, self.mpu6050):
            try:
                c.deinit()
            except Exception:
                pass
        if self.oled is not None:
            try:
                self.oled.poweroff()
            except Exception:
                pass
