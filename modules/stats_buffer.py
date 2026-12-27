import json
import os
import time


# Buffer persistente su flash (formato JSONL) per eventi e campioni in attesa di sync MQTT
class StatsBuffer:

    DEFAULT_PATH = "stats_buffer.jsonl"
    MAX_RETENTION_SEC = 7 * 24 * 3600
    # 7 giorni di env_sample (ogni 15m = 672) + ~328 eventi zen/sveglia/sonno
    MAX_RECORDS = 1000

    TYPE_ZEN_SESSION = "zen_session"
    TYPE_ALARM_EVENT = "alarm_event"
    TYPE_SLEEP_SESSION = "sleep_session"
    TYPE_ENV_SAMPLE = "env_sample"
    VALID_TYPES = (TYPE_ZEN_SESSION, TYPE_ALARM_EVENT, TYPE_SLEEP_SESSION, TYPE_ENV_SAMPLE)

    def __init__(self, config_manager, path=DEFAULT_PATH, max_records=MAX_RECORDS):
        limit = int(max_records)
        if limit <= 0:
            raise ValueError("max_records")
        self._config = config_manager
        self._path = path
        self._max_records = limit
        self._count = self._recount()

    # Sostituisce il file principale con il file temporaneo in modo atomico
    def _replace(self, tmp_path):
        if hasattr(os, "replace"):
            os.replace(tmp_path, self._path)
        else:
            try:
                os.rename(tmp_path, self._path)
            except OSError:
                try:
                    os.remove(self._path)
                except OSError:
                    pass
                os.rename(tmp_path, self._path)
        if hasattr(os, "sync"):
            try:
                os.sync()
            except OSError:
                pass

    # Genera (riga_raw, dict) leggendo il file una riga alla volta
    def _iter_valid(self):
        try:
            with open(self._path, "r") as fp:
                for line in fp:
                    raw_line = line.strip()
                    if not raw_line:
                        continue
                    try:
                        record = json.loads(raw_line)
                        if isinstance(record, dict):
                            yield raw_line, record
                    except ValueError:
                        pass
        except OSError:
            return

    def _recount(self):
        total = 0
        for _ in self._iter_valid():
            total += 1
        return total

    def _expired(self, record, check_age, min_ts):
        ts = record.get("ts")
        return check_age and isinstance(ts, (int, float)) and ts > self.MAX_RETENTION_SEC and ts < min_ts

    # Accoda un nuovo record su flash e applica il taglio se si supera MAX_RECORDS
    def append(self, record_type, payload, timestamp=None):
        if record_type not in self.VALID_TYPES or not isinstance(payload, dict):
            raise ValueError("record")
        record = dict(payload)
        record["id"] = self._config.next_stat_id()
        record["type"] = record_type
        record["ts"] = int(time.time()) if timestamp is None else int(timestamp)
        with open(self._path, "a") as fp:
            fp.write(json.dumps(record) + "\n")
            fp.flush()
        self._count += 1
        if self._count > self._max_records:
            self.trim(now_ts=record["ts"])
        return record

    # Legge i primi max_items record dal buffer senza rimuoverli
    def peek_batch(self, max_items=10):
        limit = int(max_items)
        if limit <= 0:
            return []
        batch = []
        for _, record in self._iter_valid():
            batch.append(record)
            if len(batch) >= limit:
                break
        return batch

    # Rimuove dal file i record confermati dal server (ack MQTT)
    def acknowledge(self, acked_ids):
        if not acked_ids:
            return 0
        acked_set = set()
        for raw_id in acked_ids:
            try:
                acked_set.add(int(raw_id))
            except (ValueError, TypeError):
                pass
        if not acked_set:
            return 0
        tmp_path = self._path + ".tmp"
        kept = 0
        removed = 0
        try:
            with open(tmp_path, "w") as dst:
                for raw_line, record in self._iter_valid():
                    if record.get("id") in acked_set:
                        removed += 1
                    else:
                        dst.write(raw_line + "\n")
                        kept += 1
                dst.flush()
        except OSError:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            return 0
        self._replace(tmp_path)
        self._count = kept
        return removed

    # Elimina i record scaduti (> 7 giorni) e quelli piu vecchi oltre il limite max_records
    def trim(self, now_ts=None):
        ref_ts = int(time.time()) if now_ts is None else int(now_ts)
        check_age = ref_ts > self.MAX_RETENTION_SEC
        min_ts = ref_ts - self.MAX_RETENTION_SEC
        eligible = 0
        total = 0
        for _, record in self._iter_valid():
            total += 1
            if not self._expired(record, check_age, min_ts):
                eligible += 1
        to_skip = max(0, eligible - self._max_records)
        if to_skip == 0 and eligible == total:
            self._count = eligible
            return 0
        tmp_path = self._path + ".tmp"
        kept = 0
        skipped = 0
        try:
            with open(tmp_path, "w") as dst:
                for raw_line, record in self._iter_valid():
                    if self._expired(record, check_age, min_ts):
                        continue
                    if skipped < to_skip:
                        skipped += 1
                        continue
                    dst.write(raw_line + "\n")
                    kept += 1
                dst.flush()
        except OSError:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            return 0
        self._replace(tmp_path)
        self._count = kept
        return total - kept

    def count(self):
        return self._count

    # Forza il salvataggio della configurazione (incluso last_stat_id) e sync su flash
    def flush(self):
        self._config.save_config()
        if hasattr(os, "sync"):
            try:
                os.sync()
            except OSError:
                pass
