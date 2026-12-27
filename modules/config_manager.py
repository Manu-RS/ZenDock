import json
import os


# Gestore persistente su flash per configurazione app, reti Wi-Fi/MQTT e stato lancette
class ConfigManager:

    CONFIG_PATH = "config.json"
    WIFI_PATH = "wifi.json"
    CLOCK_STATE_PATH = "clock_state.json"

    DEFAULT_CONFIG = {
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
        "alarms_enabled": True,
        "alarms": [],
        "last_stat_id": 0,
    }

    CONFIG_RANGES = {
        "lux_night_threshold": (10.0, 50.0),
        "hand_distance_cm": (5.0, 20.0),
        "buzzer_freq_hz": (600, 2400),
        "oled_sleep_sec": (60, 300),
    }

    ALLOWED_MELODIES = ("classic", "chime", "arpeggio", "urgent", "zen")
    ALLOWED_IR_LOGICS = ("AND", "OR")

    _LIMITS = {
        "door_closed_deg": (int, 0, 180),
        "door_open_deg": (int, 0, 180),
        "door_confirm_ms": (int, 0, None),
        "buzzer_duty": (int, 0, 1023),
        "lux_hysteresis": (float, 0.0, None),
        "shake_threshold_g": (float, 0.01, None),
        "tamper_threshold_g": (float, 0.01, None),
        "zen_default_min": (int, 1, None),
        "env_sample_min": (int, 1, None),
        "last_stat_id": (int, 0, None),
    }
    _BOOL_KEYS = ("ir_active_low", "hall_active_low", "tamper_enabled", "alarms_enabled")

    DEFAULT_WIFI = {
        "networks": [],
        "mqtt_broker": "192.168.137.1",
        "mqtt_port": 1883,
        "mqtt_user": "",
        "mqtt_pass": "",
        "client_id": "zendock-esp32",
    }

    DEFAULT_CLOCK_STATE = {"mechanical_minutes": 0, "step_remainder": 0.0}

    def __init__(self, config_path=CONFIG_PATH, wifi_path=WIFI_PATH, clock_state_path=CLOCK_STATE_PATH):
        self._cfg_path = config_path
        self._wifi_path = wifi_path
        self._clk_path = clock_state_path
        self._config = self._copy(self.DEFAULT_CONFIG)
        self._wifi = self._copy(self.DEFAULT_WIFI)
        self._clock_state = dict(self.DEFAULT_CLOCK_STATE)

    # Copia profonda superficiale per dizionari/liste di configurazione (evita mutazioni condivise)
    def _copy(self, data):
        out = {}
        for key, val in data.items():
            if isinstance(val, list):
                out[key] = [dict(item) if isinstance(item, dict) else item for item in val]
            else:
                out[key] = dict(val) if isinstance(val, dict) else val
        return out

    # Scrive un JSON su file temporaneo e lo sostituisce in modo atomico su flash
    def _atomic_write_json(self, path, data):
        tmp = path + ".tmp"
        with open(tmp, "w") as fp:
            json.dump(data, fp)
            fp.flush()
        if hasattr(os, "replace"):
            os.replace(tmp, path)
        else:
            try:
                os.rename(tmp, path)
            except OSError:
                try:
                    os.remove(path)
                except OSError:
                    pass
                os.rename(tmp, path)
        if hasattr(os, "sync"):
            try:
                os.sync()
            except OSError:
                pass

    def _load(self, path):
        try:
            with open(path, "r") as fp:
                data = json.load(fp)
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            pass
        return {}

    # Valida tipo, range e valori ammessi per una singola chiave di configurazione
    def _validate(self, key, val):
        if key not in self.DEFAULT_CONFIG:
            raise KeyError(key)
        if key in self.CONFIG_RANGES:
            if isinstance(val, bool):
                raise ValueError(key)
            lo, hi = self.CONFIG_RANGES[key]
            num = int(val) if isinstance(self.DEFAULT_CONFIG[key], int) else float(val)
            if not (lo <= num <= hi):
                raise ValueError(key)
            return num
        if key == "buzzer_melody":
            melody = str(val).strip().lower()
            if melody not in self.ALLOWED_MELODIES:
                raise ValueError(key)
            return melody
        if key == "ir_logic":
            logic = str(val).strip().upper()
            if logic not in self.ALLOWED_IR_LOGICS:
                raise ValueError(key)
            return logic
        if key in self._BOOL_KEYS:
            return bool(val)
        if key in self._LIMITS:
            typ, lo, hi = self._LIMITS[key]
            num = typ(val)
            if num < lo or (hi is not None and num > hi):
                raise ValueError(key)
            return num
        if key == "alarms":
            if not isinstance(val, list):
                raise ValueError(key)
            return [dict(item) if isinstance(item, dict) else item for item in val]
        return val

    @staticmethod
    def _parse_port(val):
        if val is None or isinstance(val, bool):
            return None
        port_str = str(val).strip()
        if not port_str:
            return None
        port = int(port_str)
        if not (1 <= port <= 65535):
            raise ValueError("mqtt_port")
        return port

    def _clean_net(self, entry, strict_port=False):
        if not isinstance(entry, dict) or not entry.get("ssid"):
            return None
        ssid = str(entry["ssid"]).strip()
        if not ssid:
            return None
        out = {"ssid": ssid, "password": str(entry.get("password", ""))}
        raw_broker = entry.get("mqtt_broker")
        if raw_broker is not None:
            broker_str = str(raw_broker).strip()
            if broker_str:
                out["mqtt_broker"] = broker_str
        if "mqtt_port" in entry:
            try:
                port = self._parse_port(entry.get("mqtt_port"))
                if port is not None:
                    out["mqtt_port"] = port
            except (ValueError, TypeError):
                if strict_port:
                    raise ValueError("mqtt_port")
        return out

    # Carica da flash config.json, wifi.json e clock_state.json facendo fallback sui default
    def load_all(self):
        raw_cfg = self._load(self._cfg_path)
        self._config = self._copy(self.DEFAULT_CONFIG)
        for key, val in raw_cfg.items():
            try:
                self._config[key] = self._validate(key, val)
            except (KeyError, ValueError, TypeError):
                pass

        raw_wifi = self._load(self._wifi_path)
        self._wifi = self._copy(self.DEFAULT_WIFI)
        if isinstance(raw_wifi.get("networks"), list):
            nets = []
            for entry in raw_wifi["networks"]:
                cleaned = self._clean_net(entry, strict_port=False)
                if cleaned is not None:
                    nets.append(cleaned)
            self._wifi["networks"] = nets
        for field in ("mqtt_broker", "mqtt_user", "mqtt_pass", "client_id"):
            if raw_wifi.get(field) is not None:
                self._wifi[field] = str(raw_wifi[field])
        try:
            port = self._parse_port(raw_wifi.get("mqtt_port", 1883))
            if port is not None:
                self._wifi["mqtt_port"] = port
        except (ValueError, TypeError):
            pass

        raw_clk = self._load(self._clk_path)
        try:
            mech_min = int(raw_clk.get("mechanical_minutes", 0)) % 720
        except (ValueError, TypeError):
            mech_min = 0
        try:
            step_rem = float(raw_clk.get("step_remainder", 0.0))
        except (ValueError, TypeError):
            step_rem = 0.0
        self._clock_state = {"mechanical_minutes": mech_min, "step_remainder": step_rem}
        return True

    def get(self, key, default=None):
        val = self._config.get(key, default)
        if isinstance(val, list):
            return [dict(item) if isinstance(item, dict) else item for item in val]
        return val

    def set(self, key, value, save=True):
        validated = self._validate(key, value)
        self._config[key] = validated
        if save:
            self.save_config()
        return validated

    # Applica un dizionario parziale di modifiche e salva su flash se almeno un valore cambia
    def update_config(self, patch, strict=False):
        if not isinstance(patch, dict):
            raise ValueError("patch")
        applied = {}
        for key, val in patch.items():
            if key not in self.DEFAULT_CONFIG:
                if strict:
                    raise KeyError(key)
                continue
            try:
                applied[key] = self._validate(key, val)
            except (ValueError, TypeError):
                if strict:
                    raise
        if applied:
            self._config.update(applied)
            self.save_config()
        return applied

    def save_config(self):
        self._atomic_write_json(self._cfg_path, self._config)

    def get_config_dict(self):
        return self._copy(self._config)

    def get_wifi_config(self):
        return self._copy(self._wifi)

    # Restituisce (broker, porta) usando l'eventuale override associato all'SSID attivo
    def get_mqtt_target(self, ssid=None):
        broker = self._wifi["mqtt_broker"]
        port = self._wifi["mqtt_port"]
        if ssid:
            for net in self._wifi["networks"]:
                if net.get("ssid") == ssid:
                    if net.get("mqtt_broker"):
                        broker = net["mqtt_broker"]
                    if net.get("mqtt_port") is not None:
                        port = net["mqtt_port"]
                    break
        return broker, int(port)

    # Aggiorna reti Wi-Fi e parametri broker MQTT salvando su wifi.json
    def update_wifi_config(self, wifi_patch):
        if not isinstance(wifi_patch, dict):
            raise ValueError("wifi_patch")
        changed = False
        act = wifi_patch.get("action")
        per_net_act = False
        if act is not None:
            act = str(act).strip().lower()
            ssid = str(wifi_patch.get("ssid", "")).strip()
            if act in ("add", "upsert", "set") and ssid:
                per_net_act = True
                target = None
                for net in self._wifi["networks"]:
                    if net["ssid"] == ssid:
                        target = net
                        break
                if target is None:
                    target = {"ssid": ssid, "password": str(wifi_patch.get("password", ""))}
                    self._wifi["networks"].append(target)
                elif "password" in wifi_patch and wifi_patch["password"] is not None:
                    target["password"] = str(wifi_patch["password"])
                if "mqtt_broker" in wifi_patch:
                    broker_str = str(wifi_patch["mqtt_broker"]).strip() if wifi_patch["mqtt_broker"] is not None else ""
                    if broker_str:
                        target["mqtt_broker"] = broker_str
                    else:
                        target.pop("mqtt_broker", None)
                if "mqtt_port" in wifi_patch:
                    port = self._parse_port(wifi_patch["mqtt_port"])
                    if port is not None:
                        target["mqtt_port"] = port
                    else:
                        target.pop("mqtt_port", None)
                changed = True
            elif act in ("remove", "delete") and ssid:
                nets = [net for net in self._wifi["networks"] if net["ssid"] != ssid]
                if len(nets) != len(self._wifi["networks"]):
                    self._wifi["networks"] = nets
                    changed = True

        if isinstance(wifi_patch.get("networks"), list):
            cleaned = []
            seen = set()
            for entry in wifi_patch["networks"]:
                net = self._clean_net(entry, strict_port=True)
                if net is not None and net["ssid"] not in seen:
                    seen.add(net["ssid"])
                    cleaned.append(net)
            self._wifi["networks"] = cleaned
            changed = True

        global_fields = ("mqtt_user", "mqtt_pass", "client_id") if per_net_act else ("mqtt_broker", "mqtt_user", "mqtt_pass", "client_id")
        for field in global_fields:
            if field in wifi_patch and wifi_patch[field] is not None:
                self._wifi[field] = str(wifi_patch[field]) if field == "mqtt_pass" else str(wifi_patch[field]).strip()
                changed = True

        if not per_net_act and wifi_patch.get("mqtt_port") is not None:
            port = self._parse_port(wifi_patch["mqtt_port"])
            if port is None:
                raise ValueError("mqtt_port")
            self._wifi["mqtt_port"] = port
            changed = True

        if changed:
            self._atomic_write_json(self._wifi_path, self._wifi)
        return self.get_public_wifi_info()

    # Restituisce le info Wi-Fi senza esporre le password su MQTT
    def get_public_wifi_info(self):
        nets = []
        for net in self._wifi["networks"]:
            item = {"ssid": net["ssid"]}
            if net.get("mqtt_broker"):
                item["mqtt_broker"] = net["mqtt_broker"]
            if net.get("mqtt_port") is not None:
                item["mqtt_port"] = net["mqtt_port"]
            nets.append(item)
        return {
            "ssids": [net["ssid"] for net in self._wifi["networks"]],
            "networks": nets,
            "mqtt_broker": self._wifi["mqtt_broker"],
            "mqtt_port": self._wifi["mqtt_port"],
            "client_id": self._wifi["client_id"],
        }

    def get_clock_state(self):
        return dict(self._clock_state)

    def save_clock_state(self, mechanical_minutes, step_remainder=0.0):
        self._clock_state = {
            "mechanical_minutes": int(mechanical_minutes) % 720,
            "step_remainder": float(step_remainder),
        }
        self._atomic_write_json(self._clk_path, self._clock_state)

    def next_stat_id(self):
        next_id = int(self._config.get("last_stat_id", 0)) + 1
        self._config["last_stat_id"] = next_id
        self.save_config()
        return next_id
