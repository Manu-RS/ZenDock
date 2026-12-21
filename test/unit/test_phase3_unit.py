import json
import os
import tempfile
import unittest

from mocks import CLOCK, FakePin, install_micropython_shims

install_micropython_shims()

from modules import Clock, ClockSync, ConfigManager, NetManager, StatsBuffer  # noqa: E402


class FakeWLAN:

    def __init__(self, scan_results=None):
        self._active = False
        self._connected = False
        self._ssid = None
        self._password = None
        self._ip = "192.168.137.42"
        self._rssi = -52
        self.scan_results = scan_results or []
        self.connect_calls = []

    def active(self, val=None):
        if val is None:
            return self._active
        self._active = bool(val)
        return self._active

    def scan(self):
        return list(self.scan_results)

    def connect(self, ssid, password):
        self._ssid = ssid
        self._password = password
        self.connect_calls.append((ssid, password))

    def disconnect(self):
        self._connected = False

    def isconnected(self):
        return self._connected

    def ifconfig(self):
        if not self._connected:
            return ("0.0.0.0", "0.0.0.0", "0.0.0.0", "0.0.0.0")
        return (self._ip, "255.255.255.0", "192.168.137.1", "8.8.8.8")

    def status(self, param=None):
        if param == "rssi":
            return self._rssi
        return 0


class FakeMQTTClient:

    def __init__(self, client_id, server, port=1883, user=None, password=None, keepalive=0):
        self.client_id = client_id
        self.server = server
        self.port = port
        self.user = user
        self.password = password
        self.keepalive = keepalive
        self.lwt = None
        self.callback = None
        self.connected = False
        self.subscribed = []
        self.published = []
        self.incoming = []
        self.ping_count = 0
        self.fail_connect = False
        self.fail_check_msg = False

    def set_last_will(self, topic, msg, retain=False, qos=0):
        self.lwt = (topic, msg, retain, qos)

    def set_callback(self, cb):
        self.callback = cb

    def connect(self, clean_session=True, timeout=None):
        if self.fail_connect:
            raise OSError("Broker unreachable")
        self.connected = True

    def subscribe(self, topic, qos=0):
        self.subscribed.append((topic, qos))

    def publish(self, topic, msg, retain=False, qos=0):
        self.published.append((topic, msg, retain, qos))

    def check_msg(self):
        if self.fail_check_msg:
            raise OSError("Socket closed")
        while self.incoming:
            topic, msg = self.incoming.pop(0)
            if self.callback is not None:
                self.callback(topic, msg)

    def ping(self):
        self.ping_count += 1

    def disconnect(self):
        self.connected = False


class TestConfigManager(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cfg_path = os.path.join(self._tmp.name, "config.json")
        self.wifi_path = os.path.join(self._tmp.name, "wifi.json")
        self.clk_path = os.path.join(self._tmp.name, "clock_state.json")
        self.cm = ConfigManager(self.cfg_path, self.wifi_path, self.clk_path)

    def tearDown(self):
        self._tmp.cleanup()

    def test_defaults_validation_and_atomic_persistence(self):
        self.cm.load_all()
        self.assertEqual(self.cm.get("lux_night_threshold"), 15.0)
        self.assertEqual(self.cm.get("buzzer_freq_hz"), 880)
        self.assertEqual(self.cm.get("buzzer_melody"), "classic")

        # Validazione range Node-RED
        with self.assertRaises(ValueError):
            self.cm.set("lux_night_threshold", 5.0)
        with self.assertRaises(ValueError):
            self.cm.set("hand_distance_cm", 25.0)
        with self.assertRaises(ValueError):
            self.cm.set("buzzer_freq_hz", 3000)
        with self.assertRaises(ValueError):
            self.cm.set("oled_sleep_sec", 30)
        with self.assertRaises(ValueError):
            self.cm.set("buzzer_melody", "unknown")

        # Aggiornamento parziale tollerante (ignora chiavi non valide/sconosciute)
        applied = self.cm.update_config({
            "lux_night_threshold": 25.0,
            "hand_distance_cm": 12.0,
            "buzzer_freq_hz": 1200,
            "buzzer_melody": "zen",
            "oled_sleep_sec": 180,
            "invalid_range": 999,
            "door_closed_deg": 999,
        })
        self.assertEqual(len(applied), 5)
        self.assertFalse(os.path.exists(self.cfg_path + ".tmp"))

        # Ricarica da disco e verifica persistenza
        cm2 = ConfigManager(self.cfg_path, self.wifi_path, self.clk_path)
        cm2.load_all()
        self.assertEqual(cm2.get("lux_night_threshold"), 25.0)
        self.assertEqual(cm2.get("hand_distance_cm"), 12.0)
        self.assertEqual(cm2.get("buzzer_freq_hz"), 1200)
        self.assertEqual(cm2.get("buzzer_melody"), "zen")
        self.assertEqual(cm2.get("oled_sleep_sec"), 180)
        self.assertEqual(cm2.get("door_closed_deg"), 180)

    def test_corrupted_json_falls_back_to_defaults(self):
        with open(self.cfg_path, "w") as fp:
            fp.write("{corrupted json")
        self.cm.load_all()
        self.assertEqual(self.cm.get("buzzer_freq_hz"), 880)

    def test_wifi_config_hides_passwords_and_clock_state_persists(self):
        pub = self.cm.update_wifi_config({
            "action": "add",
            "ssid": "HotspotPC",
            "password": "super-secret-password",
            "mqtt_broker": "192.168.137.1",
            "mqtt_port": 1883,
        })
        self.assertEqual(pub["ssids"], ["HotspotPC"])
        self.assertNotIn("password", json.dumps(pub))
        self.assertNotIn("super-secret-password", json.dumps(pub))

        self.cm.update_wifi_config({"action": "add", "ssid": "Casa", "password": "pw2"})
        self.cm.update_wifi_config({"action": "remove", "ssid": "Casa"})
        self.assertEqual(self.cm.get_public_wifi_info()["ssids"], ["HotspotPC"])

        self.cm.save_clock_state(725, 0.25)  # 725 % 720 == 5
        cm2 = ConfigManager(self.cfg_path, self.wifi_path, self.clk_path)
        cm2.load_all()
        self.assertEqual(cm2.get_clock_state(), {"mechanical_minutes": 5, "step_remainder": 0.25})
        self.assertEqual(cm2.next_stat_id(), 1)
        self.assertEqual(cm2.next_stat_id(), 2)

    def test_per_network_mqtt_broker_and_port_with_fallback_and_persistence(self):
        # Imposta fallback globale
        self.cm.update_wifi_config({"mqtt_broker": "192.168.137.1", "mqtt_port": 1883})

        # Aggiunge rete con broker e porta specifici: non deve sovrascrivere il fallback globale
        self.cm.update_wifi_config({
            "action": "add",
            "ssid": "Casa",
            "password": "casa-secret",
            "mqtt_broker": "192.168.1.7",
            "mqtt_port": 1884,
        })
        self.cm.update_wifi_config({
            "action": "add",
            "ssid": "Hotspot",
            "password": "hs-secret",
        })

        self.assertEqual(self.cm.get_mqtt_target("Casa"), ("192.168.1.7", 1884))
        self.assertEqual(self.cm.get_mqtt_target("Hotspot"), ("192.168.137.1", 1883))
        self.assertEqual(self.cm.get_mqtt_target(None), ("192.168.137.1", 1883))

        # Aggiornamento del solo broker preserva la password salvata
        self.cm.update_wifi_config({
            "action": "add",
            "ssid": "Casa",
            "mqtt_broker": "192.168.1.25",
            "mqtt_port": "",
        })
        self.assertEqual(self.cm.get_mqtt_target("Casa"), ("192.168.1.25", 1883))
        nets = {n["ssid"]: n for n in self.cm.get_wifi_config()["networks"]}
        self.assertEqual(nets["Casa"]["password"], "casa-secret")
        self.assertNotIn("mqtt_port", nets["Casa"])

        # Ricarica da disco e verifica persistenza + assenza password in get_public_wifi_info
        cm2 = ConfigManager(self.cfg_path, self.wifi_path, self.clk_path)
        cm2.load_all()
        self.assertEqual(cm2.get_mqtt_target("Casa"), ("192.168.1.25", 1883))
        self.assertEqual(cm2.get_mqtt_target("Hotspot"), ("192.168.137.1", 1883))
        pub = cm2.get_public_wifi_info()
        self.assertEqual(pub["networks"], [
            {"ssid": "Casa", "mqtt_broker": "192.168.1.25"},
            {"ssid": "Hotspot"},
        ])
        self.assertNotIn("casa-secret", json.dumps(pub))
        self.assertNotIn("hs-secret", json.dumps(pub))

        # Rimozione broker per-rete torna al fallback globale
        cm2.update_wifi_config({"action": "add", "ssid": "Casa", "mqtt_broker": ""})
        self.assertEqual(cm2.get_mqtt_target("Casa"), ("192.168.137.1", 1883))


class TestStatsBuffer(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(
            os.path.join(self._tmp.name, "config.json"),
            os.path.join(self._tmp.name, "wifi.json"),
            os.path.join(self._tmp.name, "clock_state.json"),
        )
        self.buf_path = os.path.join(self._tmp.name, "stats_buffer.jsonl")
        self.buf = StatsBuffer(self.cm, path=self.buf_path, max_records=5)

    def tearDown(self):
        self._tmp.cleanup()

    def test_append_peek_acknowledge_and_reload(self):
        r1 = self.buf.append(
            StatsBuffer.TYPE_ZEN_SESSION,
            {"target_min": 60, "actual_min": 60, "extra_closed_s": 420, "outcome": "completed"},
            timestamp=1797516500,
        )
        r2 = self.buf.append(
            StatsBuffer.TYPE_SLEEP_SESSION,
            {"target_min": 480, "actual_min": 450, "interrupted_early": True},
            timestamp=1797577200,
        )
        r3 = self.buf.append(
            StatsBuffer.TYPE_ENV_SAMPLE,
            {"temp_c": 21.4, "hum_pct": 48.5, "lux": 12.3, "night_mode": True},
            timestamp=1797578100,
        )
        self.assertEqual(self.buf.count(), 3)
        self.assertEqual([r1["id"], r2["id"], r3["id"]], [1, 2, 3])

        # peek_batch non rimuove i record
        batch = self.buf.peek_batch(2)
        self.assertEqual([r["id"] for r in batch], [1, 2])
        self.assertEqual(self.buf.count(), 3)

        # acknowledge rimuove solo gli ID confermati
        removed = self.buf.acknowledge([1, 3])
        self.assertEqual(removed, 2)
        self.assertEqual(self.buf.count(), 1)
        self.assertEqual([r["id"] for r in self.buf.peek_batch(10)], [2])

        # Ricarica da disco mantiene conteggio esatto
        buf2 = StatsBuffer(self.cm, path=self.buf_path, max_records=5)
        self.assertEqual(buf2.count(), 1)

    def test_fifo_max_records_and_7day_retention_trim(self):
        base_ts = 1797500000
        # Inserisce 1 record piu vecchio di 7 giorni + 5 record recenti
        self.buf.append(StatsBuffer.TYPE_ALARM_EVENT, {"stop_method": "shake"}, timestamp=base_ts - 800000)
        for idx in range(5):
            self.buf.append(
                StatsBuffer.TYPE_ENV_SAMPLE,
                {"temp_c": 20.0 + idx},
                timestamp=base_ts + idx * 60,
            )
        # Il trim automatico al 6° inserimento elimina il record scaduto (>7gg), tenendo i 5 recenti
        self.assertEqual(self.buf.count(), 5)
        ids = [r["id"] for r in self.buf.peek_batch(10)]
        self.assertEqual(ids, [2, 3, 4, 5, 6])

        # Un altro record spinge fuori il piu vecchio per limite max_records=5 (FIFO)
        self.buf.append(StatsBuffer.TYPE_ENV_SAMPLE, {"temp_c": 26.0}, timestamp=base_ts + 600)
        self.assertEqual(self.buf.count(), 5)
        self.assertEqual([r["id"] for r in self.buf.peek_batch(10)], [3, 4, 5, 6, 7])


class TestClockSync(unittest.TestCase):

    def setUp(self):
        CLOCK.reset(0)
        self._tmp = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(
            os.path.join(self._tmp.name, "config.json"),
            os.path.join(self._tmp.name, "wifi.json"),
            os.path.join(self._tmp.name, "clock_state.json"),
        )
        self.pins = [FakePin(25), FakePin(26), FakePin(27), FakePin(14)]
        self.clk = Clock(self.pins, delay=0.005, half_step=False)
        self.csync = ClockSync(self.clk, self.cm)

    def tearDown(self):
        self._tmp.cleanup()

    def _run_until_aligned(self, max_steps=100000):
        steps = 0
        while self.csync.is_aligning() and steps < max_steps:
            self.csync.update()
            CLOCK.advance(5)
            steps += 1
        self.csync.update()

    def test_boot_recovery_and_minute_tick_flash_save(self):
        # Simula posizione meccanica salvata prima del blackout: 10:00 (600 min)
        self.cm.save_clock_state(600, 0.0)
        self.cm.load_all()
        self.csync.load_from_flash()
        self.assertEqual(self.csync.get_mechanical_time(), (10, 0))

        # Arriva time/sync per le 10:10 (+10 min CW)
        self.csync.set_logical_time(10, 10, 0)
        self.assertTrue(self.csync.is_aligning())
        self._run_until_aligned()
        self.assertEqual(self.csync.get_mechanical_time(), (10, 10))
        self.assertEqual(self.cm.get_clock_state()["mechanical_minutes"], 610)

        # Passa 1 minuto esatto (60s -> 10:11): avanza automaticamente e salva in flash
        CLOCK.advance(60000)
        self.csync.update()
        self.assertEqual(self.csync.get_logical_time(), (10, 11))
        self.assertTrue(self.csync.is_aligning())
        self._run_until_aligned()
        self.assertEqual(self.csync.get_mechanical_time(), (10, 11))
        self.assertEqual(self.cm.get_clock_state()["mechanical_minutes"], 611)

    def test_manual_recovery_realigns_and_time_sync_epoch(self):
        # Epoch corrispondente a 13:30:00 UTC + 3600s (CET) = 14:30:00 locale (02:30 12h)
        epoch_utc = 1797514200  # 1797514200 % 86400 == 48600 == 13:30:00
        self.csync.apply_time_sync_payload({"epoch": epoch_utc, "tz_offset_s": 3600})
        self.assertEqual(self.csync.get_logical_time(), (14, 30))

        # Utente corregge da schermata Recovery: lancette fisiche sono sulle 02:20
        self.csync.set_mechanical_time(2, 20)
        self.assertTrue(self.csync.is_aligning())
        self._run_until_aligned()
        self.assertEqual(self.csync.get_mechanical_time(), (2, 30))
        self.assertEqual(self.cm.get_clock_state()["mechanical_minutes"], 150)


class TestNetManager(unittest.TestCase):

    def setUp(self):
        CLOCK.reset(0)
        self._tmp = tempfile.TemporaryDirectory()
        self.cm = ConfigManager(
            os.path.join(self._tmp.name, "config.json"),
            os.path.join(self._tmp.name, "wifi.json"),
            os.path.join(self._tmp.name, "clock_state.json"),
        )
        self.cm.update_wifi_config({
            "networks": [
                {"ssid": "WeakHome", "password": "pw1"},
                {"ssid": "FastHotspot", "password": "pw2"},
            ],
            "mqtt_broker": "192.168.137.1",
            "mqtt_port": 1883,
            "client_id": "zendock-test",
        })
        self.buf = StatsBuffer(self.cm, path=os.path.join(self._tmp.name, "stats.jsonl"))
        self.wlan = FakeWLAN(scan_results=[
            (b"UnknownNeighbor", b"\x00", 1, -40, 3, False),
            (b"WeakHome", b"\x01", 6, -75, 3, False),
            (b"FastHotspot", b"\x02", 11, -48, 3, False),
            (b"FastHotspot", b"\x03", 11, -60, 3, False),
        ])
        self.created_clients = []

        def _factory(*args, **kwargs):
            client = FakeMQTTClient(*args, **kwargs)
            self.created_clients.append(client)
            return client

        self.events = []
        self.net = NetManager(
            self.cm,
            self.buf,
            callbacks={
                "on_time_sync": lambda p: self.events.append(("time_sync", p)),
                "on_alarms_set": lambda p: self.events.append(("alarms_set", p)),
                "on_cmd": lambda p: self.events.append(("cmd", p)),
                "on_config_updated": lambda p: self.events.append(("config", p)),
            },
            wlan=self.wlan,
            mqtt_factory=_factory,
        )

    def tearDown(self):
        self._tmp.cleanup()

    def test_scan_connect_mqtt_sync_and_ack_flow(self):
        # 1. Scan filtra solo le reti note, deduplicate e ordinate per RSSI
        known = self.net.scan_known_networks()
        self.assertEqual([n["ssid"] for n in known], ["FastHotspot", "WeakHome"])
        self.assertEqual(known[0]["rssi"], -48)

        # 2. Avvio connessione non bloccante -> sceglie FastHotspot (RSSI migliore)
        self.assertEqual(self.net.update(), NetManager.STATE_WIFI_CONNECTING)
        self.assertEqual(self.wlan.connect_calls[-1], ("FastHotspot", "pw2"))

        # 3. Wi-Fi connesso -> passa a MQTT_CONNECTING -> CONNECTED
        self.wlan._connected = True
        self.assertEqual(self.net.update(), NetManager.STATE_MQTT_CONNECTING)
        self.assertEqual(self.net.update(), NetManager.STATE_CONNECTED)
        self.assertTrue(self.net.is_wifi_connected())
        self.assertTrue(self.net.is_mqtt_connected())
        self.assertEqual(self.net.get_active_ssid(), "FastHotspot")
        self.assertEqual(self.net.get_ip(), "192.168.137.42")

        client = self.created_clients[-1]
        self.assertEqual(client.lwt, (b"zendock/status/lwt", b"offline", True, 1))
        self.assertEqual(len(client.subscribed), len(NetManager.INBOUND_TOPICS))

        # Verifica che wifi/list non esponga mai password
        wifi_msgs = [m for t, m, _, _ in client.published if t == b"zendock/wifi/list"]
        self.assertTrue(wifi_msgs)
        self.assertNotIn(b"pw2", wifi_msgs[-1])

        # 4. Messaggi in ingresso: config/set, time/sync, alarms/set, cmd
        client.incoming.append((b"zendock/config/set", b'{"buzzer_freq_hz": 1400, "hand_distance_cm": 8}'))
        client.incoming.append((b"zendock/time/sync", b'{"epoch": 1797514200, "tz_offset_s": 3600}'))
        client.incoming.append((b"zendock/alarms/set", b'{"alarms": [{"id": 1, "h": 7, "m": 0}]}'))
        client.incoming.append((b"zendock/cmd", b'{"action": "sync_now"}'))
        self.net.update()

        self.assertEqual(self.cm.get("buzzer_freq_hz"), 1400)
        self.assertEqual(self.cm.get("hand_distance_cm"), 8.0)
        self.assertEqual([e[0] for e in self.events], ["config", "time_sync", "alarms_set", "cmd"])

        # 5. Stats sync + ACK esplicito (nessuna perdita dati senza ACK)
        r1 = self.buf.append(StatsBuffer.TYPE_ZEN_SESSION, {"outcome": "completed", "extra_closed_s": 120}, timestamp=1797516500)
        r2 = self.buf.append(StatsBuffer.TYPE_ENV_SAMPLE, {"temp_c": 22.0}, timestamp=1797516600)
        self.assertTrue(self.net.trigger_stats_sync())
        sync_msgs = [json.loads(m.decode()) for t, m, _, _ in client.published if t == b"zendock/stats/sync"]
        self.assertEqual(len(sync_msgs), 1)
        self.assertEqual(sync_msgs[0]["batch_id"], 1)
        self.assertEqual(self.buf.count(), 2)  # Ancora su flash prima dell'ACK!

        # ACK solo di r1 -> r2 resta nel buffer e viene subito rischedulato
        client.incoming.append((b"zendock/stats/ack", json.dumps({"batch_id": 1, "acked_ids": [r1["id"]]}).encode()))
        self.net.update()
        self.assertEqual(self.buf.count(), 1)
        self.assertEqual(self.buf.peek_batch(5)[0]["id"], r2["id"])

        # 6. Chiusura pulita prima di Soft Reset
        self.net.deinit()
        lwt_msgs = [m for t, m, _, _ in client.published if t == b"zendock/status/lwt"]
        self.assertEqual(lwt_msgs[-1], b"offline")

    def test_backoff_and_recovery_without_reboot(self):
        # Forza errore connessione broker EMQX -> backoff esponenziale -> ripristino
        self.wlan._connected = True
        self.net._state = NetManager.STATE_MQTT_CONNECTING

        fail_flag = [True]

        def _flaky_factory(*args, **kwargs):
            client = FakeMQTTClient(*args, **kwargs)
            client.fail_connect = fail_flag[0]
            self.created_clients.append(client)
            return client

        self.net._mqtt_factory = _flaky_factory
        self.assertEqual(self.net.update(), NetManager.STATE_BACKOFF)
        CLOCK.advance(4999)
        self.assertEqual(self.net.update(), NetManager.STATE_BACKOFF)
        CLOCK.advance(1)
        self.assertEqual(self.net.update(), NetManager.STATE_MQTT_CONNECTING)

        # Broker torna disponibile -> riconnessione pulita
        fail_flag[0] = False
        self.assertEqual(self.net.update(), NetManager.STATE_CONNECTED)
        self.assertTrue(self.net.is_mqtt_connected())

        # Scelta manuale rete dalla UI Wi-Fi
        self.assertTrue(self.net.connect_to_ssid("WeakHome"))
        self.assertEqual(self.net.get_state(), NetManager.STATE_WIFI_CONNECTING)
        self.assertFalse(self.net.connect_to_ssid("NonSavedSSID"))

    def test_auto_connect_uses_saved_networks_without_calling_scan(self):
        scan_called = [False]

        def _fail_scan():
            scan_called[0] = True
            raise OSError("Wifi Unknown Error 0x0102")

        self.wlan.scan = _fail_scan
        self.assertEqual(self.net.update(), NetManager.STATE_WIFI_CONNECTING)
        self.assertFalse(scan_called[0])
        self.assertEqual(self.wlan.connect_calls[-1], ("WeakHome", "pw1"))

    def test_per_network_mqtt_broker_selection_and_live_update(self):
        self.cm.update_wifi_config({
            "networks": [
                {"ssid": "WeakHome", "password": "pw1", "mqtt_broker": "192.168.1.50", "mqtt_port": 1885},
                {"ssid": "FastHotspot", "password": "pw2"},
            ],
            "mqtt_broker": "192.168.137.1",
            "mqtt_port": 1883,
            "client_id": "zendock-test",
        })

        # Connessione a WeakHome -> usa broker/porta specifici di WeakHome
        self.assertEqual(self.net.update(), NetManager.STATE_WIFI_CONNECTING)
        self.wlan._connected = True
        self.assertEqual(self.net.update(), NetManager.STATE_MQTT_CONNECTING)
        self.assertEqual(self.net.update(), NetManager.STATE_CONNECTED)
        c1 = self.created_clients[-1]
        self.assertEqual((c1.server, c1.port), ("192.168.1.50", 1885))

        wifi_msgs = [json.loads(m.decode()) for t, m, _, _ in c1.published if t == b"zendock/wifi/list"]
        self.assertEqual(wifi_msgs[-1]["mqtt_broker"], "192.168.1.50")
        self.assertEqual(wifi_msgs[-1]["mqtt_port"], 1885)
        self.assertEqual(wifi_msgs[-1]["default_mqtt_broker"], "192.168.137.1")
        self.assertEqual(wifi_msgs[-1]["saved_networks"], [
            {"ssid": "WeakHome", "mqtt_broker": "192.168.1.50", "mqtt_port": 1885},
            {"ssid": "FastHotspot"},
        ])
        self.assertNotIn("pw1", json.dumps(wifi_msgs[-1]))

        # Cambio rete verso FastHotspot -> usa fallback globale
        self.assertTrue(self.net.connect_to_ssid("FastHotspot"))
        self.wlan._connected = True
        self.assertEqual(self.net.update(), NetManager.STATE_MQTT_CONNECTING)
        self.assertEqual(self.net.update(), NetManager.STATE_CONNECTED)
        c2 = self.created_clients[-1]
        self.assertEqual((c2.server, c2.port), ("192.168.137.1", 1883))

        # Modifica broker di un'altra rete via MQTT -> connessione attiva invariata
        c2.incoming.append((b"zendock/wifi/set", b'{"action":"add","ssid":"WeakHome","mqtt_broker":"192.168.1.99"}'))
        self.assertEqual(self.net.update(), NetManager.STATE_CONNECTED)
        self.assertTrue(self.net.is_mqtt_connected())

        # Modifica broker della rete attiva via MQTT -> riconnette al nuovo broker
        c2.incoming.append((b"zendock/wifi/set", b'{"action":"add","ssid":"FastHotspot","mqtt_broker":"10.0.0.99","mqtt_port":1890}'))
        CLOCK.advance(100)
        self.assertEqual(self.net.update(), NetManager.STATE_MQTT_CONNECTING)
        self.assertEqual(self.net.update(), NetManager.STATE_CONNECTED)
        c3 = self.created_clients[-1]
        self.assertEqual((c3.server, c3.port), ("10.0.0.99", 1890))

    def test_wifi_oom_oserror_enters_backoff_without_crashing(self):
        import sys
        import types

        fake_net_mod = types.ModuleType("network")
        fake_net_mod.STA_IF = 0

        def _oom_wlan(_iface):
            raise OSError("WiFi Out of Memory")

        fake_net_mod.WLAN = _oom_wlan
        prev = sys.modules.get("network")
        sys.modules["network"] = fake_net_mod
        try:
            net_oom = NetManager(self.cm, self.buf, wlan=None)
            self.assertEqual(net_oom.update(), NetManager.STATE_BACKOFF)
            self.assertFalse(net_oom.is_wifi_connected())
        finally:
            if prev is None:
                sys.modules.pop("network", None)
            else:
                sys.modules["network"] = prev


class _FakeSock:

    def __init__(self, rx_bytes=b""):
        self.rx = bytearray(rx_bytes)
        self.tx = bytearray()
        self.timeouts = []
        self.closed = False

    def settimeout(self, t):
        self.timeouts.append(t)

    def send(self, data):
        b = bytes(data)
        self.tx.extend(b)
        return len(b)

    def recv(self, n):
        if not self.rx:
            return b""
        chunk = bytes(self.rx[:n])
        del self.rx[:n]
        return chunk

    def close(self):
        self.closed = True


class TestMiniMQTT(unittest.TestCase):

    def test_connect_subscribe_many_retained_pub_and_large_publish(self):
        import modules.net_manager as nm
        from modules.net_manager import _MiniMQTT

        # Simula broker: CONNACK OK + retained PUBLISH prima del SUBACK + SUBACK + QoS1 PUBLISH
        connack = b"\x20\x02\x00\x00"
        t_sync = b"zendock/time/sync"
        p_sync = b'{"epoch":1797516500,"tz_offset_s":3600}'
        ret_pub = b"\x31" + _MiniMQTT._enc_len(2 + len(t_sync) + len(p_sync)) + (
            len(t_sync).to_bytes(2, "big") + t_sync + p_sync
        )
        suback = b"\x90\x04\x00\x01\x00\x00"
        t_cmd = b"zendock/cmd"
        p_cmd = b'{"cmd":"sync_now"}'
        qos1_pub = b"\x32" + _MiniMQTT._enc_len(2 + len(t_cmd) + 2 + len(p_cmd)) + (
            len(t_cmd).to_bytes(2, "big") + t_cmd + b"\x00\x07" + p_cmd
        )

        sock = _FakeSock(connack + ret_pub + suback + qos1_pub)
        received = []
        c = _MiniMQTT("zendock-esp32", "192.168.1.7", port=1883, keepalive=60)
        c.set_last_will(b"zendock/status/lwt", b"offline", retain=True, qos=1)
        c.set_callback(lambda t, m: received.append((t, m)))

        c.connect(clean_session=True, timeout=3, sock=sock)
        self.assertEqual(sock.tx[0], 0x10)
        self.assertIn(b"\x00\x04MQTT\x04", bytes(sock.tx))
        self.assertIn(b"zendock/status/lwt", bytes(sock.tx))
        self.assertIn(3, sock.timeouts)

        sock.tx.clear()
        c.subscribe_many([b"zendock/time/sync", b"zendock/cmd"], qos=0)
        self.assertEqual(sock.tx[0], 0x82)
        self.assertIn(b"zendock/time/sync", bytes(sock.tx))
        self.assertIn(b"zendock/cmd", bytes(sock.tx))
        # Il PUBLISH retained arrivato prima del SUBACK e' accodato in _rxq
        self.assertEqual(len(received), 0)

        # check_msg drena prima _rxq e poi legge dal socket (e manda PUBACK per QoS1)
        orig_select = nm.select.select
        nm.select.select = lambda r, w, e, t: (r if sock.rx else [], [], [])
        try:
            self.assertEqual(c.check_msg(), 0x31)
            self.assertEqual(received[0], (t_sync, p_sync))
            sock.tx.clear()
            self.assertEqual(c.check_msg(), 0x32)
            self.assertEqual(received[1], (t_cmd, p_cmd))
            # Verifica PUBACK per pid=0x0007
            self.assertEqual(bytes(sock.tx), b"\x40\x02\x00\x07")
            self.assertIsNone(c.check_msg())
        finally:
            nm.select.select = orig_select

        # Publish payload > 127 B (varint 2 byte) + ping + disconnect
        sock.tx.clear()
        big_payload = b"x" * 200
        c.publish(b"zendock/telemetry", big_payload, retain=True, qos=0)
        self.assertEqual(sock.tx[0], 0x31)
        self.assertIn(big_payload, bytes(sock.tx))

        sock.tx.clear()
        c.ping()
        self.assertEqual(bytes(sock.tx), b"\xc0\x00")

        sock.tx.clear()
        c.disconnect()
        self.assertEqual(bytes(sock.tx), b"\xe0\x00")
        self.assertTrue(sock.closed)


if __name__ == "__main__":
    unittest.main()
