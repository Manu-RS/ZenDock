"""Simulatore ESP32 ZenDock per testare EMQX 5.8 + Dashboard Node-RED 2.0 (zero dipendenze esterne).

Modalita d'uso:
  - Test automatico + popolamento iniziale:
      python docker/simulate_esp32.py --once
  - Simulatore ESP32 interattivo live (risponde a tutti i comandi dalla Dashboard):
      python docker/simulate_esp32.py --live
"""

import argparse
import json
import math
import random
import select
import socket
import struct
import time


class MiniMqttClient:
    """Client MQTT 3.1.1 minimale (stdlib pura) con supporto LWT, QoS 0/1, SUB/PUB e PING."""

    def __init__(self, client_id, host="127.0.0.1", port=1883, keepalive=60):
        self.client_id = client_id
        self.host = host
        self.port = port
        self.keepalive = keepalive
        self._sock = None
        self._buf = bytearray()
        self._pkt_id = 1
        self._last_ping = time.time()
        self._lwt = None

    def set_last_will(self, topic, payload, qos=1, retain=True):
        self._lwt = (topic, payload if isinstance(payload, bytes) else str(payload).encode("utf-8"), qos, retain)

    @staticmethod
    def _encode_str(s):
        b = s.encode("utf-8") if isinstance(s, str) else s
        return struct.pack("!H", len(b)) + b

    @staticmethod
    def _encode_varint(n):
        out = bytearray()
        while True:
            byte = n % 128
            n //= 128
            if n > 0:
                byte |= 0x80
            out.append(byte)
            if n == 0:
                break
        return bytes(out)

    @staticmethod
    def _decode_varint(buf, offset):
        mult = 1
        val = 0
        pos = offset
        while True:
            if pos >= len(buf):
                return None, offset
            b = buf[pos]
            pos += 1
            val += (b & 0x7F) * mult
            if not (b & 0x80):
                return val, pos
            mult *= 128
            if mult > 128 * 128 * 128 * 128:
                raise ValueError("Malformed MQTT remaining length")

    def _next_id(self):
        pid = self._pkt_id
        self._pkt_id = (self._pkt_id % 65535) + 1
        return pid

    def connect(self):
        self._sock = socket.create_connection((self.host, self.port), timeout=5.0)
        flags = 0x02  # clean session
        payload = self._encode_str(self.client_id)
        if self._lwt is not None:
            topic, msg, qos, retain = self._lwt
            flags |= 0x04 | ((qos & 0x03) << 3) | (0x20 if retain else 0)
            payload += self._encode_str(topic) + struct.pack("!H", len(msg)) + msg

        var_hdr = self._encode_str("MQTT") + bytes([0x04, flags]) + struct.pack("!H", self.keepalive)
        body = var_hdr + payload
        pkt = bytes([0x10]) + self._encode_varint(len(body)) + body
        self._sock.sendall(pkt)

        # Wait CONNACK
        t0 = time.time()
        while time.time() - t0 < 5.0:
            for ptype, _, _ in self._read_packets(timeout=0.2):
                if ptype == 2:
                    self._last_ping = time.time()
                    return True
        raise RuntimeError("Timeout in attesa di CONNACK dal broker MQTT")

    def subscribe(self, topics, qos=1):
        pid = self._next_id()
        body = struct.pack("!H", pid)
        for t in topics:
            body += self._encode_str(t) + bytes([qos])
        pkt = bytes([0x82]) + self._encode_varint(len(body)) + body
        self._sock.sendall(pkt)

    def publish(self, topic, payload, qos=0, retain=False):
        if isinstance(payload, (dict, list)):
            data = json.dumps(payload).encode("utf-8")
        elif isinstance(payload, str):
            data = payload.encode("utf-8")
        else:
            data = bytes(payload)

        hdr_byte = 0x30 | ((qos & 0x03) << 1) | (0x01 if retain else 0)
        body = self._encode_str(topic)
        if qos > 0:
            body += struct.pack("!H", self._next_id())
        body += data
        pkt = bytes([hdr_byte]) + self._encode_varint(len(body)) + body
        self._sock.sendall(pkt)

    def _send_puback(self, pid):
        self._sock.sendall(struct.pack("!BBH", 0x40, 2, pid))

    def ping_if_needed(self):
        if time.time() - self._last_ping >= self.keepalive / 2:
            self._sock.sendall(b"\xC0\x00")
            self._last_ping = time.time()

    def _read_packets(self, timeout=0.1):
        packets = []
        r, _, _ = select.select([self._sock], [], [], timeout)
        if r:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise ConnectionError("Connessione chiusa dal broker MQTT")
            self._buf.extend(chunk)

        while len(self._buf) >= 2:
            b0 = self._buf[0]
            rem_len, pos = self._decode_varint(self._buf, 1)
            if rem_len is None or len(self._buf) < pos + rem_len:
                break
            payload = bytes(self._buf[pos : pos + rem_len])
            del self._buf[: pos + rem_len]
            ptype = (b0 >> 4) & 0x0F
            flags = b0 & 0x0F
            packets.append((ptype, flags, payload))
        return packets

    def poll_messages(self, timeout=0.1):
        self.ping_if_needed()
        msgs = []
        for ptype, flags, payload in self._read_packets(timeout=timeout):
            if ptype == 3:  # PUBLISH
                qos = (flags >> 1) & 0x03
                tlen = struct.unpack("!H", payload[:2])[0]
                topic = payload[2 : 2 + tlen].decode("utf-8", errors="replace")
                idx = 2 + tlen
                if qos > 0:
                    pid = struct.unpack("!H", payload[idx : idx + 2])[0]
                    idx += 2
                    self._send_puback(pid)
                body = payload[idx:].decode("utf-8", errors="replace")
                msgs.append((topic, body))
        return msgs

    def disconnect(self):
        if self._sock:
            try:
                self._sock.sendall(b"\xE0\x00")
            except OSError:
                pass
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None


class VirtualZenDockEsp32:
    """Replica fedele del contratto MQTT di ZenDockApp (modules/app.py & net_manager.py)."""

    def __init__(self, host="127.0.0.1", port=1883):
        self.client = MiniMqttClient("zendock-esp32-sim", host=host, port=port)
        self.config = {
            "zen_default_min": 30,
            "ir_logic": "AND",
            "ir_active_low": True,
            "hall_active_low": False,
            "door_closed_deg": 180,
            "door_open_deg": 10,
            "door_confirm_ms": 1500,
            "lux_night_threshold": 15.0,
            "lux_hysteresis": 5.0,
            "oled_sleep_sec": 60,
            "buzzer_freq_hz": 880,
            "buzzer_melody": "classic",
            "buzzer_duty": 512,
            "shake_threshold_g": 0.8,
            "tamper_enabled": False,
            "tamper_threshold_g": 0.45,
            "hand_distance_cm": 10.0,
            "env_sample_min": 15,
        }
        self.alarms_enabled = True
        self.alarm_ringing = False
        self.alarms = [
            {"id": 1, "hour": 7, "minute": 30, "enabled": True, "one_shot": False, "is_sleep_alarm": False},
            {"id": 2, "hour": 8, "minute": 15, "enabled": False, "one_shot": True, "is_sleep_alarm": False},
        ]
        self.next_alarm_id = 3
        self.wifi_networks = [
            {"ssid": "ZenDock-Hotspot", "mqtt_broker": "192.168.137.1", "mqtt_port": 1883},
            {"ssid": "Casa-WiFi", "mqtt_broker": "192.168.1.7"},
        ]
        self.active_ssid = "ZenDock-Hotspot"
        self.ip = "192.168.137.42"
        self.mqtt_broker = host
        self.mqtt_port = port

        self.zen_state = "IDLE"
        self.zen_rem_s = 0
        self.door_cmd = "closed"
        self.door_phys_closed = True
        self.ir_phone = True
        self.sleep_locked = False
        now = time.localtime()
        self.clock_logical = (now.tm_hour, now.tm_min)
        self.clock_mech = (now.tm_hour % 12, now.tm_min)
        self.buf_count = 0

        self.received_acks = []
        self.received_time_sync = []

    def connect(self):
        self.client.set_last_will("zendock/status/lwt", "offline", qos=1, retain=True)
        self.client.connect()
        self.client.subscribe(
            [
                "zendock/cmd",
                "zendock/time/sync",
                "zendock/alarms/set",
                "zendock/config/set",
                "zendock/wifi/set",
                "zendock/stats/ack",
            ],
            qos=1,
        )
        self.client.publish("zendock/status/lwt", "online", qos=1, retain=True)
        self.publish_config_state()
        self.publish_alarms_state()
        self.publish_wifi_list()
        print("[SIM] Connesso a EMQX e stati iniziali pubblicati.")

    def publish_config_state(self):
        self.client.publish("zendock/config/state", self.config, qos=1, retain=True)

    def publish_alarms_state(self):
        payload = {
            "enabled": self.alarms_enabled,
            "ringing": self.alarm_ringing,
            "alarms": self.alarms,
        }
        self.client.publish("zendock/alarms/state", payload, qos=1, retain=True)

    def publish_wifi_list(self):
        ssids = [n["ssid"] for n in self.wifi_networks]
        active_net = next((n for n in self.wifi_networks if n["ssid"] == self.active_ssid), {})
        payload = {
            "connected": True,
            "active_ssid": self.active_ssid,
            "ip": self.ip,
            "rssi": random.randint(-58, -46),
            "saved_ssids": ssids,
            "saved_networks": [dict(n) for n in self.wifi_networks],
            "available_known": [{"ssid": s, "rssi": -52, "channel": 6} for s in ssids],
            "mqtt_broker": active_net.get("mqtt_broker", self.mqtt_broker),
            "mqtt_port": active_net.get("mqtt_port", self.mqtt_port),
            "default_mqtt_broker": self.mqtt_broker,
            "default_mqtt_port": self.mqtt_port,
        }
        self.client.publish("zendock/wifi/list", payload, qos=1, retain=True)

    def publish_telemetry(self, step_idx=0):
        temp = round(21.8 + 0.6 * math.sin(step_idx / 4.0) + random.uniform(-0.1, 0.1), 1)
        hum = round(48.0 + 2.0 * math.cos(step_idx / 5.0) + random.uniform(-0.3, 0.3), 1)
        lux = round(max(2.0, 28.0 + 18.0 * math.sin(step_idx / 3.0)), 1)
        night = lux <= float(self.config["lux_night_threshold"])
        payload = {
            "ts": int(time.time()),
            "temp": temp,
            "hum": hum,
            "lux": lux,
            "night_mode": night,
            "zen_state": self.zen_state,
            "zen_rem_s": self.zen_rem_s,
            "door_cmd": self.door_cmd,
            "door_phys_closed": self.door_phys_closed,
            "ir_phone": self.ir_phone,
            "alarm_active_count": sum(1 for a in self.alarms if a["enabled"]) if self.alarms_enabled else 0,
            "alarm_ringing": self.alarm_ringing,
            "sleep_locked": self.sleep_locked,
            "clock_logical": f"{self.clock_logical[0]:02d}:{self.clock_logical[1]:02d}",
            "clock_mech": f"{self.clock_mech[0]:02d}:{self.clock_mech[1]:02d}",
            "buf_count": self.buf_count,
            "ssid": self.active_ssid,
            "rssi": random.randint(-58, -46),
        }
        self.client.publish("zendock/telemetry", payload, qos=0, retain=False)

    def send_demo_stats_batch(self, batch_id=1):
        now = int(time.time())
        day = 86400
        records = [
            # Env samples ultime 6 ore
            {"id": 1001, "type": "env_sample", "ts": now - 6 * 3600, "temp_c": 20.8, "hum_pct": 51.0, "lux": 8.5, "night_mode": True},
            {"id": 1002, "type": "env_sample", "ts": now - 4 * 3600, "temp_c": 21.3, "hum_pct": 49.5, "lux": 24.0, "night_mode": False},
            {"id": 1003, "type": "env_sample", "ts": now - 2 * 3600, "temp_c": 22.1, "hum_pct": 47.2, "lux": 42.5, "night_mode": False},
            {"id": 1004, "type": "env_sample", "ts": now - 1800, "temp_c": 22.0, "hum_pct": 47.8, "lux": 19.2, "night_mode": False},
            # Zen sessions (completate con tempo extra, apertura anticipata, door fault)
            {"id": 1010, "type": "zen_session", "ts": now - 3 * day, "start_ts": now - 3 * day - 3600, "target_min": 60, "actual_min": 60, "extra_closed_s": 420, "early_open_attempts": 1, "outcome": "completed", "door_faults": 0, "ir_mode": "AND"},
            {"id": 1011, "type": "zen_session", "ts": now - 2 * day, "start_ts": now - 2 * day - 2700, "target_min": 45, "actual_min": 32, "extra_closed_s": 0, "early_open_attempts": 2, "outcome": "early_opened", "door_faults": 0, "ir_mode": "AND"},
            {"id": 1012, "type": "zen_session", "ts": now - 1 * day, "start_ts": now - 1 * day - 1800, "target_min": 30, "actual_min": 30, "extra_closed_s": 540, "early_open_attempts": 0, "outcome": "completed", "door_faults": 0, "ir_mode": "AND"},
            {"id": 1013, "type": "zen_session", "ts": now - 7200, "start_ts": now - 9900, "target_min": 45, "actual_min": 45, "extra_closed_s": 300, "early_open_attempts": 0, "outcome": "completed", "door_faults": 0, "ir_mode": "AND"},
            # Sleep sessions (settimana corrente)
            {"id": 1020, "type": "sleep_session", "ts": now - 3 * day, "start_ts": now - 3 * day - 28800, "target_end_ts": now - 3 * day, "actual_end_ts": now - 3 * day, "target_min": 480, "actual_min": 480, "interrupted_early": False},
            {"id": 1021, "type": "sleep_session", "ts": now - 2 * day, "start_ts": now - 2 * day - 27000, "target_end_ts": now - 2 * day, "actual_end_ts": now - 2 * day - 2400, "target_min": 450, "actual_min": 410, "interrupted_early": True},
            {"id": 1022, "type": "sleep_session", "ts": now - 1 * day, "start_ts": now - 1 * day - 28800, "target_end_ts": now - 1 * day, "actual_end_ts": now - 1 * day, "target_min": 480, "actual_min": 480, "interrupted_early": False},
            # Alarm events
            {"id": 1030, "type": "alarm_event", "ts": now - 2 * day, "alarm_id": 1, "scheduled_ts": now - 2 * day - 35, "stopped_ts": now - 2 * day, "ring_duration_s": 35, "stop_method": "shake"},
            {"id": 1031, "type": "alarm_event", "ts": now - 1 * day, "alarm_id": 1, "scheduled_ts": now - 1 * day - 18, "stopped_ts": now - 1 * day, "ring_duration_s": 18, "stop_method": "shake"},
            {"id": 1032, "type": "alarm_event", "ts": now - 3600, "alarm_id": 2, "scheduled_ts": now - 3612, "stopped_ts": now - 3600, "ring_duration_s": 12, "stop_method": "remote"},
        ]
        self.client.publish("zendock/stats/sync", {"batch_id": batch_id, "records": records}, qos=1, retain=False)
        return [r["id"] for r in records]

    def handle_incoming(self, topic, raw_payload):
        try:
            data = json.loads(raw_payload)
        except ValueError:
            print(f"[SIM] RX {topic}: {raw_payload}")
            return

        if topic == "zendock/stats/ack":
            self.received_acks.append(data)
            print(f"[SIM] RX ACK batch={data.get('batch_id')} ids={len(data.get('acked_ids', []))}")
        elif topic == "zendock/time/sync":
            self.received_time_sync.append(data)
            if "epoch" in data:
                lt = time.gmtime(int(data["epoch"]) + int(data.get("tz_offset_s", 0)))
                self.clock_logical = (lt.tm_hour, lt.tm_min)
                self.clock_mech = (lt.tm_hour % 12, lt.tm_min)
            print(f"[SIM] RX TIME SYNC -> {self.clock_logical[0]:02d}:{self.clock_logical[1]:02d}")
        elif topic == "zendock/cmd" and isinstance(data, dict):
            cmd = str(data.get("cmd", "")).lower()
            print(f"[SIM] RX CMD: {data}")
            if cmd == "zen_start":
                dur = max(5, min(240, int(data.get("duration_min", 30))))
                self.door_cmd = "closed"
                self.door_phys_closed = True
                self.ir_phone = True
                self.zen_state = "ACTIVE"
                self.zen_rem_s = dur * 60
            elif cmd == "zen_stop":
                self.zen_state = "IDLE"
                self.zen_rem_s = 0
                self.door_cmd = "open"
                self.door_phys_closed = False
            elif cmd == "door_open":
                self.door_cmd = "open"
                self.door_phys_closed = False
            elif cmd == "door_close":
                self.door_cmd = "closed"
                self.door_phys_closed = True
            elif cmd == "alarm_stop":
                self.alarm_ringing = False
                self.publish_alarms_state()
            elif cmd == "clock_set_logical":
                self.clock_logical = (int(data.get("hours", 0)) % 24, int(data.get("minutes", 0)) % 60)
            elif cmd == "clock_set_mechanical":
                self.clock_mech = (int(data.get("hours", 0)) % 12, int(data.get("minutes", 0)) % 60)
            elif cmd == "sync_now":
                self.send_demo_stats_batch(batch_id=int(time.time()) % 10000)
            self.publish_telemetry()
        elif topic == "zendock/config/set" and isinstance(data, dict):
            print(f"[SIM] RX CONFIG SET: {data}")
            self.config.update(data)
            self.publish_config_state()
        elif topic == "zendock/alarms/set" and isinstance(data, dict):
            print(f"[SIM] RX ALARMS SET: {data}")
            act = str(data.get("action", "")).lower()
            if act == "set_global":
                self.alarms_enabled = bool(data.get("enabled", True))
            elif act == "add":
                self.alarms.append({
                    "id": self.next_alarm_id,
                    "hour": int(data.get("hour", 7)) % 24,
                    "minute": int(data.get("minute", 0)) % 60,
                    "enabled": bool(data.get("enabled", True)),
                    "one_shot": bool(data.get("one_shot", False)),
                    "is_sleep_alarm": bool(data.get("is_sleep_alarm", False)),
                })
                self.next_alarm_id += 1
            elif act == "toggle":
                aid = int(data.get("id", -1))
                for a in self.alarms:
                    if a["id"] == aid:
                        a["enabled"] = not a["enabled"]
            elif act in ("remove", "delete"):
                aid = int(data.get("id", -1))
                self.alarms = [a for a in self.alarms if a["id"] != aid]
            self.publish_alarms_state()
        elif topic == "zendock/wifi/set" and isinstance(data, dict):
            print(f"[SIM] RX WIFI SET: {data}")
            act = str(data.get("action", "")).lower()
            ssid = str(data.get("ssid", "")).strip()
            if act in ("add", "upsert", "set") and ssid:
                target = next((n for n in self.wifi_networks if n["ssid"] == ssid), None)
                if target is None:
                    target = {"ssid": ssid}
                    self.wifi_networks.append(target)
                if "mqtt_broker" in data:
                    b = str(data.get("mqtt_broker") or "").strip()
                    if b:
                        target["mqtt_broker"] = b
                    else:
                        target.pop("mqtt_broker", None)
                if "mqtt_port" in data:
                    ps = str(data.get("mqtt_port") if data.get("mqtt_port") is not None else "").strip()
                    if ps:
                        try:
                            p = int(ps)
                            if 1 <= p <= 65535:
                                target["mqtt_port"] = p
                        except ValueError:
                            pass
                    else:
                        target.pop("mqtt_port", None)
            elif act in ("remove", "delete") and ssid:
                self.wifi_networks = [n for n in self.wifi_networks if n["ssid"] != ssid]
            self.publish_wifi_list()


def run_once(host, port):
    sim = VirtualZenDockEsp32(host=host, port=port)
    sim.connect()
    sim.publish_telemetry(0)
    expected_ids = sim.send_demo_stats_batch(batch_id=1)

    t0 = time.time()
    while time.time() - t0 < 4.0:
        for topic, body in sim.client.poll_messages(timeout=0.15):
            sim.handle_incoming(topic, body)
        if sim.received_acks and sim.received_time_sync:
            break

    # Test deduplica: invia di nuovo lo stesso batch con batch_id=2 e verifica ACK
    sim.send_demo_stats_batch(batch_id=2)
    t1 = time.time()
    while time.time() - t1 < 3.0:
        for topic, body in sim.client.poll_messages(timeout=0.15):
            sim.handle_incoming(topic, body)
        if len(sim.received_acks) >= 2:
            break

    ok_time = len(sim.received_time_sync) >= 1
    ok_ack1 = len(sim.received_acks) >= 1 and set(sim.received_acks[0].get("acked_ids", [])) == set(expected_ids)
    ok_ack2 = len(sim.received_acks) >= 2 and set(sim.received_acks[1].get("acked_ids", [])) == set(expected_ids)

    print("\n=== RIEPILOGO TEST E2E MQTT ===")
    print(f"1. Time Sync ricevuto (retained): {'PASS' if ok_time else 'FAIL'}")
    print(f"2. Stats Batch 1 ACK ({len(expected_ids)} record): {'PASS' if ok_ack1 else 'FAIL'}")
    print(f"3. Stats Batch 2 (deduplica) ACK: {'PASS' if ok_ack2 else 'FAIL'}")

    sim.client.publish("zendock/status/lwt", "offline", qos=1, retain=True)
    time.sleep(0.1)
    sim.client.disconnect()
    if not (ok_time and ok_ack1 and ok_ack2):
        raise SystemExit(1)


def run_live(host, port, interval):
    sim = VirtualZenDockEsp32(host=host, port=port)
    sim.connect()
    sim.send_demo_stats_batch(batch_id=1)
    step = 0
    last_tel = 0.0
    print(f"[SIM] Modalita LIVE attiva (telemetria ogni {interval}s). Premi Ctrl+C per uscire.")
    try:
        while True:
            for topic, body in sim.client.poll_messages(timeout=0.2):
                sim.handle_incoming(topic, body)
            now = time.time()
            if now - last_tel >= interval:
                if sim.zen_state == "ACTIVE" and sim.zen_rem_s > 0:
                    sim.zen_rem_s = max(0, sim.zen_rem_s - int(interval))
                    if sim.zen_rem_s == 0:
                        sim.zen_state = "OVERTIME_WAIT"
                sim.publish_telemetry(step)
                step += 1
                last_tel = now
    except KeyboardInterrupt:
        print("\n[SIM] Disconnessione pulita...")
        sim.client.publish("zendock/status/lwt", "offline", qos=1, retain=True)
        sim.client.disconnect()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulatore MQTT ESP32 ZenDock")
    parser.add_argument("--host", default="127.0.0.1", help="Indirizzo broker EMQX (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=1883, help="Porta MQTT (default: 1883)")
    parser.add_argument("--live", action="store_true", help="Resta online e risponde ai comandi della dashboard")
    parser.add_argument("--once", action="store_true", help="Esegue test E2E + popolamento dati ed esce")
    parser.add_argument("--interval", type=float, default=3.0, help="Intervallo telemetria in secondi (--live)")
    args = parser.parse_args()

    if args.live:
        run_live(args.host, args.port, args.interval)
    else:
        run_once(args.host, args.port)
