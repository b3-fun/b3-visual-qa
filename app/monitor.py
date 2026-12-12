"""One opt-in daily audit for a single-worker Visual QA deployment."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import Settings
from app.db import AuditStore
from app.models import normalize_url
from app.pipeline import AuditPipeline


def next_check(now: datetime) -> datetime:
    today = now.replace(hour=6, minute=0, second=0, microsecond=0)
    return today if now < today else today + timedelta(days=1)


class DailyMonitor:
    def __init__(self, settings: Settings, store: AuditStore, pipeline: AuditPipeline) -> None:
        self.demo = settings.demo_mode
        self.available = self.demo or len(settings.monitor_key) >= 24
        self.store = store
        self.pipeline = pipeline

    def status(self) -> dict[str, Any]:
        config = self.store.get_monitor()
        latest = self.store.latest_summary(normalize_url(config["url"]), demo_mode=self.demo) if config else None
        return {
            "demo": self.demo,
            "available": self.available,
            "enabled": bool(config),
            "url": config["url"] if config else None,
            "next_run_at": datetime.fromtimestamp(config["next_run"], timezone.utc).isoformat() if config else None,
            "last_skip": config["last_skip"] if config else None,
            "latest": latest,
        }

    def start(self) -> None:
        config = self.store.get_monitor()
        # Never carry a free demo opt-in into a paid deployment or restore
        # a schedule automatically after an operator removed the key.
        if config and (not self.available or bool(config["demo"]) != self.demo):
            self.store.stop_monitor()
        self.tick(datetime.now(timezone.utc), restarting=True)

    def tick(self, now: datetime, *, restarting: bool = False) -> None:
        config = self.store.get_monitor()
        if not self.available or not config or now.timestamp() < config["next_run"]:
            return

        url = config["url"]
        skip = None
        if restarting or now.timestamp() - config["next_run"] >= 60:
            skip = "The service missed the last check. No catch-up run."
        elif self.store.active_or_recent(normalize_url(url), now - timedelta(minutes=5)):
            skip = "Skipped the last check because this page had an active or recent audit."

        # Advance the persisted slot before starting any paid work. A crash
        # or failed audit must not cause another attempt at the same slot.
        if self.store.advance_monitor(config, int(next_check(now).timestamp()), skip) and not skip:
            self.pipeline.start_audit(url=url, include_video=False, scheduled=True)

    async def run(self) -> None:
        while True:
            await asyncio.sleep(20)
            try:
                self.tick(datetime.now(timezone.utc))
            except Exception:
                logging.exception("Daily QA check failed")
