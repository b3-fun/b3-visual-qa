"""Pydantic request and response schemas for the Visual QA API."""

from __future__ import annotations

import re
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator

DEFAULT_WALKTHROUGH_GOAL = (
    "Inspect primary navigation, hero CTA, interactive controls, and mobile layout"
)

Severity = Literal["Blocker", "Major", "Minor", "Pass"]
FindingSource = Literal["static", "render", "ai"]
AuditStatus = Literal["queued", "running", "completed", "failed"]

_SCHEME_PREFIX_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):")


def validate_http_url(raw: str) -> str:
    value = raw.strip()
    if not value:
        raise ValueError("URL is required")
    if any(ch in value for ch in ("\r", "\n", "\x00", " ", "\t")):
        raise ValueError("URL contains invalid whitespace or control characters")

    scheme_match = _SCHEME_PREFIX_RE.match(value)
    if scheme_match:
        scheme = scheme_match.group(1).lower()
        if scheme not in {"http", "https"} or not value.lower().startswith(f"{scheme}://"):
            raise ValueError("URL must use http:// or https://")
    else:
        value = f"https://{value}"

    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("URL must use http:// or https://")
    if not parsed.hostname:
        raise ValueError("URL must include a valid hostname")
    if "." not in parsed.hostname and parsed.hostname != "localhost":
        raise ValueError("URL hostname must be a valid domain or localhost")
    return value


def normalize_url(raw: str) -> str:
    parsed = urlparse(raw.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    if scheme == "https" and netloc.endswith(":443"):
        netloc = netloc[:-4]
    elif scheme == "http" and netloc.endswith(":80"):
        netloc = netloc[:-3]
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    query = f"?{parsed.query}" if parsed.query else ""
    return f"{scheme}://{netloc}{path}{query}"


class CreateAuditRequest(BaseModel):
    url: str = Field(..., max_length=2048, description="Target web app or staging URL")
    goal: str | None = Field(
        default=None,
        max_length=500,
        description="Optional walkthrough objective for B3IQ Render MP4 planning and AI review",
    )
    include_video: bool = Field(
        default=True,
        description="Whether to queue a goal-planned MP4 walkthrough clip via B3IQ Render",
    )
    stealth: bool = Field(
        default=False,
        description="Use proxy: auto during B3IQ Vision scrape",
    )

    @field_validator("url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        return validate_http_url(value)

    @field_validator("goal")
    @classmethod
    def _clean_goal(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class RoutineRunRequest(BaseModel):
    url: str = Field(..., max_length=2048)

    @field_validator("url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        return validate_http_url(value)


class MonitorRequest(RoutineRunRequest):
    @field_validator("url")
    @classmethod
    def _check_public_site(cls, value: str) -> str:
        # The managed browser handles DNS and redirects. Restrict recurring
        # requests to conventional public domain names on standard web ports.
        parsed = urlparse(value)
        host = (parsed.hostname or "").encode("idna").decode().lower()
        if (
            parsed.username is not None
            or parsed.port not in (None, 443 if parsed.scheme == "https" else 80)
            or "\\" in value
            or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host)
            or host.endswith((".local", ".internal", ".localhost", ".home", ".lan", ".invalid", ".test", ".arpa"))
        ):
            raise ValueError("Enter a public web domain without credentials or custom ports.")
        return value


class EvalRequest(BaseModel):
    url: str = Field(..., max_length=2048)
    html: str | None = Field(default=None)
    markdown: str | None = Field(default=None)
    links: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    http_status: int = Field(default=200)
    page_state: dict[str, Any] | None = Field(default=None)
    render_warnings: list[dict[str, Any]] = Field(default_factory=list)
    goal: str | None = Field(default=None, max_length=500)
    previous_audit: dict[str, Any] | None = Field(default=None)
    use_llm: bool = Field(default=False)

    @field_validator("url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        return validate_http_url(value)


class Finding(BaseModel):
    rule_id: str
    severity: Severity
    category: str
    title: str
    detail: str
    fix: str
    source: FindingSource = "static"
    evidence: str = ""
    wcag: str = ""
    regression_status: Literal["new", "persisted", "baseline", "pass"] = "baseline"
