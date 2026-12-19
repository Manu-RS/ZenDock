import time
from tools.non_blocking_timer import NonBlockingTimer


class AlarmController:

    STATE_IDLE = "IDLE"
    STATE_RINGING = "RINGING"
    BLINK_INTERVAL_MS = 400

    def __init__(self, clock_sync, mpu6050, buzzer, led_manager, config_manager, stats_buffer):
        self._clk = clock_sync
        self._mpu = mpu6050
        self._buz = buzzer
        self._lm = led_manager
        self._cfg = config_manager
        self._buf = stats_buffer

        self._st = self.STATE_IDLE
        self._alarms = []
        self._next_id = 1
        self._enabled = True
        self._active = None
        self._ring_ts = 0
        self._ring_ms = 0
        self._last_hm = None
        self._blk_t = NonBlockingTimer(self.BLINK_INTERVAL_MS, periodic=True)
        self._blk_ph = False
        self._dirty = False
        self._on_sleep_done = None

    def set_sleep_alarm_finished_callback(self, callback):
        self._on_sleep_done = callback

    def _save(self):
        self._alarms.sort(key=lambda a: (a["hour"], a["minute"], a["id"]))
        self._cfg.set("alarms_enabled", self._enabled, save=False)
        self._cfg.set("alarms", self._alarms, save=True)
        self._dirty = True

    def _norm(self, raw):
        if not isinstance(raw, dict):
            return None
        try:
            h = int(raw.get("hour", raw.get("h", 0)))
            m = int(raw.get("minute", raw.get("m", 0)))
        except (ValueError, TypeError):
            return None
        if not (0 <= h < 24 and 0 <= m < 60):
            return None
        aid = raw.get("id")
        if aid is None:
            aid = self._next_id
            self._next_id += 1
        else:
            aid = int(aid)
            if aid >= self._next_id:
                self._next_id = aid + 1
        return {
            "id": aid, "hour": h, "minute": m,
            "enabled": bool(raw.get("enabled", True)),
            "one_shot": bool(raw.get("one_shot", False)),
            "is_sleep_alarm": bool(raw.get("is_sleep_alarm", False)),
        }

    def _start_ring(self, alarm):
        self._st = self.STATE_RINGING
        self._active = dict(alarm)
        self._ring_ts = self._clk.get_epoch() if self._clk else int(time.time())
        self._ring_ms = time.ticks_ms()
        self._blk_ph = True
        self._blk_t.start()
        if self._mpu:
            self._mpu.reset_events()
        if self._lm:
            self._lm.set_alarm_ringing(True)
        if self._buz:
            self._buz.play_melody(self._cfg.get("buzzer_melody", "classic"), loop=True)

    def load_alarms(self):
        self._enabled = bool(self._cfg.get("alarms_enabled", True))
        self._alarms = []
        self._next_id = 1
        for item in self._cfg.get("alarms", []):
            n = self._norm(item)
            if n:
                self._alarms.append(n)
        self._alarms.sort(key=lambda a: (a["hour"], a["minute"], a["id"]))
        return self.get_alarms()

    def get_alarms(self):
        return [dict(a) for a in self._alarms]

    def is_global_enabled(self):
        return self._enabled

    def upsert_alarm(self, hour, minute, enabled=True, alarm_id=None, one_shot=False, is_sleep_alarm=False):
        h, m = int(hour), int(minute)
        if not (0 <= h < 24 and 0 <= m < 60):
            raise ValueError("time")
        if alarm_id is not None:
            aid = int(alarm_id)
            for a in self._alarms:
                if a["id"] == aid:
                    a.update(hour=h, minute=m, enabled=bool(enabled), one_shot=bool(one_shot), is_sleep_alarm=bool(is_sleep_alarm))
                    self._save()
                    return aid
        aid = self._next_id if alarm_id is None else int(alarm_id)
        if aid >= self._next_id:
            self._next_id = aid + 1
        self._alarms.append({
            "id": aid, "hour": h, "minute": m,
            "enabled": bool(enabled), "one_shot": bool(one_shot), "is_sleep_alarm": bool(is_sleep_alarm),
        })
        self._save()
        return aid

    def remove_alarm(self, alarm_id):
        aid = int(alarm_id)
        new_l = [a for a in self._alarms if a["id"] != aid]
        if len(new_l) != len(self._alarms):
            self._alarms = new_l
            self._save()
            return True
        return False

    def toggle_alarm(self, alarm_id, enabled=None):
        aid = int(alarm_id)
        for a in self._alarms:
            if a["id"] == aid:
                a["enabled"] = (not a["enabled"]) if enabled is None else bool(enabled)
                self._save()
                return a["enabled"]
        return None

    def set_global_enabled(self, enabled):
        self._enabled = bool(enabled)
        if not self._enabled and self.is_ringing():
            self.stop_ringing("disabled")
        self._save()

    def sync_from_remote(self, payload):
        if isinstance(payload, list):
            self._alarms = [n for n in (self._norm(x) for x in payload) if n]
            self._save()
            return True
        if not isinstance(payload, dict):
            return False
        act = payload.get("action")
        if act is not None:
            act = str(act).strip().lower()
            if act in ("add", "upsert", "set"):
                self.upsert_alarm(
                    payload.get("hour", payload.get("h", 0)),
                    payload.get("minute", payload.get("m", 0)),
                    payload.get("enabled", True), payload.get("id"),
                    payload.get("one_shot", False), payload.get("is_sleep_alarm", False),
                )
                return True
            if act in ("remove", "delete") and "id" in payload:
                return self.remove_alarm(payload["id"])
            if act == "toggle" and "id" in payload:
                return self.toggle_alarm(payload["id"], payload.get("enabled")) is not None
            if act == "set_global" and "enabled" in payload:
                self.set_global_enabled(payload["enabled"])
                return True
        ch = False
        if "enabled" in payload or "alarms_enabled" in payload:
            self._enabled = bool(payload.get("enabled", payload.get("alarms_enabled")))
            ch = True
        if isinstance(payload.get("alarms"), list):
            self._alarms = [n for n in (self._norm(x) for x in payload["alarms"]) if n]
            ch = True
        if ch:
            self._save()
        return ch

    def get_sync_payload(self):
        return {"enabled": self._enabled, "ringing": self.is_ringing(), "alarms": self.get_alarms()}

    def consume_sync_dirty(self):
        d = self._dirty
        self._dirty = False
        return d

    def get_active_alarm_count(self):
        return sum(1 for a in self._alarms if a["enabled"]) if self._enabled else 0

    def has_active_alarm(self):
        return self.get_active_alarm_count() > 0

    def is_ringing(self):
        return self._st == self.STATE_RINGING

    def get_oled_blink_phase(self):
        return self._blk_ph

    def stop_ringing(self, stop_method="shake"):
        if not self.is_ringing():
            return False
        alarm = self._active
        self._st = self.STATE_IDLE
        self._active = None
        self._blk_t.stop()
        self._blk_ph = False
        if self._buz:
            self._buz.stop()
        if self._lm:
            self._lm.set_alarm_ringing(False)
        if self._mpu:
            self._mpu.reset_events()
        now = self._clk.get_epoch() if self._clk else int(time.time())
        if self._buf and alarm:
            self._buf.append(self._buf.TYPE_ALARM_EVENT, {
                "alarm_id": alarm["id"],
                "scheduled_ts": self._ring_ts,
                "stopped_ts": now,
                "ring_duration_s": max(0, time.ticks_diff(time.ticks_ms(), self._ring_ms) // 1000),
                "stop_method": str(stop_method),
            }, timestamp=now)
        if alarm:
            if alarm.get("is_sleep_alarm"):
                self.remove_alarm(alarm["id"])
                if callable(self._on_sleep_done):
                    self._on_sleep_done()
            elif alarm.get("one_shot"):
                self.toggle_alarm(alarm["id"], False)
        self._dirty = True
        return True

    def update(self):
        if self._st == self.STATE_RINGING:
            if self._blk_t.is_expired():
                self._blk_ph = not self._blk_ph
            if self._mpu and self._mpu.is_shaken():
                self.stop_ringing("shake")
            return self._st
        if not self._enabled or not self._clk or not self._clk.is_logical_valid():
            return self._st
        hm = self._clk.get_logical_time()
        if hm != self._last_hm:
            matched = None
            for a in self._alarms:
                if a["enabled"] and a["hour"] == hm[0] and a["minute"] == hm[1]:
                    matched = a
                    if a.get("is_sleep_alarm"):
                        break
            if matched:
                self._last_hm = hm
                self._start_ring(matched)
        return self._st
