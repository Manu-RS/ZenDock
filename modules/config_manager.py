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
            self._wifi["networks"] = [
                {"ssid": str(e["ssid"]), "password": str(e.get("password", ""))}
                for e in rw["networks"] if isinstance(e, dict) and e.get("ssid")
            ]
        for f in ("mqtt_broker", "mqtt_user", "mqtt_pass", "client_id"):
            if rw.get(f) is not None:
                self._wifi[f] = str(rw[f])
        try:
            p = int(rw.get("mqtt_port", 1883))
            if 1 <= p <= 65535:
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

    def update_wifi_config(self, wifi_patch):
        if not isinstance(wifi_patch, dict):
            raise ValueError("wifi_patch")
        ch = False
        act = wifi_patch.get("action")
        if act is not None:
            act = str(act).strip().lower()
            ssid = str(wifi_patch.get("ssid", "")).strip()
            if act in ("add", "upsert", "set") and ssid:
                pw = str(wifi_patch.get("password", ""))
                for n in self._wifi["networks"]:
                    if n["ssid"] == ssid:
                        n["password"] = pw
                        break
                else:
                    self._wifi["networks"].append({"ssid": ssid, "password": pw})
                ch = True
            elif act in ("remove", "delete") and ssid:
                nets = [n for n in self._wifi["networks"] if n["ssid"] != ssid]
                if len(nets) != len(self._wifi["networks"]):
                    self._wifi["networks"] = nets
                    ch = True

        if isinstance(wifi_patch.get("networks"), list):
            cleaned, seen = [], set()
            for e in wifi_patch["networks"]:
                if isinstance(e, dict) and e.get("ssid"):
                    s = str(e["ssid"]).strip()
                    if s and s not in seen:
                        seen.add(s)
                        cleaned.append({"ssid": s, "password": str(e.get("password", ""))})
            self._wifi["networks"] = cleaned
            ch = True

        for f in ("mqtt_broker", "mqtt_user", "mqtt_pass", "client_id"):
            if f in wifi_patch and wifi_patch[f] is not None:
                self._wifi[f] = str(wifi_patch[f]) if f == "mqtt_pass" else str(wifi_patch[f]).strip()
                ch = True

        if wifi_patch.get("mqtt_port") is not None:
            p = int(wifi_patch["mqtt_port"])
            if not (1 <= p <= 65535):
                raise ValueError("mqtt_port")
            self._wifi["mqtt_port"] = p
            ch = True

        if ch:
            self._atomic_write_json(self._wifi_p, self._wifi)
        return self.get_public_wifi_info()

    def get_public_wifi_info(self):
        return {
            "ssids": [n["ssid"] for n in self._wifi["networks"]],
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
