"""Single-process, per-household series refresh queue. No polling writes."""
import asyncio
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field
import logging
import time

from app import household
from app.config import BOOK_MEDIA_TYPES
from app.database import get_db
from app.features import feature_enabled
from app.services import series_names

log = logging.getLogger(__name__)


@dataclass
class Queue:
    seen: dict = field(default_factory=dict)
    pending: OrderedDict = field(default_factory=OrderedDict)
    manual: set = field(default_factory=set)
    total: int = 0
    failed: int = 0
    active: str | None = None

    def scan(self, db, force=False):
        if force and self.manual:
            return
        rows = db.execute(
            "SELECT id, series_name, title, authors, isbn, series_position, series_label, "
            "language, media_type, owned FROM items_live "
            "WHERE TRIM(series_name) != '' ORDER BY id"
        )
        groups = defaultdict(list)
        for row in rows:
            if row["media_type"] in BOOK_MEDIA_TYPES:
                groups[series_names.key(row["series_name"])].append(tuple(row))
        for key in self.seen.keys() - groups.keys():
            self.pending.pop(key, None)
            self.seen.pop(key)
            self.manual.discard(key)
        now = time.monotonic()
        if force:
            self.manual = set(groups)
            self.total = len(groups)
            self.failed = 0
        initialized = bool(self.seen)
        for key, fingerprint in groups.items():
            previous, due = self.seen.get(key, (None, 0))
            changed = previous != fingerprint
            if changed or force or (due <= now and self.active != key):
                self.seen[key] = (fingerprint, due)
                if self.active != key or changed:
                    self.pending[key] = fingerprint[0][1].strip()
                    if changed and initialized:
                        self.pending.move_to_end(key, last=False)

    async def step(self):
        from app.routers.series import refresh_reference
        if not self.pending:
            return
        key, name = self.pending.popitem(last=False)
        self.active = key
        ok = False
        interval = 604800
        try:
            result = await asyncio.wait_for(refresh_reference(name, True, background=True), timeout=80)
            ok = isinstance(result, dict) and result.get("ok", False)
            if ok:
                from app.services import series_discovery
                # Poll the persisted due date daily for curated lists. The
                # discovery service makes network calls only when due.
                from app.services import bibliography
                with get_db() as db:
                    tracked = key in bibliography.CYCLES or db.execute(
                        "SELECT 1 FROM series_meta_live WHERE TRIM(name) = ? COLLATE NOCASE "
                        "AND bibliography IS NOT NULL", (key,)).fetchone()
                if tracked:
                    interval = 86400
                    ok = await series_discovery.check(name, manual=key in self.manual)
        except Exception:
            log.exception("Series refresh failed")
        finally:
            self.active = None
            if key in self.seen and key not in self.pending:
                self.seen[key] = (self.seen[key][0], time.monotonic() + (interval if ok else 86400))
                if key in self.manual:
                    self.manual.remove(key)
                    self.failed += int(not ok)


queues = defaultdict(Queue)


async def run():
    from app.main import _household_ids
    await asyncio.sleep(10)
    next_scan = 0
    while True:
        try:
            if time.monotonic() >= next_scan:
                ids = set(_household_ids())
                for hid in queues.keys() - ids:
                    del queues[hid]
                for hid in ids:
                    with household.household_scope(hid):
                        if feature_enabled("series"):
                            with get_db() as db:
                                queues[hid].scan(db)
                next_scan = time.monotonic() + 60
            for hid, queue in list(queues.items()):
                if queue.pending:
                    with household.household_scope(hid):
                        if feature_enabled("series"):
                            await queue.step()
        except Exception:
            log.exception("Series refresh cycle failed")
        await asyncio.sleep(5)
