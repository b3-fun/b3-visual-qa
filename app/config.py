"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    b3iq_model: str
    data_dir: Path
    demo_mode: bool
    http_timeout_s: float
    video_poll_interval_s: float
    video_poll_timeout_s: float
    drain_s: float
    is_in_sandbox: bool = False
    monitor_key: str = field(default="", repr=False)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "visual_qa.db"


def load_settings() -> Settings:
    model = (
        os.getenv("B3IQ_MODEL")
        or os.getenv("B3OS_MODEL")
        or "b3os/default"
    ).strip() or "b3os/default"
    data_dir = Path(os.getenv("DATA_DIR", "./data").strip() or "./data")
    demo_mode = _env_bool("DEMO_MODE", False)
    return Settings(
        b3iq_model=model,
        data_dir=data_dir,
        demo_mode=demo_mode,
        # Every B3IQ sandbox has its own ID in the environment.
        is_in_sandbox=bool(os.getenv("B3IQ_SANDBOX_ID") or os.getenv("B3OS_SANDBOX_ID")),
        monitor_key=os.getenv("QA_MONITOR_KEY", "").strip(),
        http_timeout_s=_env_float("HTTP_TIMEOUT_S", 60.0),
        video_poll_interval_s=_env_float("VIDEO_POLL_INTERVAL_S", 2.0),
        video_poll_timeout_s=_env_float("VIDEO_POLL_TIMEOUT_S", 120.0),
        drain_s=_env_float("DRAIN_S", 25.0),
    )
