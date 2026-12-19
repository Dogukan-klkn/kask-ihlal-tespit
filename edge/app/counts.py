"""Hourly vehicle counts for the heartbeat (PROJE.md 10 traffic_counts, FR-33).

A track is counted once, when it closes, in the hour it was first seen, if its whole-track
class vote is decided (motorcycle or bicycle, 6.4) and it was seen in at least
decision.min_frames frames (the same minimum evidence the violation rule needs).
The backend stores counts as absolute values per hour, so they are kept in a small JSON file
and survive a restart instead of overwriting a bucket with a smaller number.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger(__name__)

CLASSES = ("motorcycle", "bicycle")


def hour_start(t: datetime) -> datetime:
    """Start of the UTC hour (the backend requires buckets aligned to a full UTC hour)."""
    return t.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


class HourlyCounts:
    def __init__(self, path: Path | None, keep_hours: int) -> None:
        self.path = path
        self.keep_hours = keep_hours
        self._lock = threading.Lock()
        self._buckets: dict[datetime, dict[str, int]] = {}
        self._load()

    def _load(self) -> None:
        if self.path is None or not self.path.is_file():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            for k, v in raw.items():
                self._buckets[datetime.fromisoformat(k)] = {c: int(v.get(c, 0)) for c in CLASSES}
        except (ValueError, OSError, AttributeError) as e:
            log.error("ignoring unreadable counts file %s: %s", self.path, e)

    def _save(self) -> None:
        if self.path is None:
            return
        # A locked or full disk (seen: a virus scanner holding the file) must not break the frame loop;
        # the counts stay in memory and the next save writes them all.
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({k.isoformat(): v for k, v in sorted(self._buckets.items())}), encoding="utf-8")
            tmp.replace(self.path)
        except OSError as e:
            log.warning("counts file %s not saved, will retry with the next count: %s", self.path, e)

    def add(self, vehicle_class: str, first_seen: datetime) -> None:
        if vehicle_class not in CLASSES:
            return
        with self._lock:
            bucket = self._buckets.setdefault(hour_start(first_seen), {c: 0 for c in CLASSES})
            bucket[vehicle_class] += 1
            self._prune(first_seen)
            self._save()

    def _prune(self, now: datetime) -> None:
        limit = hour_start(now) - timedelta(hours=self.keep_hours - 1)
        for k in [k for k in self._buckets if k < limit]:
            del self._buckets[k]

    def snapshot(self) -> list[dict]:
        """Heartbeat `counts`: every kept bucket, oldest first (bucket_start in UTC ISO 8601)."""
        with self._lock:
            return [{"bucket_start": k.isoformat(),
                     "motorcycle_count": v["motorcycle"], "bicycle_count": v["bicycle"]}
                    for k, v in sorted(self._buckets.items())]
