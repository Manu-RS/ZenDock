import json
import os
import time


class StatsBuffer:

    DEFAULT_PATH = "stats_buffer.jsonl"
    MAX_RETENTION_SEC = 7 * 24 * 3600
    MAX_RECORDS = 1200

    TYPE_ZEN_SESSION = "zen_session"
    TYPE_ALARM_EVENT = "alarm_event"
    TYPE_SLEEP_SESSION = "sleep_session"
    TYPE_ENV_SAMPLE = "env_sample"
    VALID_TYPES = (TYPE_ZEN_SESSION, TYPE_ALARM_EVENT, TYPE_SLEEP_SESSION, TYPE_ENV_SAMPLE)

    def __init__(self, config_manager, path=DEFAULT_PATH, max_records=MAX_RECORDS):
        m = int(max_records)
        if m <= 0:
            raise ValueError("max_records")
        self._cfg = config_manager
        self._path = path
        self._max = m
        self._count = self._recount()

    def _replace(self, tmp):
        if hasattr(os, "replace"):
            os.replace(tmp, self._path)
        else:
            try:
                os.rename(tmp, self._path)
            except OSError:
                try:
                    os.remove(self._path)
                except OSError:
                    pass
                os.rename(tmp, self._path)
        if hasattr(os, "sync"):
            try:
                os.sync()
            except OSError:
                pass

    def _iter_valid(self):
        try:
            with open(self._path, "r") as fp:
                for line in fp:
                    t = line.strip()
                    if not t:
                        continue
                    try:
                        r = json.loads(t)
                        if isinstance(r, dict):
                            yield t, r
                    except ValueError:
                        pass
        except OSError:
            return

    def _recount(self):
        n = 0
        for _ in self._iter_valid():
            n += 1
        return n

    def _expired(self, rec, check_age, min_ts):
        ts = rec.get("ts")
        return check_age and isinstance(ts, (int, float)) and ts > self.MAX_RETENTION_SEC and ts < min_ts

    def append(self, record_type, payload, timestamp=None):
        if record_type not in self.VALID_TYPES or not isinstance(payload, dict):
            raise ValueError("record")
        rec = dict(payload)
        rec["id"] = self._cfg.next_stat_id()
        rec["type"] = record_type
        rec["ts"] = int(time.time()) if timestamp is None else int(timestamp)
        with open(self._path, "a") as fp:
            fp.write(json.dumps(rec) + "\n")
            fp.flush()
        self._count += 1
        if self._count > self._max:
            self.trim(now_ts=rec["ts"])
        return rec

    def peek_batch(self, max_items=10):
        lim = int(max_items)
        if lim <= 0:
            return []
        out = []
        for _, r in self._iter_valid():
            out.append(r)
            if len(out) >= lim:
                break
        return out

    def acknowledge(self, acked_ids):
        if not acked_ids:
            return 0
        acks = set()
        for x in acked_ids:
            try:
                acks.add(int(x))
            except (ValueError, TypeError):
                pass
        if not acks:
            return 0
        tmp = self._path + ".tmp"
        kept = removed = 0
        try:
            with open(tmp, "w") as dst:
                for txt, rec in self._iter_valid():
                    if rec.get("id") in acks:
                        removed += 1
                    else:
                        dst.write(txt + "\n")
                        kept += 1
                dst.flush()
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            return 0
        self._replace(tmp)
        self._count = kept
        return removed

    def trim(self, now_ts=None):
        ref = int(time.time()) if now_ts is None else int(now_ts)
        chk = ref > self.MAX_RETENTION_SEC
        min_ts = ref - self.MAX_RETENTION_SEC
        elig = total = 0
        for _, rec in self._iter_valid():
            total += 1
            if not self._expired(rec, chk, min_ts):
                elig += 1
        skip = max(0, elig - self._max)
        if skip == 0 and elig == total:
            self._count = elig
            return 0
        tmp = self._path + ".tmp"
        kept = skipped = 0
        try:
            with open(tmp, "w") as dst:
                for txt, rec in self._iter_valid():
                    if self._expired(rec, chk, min_ts):
                        continue
                    if skipped < skip:
                        skipped += 1
                        continue
                    dst.write(txt + "\n")
                    kept += 1
                dst.flush()
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            return 0
        self._replace(tmp)
        self._count = kept
        return total - kept

    def count(self):
        return self._count

    def flush(self):
        self._cfg.save_config()
        if hasattr(os, "sync"):
            try:
                os.sync()
            except OSError:
                pass
