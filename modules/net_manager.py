import gc
import json
from tools.non_blocking_timer import NonBlockingTimer


class NetManager:

    STATE_WIFI_DISCONNECTED = "WIFI_DISCONNECTED"
    STATE_WIFI_CONNECTING = "WIFI_CONNECTING"
    STATE_MQTT_CONNECTING = "MQTT_CONNECTING"
    STATE_MQTT_PROBING = "MQTT_PROBING"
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

    INBOUND_TOPICS = (
        TOPIC_CMD, TOPIC_TIME_SYNC, TOPIC_ALARMS_SET,
        TOPIC_CONFIG_SET, TOPIC_WIFI_SET, TOPIC_STATS_ACK,
    )

    BACKOFF_MIN_MS = 5000
    BACKOFF_MAX_MS = 30000
    WIFI_CONNECT_TIMEOUT_MS = 12000
    MQTT_KEEPALIVE_SEC = 60
    MQTT_PING_INTERVAL_MS = 30000
    TELEMETRY_INTERVAL_MS = 15000
    STATS_SYNC_INTERVAL_MS = 10000
    STATS_ACK_TIMEOUT_MS = 15000
    STATS_BATCH_SIZE = 10

    def __init__(self, config_manager, stats_buffer, callbacks=None, wlan=None, mqtt_factory=None, initial_delay_ms=0, initial_ssid=None):
        self._cfg = config_manager
        self._buf = stats_buffer
        self._cb = dict(callbacks) if callbacks else {}
        self._wlan = wlan
        self._mqtt_factory = mqtt_factory
        self._mqtt = None
        self._probe_s = None

        self._state = self.STATE_WIFI_CONNECTING if initial_ssid else self.STATE_WIFI_DISCONNECTED
        self._ssid = None
        self._pend_ssid = initial_ssid
        self._q = []
        self._known = []

        self._backoff = self.BACKOFF_MIN_MS
        self._init_t = NonBlockingTimer(int(initial_delay_ms), periodic=False, auto_start=int(initial_delay_ms) > 0)
        self._rec_t = NonBlockingTimer(self._backoff, periodic=False)
        self._wifi_t = NonBlockingTimer(self.WIFI_CONNECT_TIMEOUT_MS, periodic=False, auto_start=bool(initial_ssid))
        self._probe_t = NonBlockingTimer(3000, periodic=False)
        self._tel_t = NonBlockingTimer(self.TELEMETRY_INTERVAL_MS, periodic=True)
        self._sync_t = NonBlockingTimer(self.STATS_SYNC_INTERVAL_MS, periodic=True)
        self._ping_t = NonBlockingTimer(self.MQTT_PING_INTERVAL_MS, periodic=True)
        self._poll_t = NonBlockingTimer(100, periodic=True, auto_start=False)
        self._ack_t = NonBlockingTimer(self.STATS_ACK_TIMEOUT_MS, periodic=False)

        self._bseq = 0
        self._inflight = None
        self._force_sync = False

    def _ensure_wlan(self):
        if self._wlan is None:
            try:
                import network
            except ImportError:
                return None
            for _ in range(2):
                gc.collect()
                try:
                    self._wlan = network.WLAN(network.STA_IF)
                    break
                except OSError:
                    self._wlan = None
            if self._wlan is None:
                return None
        try:
            if not self._wlan.active():
                gc.collect()
                self._wlan.active(True)
        except Exception:
            return None
        return self._wlan

    def _get_factory(self):
        if self._mqtt_factory is not None:
            return self._mqtt_factory
        try:
            from umqtt.simple import MQTTClient
            return MQTTClient
        except ImportError:
            return None

    def _drop_probe(self):
        if self._probe_s is not None:
            try:
                self._probe_s.close()
            except Exception:
                pass
            self._probe_s = None
        self._probe_t.stop()

    def _drop_mqtt(self):
        self._drop_probe()
        if self._mqtt is not None:
            try:
                self._mqtt.disconnect()
            except Exception:
                pass
            self._mqtt = None
        self._inflight = None
        self._ack_t.stop()

    def _backoff_enter(self):
        self._state = self.STATE_BACKOFF
        self._rec_t.set_interval(self._backoff)
        self._rec_t.start()
        self._backoff = min(self._backoff * 2, self.BACKOFF_MAX_MS)

    def _publish(self, topic, payload, retain=False, qos=0):
        if self._mqtt is None or self._state != self.STATE_CONNECTED:
            return False
        try:
            tb = topic.encode("utf-8") if isinstance(topic, str) else topic
            if isinstance(payload, bytes):
                mb = payload
            elif isinstance(payload, str):
                mb = payload.encode("utf-8")
            else:
                mb = json.dumps(payload).encode("utf-8")
            self._mqtt.publish(tb, mb, retain=retain, qos=qos)
            return True
        except Exception:
            self._drop_mqtt()
            self._backoff_enter()
            return False

    def _find_pw(self, ssid):
        for n in self._cfg.get_wifi_config().get("networks", []):
            if n.get("ssid") == ssid:
                return n.get("password", "")
        return None

    def _next_wifi(self):
        wlan = self._ensure_wlan()
        if wlan is None:
            self._backoff_enter()
            return False
        if not self._q:
            if self._known:
                self._q = [n["ssid"] for n in self._known]
            else:
                self._q = [
                    n["ssid"] for n in self._cfg.get_wifi_config().get("networks", [])
                    if n.get("ssid")
                ]
        while self._q:
            cand = self._q.pop(0)
            pw = self._find_pw(cand)
            if pw is None:
                continue
            try:
                print("[net] WiFi ->", cand)
                wlan.connect(cand, pw)
                self._pend_ssid = cand
                self._wifi_t.start()
                self._state = self.STATE_WIFI_CONNECTING
                return True
            except Exception as e:
                print("[net] WiFi err:", e)
                continue
        self._backoff_enter()
        return False

    def _start_mqtt_probe(self):
        if not self.is_wifi_connected():
            self._ssid = None
            self._state = self.STATE_WIFI_DISCONNECTED
            return False
        w = self._cfg.get_wifi_config()
        broker = w.get("mqtt_broker", "")
        if not broker:
            self._backoff_enter()
            return False
        if self._mqtt_factory is not None:
            return self._connect_mqtt()
        port = int(w.get("mqtt_port", 1883))
        self._drop_probe()
        try:
            import socket
            gc.collect()
            addr = socket.getaddrinfo(broker, port)[0][-1]
            s = socket.socket()
            s.setblocking(False)
            try:
                s.connect(addr)
            except OSError as e:
                if not e.args or e.args[0] not in (119, 115, 36):
                    raise
            self._probe_s = s
            self._probe_t.start()
            self._state = self.STATE_MQTT_PROBING
            print("[net] MQTT probe ->", broker, port)
            return True
        except Exception as e:
            print("[net] MQTT probe err:", e)
            self._drop_probe()
            self._backoff_enter()
            return False

    def _poll_mqtt_probe(self):
        if not self.is_wifi_connected():
            self._drop_probe()
            self._ssid = None
            self._state = self.STATE_WIFI_DISCONNECTED
            return False
        if self._probe_s is None:
            self._state = self.STATE_MQTT_CONNECTING
            return False
        try:
            import select
            _, wr, er = select.select([], [self._probe_s], [self._probe_s], 0)
            if er:
                print("[net] MQTT rifiutato (EMQX spento?)")
                self._drop_probe()
                self._backoff_enter()
                return False
            if wr:
                self._drop_probe()
                return self._connect_mqtt()
        except Exception as e:
            print("[net] MQTT probe err:", e)
            self._drop_probe()
            self._backoff_enter()
            return False
        if self._probe_t.is_expired():
            print("[net] MQTT timeout (firewall/porta 1883?)")
            self._drop_probe()
            self._backoff_enter()
        return False

    def _connect_mqtt(self):
        if not self.is_wifi_connected():
            self._ssid = None
            self._state = self.STATE_WIFI_DISCONNECTED
            return False
        fac = self._get_factory()
        w = self._cfg.get_wifi_config()
        broker = w.get("mqtt_broker", "")
        if fac is None or not broker:
            if fac is None:
                print("[net] umqtt.simple mancante")
            self._backoff_enter()
            return False

        self._drop_mqtt()
        try:
            port = int(w.get("mqtt_port", 1883))
            print("[net] MQTT ->", broker, port)
            c = fac(
                w.get("client_id", "zendock-esp32"),
                broker,
                port=port,
                user=w.get("mqtt_user") or None,
                password=w.get("mqtt_pass") or None,
                keepalive=self.MQTT_KEEPALIVE_SEC,
            )
            c.set_last_will(self.TOPIC_LWT.encode("utf-8"), b"offline", retain=True, qos=1)
            c.set_callback(self._on_msg)
            gc.collect()
            try:
                c.connect(clean_session=True, timeout=3)
            except TypeError:
                c.connect()
            for t in self.INBOUND_TOPICS:
                c.subscribe(t.encode("utf-8"), qos=1)
            self._mqtt = c
            self._state = self.STATE_CONNECTED
            self._backoff = self.BACKOFF_MIN_MS
            self._tel_t.start()
            self._sync_t.start()
            self._ping_t.start()
            self._publish(self.TOPIC_LWT, b"online", retain=True, qos=1)
            self.publish_config_state()
            self.publish_wifi_list()
            print("[net] MQTT OK")
            cb = self._cb.get("on_mqtt_connected")
            if callable(cb):
                cb()
            return True
        except Exception as e:
            print("[net] MQTT err:", e)
            self._drop_mqtt()
            self._backoff_enter()
            return False

    def _send_batch(self):
        if self._buf is None or self._inflight is not None:
            return False
        recs = self._buf.peek_batch(self.STATS_BATCH_SIZE)
        if not recs:
            self._force_sync = False
            return False
        self._bseq += 1
        bid = self._bseq
        if self._publish(self.TOPIC_STATS_SYNC, {"batch_id": bid, "records": recs}, retain=False, qos=1):
            self._inflight = bid
            self._ack_t.start()
            self._force_sync = False
            return True
        return False

    def _call(self, key, arg):
        cb = self._cb.get(key)
        if callable(cb):
            cb(arg)

    def _on_msg(self, topic, msg):
        ts = topic.decode("utf-8") if isinstance(topic, bytes) else str(topic)
        ms = msg.decode("utf-8") if isinstance(msg, bytes) else str(msg)
        try:
            p = json.loads(ms)
        except ValueError:
            return

        if ts == self.TOPIC_STATS_ACK:
            if isinstance(p, dict) and self._buf is not None:
                self._buf.acknowledge(p.get("acked_ids", []))
                bid = p.get("batch_id")
                if bid is None or bid == self._inflight:
                    self._inflight = None
                    self._ack_t.stop()
                    if self._buf.count() > 0:
                        self._force_sync = True
                self._call("on_stats_ack", p)
        elif ts == self.TOPIC_CONFIG_SET and isinstance(p, dict):
            app = self._cfg.update_config(p, strict=False)
            self.publish_config_state()
            if app:
                self._call("on_config_updated", app)
        elif ts == self.TOPIC_WIFI_SET and isinstance(p, dict):
            try:
                self._cfg.update_wifi_config(p)
                self.publish_wifi_list()
                self._call("on_wifi_updated", p)
            except ValueError:
                pass
        elif ts == self.TOPIC_TIME_SYNC:
            self._call("on_time_sync", p)
        elif ts == self.TOPIC_ALARMS_SET:
            self._call("on_alarms_set", p)
        elif ts == self.TOPIC_CMD:
            self._call("on_cmd", p)

    def update(self, telemetry_data=None):
        if self._init_t.is_running() and not self._init_t.is_expired():
            return self._state

        st = self._state
        if st == self.STATE_WIFI_DISCONNECTED:
            if self.is_wifi_connected():
                self._state = self.STATE_MQTT_CONNECTING
            else:
                self._next_wifi()
        elif st == self.STATE_WIFI_CONNECTING:
            if self.is_wifi_connected():
                self._ssid = self._pend_ssid
                self._pend_ssid = None
                self._wifi_t.stop()
                self._backoff = self.BACKOFF_MIN_MS
                self._state = self.STATE_MQTT_CONNECTING
                print("[net] WiFi OK:", self._ssid, self.get_ip())
                cb = self._cb.get("on_wifi_connected")
                if callable(cb):
                    cb()
            elif self._wifi_t.is_expired():
                st_code = None
                try:
                    st_code = self._wlan.status()
                    self._wlan.disconnect()
                except Exception:
                    pass
                print("[net] WiFi timeout:", self._pend_ssid, "status:", st_code)
                self._pend_ssid = None
                if self._q:
                    self._next_wifi()
                else:
                    self._backoff_enter()
        elif st == self.STATE_MQTT_CONNECTING:
            self._start_mqtt_probe()
        elif st == self.STATE_MQTT_PROBING:
            self._poll_mqtt_probe()
        elif st == self.STATE_CONNECTED:
            if not self.is_wifi_connected():
                print("[net] WiFi perso")
                self._drop_mqtt()
                self._ssid = None
                self._state = self.STATE_WIFI_DISCONNECTED
                return self._state
            try:
                if not self._poll_t.is_running() or self._poll_t.is_expired() or self._inflight is not None:
                    if not self._poll_t.is_running():
                        self._poll_t.start()
                    self._mqtt.check_msg()
                if self._ping_t.is_expired():
                    self._mqtt.ping()
            except Exception as e:
                print("[net] MQTT drop:", e)
                self._drop_mqtt()
                self._backoff_enter()
                return self._state
            if telemetry_data is not None and self._tel_t.is_expired():
                data = telemetry_data() if callable(telemetry_data) else telemetry_data
                if data is not None:
                    self.publish_telemetry(data)
            if self._inflight is not None and self._ack_t.is_expired():
                self._inflight = None
            if self._inflight is None and (self._force_sync or self._sync_t.is_expired()):
                self._send_batch()
        elif st == self.STATE_BACKOFF:
            if self._rec_t.is_expired():
                self._state = self.STATE_MQTT_CONNECTING if self.is_wifi_connected() else self.STATE_WIFI_DISCONNECTED
        return self._state

    def scan_known_networks(self):
        wlan = self._ensure_wlan()
        if wlan is None:
            self._known = []
            return []
        saved = set(n.get("ssid", "") for n in self._cfg.get_wifi_config().get("networks", []) if n.get("ssid"))
        if not saved:
            self._known = []
            return []
        best = {}
        try:
            gc.collect()
            res = wlan.scan()
        except Exception as e:
            print("[net] scan err:", e)
            self._known = [{"ssid": s, "rssi": 0, "channel": 0} for s in saved]
            return [dict(x) for x in self._known]
        for item in res:
            if not item:
                continue
            try:
                s = item[0].decode("utf-8") if isinstance(item[0], bytes) else str(item[0])
            except Exception:
                continue
            if s not in saved:
                continue
            ch = int(item[2]) if len(item) > 2 else 0
            rssi = int(item[3]) if len(item) > 3 else -100
            if s not in best or rssi > best[s]["rssi"]:
                best[s] = {"ssid": s, "rssi": rssi, "channel": ch}
        self._known = sorted(best.values(), key=lambda x: x["rssi"], reverse=True)
        return [dict(x) for x in self._known]

    def get_available_known_networks(self):
        return [dict(x) for x in self._known]

    def connect_to_ssid(self, ssid):
        pw = self._find_pw(ssid)
        wlan = self._ensure_wlan() if pw is not None else None
        if pw is None or wlan is None:
            return False
        self._drop_mqtt()
        try:
            if wlan.isconnected():
                wlan.disconnect()
            wlan.connect(ssid, pw)
        except Exception:
            self._backoff_enter()
            return False
        self._ssid = None
        self._pend_ssid = ssid
        self._q = []
        self._wifi_t.start()
        self._state = self.STATE_WIFI_CONNECTING
        return True

    def get_state(self):
        return self._state

    def is_wifi_connected(self):
        try:
            return bool(self._wlan and self._wlan.isconnected())
        except Exception:
            return False

    def is_mqtt_connected(self):
        return self._state == self.STATE_CONNECTED and self._mqtt is not None

    def get_active_ssid(self):
        return self._ssid if self.is_wifi_connected() else None

    def get_ip(self):
        if not self.is_wifi_connected():
            return None
        try:
            ip = self._wlan.ifconfig()[0]
            return ip if ip and ip != "0.0.0.0" else None
        except Exception:
            return None

    def get_rssi(self):
        if not self.is_wifi_connected():
            return None
        try:
            return int(self._wlan.status("rssi"))
        except Exception:
            return None

    def publish_telemetry(self, telemetry_data):
        return self._publish(self.TOPIC_TELEMETRY, telemetry_data, retain=False, qos=0)

    def publish_alarms_state(self, alarms_payload):
        return self._publish(self.TOPIC_ALARMS_STATE, alarms_payload, retain=True, qos=1)

    def publish_config_state(self):
        return self._publish(self.TOPIC_CONFIG_STATE, self._cfg.get_config_dict(), retain=True, qos=1)

    def publish_wifi_list(self):
        pub = self._cfg.get_public_wifi_info()
        return self._publish(self.TOPIC_WIFI_LIST, {
            "connected": self.is_wifi_connected(),
            "active_ssid": self.get_active_ssid(),
            "ip": self.get_ip(),
            "rssi": self.get_rssi(),
            "saved_ssids": pub["ssids"],
            "available_known": self.get_available_known_networks(),
            "mqtt_broker": pub["mqtt_broker"],
            "mqtt_port": pub["mqtt_port"],
        }, retain=True, qos=1)

    def trigger_stats_sync(self):
        self._force_sync = True
        return self._send_batch() if (self.is_mqtt_connected() and self._inflight is None) else False

    def deinit(self):
        if self.is_mqtt_connected():
            self._publish(self.TOPIC_LWT, b"offline", retain=True, qos=1)
        self._drop_mqtt()
        self._state = self.STATE_WIFI_DISCONNECTED
