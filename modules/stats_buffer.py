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

    VALID_TYPES = (
        TYPE_ZEN_SESSION,
        TYPE_ALARM_EVENT,
        TYPE_SLEEP_SESSION,
        TYPE_ENV_SAMPLE,
    )

    # Inizializza la coda FIFO offline su flash (7 giorni) con rimozione vincolata ad ACK
    def __init__(self, config_manager, path=DEFAULT_PATH, max_records=MAX_RECORDS):
        max_rec = int(max_records)
        if max_rec <= 0:
            raise ValueError("max_records must be strictly positive.")
        self._config_manager = config_manager
        self._path = path
        self._max_records = max_rec
        self._count = self._recount_file()

    # Sostituisce atomicamente il file jsonl principale con il file temporaneo
    def _atomic_replace(self, tmp_path):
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

    # Conta i record JSON validi presenti su flash senza caricare il file intero in RAM
    def _recount_file(self):
        total = 0
        try:
            with open(self._path, "r") as fp:
                for line in fp:
                    text = line.strip()
                    if not text:
                        continue
                    try:
                        rec = json.loads(text)
                        if isinstance(rec, dict):
                            total += 1
                    except ValueError:
                        pass
        except OSError:
            return 0
        return total

    # Accoda un nuovo record statistico tipizzato su stats_buffer.jsonl
    def append(self, record_type, payload, timestamp=None):
        if record_type not in self.VALID_TYPES:
            raise ValueError(f"Unsupported record_type: {record_type}")
        if not isinstance(payload, dict):
            raise ValueError("payload must be a dictionary.")

        record = dict(payload)
        record["id"] = self._config_manager.next_stat_id()
        record["type"] = record_type
        record["ts"] = int(time.time()) if timestamp is None else int(timestamp)

        with open(self._path, "a") as fp:
            fp.write(json.dumps(record) + "\n")
            fp.flush()

        self._count += 1
        if self._count > self._max_records:
            self.trim(now_ts=record["ts"])

        return record

    # Estrae fino a max_items record FIFO senza rimuoverli fino alla ricezione dell'ACK
    def peek_batch(self, max_items=10):
        limit = int(max_items)
        if limit <= 0:
            return []

        batch = []
        try:
            with open(self._path, "r") as fp:
                for line in fp:
                    text = line.strip()
                    if not text:
                        continue
                    try:
                        rec = json.loads(text)
                        if isinstance(rec, dict):
                            batch.append(rec)
                            if len(batch) >= limit:
                                break
                    except ValueError:
                        pass
        except OSError:
            return []

        return batch

    # Rimuove atomicamente dalla flash solo i record confermati da zendock/stats/ack
    def acknowledge(self, acked_ids):
        if not acked_ids:
            return 0

        ack_set = set()
        for item in acked_ids:
            try:
                ack_set.add(int(item))
            except (ValueError, TypeError):
                pass
        if not ack_set:
            return 0

        tmp_path = self._path + ".tmp"
        kept = 0
        removed = 0
        try:
            with open(self._path, "r") as src, open(tmp_path, "w") as dst:
                for line in src:
                    text = line.strip()
                    if not text:
                        continue
                    try:
                        rec = json.loads(text)
                    except ValueError:
                        continue
                    if not isinstance(rec, dict):
                        continue

                    rec_id = rec.get("id")
                    if rec_id in ack_set:
                        removed += 1
                    else:
                        dst.write(text + "\n")
                        kept += 1
                dst.flush()
        except OSError:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            return 0

        self._atomic_replace(tmp_path)
        self._count = kept
        return removed

    # Applica la politica FIFO rimuovendo i record piu vecchi di 7 giorni o oltre max_records
    def trim(self, now_ts=None):
        ref_ts = int(time.time()) if now_ts is None else int(now_ts)
        check_age = ref_ts > self.MAX_RETENTION_SEC
        min_allowed_ts = ref_ts - self.MAX_RETENTION_SEC

        # Passata 1: conta i record validi non scaduti (senza caricare tutto in RAM)
        eligible = 0
        total_seen = 0
        try:
            with open(self._path, "r") as src:
                for line in src:
                    text = line.strip()
                    if not text:
                        continue
                    try:
                        rec = json.loads(text)
                    except ValueError:
                        continue
                    if not isinstance(rec, dict):
                        continue
                    total_seen += 1
                    rec_ts = rec.get("ts")
                    if (
                        check_age
                        and isinstance(rec_ts, (int, float))
                        and rec_ts > self.MAX_RETENTION_SEC
                        and rec_ts < min_allowed_ts
                    ):
                        continue
                    eligible += 1
        except OSError:
            self._count = 0
            return 0

        skip_fifo = max(0, eligible - self._max_records)
        if skip_fifo == 0 and eligible == total_seen:
            self._count = eligible
            return 0

        # Passata 2: riscrive solo i record validi e dentro finestra FIFO
        tmp_path = self._path + ".tmp"
        kept = 0
        skipped_so_far = 0
        try:
            with open(self._path, "r") as src, open(tmp_path, "w") as dst:
                for line in src:
                    text = line.strip()
                    if not text:
                        continue
                    try:
                        rec = json.loads(text)
                    except ValueError:
                        continue
                    if not isinstance(rec, dict):
                        continue
                    rec_ts = rec.get("ts")
                    if (
                        check_age
                        and isinstance(rec_ts, (int, float))
                        and rec_ts > self.MAX_RETENTION_SEC
                        and rec_ts < min_allowed_ts
                    ):
                        continue
                    if skipped_so_far < skip_fifo:
                        skipped_so_far += 1
                        continue
                    dst.write(text + "\n")
                    kept += 1
                dst.flush()
        except OSError:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            return 0

        self._atomic_replace(tmp_path)
        self._count = kept
        return total_seen - kept

    # Restituisce il numero di record attualmente in attesa di sincronizzazione
    def count(self):
        return self._count

    # Garantisce la coerenza su flash prima di un Soft Reset
    def flush(self):
        self._config_manager.save_config()
        if hasattr(os, "sync"):
            try:
                os.sync()
            except OSError:
                pass
