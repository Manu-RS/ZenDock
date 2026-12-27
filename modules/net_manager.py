import gc
import json
import select
import socket
import struct
import time
from tools.non_blocking_timer import NonBlockingTimer


# Client MQTT 3.1.1 minimale non bloccante
class _MiniMQTT:

    def __init__(self, client_id, server, port=1883, user=None, password=None, keepalive=60):
        self.cid = client_id
        self.server = server
        self.port = int(port)
        self.user = user
        self.pw = password
        self.ka = int(keepalive)
        self.sock = None
        self.cb = None
        self.pid = 0
        self.lwt = None
        self._rxq = []

    @staticmethod
    def _enc_len(n):
        out = bytearray()
        while True:
            b = n & 0x7F
            n >>= 7
            if n:
                b |= 0x80
            out.append(b)
            if not n:
                return bytes(out)

    @staticmethod
    def _pack_s(s):
        b = s.encode("utf-8") if isinstance(s, str) else bytes(s)
        return struct.pack("!H", len(b)) + b

    def set_last_will(self, topic, msg, retain=False, qos=0):
        self.lwt = (topic, msg, bool(retain), int(qos))

    def set_callback(self, cb):
        self.cb = cb

    def _tx(self, data):
        mv = memoryview(data)
        sent = 0
        total = len(data)
        while sent < total:
            n = self.sock.send(mv[sent:])
            if n is None or n <= 0:
                raise OSError("mqtt tx")
            sent += n

    def _rx(self, n):
        buf = bytearray()
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise OSError("mqtt eof")
            buf.extend(chunk)
        return bytes(buf)

    def _rx_len(self):
        sz = 0
        sh = 0
        for _ in range(4):
            b = self._rx(1)[0]
            sz |= (b & 0x7F) << sh
            if not (b & 0x80):
                return sz
            sh += 7
        raise OSError("mqtt len")

    def _read_pkt(self):
        op = self._rx(1)[0]
        sz = self._rx_len()
        return (op, self._rx(sz) if sz else b"")

    def _dispatch_pub(self, op, body):
        if len(body) < 2:
            return
        tlen = (body[0] << 8) | body[1]
        idx = 2 + tlen
        topic = body[2:idx]
        qos = (op >> 1) & 3
        if qos > 0:
            pid = body[idx:idx + 2]
            idx += 2
            if qos == 1:
                self._tx(b"\x40\x02" + pid)
        if self.cb is not None:
            self.cb(topic, body[idx:])

    def connect(self, clean_session=True, timeout=3, sock=None):
        if sock is not None:
            self.sock = sock
        else:
            addr = socket.getaddrinfo(self.server, self.port)[0][-1]
            self.sock = socket.socket()
            self.sock.settimeout(timeout)
            self.sock.connect(addr)
        self.sock.settimeout(timeout)

        flags = 0x02 if clean_session else 0
        pl = bytearray(self._pack_s(self.cid))
        if self.lwt is not None:
            lt, lm, lret, lqos = self.lwt
            flags |= 0x04 | ((lqos & 3) << 3) | (0x20 if lret else 0)
            pl.extend(self._pack_s(lt))
            pl.extend(self._pack_s(lm))
        if self.user is not None:
            flags |= 0x80
            pl.extend(self._pack_s(self.user))
        if self.pw is not None:
            flags |= 0x40
            pl.extend(self._pack_s(self.pw))

        vh = b"\x00\x04MQTT\x04" + bytes((flags,)) + struct.pack("!H", self.ka)
        body = vh + bytes(pl)
        self._tx(b"\x10" + self._enc_len(len(body)) + body)

        op, resp = self._read_pkt()
        if op != 0x20 or len(resp) < 2 or resp[1] != 0:
            raise OSError("connack " + str(resp[1] if len(resp) >= 2 else op))

    def subscribe_many(self, topics, qos=0):
        self.pid = (self.pid % 65535) + 1
        body = bytearray(struct.pack("!H", self.pid))
        q = int(qos) & 3
        for t in topics:
            body.extend(self._pack_s(t))
            body.append(q)
        self.sock.settimeout(5)
        self._tx(b"\x82" + self._enc_len(len(body)) + bytes(body))

        t0 = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), t0) < 5500:
            op, rbody = self._read_pkt()
            if op == 0x90:
                if len(rbody) >= 2 and ((rbody[0] << 8) | rbody[1]) == self.pid:
                    if 0x80 in rbody[2:]:
                        raise OSError("suback err")
                    return
            elif (op & 0xF0) == 0x30:
                self._rxq.append((op, rbody))
        raise OSError("suback timeout")

    def subscribe(self, topic, qos=0):
        self.subscribe_many((topic,), qos=qos)

    def publish(self, topic, msg, retain=False, qos=0):
        tb = self._pack_s(topic)
        mb = msg.encode("utf-8") if isinstance(msg, str) else bytes(msg)
        hdr = 0x30 | (1 if retain else 0)
        self.sock.settimeout(3)
        self._tx(bytes((hdr,)) + self._enc_len(len(tb) + len(mb)) + tb + mb)

    def ping(self):
        self.sock.settimeout(3)
        self._tx(b"\xc0\x00")

    def check_msg(self):
        if self._rxq:
            op, body = self._rxq.pop(0)
            self._dispatch_pub(op, body)
            return op
        if self.sock is None or not select.select((self.sock,), (), (), 0)[0]:
            return None
        self.sock.settimeout(3)
        op, body = self._read_pkt()
        if (op & 0xF0) == 0x30:
            self._dispatch_pub(op, body)
        return op

    def disconnect(self):
        if self.sock is not None:
            try:
                self.sock.settimeout(1)
                self._tx(b"\xe0\x00")
            except Exception:
                pass
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None


# Gestore connettivita Wi-Fi + MQTT con macchina a stati non bloccante e backoff esponenziale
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
            try:
                self._wlan.config(pm=self._wlan.PM_NONE)
            except Exception:
                pass
        except Exception:
            return None
        return self._wlan

    def _get_factory(self):
        if self._mqtt_factory is not None:
            return self._mqtt_factory
        return _MiniMQTT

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
            self._mqtt.publish(tb, mb, retain=retain, qos=0)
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

    @staticmethod
    def _resolve_addr(host, port):
        parts = host.split(".")
        if len(parts) == 4:
            ok = True
            for p in parts:
                if not p or len(p) > 3 or not p.isdigit() or int(p) > 255:
                    ok = False
                    break
            if ok:
                return (host, int(port))
        return socket.getaddrinfo(host, int(port))[0][-1]

    def _get_mqtt_target(self):
        ssid = self.get_active_ssid()
        if hasattr(self._cfg, "get_mqtt_target"):
            return self._cfg.get_mqtt_target(ssid)
        w = self._cfg.get_wifi_config()
        return w.get("mqtt_broker", ""), int(w.get("mqtt_port", 1883))

    # Probe TCP non bloccante prima del handshake MQTT per evitare blocchi del loop su broker offline
    def _start_mqtt_probe(self):
        if not self.is_wifi_connected():
            self._ssid = None
            self._state = self.STATE_WIFI_DISCONNECTED
            return False
        broker, port = self._get_mqtt_target()
        if not broker:
            self._backoff_enter()
            return False
        if self._mqtt_factory is not None:
            return self._connect_mqtt()
        self._drop_probe()
        try:
            gc.collect()
            addr = self._resolve_addr(broker, port)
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
            _, wr, er = select.select([], [self._probe_s], [self._probe_s], 0)
            if er:
                print("[net] MQTT rifiutato (EMQX spento?)")
                self._drop_probe()
                self._backoff_enter()
                return False
            if wr:
                so_err = 0
                try:
                    so_err = self._probe_s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                except Exception:
                    pass
                if so_err != 0:
                    print("[net] MQTT probe err:", so_err)
                    self._drop_probe()
                    self._backoff_enter()
                    return False
                s = self._probe_s
                self._probe_s = None
                self._probe_t.stop()
                return self._connect_mqtt(sock=s)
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

    # Istanzia il client MQTT, sottoscrive i topic e pubblica stato iniziale (LWT, config, wifi)
    def _connect_mqtt(self, sock=None):
        if not self.is_wifi_connected():
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
            self._ssid = None
            self._state = self.STATE_WIFI_DISCONNECTED
            return False
        fac = self._get_factory()
        w = self._cfg.get_wifi_config()
        broker, port = self._get_mqtt_target()
        if fac is None or not broker:
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
            self._backoff_enter()
            return False

        self._drop_mqtt()
        c = None
        try:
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
            if sock is not None and self._mqtt_factory is None:
                s = sock
                sock = None
                c.connect(clean_session=True, timeout=3, sock=s)
            else:
                if sock is not None:
                    try:
                        sock.close()
                    except Exception:
                        pass
                    sock = None
                try:
                    c.connect(clean_session=True, timeout=3)
                except TypeError:
                    c.connect()
            print("[net] mqtt:conn OK")
            if hasattr(c, "subscribe_many"):
                c.subscribe_many([t.encode("utf-8") for t in self.INBOUND_TOPICS], qos=0)
            else:
                for t in self.INBOUND_TOPICS:
                    c.subscribe(t.encode("utf-8"), qos=0)
            print("[net] mqtt:sub OK")
            self._mqtt = c
            self._state = self.STATE_CONNECTED
            self._backoff = self.BACKOFF_MIN_MS
            self._tel_t.start()
            self._sync_t.start()
            self._ping_t.start()
            self._publish(self.TOPIC_LWT, b"online", retain=True, qos=0)
            self.publish_config_state()
            self.publish_wifi_list()
            print("[net] MQTT OK")
            cb = self._cb.get("on_mqtt_connected")
            if callable(cb):
                cb()
            return True
        except Exception as e:
            print("[net] MQTT err:", e)
            if c is not None:
                try:
                    c.disconnect()
                except Exception:
                    pass
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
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

    # Smista i messaggi MQTT in ingresso verso buffer statistiche, configurazione e callback app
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
                prev = self._get_mqtt_target()
                self._cfg.update_wifi_config(p)
                self.publish_wifi_list()
                self._call("on_wifi_updated", p)
                if self._get_mqtt_target() != prev:
                    self._drop_mqtt()
                    self._state = self.STATE_MQTT_CONNECTING
            except ValueError:
                pass
        elif ts == self.TOPIC_TIME_SYNC:
            self._call("on_time_sync", p)
        elif ts == self.TOPIC_ALARMS_SET:
            self._call("on_alarms_set", p)
        elif ts == self.TOPIC_CMD:
            self._call("on_cmd", p)

    # Macchina a stati principale: Wi-Fi -> Probe TCP -> Connessione MQTT -> Polling/Telemetria/Sync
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
                try:
                    import esp32
                    info = esp32.idf_heap_info(esp32.HEAP_DATA)
                    print("[mem wifi-ok] idf_free:", sum(x[1] for x in info), "idf_blk:", max(x[2] for x in info))
                except Exception:
                    pass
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
                    if self._mqtt_factory is None:
                        for _ in range(8):
                            if self._mqtt is None or self._mqtt.check_msg() is None:
                                break
                    else:
                        self._mqtt.check_msg()
                if self._state != self.STATE_CONNECTED or self._mqtt is None:
                    return self._state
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

    # Scansiona le reti Wi-Fi vicine filtrando solo quelle salvate in wifi.json, ordinate per RSSI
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
        broker, port = self._get_mqtt_target()
        return self._publish(self.TOPIC_WIFI_LIST, {
            "connected": self.is_wifi_connected(),
            "active_ssid": self.get_active_ssid(),
            "ip": self.get_ip(),
            "rssi": self.get_rssi(),
            "saved_ssids": pub["ssids"],
            "saved_networks": pub.get("networks", []),
            "available_known": self.get_available_known_networks(),
            "mqtt_broker": broker,
            "mqtt_port": port,
            "default_mqtt_broker": pub["mqtt_broker"],
            "default_mqtt_port": pub["mqtt_port"],
        }, retain=True, qos=1)

    def trigger_stats_sync(self):
        self._force_sync = True
        return self._send_batch() if (self.is_mqtt_connected() and self._inflight is None) else False

    def deinit(self):
        if self.is_mqtt_connected():
            self._publish(self.TOPIC_LWT, b"offline", retain=True, qos=1)
        self._drop_mqtt()
        self._state = self.STATE_WIFI_DISCONNECTED
