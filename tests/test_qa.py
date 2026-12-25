"""Unit and HTTP integration tests for b3-visual-qa."""

from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from b3iq import ERROR_CATALOG, AsyncB3IQ
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.analyzer import (
    analyze_page,
    compute_regression_diff,
    reconcile_release_readiness_summary,
    render_issue_markdown,
)
from app.b3iq_client import B3IQClient
from app.config import Settings, load_settings
from app.main import create_app

REPO_ROOT = Path(__file__).resolve().parent.parent


def _problem(code: str, detail: str) -> tuple[int, dict[str, Any]]:
    """An error as the API answers it: an RFC 9457 problem, with the status and title of its code."""
    status, _, title = ERROR_CATALOG[code]
    return status, {
        "type": f"https://docs.b3iq.org/errors#{code}",
        "title": title,
        "status": status,
        "code": code,
        "detail": detail,
    }


def _openai_error(code: str, message: str) -> tuple[int, dict[str, Any]]:
    """An error as the OpenAI-compatible routes answer it."""
    return ERROR_CATALOG[code][0], {"error": {"code": code, "message": message}}


# ---------------------------------------------------------------------------
# Local Mock B3IQ Platform HTTP Server (real TCP/HTTP wire testing)
# ---------------------------------------------------------------------------


class MockB3IQState:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.scrape_html: str = (
            "<!doctype html><html><head><title>Staging</title></head>"
            "<body><main><h1>Dashboard</h1><h3>Metrics</h3>"
            '<img src="/chart.png"><button></button>'
            '<a href="#missing-id">Jump</a>'
            '<div style="width: 1200px;">Wide panel</div>'
            "</main></body></html>"
        )
        self.scrape_status: int = 200
        self.scrape_http_error: tuple[int, dict[str, Any]] | None = None
        self.scrape_cache_value: Any = {"state": "miss", "age_s": 0}
        self.scrape_failures: list[tuple[int, dict[str, Any]]] = []
        self.scrape_delay_s: float = 0.0
        self.infer_http_error: tuple[int, dict[str, Any]] | None = None
        self.infer_vision_error: tuple[int, dict[str, Any]] | None = None
        self.infer_summary_override: str | None = None
        # How many tokens the model's review needs. Asking for fewer cuts the answer off, as the real API does.
        self.infer_review_tokens: int = 0
        self.video_poll_count: int = 0
        self.video_create_response: tuple[int, dict[str, Any]] | None = None
        self.video_poll_response: tuple[int, Any] | None = None
        self.screenshot_warnings: list[dict[str, Any]] = []


class _MockB3IQServer:
    def __init__(self) -> None:
        self.state = MockB3IQState()
        state = self.state

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _read_json(self) -> dict[str, Any]:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                return json.loads(raw.decode("utf-8"))

            def _send(self, code: int, payload: dict[str, Any]) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                # An error is a problem document, except on the OpenAI-compatible routes.
                problem = code >= 400 and "error" not in payload
                self.send_header("Content-Type", "application/problem+json" if problem else "application/json")
                if code in (429, 503):
                    self.send_header("Retry-After", "0")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:  # noqa: N802
                path, _, query = self.path.partition("?")
                body = self._read_json()
                auth = self.headers.get("Authorization")
                state.requests.append({"method": "POST", "path": path, "query": query, "body": body, "auth": auth})

                if path == "/v1/vision/scrape":
                    if state.scrape_delay_s > 0:
                        time.sleep(state.scrape_delay_s)
                    if state.scrape_failures:
                        err_code, err_payload = state.scrape_failures.pop(0)
                        self._send(err_code, err_payload)
                        return
                    if state.scrape_http_error:
                        self._send(*state.scrape_http_error)
                        return
                    self._send(
                        200,
                        {
                            "object": "scrape",
                            "url": body["url"],
                            "final_url": body["url"],
                            "status_code": state.scrape_status,
                            "tier": "browser",
                            "cache": state.scrape_cache_value,
                            "markdown": "# Dashboard\n\nStaging metrics overview.",
                            "html": state.scrape_html,
                            "links": [f"{body['url'].rstrip('/')}/#missing-id"],
                            "metadata": {"title": "Staging"},
                            "page_state": {"state": "ok"},
                            "warnings": [],
                        },
                    )
                    return

                if path == "/v1/render/screenshots":
                    vp = body.get("viewport") or {"width": 1440, "height": 900}
                    w, h = vp.get("width", 1440), vp.get("height", 900)
                    label = "mobile" if w <= 480 else "desktop"
                    self._send(
                        200,
                        {
                            "id": f"shot_{label}_01",
                            "status_code": 200,
                            "final_url": body["url"],
                            "page_state": {"state": "ok"},
                            "warnings": state.screenshot_warnings,
                            "artifacts": [
                                {
                                    "id": f"art_{label}_01",
                                    "format": body.get("format", "png"),
                                    "width": w,
                                    "height": h,
                                    "bytes": 48200,
                                    "url": f"https://usercontent.b3iq.app/a/art_{label}_01/{label}.png",
                                }
                            ],
                        },
                    )
                    return

                if path == "/v1/render/videos":
                    state.video_poll_count = 0
                    if state.video_create_response:
                        self._send(*state.video_create_response)
                        return
                    self._send(
                        202,
                        {
                            "id": "vid_repro_01",
                            "status": "queued",
                            "queue_position": 1,
                        },
                    )
                    return

                if path == "/v1/infer/chat/completions":
                    if state.infer_vision_error:
                        msgs = body.get("messages") or []
                        user_msg = msgs[-1] if msgs else {}
                        if isinstance(user_msg.get("content"), list):
                            self._send(*state.infer_vision_error)
                            return
                    if state.infer_http_error:
                        self._send(*state.infer_http_error)
                        return
                    review = {
                        "summary": state.infer_summary_override
                        or "Staging dashboard has missing viewport meta and an unnamed button blocking mobile release.",
                        "design_notes": "Tighten mobile container breakpoints and add accessible labels on icon controls.",
                        "score_adjustment": -2,
                        "ai_findings": [
                            {
                                "severity": "Minor",
                                "category": "Design Review",
                                "title": "Primary CTA contrast border could be crisper",
                                "detail": "The primary action button sits close to the fixed-width table container.",
                                "fix": "Add 16px vertical spacing and a subtle 1px border ring around the CTA.",
                            }
                        ],
                    }
                    content = json.dumps(review)
                    finish_reason = "stop"
                    if body.get("max_tokens", 0) < state.infer_review_tokens:
                        content = content[:200]
                        finish_reason = "length"
                    self._send(
                        200,
                        {
                            "id": "chatcmpl_test_01",
                            "model": body.get("model", "b3os/default"),
                            "choices": [
                                {
                                    "index": 0,
                                    "message": {"role": "assistant", "content": content},
                                    "finish_reason": finish_reason,
                                }
                            ],
                            "usage": {"prompt_tokens": 412, "completion_tokens": 118},
                        },
                    )
                    return

                if path == "/v1/routines/nightly-audit/runs":
                    url = (body.get("input") or {}).get("url", "")
                    self._send(
                        200,
                        {
                            "id": "run_nightly_01",
                            "status": "succeeded",
                            "result": {
                                "url": url,
                                "final_url": url,
                                "status_code": 200,
                                "title": "Staging",
                                "links_count": 1,
                                "desktop_screenshot_url": "https://usercontent.b3iq.app/a/art_d/desktop.png",
                                "mobile_screenshot_url": "https://usercontent.b3iq.app/a/art_m/mobile.png",
                            },
                            "steps": [
                                {"id": "scrape_dom", "status": "succeeded", "duration_ms": 140},
                                {"id": "desktop_shot", "status": "succeeded", "duration_ms": 180},
                                {"id": "mobile_shot", "status": "succeeded", "duration_ms": 195},
                            ],
                        },
                    )
                    return

                self._send(*_problem("route_not_found", f"Unknown mock path {path}"))

            def do_GET(self) -> None:  # noqa: N802
                path = self.path.split("?", 1)[0]
                state.requests.append({"method": "GET", "path": path})
                if path == "/v1/render/videos/vid_repro_01":
                    state.video_poll_count += 1
                    if state.video_poll_response:
                        self._send(*state.video_poll_response)
                        return
                    if state.video_poll_count == 1:
                        self._send(
                            200,
                            {
                                "id": "vid_repro_01",
                                "status": "running",
                                "progress": {"completed": 2, "total": 4, "unit": "steps"},
                            },
                        )
                        return
                    self._send(
                        200,
                        {
                            "id": "vid_repro_01",
                            "status": "succeeded",
                            "progress": {"completed": 4, "total": 4, "unit": "steps"},
                            "result": {
                                "duration_ms": 8400,
                                "width": 1280,
                                "height": 720,
                                "fps": 24,
                                "artifacts": [
                                    {
                                        "id": "art_vid_mp4",
                                        "kind": "mp4",
                                        "url": "https://usercontent.b3iq.org/a/art_vid/repro.mp4",
                                    },
                                    {
                                        "id": "art_vid_gif",
                                        "kind": "gif",
                                        "url": "https://usercontent.b3iq.org/a/art_vid/repro.gif",
                                    },
                                    {
                                        "id": "art_vid_poster",
                                        "kind": "poster",
                                        "url": "https://usercontent.b3iq.org/a/art_vid/poster.webp",
                                    },
                                    {
                                        "id": "art_vid_vtt",
                                        "kind": "vtt",
                                        "url": "https://usercontent.b3iq.org/a/art_vid/captions.vtt",
                                    },
                                ],
                            },
                        },
                    )
                    return
                self._send(*_problem("route_not_found", path))

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture(scope="module")
def mock_b3iq() -> _MockB3IQServer:
    srv = _MockB3IQServer()
    yield srv
    srv.close()


def _settings(data_dir: Path) -> Settings:
    return Settings(
        b3iq_model="b3os/default",
        data_dir=data_dir,
        demo_mode=False,
        http_timeout_s=15.0,
        video_poll_interval_s=0.02,
        video_poll_timeout_s=10.0,
        drain_s=5.0,
    )


def _live_app(settings: Settings, mock: _MockB3IQServer) -> FastAPI:
    """The app on the mock API: the SDK sends every call to the mock server, as it would from inside the service."""
    sdk = AsyncB3IQ(node_url=mock.base_url, api_key=None, max_retries=3)
    return create_app(settings, client_override=B3IQClient(settings, sdk=sdk))


@pytest.fixture()
def test_client(tmp_path: Path, mock_b3iq: _MockB3IQServer) -> TestClient:
    mock_b3iq.state.reset()
    with TestClient(_live_app(_settings(tmp_path / "data"), mock_b3iq)) as client:
        yield client


def _wait_for_audit(client: TestClient, audit_id: str, timeout_s: float = 5.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        resp = client.get(f"/api/audits/{audit_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in {"completed", "failed"}:
            return data
        time.sleep(0.03)
    raise AssertionError(f"Audit {audit_id} did not finish within {timeout_s}s")


# ---------------------------------------------------------------------------
# 1. Deterministic Static DOM / A11y / Contrast / Runtime Analyzer Tests
# ---------------------------------------------------------------------------


def test_deterministic_analyzer_catches_all_core_defects() -> None:
    broken_html = """<!doctype html>
    <html>
    <head></head>
    <body>
      <h1>Main</h1>
      <h3>Skipped Level</h3>
      <img src="/logo.png">
      <img src="">
      <button></button>
      <a href="/pricing"></a>
      <a href="#does-not-exist">Broken Jump</a>
      <a href="javascript:void(0)">Dead Link</a>
      <form><input type="email" placeholder="Email"></form>
      <div style="width: 1100px; color: #cccccc; background-color: #ffffff;">Low contrast wide box</div>
      <p>Application error: a client-side exception has occurred</p>
    </body>
    </html>"""

    res = analyze_page(url="https://broken.example.test/", html=broken_html, http_status=200)
    rule_ids = set(res["detected_rule_ids"])

    expected = {
        "missing-title",
        "missing-lang",
        "missing-viewport",
        "missing-meta-description",
        "heading-hierarchy-jump",
        "img-missing-alt",
        "broken-image-src",
        "empty-button",
        "empty-link",
        "broken-internal-anchor",
        "dead-href-placeholder",
        "form-input-missing-label",
        "missing-main-landmark",
        "layout-overflow-risk",
        "inline-low-contrast",
        "raw-error-string",
    }
    assert expected.issubset(rule_ids)
    assert res["counts"]["Blocker"] >= 3
    assert res["score"] < 40
    assert res["grade"] == "F"


def test_deterministic_analyzer_scores_clean_accessible_page_100() -> None:
    clean_html = """<!doctype html>
    <html lang="en">
    <head>
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <meta name="description" content="Clean accessible page">
      <title>Billing Overview</title>
    </head>
    <body>
      <header><nav><a href="#plans">Plans</a></nav></header>
      <main id="plans">
        <h1>Billing Overview</h1>
        <h2>Current Subscription</h2>
        <img src="/diagram.png" alt="Usage breakdown diagram">
        <img src="/decor.svg" alt="">
        <form>
          <label for="seats">Team seats</label>
          <input id="seats" type="number" value="10">
          <button type="submit">Save</button>
        </form>
      </main>
    </body>
    </html>"""

    res = analyze_page(url="https://clean.example.test/", html=clean_html, http_status=200)
    assert res["score"] == 100
    assert res["grade"] == "A"
    assert res["counts"]["Blocker"] == 0
    assert res["counts"]["Major"] == 0
    assert res["counts"]["Minor"] == 0
    assert "pass-a11y-basics" in res["detected_rule_ids"]


def test_analyzer_does_not_false_positive_missing_viewport_without_head() -> None:
    # Markdown-only or body-only fragment returned by Vision without <head> must NOT trigger missing-viewport Blocker
    md_only = analyze_page(
        url="https://b3iq.org/",
        html="",
        markdown="# B3IQ Cloud\n\nAgent runtime platform.",
        metadata={"title": "B3IQ Cloud"},
        http_status=200,
    )
    assert "missing-viewport" not in md_only["detected_rule_ids"]
    assert "missing-lang" not in md_only["detected_rule_ids"]
    assert "missing-h1" not in md_only["detected_rule_ids"]
    assert md_only["counts"]["Blocker"] == 0
    assert md_only["grade"] == "A"

    body_fragment = analyze_page(
        url="https://b3iq.org/",
        html="<main><h1>B3IQ</h1><h2>Overview</h2></main>",
        markdown="# B3IQ\n## Overview",
        metadata={"title": "B3IQ"},
        http_status=200,
    )
    assert "missing-viewport" not in body_fragment["detected_rule_ids"]
    assert body_fragment["counts"]["Blocker"] == 0
    assert body_fragment["grade"] == "A"


def test_regression_diff_engine_tracks_new_and_resolved_findings() -> None:
    prev_findings = [
        {"rule_id": "missing-viewport", "severity": "Blocker", "category": "Mobile", "title": "No viewport"},
        {"rule_id": "empty-button", "severity": "Blocker", "category": "A11y", "title": "Empty button"},
    ]
    curr_findings = [
        {"rule_id": "empty-button", "severity": "Blocker", "category": "A11y", "title": "Empty button"},
        {"rule_id": "missing-lang", "severity": "Minor", "category": "A11y", "title": "No lang"},
    ]
    diff = compute_regression_diff(
        current_score=75,
        current_findings=curr_findings,
        previous_audit={"id": "qa_prev01", "score": 56, "findings": prev_findings, "completed_at": "2026-11-01T00:00:00Z"},
    )
    assert diff["has_previous"] is True
    assert diff["score_delta"] == 19
    assert diff["trend"] == "improved"
    assert [f["rule_id"] for f in diff["resolved_findings"]] == ["missing-viewport"]
    assert [f["rule_id"] for f in diff["new_findings"]] == ["missing-lang"]
    assert diff["persistent_findings_count"] == 1
    assert curr_findings[0]["regression_status"] == "persisted"
    assert curr_findings[1]["regression_status"] == "new"


# ---------------------------------------------------------------------------
# 2. End-to-End API, Mocked B3IQ Pipeline, SSE Stream, Regression & Exports
# ---------------------------------------------------------------------------


def test_healthz_and_static_assets_hygiene(test_client: TestClient) -> None:
    h = test_client.get("/healthz")
    assert h.status_code == 200
    assert h.json()["ok"] is True
    assert h.json()["db"] == "ok"
    assert "no-cache" in h.headers["cache-control"]

    for path, expected_snippet in [
        ("/", "./b3iq-ui.css"),
        ("/", "./styles.css"),
        ("/", "./app.js"),
        ("/styles.css", "--b3-blue"),
        ("/app.js", "./api/audits"),
    ]:
        r = test_client.get(path)
        assert r.status_code == 200
        assert "private" in r.headers["cache-control"]
        assert "no-cache" in r.headers["cache-control"]
        assert expected_snippet in r.text

    for font_path in ("/manrope.woff2", "/geist-mono.woff2"):
        fr = test_client.get(font_path)
        assert fr.status_code == 200
        assert fr.headers["content-type"].startswith("font/woff2")
        assert len(fr.content) > 1000

    assert test_client.get("/favicon.ico").status_code == 204


def test_interactive_default_skips_video_but_keeps_both_screenshots(
    test_client: TestClient, mock_b3iq: _MockB3IQServer
) -> None:
    page = test_client.get("/").text
    control = re.search(r'<b3-checkbox\b[^>]*\bid="video-toggle"[^>]*>', page)
    assert control and "checked" not in control.group()
    assert 'id="plan-video">Off</dd>' in page

    # The launcher sends an explicit false. Omitting the field still requests video for API users.
    created = test_client.post("/api/audits", json={"url": "https://example.test/", "include_video": False})
    audit = _wait_for_audit(test_client, created.json()["id"])
    assert audit["status"] == "completed"
    assert audit["media"]["video"]["status"] == "skipped"
    assert all(audit["media"][f"{view}_screenshot"]["url"] for view in ("desktop", "mobile"))
    assert not any(req["path"].startswith("/v1/render/videos") for req in mock_b3iq.state.requests)


def test_full_pipeline_sse_video_and_markdown_export(
    test_client: TestClient,
    mock_b3iq: _MockB3IQServer,
) -> None:
    create = test_client.post(
        "/api/audits",
        json={
            "url": "https://staging.example.test/dashboard",
            "goal": "Check navigation and dashboard chart overflow",
            "include_video": True,
            "stealth": True,
        },
    )
    assert create.status_code == 202
    created = create.json()
    audit_id = created["id"]
    assert created["stream_url"] == f"./api/audits/{audit_id}/stream"

    # Consume live SSE stream until completion
    sse_events: list[tuple[str, dict[str, Any]]] = []
    with test_client.stream("GET", f"/api/audits/{audit_id}/stream") as stream_resp:
        assert stream_resp.status_code == 200
        assert "text/event-stream" in stream_resp.headers["content-type"]
        current_event = ""
        for line in stream_resp.iter_lines():
            if line.startswith("event: "):
                current_event = line.removeprefix("event: ").strip()
            elif line.startswith("data: "):
                sse_events.append((current_event, json.loads(line.removeprefix("data: "))))

    event_types = [t for t, _ in sse_events]
    assert "stage_started" in event_types
    assert "media_ready" in event_types
    assert "video_progress" in event_types
    assert "audit_completed" in event_types

    # Verify full persisted audit record
    audit = _wait_for_audit(test_client, audit_id)
    assert audit["status"] == "completed"
    assert audit["http_status"] == 200
    assert audit["media"]["desktop_screenshot"]["url"].endswith("desktop.png")
    assert audit["media"]["desktop_screenshot"]["artifact_id"] == "art_desktop_01"
    assert audit["media"]["mobile_screenshot"]["url"].endswith("mobile.png")
    assert audit["media"]["mobile_screenshot"]["artifact_id"] == "art_mobile_01"
    assert audit["media"]["video"]["status"] == "succeeded"
    assert audit["media"]["video"]["mp4_url"].endswith("repro.mp4")
    assert audit["media"]["video"]["gif_url"].endswith("repro.gif")
    assert audit["media"]["video"]["vtt_url"].endswith("captions.vtt")
    assert audit["media"]["video"]["duration_s"] == 8.4
    assert audit["media"]["video"]["planned_beats"] == []
    assert audit["telemetry"]["ai_triage_status"] == "succeeded"
    assert audit["regression_diff"]["trend"] == "baseline"

    # Verify live Render OpenAPI schemas (dpr, never device_scale_factor; explicit non-interactive script)
    shot_calls = [r for r in mock_b3iq.state.requests if r["path"] == "/v1/render/screenshots"]
    assert len(shot_calls) == 2
    for sc in shot_calls:
        assert "dpr" in sc["body"]
        assert "device_scale_factor" not in sc["body"]
        assert sc["body"]["wait_until"] == "networkidle"
        assert sc["body"]["wait_for_ms"] == 2500

    vid_calls = [r for r in mock_b3iq.state.requests if r["path"] == "/v1/render/videos"]
    assert len(vid_calls) == 1
    video_body = vid_calls[0]["body"]
    focus = "Check navigation and dashboard chart overflow"
    assert "goal" not in video_body and focus not in json.dumps(video_body)
    assert any(focus in json.dumps(r["body"]) for r in mock_b3iq.state.requests if r["path"] == "/v1/infer/chat/completions")
    assert video_body["formats"] == ["mp4", "gif", "poster"]
    assert video_body["output"] == {"width": 1280, "height": 720, "fps": 24}
    assert video_body["viewport"] == {"width": 1440, "height": 900}
    assert video_body["voice"] is None
    assert video_body["camera"]["style"] == "off"
    assert video_body["captions"]["burn_in"] == "none"
    steps = [step for beat in video_body["beats"] for step in beat["do"]]
    assert [s["kind"] for s in steps] == ["wait", "scroll", "scroll"]
    assert all("target" not in s for s in steps)
    assert steps[1]["by"]["y"] > 0 and steps[2]["to"] == {"x": 0, "y": 0}

    # Verify stealth proxy flag reached /v1/vision/scrape
    scrape_calls = [r for r in mock_b3iq.state.requests if r["path"] == "/v1/vision/scrape"]
    assert len(scrape_calls) == 1
    assert scrape_calls[0]["body"].get("proxy") == "auto"

    # Verify GitHub Issue Markdown export route
    md_resp = test_client.get(f"/api/audits/{audit_id}/report.md")
    assert md_resp.status_code == 200
    assert "text/markdown" in md_resp.headers["content-type"]
    assert "## Visual QA Report: https://staging.example.test/dashboard" in md_resp.text
    assert "Watch MP4" in md_resp.text
    assert "Desktop Screenshot" in md_resp.text
    assert "| **Blocker** |" in md_resp.text


@pytest.mark.parametrize("phase", ["create", "poll", "http", "missing_mp4", "canceled", "malformed"])
def test_recording_failure_keeps_review_and_omits_dom_details(
    test_client: TestClient, mock_b3iq: _MockB3IQServer, phase: str
) -> None:
    status, error = _problem(
        "script_step_failed",
        'link "Deploy" is not under the pointer at (153, 363); div.site-chrome-curtain is',
    )
    failure = {"id": "vid_repro_01", "status": "failed", "error": error}
    state = mock_b3iq.state
    if phase == "create":
        state.video_create_response = (200, failure)
    elif phase == "http":
        state.video_poll_response = (status, error)
    elif phase == "missing_mp4":
        state.video_create_response = (200, {"status": "succeeded", "result": {"artifacts": []}})
    elif phase == "malformed":
        state.video_poll_response = (200, [])
    elif phase == "canceled":
        state.video_poll_response = (200, {"status": "canceled"})
    else:
        state.video_poll_response = (200, failure)

    create = test_client.post("/api/audits", json={"url": "https://staging.example.test/dashboard"})
    audit = _wait_for_audit(test_client, create.json()["id"])
    assert audit["status"] == "completed" and audit["findings"]
    assert audit["media"]["desktop_screenshot"]["url"] and audit["media"]["mobile_screenshot"]["url"]
    clip = audit["media"]["video"]
    assert clip["status"] == ("canceled" if phase == "canceled" else "failed")
    assert not clip["mp4_url"]
    assert "site-chrome-curtain" not in json.dumps(audit)
    if phase in {"create", "poll", "http"}:
        assert clip["error_code"] == "script_step_failed"
        assert clip["error"] == "The page blocked a recording step."
    assert any(e["event_type"] == "stage_warning" and e["stage"] == "render" for e in audit["events"])
    assert len([r for r in state.requests if r["path"] == "/v1/render/videos"]) == 1
    assert state.video_poll_count == (0 if phase in {"create", "missing_mp4"} else 1)


def test_consecutive_audits_produce_sqlite_regression_diff_and_delete(
    test_client: TestClient,
    mock_b3iq: _MockB3IQServer,
) -> None:
    target = "https://app.example.test/checkout"

    # Run 1: broken page
    r1 = test_client.post("/api/audits", json={"url": target, "include_video": False})
    assert r1.status_code == 202
    a1 = _wait_for_audit(test_client, r1.json()["id"])
    assert a1["status"] == "completed"
    assert a1["regression_diff"]["has_previous"] is False

    # Fix the page HTML and run 2 on same URL (with trailing slash to test normalization!)
    mock_b3iq.state.scrape_html = """<!doctype html>
    <html lang="en">
    <head>
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <meta name="description" content="Fixed checkout page">
      <title>Checkout Fixed</title>
    </head>
    <body>
      <main>
        <h1>Checkout</h1>
        <h2>Order Summary</h2>
        <img src="/card.png" alt="Payment methods">
        <button type="submit">Pay Now</button>
      </main>
    </body>
    </html>"""

    r2 = test_client.post("/api/audits", json={"url": f"{target}/", "include_video": False})
    assert r2.status_code == 202
    a2 = _wait_for_audit(test_client, r2.json()["id"])
    assert a2["status"] == "completed"
    assert a2["previous_audit_id"] == a1["id"]
    assert a2["regression_diff"]["has_previous"] is True
    assert a2["regression_diff"]["score_delta"] > 0
    assert a2["regression_diff"]["trend"] == "improved"
    assert len(a2["regression_diff"]["resolved_findings"]) >= 3

    # History list & filter
    listing = test_client.get("/api/audits?q=checkout")
    assert listing.status_code == 200
    items = listing.json()["items"]
    assert len(items) == 2
    assert items[0]["id"] == a2["id"]
    assert items[0]["regression_trend"] == "improved"

    # Delete first run
    del_resp = test_client.delete(f"/api/audits/{a1['id']}")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True
    assert test_client.get(f"/api/audits/{a1['id']}").status_code == 404


def test_honest_upstream_error_reporting(
    test_client: TestClient,
    mock_b3iq: _MockB3IQServer,
) -> None:
    # 1. Scrape failure fails audit with clear structured error (never fakes data)
    mock_b3iq.state.scrape_http_error = _problem("navigation_failed", "Upstream target refused connection")
    r = test_client.post("/api/audits", json={"url": "https://down.example.test", "include_video": False})
    assert r.status_code == 202
    failed = _wait_for_audit(test_client, r.json()["id"])
    assert failed["status"] == "failed"
    assert failed["error"]["stage"] == "scrape"
    assert failed["error"]["status_code"] == 502
    assert failed["error"]["code"] == "navigation_failed"
    assert failed["error"]["detail"] == "Upstream target refused connection"

    # 2. Inference failure reports honest ai_triage_error while preserving real deterministic findings
    mock_b3iq.state.reset()
    mock_b3iq.state.infer_http_error = _openai_error("infer_backend_unavailable", "Inference worker busy")
    r2 = test_client.post("/api/audits", json={"url": "https://partial.example.test", "include_video": False})
    partial = _wait_for_audit(test_client, r2.json()["id"])
    assert partial["status"] == "completed"
    assert partial["telemetry"]["ai_triage_status"] == "failed"
    assert partial["telemetry"]["ai_triage_error"]["status_code"] == 503
    assert len(partial["findings"]) > 0


def test_audits_read_the_live_page_not_a_saved_copy(test_client: TestClient, mock_b3iq: _MockB3IQServer) -> None:
    run = test_client.post("/api/audits", json={"url": "https://recheck.example.test", "include_video": False})
    assert _wait_for_audit(test_client, run.json()["id"])["status"] == "completed"
    scrapes = [r["body"] for r in mock_b3iq.state.requests if r["path"] == "/v1/vision/scrape"]
    assert [body["max_age_ms"] for body in scrapes] == [0]


def test_long_model_review_is_kept_and_a_cut_off_one_says_so(test_client: TestClient, mock_b3iq: _MockB3IQServer) -> None:
    # A review longer than the old 900-token limit now arrives whole, with the model's own finding.
    mock_b3iq.state.infer_review_tokens = 1300
    run = test_client.post("/api/audits", json={"url": "https://long.example.test", "include_video": False})
    whole = _wait_for_audit(test_client, run.json()["id"])
    assert whole["telemetry"]["ai_triage_status"] == "succeeded"
    assert any(f.get("source") == "ai" for f in whole["findings"])

    # One that still doesn't fit is reported as cut off, not as bad JSON, and the rule-based findings stay.
    mock_b3iq.state.infer_review_tokens = 100_000
    run = test_client.post("/api/audits", json={"url": "https://longer.example.test", "include_video": False})
    cut = _wait_for_audit(test_client, run.json()["id"])
    assert cut["status"] == "completed"
    assert cut["telemetry"]["ai_triage_error"]["code"] == "model_output_truncated"
    assert "cut off" in cut["telemetry"]["ai_triage_error"]["message"]
    assert len(cut["findings"]) > 0


def test_nightly_routine_endpoint(test_client: TestClient, mock_b3iq: _MockB3IQServer) -> None:
    spec = test_client.get("/api/routines/nightly-audit")
    assert spec.status_code == 200
    assert "max_age_ms: 0" in spec.json()["definition"]
    assert "vision/scrape@1" in spec.json()["definition"]
    assert "render/screenshot@1" in spec.json()["definition"]

    run = test_client.post("/api/routines/nightly-audit/run", json={"url": "https://b3iq.org/"})
    assert run.status_code == 200
    payload = run.json()
    assert payload["ok"] is True
    assert payload["run"]["status"] == "succeeded"
    assert payload["run"]["result"]["desktop_screenshot_url"].endswith("desktop.png")

    # One request starts the run and waits up to 60 s for it.
    (started,) = [r for r in mock_b3iq.state.requests if r["path"] == "/v1/routines/nightly-audit/runs"]
    assert started["query"] == "wait=60"
    assert started["body"] == {"input": {"url": "https://b3iq.org/"}}


def test_eval_endpoint_matches_all_eval_cases(test_client: TestClient) -> None:
    cases_path = REPO_ROOT / "evals" / "cases.jsonl"
    schema_path = REPO_ROOT / "evals" / "report.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    required_keys = set(schema["required"])

    lines = [ln.strip() for ln in cases_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) >= 5

    for raw_line in lines:
        case = json.loads(raw_line)
        resp = test_client.post("/api/eval", json=case["input"])
        assert resp.status_code == 200, f"Case {case['id']} failed: {resp.text}"
        out = resp.json()
        assert required_keys.issubset(out.keys())
        assert 0 <= out["score"] <= 100
        assert out["grade"] in {"A", "B", "C", "D", "F"}
        expected_rule = case["expected"]["rule_id"]
        assert expected_rule in out["detected_rule_ids"], f"Case {case['id']} missed {expected_rule}"
        if "min_blockers" in case["expected"]:
            assert out["counts"]["Blocker"] >= case["expected"]["min_blockers"]


def test_invalid_url_rejected(test_client: TestClient) -> None:
    resp = test_client.post("/api/audits", json={"url": "javascript:alert(1)"})
    assert resp.status_code == 422


def test_issue_markdown_renders_resolved_section() -> None:
    md = render_issue_markdown(
        {
            "id": "qa_demo01",
            "url": "https://example.test",
            "score": 92,
            "grade": "A",
            "counts": {"Blocker": 0, "Major": 0, "Minor": 1, "Pass": 4},
            "summary": "Clean build.",
            "findings": [
                {
                    "rule_id": "missing-lang",
                    "severity": "Minor",
                    "category": "Accessibility",
                    "title": "Missing lang",
                    "detail": "Add lang",
                    "fix": "Set lang=en",
                    "regression_status": "new",
                }
            ],
            "regression_diff": {
                "has_previous": True,
                "previous_audit_id": "qa_old",
                "score_delta": 14,
                "new_findings": [{"rule_id": "missing-lang"}],
                "resolved_findings": [{"rule_id": "empty-button", "severity": "Blocker", "title": "Empty button"}],
            },
        }
    )
    assert "### Resolved Since Previous Audit" in md
    assert "Empty button" in md
    assert "*(NEW)*" in md


def test_reconcile_release_readiness_summary_blocks_contradictions() -> None:
    # Grade C with 1 blocker must NOT claim visually ready for release
    fixed = reconcile_release_readiness_summary(
        summary="The page is visually ready for release with a strong, modern layout. Improve code block contrast.",
        score=70,
        grade="C",
        counts={"Blocker": 1, "Major": 0, "Minor": 5, "Pass": 5},
    )
    assert fixed.startswith("Not ready for release yet — 1 release-blocking issue remains")
    assert "visually ready for release" not in fixed.lower()
    assert "Improve code block contrast." in fixed

    # Score < 80 without blockers must still reject "ready for release"
    low_score = reconcile_release_readiness_summary(
        summary="Looks ship-ready overall.",
        score=74,
        grade="C",
        counts={"Blocker": 0, "Major": 2, "Minor": 2, "Pass": 4},
    )
    assert low_score.startswith("Not ready for release yet — Grade C (74/100)")

    # Already accurate negative summary is kept verbatim
    accurate = "Not ready for release until unnamed buttons are labeled."
    assert (
        reconcile_release_readiness_summary(
            summary=accurate,
            score=70,
            grade="C",
            counts={"Blocker": 1, "Major": 0, "Minor": 2, "Pass": 4},
        )
        == accurate
    )

    # Clean Grade A page with zero blockers can keep positive readiness summary
    clean = "The page is ready for release with crisp contrast and valid landmarks."
    assert (
        reconcile_release_readiness_summary(
            summary=clean,
            score=96,
            grade="A",
            counts={"Blocker": 0, "Major": 0, "Minor": 1, "Pass": 6},
        )
        == clean
    )


def test_pipeline_reconciles_contradictory_llm_readiness_summary(
    test_client: TestClient,
    mock_b3iq: _MockB3IQServer,
) -> None:
    mock_b3iq.state.infer_summary_override = (
        "The page is visually ready for release with strong typography. Minor contrast tweaks remain."
    )
    r = test_client.post(
        "/api/audits",
        json={"url": "https://contradiction.example.test/", "include_video": False},
    )
    assert r.status_code == 202
    audit = _wait_for_audit(test_client, r.json()["id"])
    assert audit["status"] == "completed"
    assert audit["counts"]["Blocker"] >= 1
    assert audit["summary"].startswith("Not ready for release yet")
    assert "visually ready for release" not in audit["summary"].lower()
    assert "Minor contrast tweaks remain." in audit["summary"]

    infer_calls = [req for req in mock_b3iq.state.requests if req["path"] == "/v1/infer/chat/completions"]
    assert len(infer_calls) == 1
    system_msg = infer_calls[0]["body"]["messages"][0]["content"]
    assert "NEVER claim the page is 'ready for release'" in system_msg


def test_vision_string_cache_and_render_issue_markdown_score_none(
    test_client: TestClient,
    mock_b3iq: _MockB3IQServer,
) -> None:
    # Vision returning cache="hit" (string instead of dict) must NOT crash pipeline.py
    mock_b3iq.state.scrape_cache_value = "hit"
    r = test_client.post("/api/audits", json={"url": "https://b3iq.org/", "include_video": False})
    assert r.status_code == 202
    audit = _wait_for_audit(test_client, r.json()["id"])
    assert audit["status"] == "completed"
    assert audit["telemetry"]["cache_state"] == "hit"

    # render_issue_markdown with score=None must render N/A (audit failed), never `None/100`
    md = render_issue_markdown(
        {
            "id": "qa_fail01",
            "url": "https://b3iq.org/",
            "score": None,
            "grade": None,
            "error": {"stage": "scrape", "code": "scrape_failed", "message": "Target timed out"},
            "findings": [],
        }
    )
    assert "None/100" not in md
    assert "N/A (audit failed)" in md
    assert "Target timed out" in md


def test_retry_backoff_multimodal_502_fallback_and_b3os_env_fallbacks(
    tmp_path: Path,
    mock_b3iq: _MockB3IQServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The model has a B3OS_* fallback. The API's URL and key are the SDK's to read: with the node's URL in the
    # environment, as inside a sandbox, the app's own client calls the node and sends no key, even when one is set.
    monkeypatch.delenv("B3IQ_API_URL", raising=False)
    monkeypatch.delenv("B3IQ_API_KEY", raising=False)
    monkeypatch.delenv("B3IQ_MODEL", raising=False)
    monkeypatch.setenv("B3OS_API_URL", mock_b3iq.base_url)
    monkeypatch.setenv("B3OS_API_KEY", "b3os_secret_key")
    monkeypatch.setenv("B3OS_MODEL", "b3os/custom")
    assert load_settings().b3iq_model == "b3os/custom"

    # Test transient 503/429 retry recovery + 502 multimodal fallback, with no key sent to the node
    mock_b3iq.state.reset()
    mock_b3iq.state.scrape_failures = [
        _problem("node_unavailable", "worker restarting"),
        _problem("concurrency_limited", "busy"),
    ]
    mock_b3iq.state.infer_vision_error = _openai_error("upstream_error", "Upstream could not fetch signed image URL")
    with TestClient(create_app(settings=_settings(tmp_path / "retry"))) as client:
        r = client.post("/api/audits", json={"url": "https://b3iq.org/", "include_video": False})
        audit = _wait_for_audit(client, r.json()["id"])
        assert audit["status"] == "completed"
        assert audit["telemetry"]["ai_triage_status"] == "succeeded"

        scrape_calls = [req for req in mock_b3iq.state.requests if req["path"] == "/v1/vision/scrape"]
        assert len(scrape_calls) == 3
        assert all(req["auth"] is None for req in scrape_calls)
        shot_calls = [req for req in mock_b3iq.state.requests if req["path"] == "/v1/render/screenshots"]
        assert all(req["auth"] is None for req in shot_calls)
        infer_calls = [req for req in mock_b3iq.state.requests if req["path"] == "/v1/infer/chat/completions"]
        # First multimodal call got 502, second text-only fallback succeeded!
        assert len(infer_calls) == 2
        assert all(req["auth"] is None for req in infer_calls)
        assert isinstance(infer_calls[0]["body"]["messages"][-1]["content"], list)
        assert isinstance(infer_calls[1]["body"]["messages"][-1]["content"], str)

        # Verify exhausted 429 concurrency_limited surfaces human-readable message after 4 attempts
        mock_b3iq.state.reset()
        mock_b3iq.state.scrape_failures = [_problem("concurrency_limited", "max concurrent") for _ in range(4)]
        r2 = client.post("/api/audits", json={"url": "https://b3iq.org/pricing", "include_video": False})
        failed = _wait_for_audit(client, r2.json()["id"])
        assert failed["status"] == "failed"
        assert "concurrency limit" in failed["error"]["message"].lower()
        assert len([req for req in mock_b3iq.state.requests if req["path"] == "/v1/vision/scrape"]) == 4

        # Verify 400 is NEVER retried
        mock_b3iq.state.reset()
        mock_b3iq.state.scrape_http_error = _problem("invalid_url", "The URL must be public")
        r3 = client.post("/api/audits", json={"url": "https://b3iq.org/bad", "include_video": False})
        failed400 = _wait_for_audit(client, r3.json()["id"])
        assert failed400["status"] == "failed"
        assert len([req for req in mock_b3iq.state.requests if req["path"] == "/v1/vision/scrape"]) == 1


def test_the_app_reaches_b3iq_only_through_the_sdk() -> None:
    for module in sorted((REPO_ROOT / "app").glob("*.py")):
        code = module.read_text(encoding="utf-8")
        for library in ("httpx", "requests", "aiohttp", "urllib.request"):
            assert not re.search(rf"^\s*(import|from) {re.escape(library)}\b", code, re.M), (
                f"app/{module.name} imports {library}: call B3IQ through the b3iq SDK"
            )


def test_delete_active_audit_cancels_cleanly_without_fk_error(
    test_client: TestClient,
    mock_b3iq: _MockB3IQServer,
) -> None:
    mock_b3iq.state.scrape_delay_s = 0.25
    r = test_client.post("/api/audits", json={"url": "https://b3iq.org/slow", "include_video": False})
    assert r.status_code == 202
    audit_id = r.json()["id"]
    del_resp = test_client.delete(f"/api/audits/{audit_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True
    assert test_client.get(f"/api/audits/{audit_id}").status_code == 404


def test_monitor_off_by_default_and_capture_routine_is_manual(test_client: TestClient) -> None:
    status = test_client.get("/api/monitor").json()
    assert not status["available"] and not status["enabled"]
    assert status["next_run_at"] is None
    assert test_client.put("/api/monitor", json={"url": "example.com"}).status_code == 403
    spec = test_client.get("/api/routines/nightly-audit").json()
    assert spec["schedule"] == "Manual only"
    assert "cron:" not in spec["definition"]


def test_monitor_opt_in_restart_and_comparison(tmp_path: Path, mock_b3iq: _MockB3IQServer) -> None:
    target = {"url": "https://example.com/plans"}
    key = "test-only-monitor-key-123456"
    headers = {"X-QA-Monitor-Key": key}
    settings = replace(load_settings(), data_dir=tmp_path, demo_mode=False, monitor_key=key)
    mock_b3iq.state.reset()
    with TestClient(_live_app(settings, mock_b3iq)) as client:
        assert client.put("/api/monitor", json=target).status_code == 403
        for invalid in ["127.0.0.1", "localhost", "file:///etc", "https://name:x@example.org",
                        "example.local", "https://example.com:8080", "foo.internal", "0x7f.0.0.1"]:
            assert client.put("/api/monitor", json={"url": invalid}, headers=headers).status_code == 422
        saved = client.put("/api/monitor", json=target, headers=headers)
        assert saved.status_code == 200 and key not in saved.text
        due = datetime.fromisoformat(saved.json()["next_run_at"])
        assert due.hour == 6 and due.minute == 0
        assert client.put("/api/monitor", json=target, headers=headers).json() == saved.json()
        assert client.put("/api/monitor", json={"url": "example.org"}, headers=headers).status_code == 409
        assert not mock_b3iq.state.requests

    with TestClient(_live_app(settings, mock_b3iq)) as client:
        assert client.get("/api/monitor").json() == saved.json()
        monitor = client.app.state.monitor

        def tick(now: datetime) -> None:
            client.portal.call(monitor.tick, now)

        tick(due - timedelta(seconds=1))
        assert not mock_b3iq.state.requests
        tick(due)
        tick(due)
        audit_id = client.get("/api/monitor").json()["latest"]["id"]
        baseline = _wait_for_audit(client, audit_id)
        assert baseline["status"] == "completed" and not baseline["include_video"]
        assert not baseline["regression_diff"]["has_previous"]
        assert baseline["telemetry"]["scheduled"]
        assert [r["path"] for r in mock_b3iq.state.requests].count("/v1/vision/scrape") == 1
        assert not any("/videos" in r["path"] for r in mock_b3iq.state.requests)

        mock_b3iq.state.scrape_html = '''<!doctype html><html lang="en"><head><title>Plans</title>
        <meta name="viewport" content="width=device-width,initial-scale=1"></head>
        <body><main><input type="email"></main></body></html>'''
        tick(due + timedelta(days=1))
        second = client.get("/api/monitor").json()["latest"]["id"]
        report = _wait_for_audit(client, second)
        assert report["previous_audit_id"] == audit_id
        latest = client.get("/api/monitor").json()["latest"]
        assert latest["new_count"] and latest["resolved_count"]
        assert latest["scheduled"] and latest["id"] == second

        # A manual check close to the daily slot suppresses duplicate work.
        store = client.app.state.store
        now = datetime.now(timezone.utc)
        slot = store.get_monitor()
        assert store.advance_monitor(slot, int(now.timestamp()), None)
        assert not store.advance_monitor(slot, int(now.timestamp()), None)
        tick(now)
        assert "recent" in client.get("/api/monitor").json()["last_skip"]
        assert client.get("/api/audits").json()["total"] == 2
        assert client.delete("/api/monitor", headers={"X-QA-Monitor-Key": "wrong"}).status_code == 403
        assert not client.delete("/api/monitor", headers=headers).json()["enabled"]
        tick(due + timedelta(days=2))
        assert client.get("/api/audits").json()["total"] == 2

    with TestClient(_live_app(settings, mock_b3iq)) as client:
        assert not client.get("/api/monitor").json()["enabled"]


def test_monitor_missed_slot_and_demo_isolation(tmp_path: Path) -> None:
    cfg = replace(load_settings(), data_dir=tmp_path, demo_mode=True, monitor_key="")
    with TestClient(create_app(cfg)) as client:
        assert client.put("/api/monitor", json={"url": "example.org"}).json()["enabled"]
        store = client.app.state.store
        now = datetime.now(timezone.utc)
        store.advance_monitor(store.get_monitor(), int((now - timedelta(days=3)).timestamp()), None)
        stale = store.create_audit(
            url="https://example.org", normalized_url="https://example.org/",
            goal="test", include_video=False, stealth=False, scheduled=True,
        )

    with TestClient(create_app(cfg)) as client:
        status = client.get("/api/monitor").json()
        assert status["last_skip"] and datetime.fromisoformat(status["next_run_at"]) > now
        assert status["latest"]["id"] == stale["id"] and status["latest"]["status"] == "failed"
        assert client.get("/api/audits").json()["total"] == 1

    live = replace(cfg, demo_mode=False, monitor_key="valid-key-for-live-mode-test")
    with TestClient(create_app(live)) as client:
        status = client.get("/api/monitor").json()
        assert status["available"] and not status["enabled"]


def test_monitor_key_removal_disarms_schedule(tmp_path: Path) -> None:
    key = "operator-key-removal-test-123"
    cfg = replace(load_settings(), data_dir=tmp_path, demo_mode=False, monitor_key=key)
    with TestClient(create_app(cfg)) as client:
        saved = client.put("/api/monitor", json={"url": "example.org"}, headers={"X-QA-Monitor-Key": key})
        assert saved.json()["enabled"]
    with TestClient(create_app(replace(cfg, monitor_key=""))) as client:
        assert not client.get("/api/monitor").json()["enabled"]
    with TestClient(create_app(cfg)) as client:
        assert not client.get("/api/monitor").json()["enabled"]


def test_audit_baselines_isolate_samples_and_retain_legacy_history(tmp_path: Path) -> None:
    from app.db import AuditStore

    store = AuditStore(tmp_path / "history.db")
    store.init()
    try:
        url = "https://example.com/pricing"
        def row(mode):
            return store.create_audit(
                url=url, normalized_url=url, goal="test", include_video=False, stealth=False, demo_mode=mode,
            )["id"]
        live, demo, legacy = row(False), row(True), row(None)
        for key in [live, demo, legacy]:
            store.update_audit(key, status="completed")
        store.update_audit(legacy, telemetry={"scrape_tier": "demo"})
        assert store.latest_summary(url, demo_mode=False)["id"] == live
        assert store.get_previous_completed_audit(url, exclude_audit_id=demo, demo_mode=True)["id"] == legacy
        assert store.get_previous_completed_audit(url, exclude_audit_id=live, demo_mode=False) is None
        assert "simulated" in render_issue_markdown(store.get_audit(legacy))
        assert "simulated" not in render_issue_markdown(store.get_audit(live))
    finally:
        store.close()


def test_simulated_blocker_and_model_observation_have_distinct_capture_evidence(tmp_path: Path) -> None:
    import base64

    settings = replace(load_settings(), data_dir=tmp_path, demo_mode=True)
    with TestClient(create_app(settings=settings)) as client:
        run = client.post("/api/audits", json={"url": "https://example.com/pricing", "include_video": False})
        audit = _wait_for_audit(client, run.json()["id"])
        findings = {f["rule_id"]: f for f in audit["findings"]}
        blocker = findings["empty-button"]
        assert blocker["severity"] == "Blocker" and blocker["source"] == "static"
        assert "menu-toggle" in blocker["evidence"]
        assert findings["ai-design-1"]["severity"] == "Minor"
        for key, h in [("desktop_screenshot", 62), ("mobile_screenshot", 30)]:
            shot = audit["media"][key]
            bounds = shot["page_state"]["capture_bounds"]
            assert bounds["ai-design-1"]["height"] == h
            menu = bounds["empty-button"]
            assert menu["width"] == menu["height"] == 44
            svg = base64.b64decode(shot["url"].split(",")[1]).decode()
            assert f"""translate({menu['x']} {menu['y']})""" in svg
            assert 'id="menu-toggle"' in svg
