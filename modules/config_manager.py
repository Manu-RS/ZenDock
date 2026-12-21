import json
import os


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
        self._cfg_p = config_path
        self._wifi_p = wifi_path
        self._clk_p = clock_state_path
        self._cfg = self._copy(self.DEFAULT_CONFIG)
        self._wifi = self._copy(self.DEFAULT_WIFI)
        self._clk = dict(self.DEFAULT_CLOCK_STATE)

    def _copy(self, d):
        out = {}
        for k, v in d.items():
            if isinstance(v, list):
                out[k] = [dict(x) if isinstance(x, dict) else x for x in v]
            else:
                out[k] = dict(v) if isinstance(v, dict) else v
        return out

    def _atomic_write_json(self, path, data):
        tmp = path + ".tmp"
        with open(tmp, "w") as fp:
            fp.write(json.dumps(data))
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

    def _load(self, path, defaults):
        res = self._copy(defaults)
        try:
            with open(path, "r") as fp:
                data = json.load(fp)
            if isinstance(data, dict):
                for k, v in data.items():
                    if k in res:
                        res[k] = v
        except (OSError, ValueError):
            pass
        return res

    def _validate(self, key, val):
        if key not in self.DEFAULT_CONFIG:
            raise KeyError(key)
        if key in self.CONFIG_RANGES:
            if isinstance(val, bool):
                raise ValueError(key)
            lo, hi = self.CONFIG_RANGES[key]
            v = int(val) if isinstance(self.DEFAULT_CONFIG[key], int) else float(val)
            if not (lo <= v <= hi):
                raise ValueError(key)
            return v
        if key == "buzzer_melody":
            m = str(val).strip().lower()
            if m not in self.ALLOWED_MELODIES:
                raise ValueError(key)
            return m
        if key == "ir_logic":
            m = str(val).strip().upper()
            if m not in self.ALLOWED_IR_LOGICS:
                raise ValueError(key)
            return m
        if key in self._BOOL_KEYS:
            return bool(val)
        if key in self._LIMITS:
            typ, lo, hi = self._LIMITS[key]
            v = typ(val)
            if v < lo or (hi is not None and v > hi):
                raise ValueError(key)
            return v
        if key == "alarms":
            if not isinstance(val, list):
                raise ValueError(key)
            return [dict(x) if isinstance(x, dict) else x for x in val]
        return val

    @staticmethod
    def _parse_port(val):
        if val is None or isinstance(val, bool):
            return None
        s = str(val).strip()
        if not s:
            return None
        p = int(s)
        if not (1 <= p <= 65535):
            raise ValueError("mqtt_port")
        return p

    def _clean_net(self, entry, strict_port=False):
        if not isinstance(entry, dict) or not entry.get("ssid"):
            return None
        ssid = str(entry["ssid"]).strip()
        if not ssid:
            return None
        out = {"ssid": ssid, "password": str(entry.get("password", ""))}
        b = entry.get("mqtt_broker")
        if b is not None:
            bs = str(b).strip()
            if bs:
                out["mqtt_broker"] = bs
        if "mqtt_port" in entry:
            try:
                p = self._parse_port(entry.get("mqtt_port"))
                if p is not None:
                    out["mqtt_port"] = p
            except (ValueError, TypeError):
                if strict_port:
                    raise ValueError("mqtt_port")
        return out

    def load_all(self):
        raw = self._load(self._cfg_p, self.DEFAULT_CONFIG)
        self._cfg = self._copy(self.DEFAULT_CONFIG)
        for k, v in raw.items():
            try:
                self._cfg[k] = self._validate(k, v)
            except (KeyError, ValueError, TypeError):
                pass

        rw = self._load(self._wifi_p, self.DEFAULT_WIFI)
        self._wifi = self._copy(self.DEFAULT_WIFI)
        if isinstance(rw.get("networks"), list):
            nets = []
            for e in rw["networks"]:
                cn = self._clean_net(e, strict_port=False)
                if cn is not None:
                    nets.append(cn)
            self._wifi["networks"] = nets
        for f in ("mqtt_broker", "mqtt_user", "mqtt_pass", "client_id"):
            if rw.get(f) is not None:
                self._wifi[f] = str(rw[f])
        try:
            p = self._parse_port(rw.get("mqtt_port", 1883))
            if p is not None:
                self._wifi["mqtt_port"] = p
        except (ValueError, TypeError):
            pass

        rc = self._load(self._clk_p, self.DEFAULT_CLOCK_STATE)
        try:
            mm = int(rc.get("mechanical_minutes", 0)) % 720
        except (ValueError, TypeError):
            mm = 0
        try:
            sr = float(rc.get("step_remainder", 0.0))
        except (ValueError, TypeError):
            sr = 0.0
        self._clk = {"mechanical_minutes": mm, "step_remainder": sr}
        return True

    def get(self, key, default=None):
        v = self._cfg.get(key, default)
        if isinstance(v, list):
            return [dict(x) if isinstance(x, dict) else x for x in v]
        return v

    def set(self, key, value, save=True):
        v = self._validate(key, value)
        self._cfg[key] = v
        if save:
            self.save_config()
        return v

    def update_config(self, patch, strict=False):
        if not isinstance(patch, dict):
            raise ValueError("patch")
        applied = {}
        for k, v in patch.items():
            if k not in self.DEFAULT_CONFIG:
                if strict:
                    raise KeyError(k)
                continue
            try:
                applied[k] = self._validate(k, v)
            except (ValueError, TypeError):
                if strict:
                    raise
        if applied:
            self._cfg.update(applied)
            self.save_config()
        return applied

    def save_config(self):
        self._atomic_write_json(self._cfg_p, self._cfg)

    def get_config_dict(self):
        return self._copy(self._cfg)

    def get_wifi_config(self):
        return self._copy(self._wifi)

    def get_mqtt_target(self, ssid=None):
        broker = self._wifi["mqtt_broker"]
        port = self._wifi["mqtt_port"]
        if ssid:
            for n in self._wifi["networks"]:
                if n.get("ssid") == ssid:
                    if n.get("mqtt_broker"):
                        broker = n["mqtt_broker"]
                    if n.get("mqtt_port") is not None:
                        port = n["mqtt_port"]
                    break
        return broker, int(port)

    def update_wifi_config(self, wifi_patch):
        if not isinstance(wifi_patch, dict):
            raise ValueError("wifi_patch")
        ch = False
        act = wifi_patch.get("action")
        per_net_act = False
        if act is not None:
            act = str(act).strip().lower()
            ssid = str(wifi_patch.get("ssid", "")).strip()
            if act in ("add", "upsert", "set") and ssid:
                per_net_act = True
                target = None
                for n in self._wifi["networks"]:
                    if n["ssid"] == ssid:
                        target = n
                        break
                if target is None:
                    target = {"ssid": ssid, "password": str(wifi_patch.get("password", ""))}
                    self._wifi["networks"].append(target)
                elif "password" in wifi_patch and wifi_patch["password"] is not None:
                    target["password"] = str(wifi_patch["password"])
                if "mqtt_broker" in wifi_patch:
                    bs = str(wifi_patch["mqtt_broker"]).strip() if wifi_patch["mqtt_broker"] is not None else ""
                    if bs:
                        target["mqtt_broker"] = bs
                    else:
                        target.pop("mqtt_broker", None)
                if "mqtt_port" in wifi_patch:
                    p = self._parse_port(wifi_patch["mqtt_port"])
                    if p is not None:
                        target["mqtt_port"] = p
                    else:
                        target.pop("mqtt_port", None)
                ch = True
            elif act in ("remove", "delete") and ssid:
                nets = [n for n in self._wifi["networks"] if n["ssid"] != ssid]
                if len(nets) != len(self._wifi["networks"]):
                    self._wifi["networks"] = nets
                    ch = True

        if isinstance(wifi_patch.get("networks"), list):
            cleaned, seen = [], set()
            for e in wifi_patch["networks"]:
                cn = self._clean_net(e, strict_port=True)
                if cn is not None and cn["ssid"] not in seen:
                    seen.add(cn["ssid"])
                    cleaned.append(cn)
            self._wifi["networks"] = cleaned
            ch = True

        global_fields = ("mqtt_user", "mqtt_pass", "client_id") if per_net_act else ("mqtt_broker", "mqtt_user", "mqtt_pass", "client_id")
        for f in global_fields:
            if f in wifi_patch and wifi_patch[f] is not None:
                self._wifi[f] = str(wifi_patch[f]) if f == "mqtt_pass" else str(wifi_patch[f]).strip()
                ch = True

        if not per_net_act and wifi_patch.get("mqtt_port") is not None:
            p = self._parse_port(wifi_patch["mqtt_port"])
            if p is None:
                raise ValueError("mqtt_port")
            self._wifi["mqtt_port"] = p
            ch = True

        if ch:
            self._atomic_write_json(self._wifi_p, self._wifi)
        return self.get_public_wifi_info()

    def get_public_wifi_info(self):
        nets = []
        for n in self._wifi["networks"]:
            item = {"ssid": n["ssid"]}
            if n.get("mqtt_broker"):
                item["mqtt_broker"] = n["mqtt_broker"]
            if n.get("mqtt_port") is not None:
                item["mqtt_port"] = n["mqtt_port"]
            nets.append(item)
        return {
            "ssids": [n["ssid"] for n in self._wifi["networks"]],
            "networks": nets,
            "mqtt_broker": self._wifi["mqtt_broker"],
            "mqtt_port": self._wifi["mqtt_port"],
            "client_id": self._wifi["client_id"],
        }

    def get_clock_state(self):
        return dict(self._clk)

    def save_clock_state(self, mechanical_minutes, step_remainder=0.0):
        self._clk = {
            "mechanical_minutes": int(mechanical_minutes) % 720,
            "step_remainder": float(step_remainder),
        }
        self._atomic_write_json(self._clk_p, self._clk)

    def next_stat_id(self):
        nid = int(self._cfg.get("last_stat_id", 0)) + 1
        self._cfg["last_stat_id"] = nid
        self.save_config()
        return nid
