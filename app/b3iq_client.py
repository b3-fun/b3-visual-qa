"""Async HTTP client for B3IQ platform endpoints (Vision, Render, Inference, Routines)."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from app.config import Settings

RETRYABLE_STATUSES = {429, 503}
MAX_RETRY_AFTER_S = 6.0


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    raw = header_value.strip()
    if not raw:
        return None
    try:
        return max(0.0, min(float(raw), MAX_RETRY_AFTER_S))
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = (dt - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, min(delta, MAX_RETRY_AFTER_S))
    except (TypeError, ValueError):
        return None


def _format_transient_message(path: str, status: int, code: str, msg: str) -> str:
    code_l = (code or "").lower()
    msg_l = (msg or "").lower()
    if status == 429 and (code_l == "concurrency_limited" or "concurrency" in msg_l):
        return (
            "B3IQ concurrency limit reached after retries — too many active jobs are running right now. "
            f"Please retry once an active run finishes. ({msg})"
        )
    if status == 429:
        return f"B3IQ {path} rate-limited after retries. Please wait a moment and try again. ({msg})"
    if status == 503 and (code_l == "node_unavailable" or "node_unavailable" in msg_l):
        return f"B3IQ worker node temporarily unavailable after retries ({path}). Please try again shortly. ({msg})"
    return f"B3IQ {path} returned HTTP {status}: {msg}"


class B3IQAPIError(Exception):
    """Structured upstream B3IQ error — never silently hidden in production."""

    def __init__(
        self,
        *,
        stage: str,
        endpoint: str,
        message: str,
        status_code: int | None = None,
        code: str = "upstream_error",
        detail: str | None = None,
    ) -> None:
        super().__init__(message)
        self.stage = stage
        self.endpoint = endpoint
        self.message = message
        self.status_code = status_code
        self.code = code
        self.detail = detail or message

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "endpoint": self.endpoint,
            "code": self.code,
            "status_code": self.status_code,
            "message": self.message,
            "detail": self.detail,
        }


def _extract_error_info(resp: httpx.Response) -> tuple[str, str]:
    try:
        data = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                code = str(err.get("code") or err.get("type") or f"http_{resp.status_code}")
                msg = str(err.get("message") or err.get("detail") or resp.text[:300])
                return code, msg
            code = str(data.get("code") or f"http_{resp.status_code}")
            msg = str(data.get("detail") or data.get("message") or resp.text[:300])
            return code, msg
    except Exception:
        pass
    return f"http_{resp.status_code}", (resp.text or f"HTTP {resp.status_code}")[:300]


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    # Fallback: extract outermost JSON object if the model prefixed prose
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(text[start : end + 1])
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("Model response did not contain a valid JSON object")


class B3IQClient:
    """Real B3IQ API client using http://127.0.0.1:7700 grant auth in-sandbox or B3IQ_API_KEY locally."""

    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            base_url=settings.b3iq_api_url,
            timeout=httpx.Timeout(settings.http_timeout_s, connect=10.0),
        )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def _headers(self, *, openai_compat: bool = False) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.settings.has_explicit_api_key:
            headers["Authorization"] = f"Bearer {self.settings.b3iq_api_key.strip()}"
        elif openai_compat:
            # Inside a B3IQ sandbox, the sandbox grant authenticates the request;
            # OpenAI wire format expects a placeholder Authorization header.
            headers["Authorization"] = "Bearer in-sandbox"
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        stage: str,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        openai_compat: bool = False,
        timeout_s: float | None = None,
    ) -> tuple[dict[str, Any], float]:
        t0 = time.perf_counter()
        retry_delays = self.settings.retry_delays
        max_attempts = 1 + len(retry_delays)
        resp: httpx.Response | None = None

        for attempt in range(max_attempts):
            try:
                resp = await self._client.request(
                    method,
                    path,
                    json=json_body,
                    params=params,
                    headers=self._headers(openai_compat=openai_compat),
                    timeout=timeout_s or self.settings.http_timeout_s,
                )
            except httpx.TimeoutException as exc:
                raise B3IQAPIError(
                    stage=stage,
                    endpoint=path,
                    code="upstream_timeout",
                    message=f"B3IQ request timed out calling {method} {path}",
                    detail=str(exc),
                ) from exc
            except httpx.HTTPError as exc:
                raise B3IQAPIError(
                    stage=stage,
                    endpoint=path,
                    code="connection_error",
                    message=f"Could not reach B3IQ API at {self.settings.b3iq_api_url}{path}",
                    detail=str(exc),
                ) from exc

            if resp.status_code in RETRYABLE_STATUSES and attempt < len(retry_delays):
                base_delay = retry_delays[attempt]
                if base_delay > 0:
                    retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
                    await asyncio.sleep(retry_after if retry_after is not None else base_delay)
                continue

            if resp.status_code >= 400:
                code, msg = _extract_error_info(resp)
                raise B3IQAPIError(
                    stage=stage,
                    endpoint=path,
                    status_code=resp.status_code,
                    code=code,
                    message=_format_transient_message(path, resp.status_code, code, msg),
                    detail=msg,
                )
            break

        assert resp is not None
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

        try:
            payload = resp.json()
        except ValueError as exc:
            raise B3IQAPIError(
                stage=stage,
                endpoint=path,
                status_code=resp.status_code,
                code="invalid_json",
                message=f"B3IQ {path} returned non-JSON body",
                detail=resp.text[:300],
            ) from exc

        return payload, elapsed_ms

    async def scrape(self, url: str, *, stealth: bool = False) -> tuple[dict[str, Any], float]:
        body: dict[str, Any] = {
            "url": url,
            "formats": ["markdown", "html", "links"],
            "only_main_content": False,
        }
        if stealth:
            body["proxy"] = "auto"
        return await self._request("POST", "/v1/vision/scrape", stage="scrape", json_body=body)

    async def capture_screenshot(
        self,
        url: str,
        *,
        width: int = 1440,
        height: int = 900,
        img_format: str = "png",
        dpr: int = 1,
        wait_until: str = "networkidle",
        wait_for_ms: int = 2500,
        style: dict[str, str] | None = None,
    ) -> tuple[dict[str, Any], float]:
        body: dict[str, Any] = {
            "url": url,
            "viewport": {"width": width, "height": height},
            "dpr": dpr,
            "format": img_format,
            "wait_until": wait_until,
            "wait_for_ms": wait_for_ms,
            "overlays": "remove",
        }
        if style:
            body["style"] = style
        return await self._request("POST", "/v1/render/screenshots", stage="render", json_body=body)

    async def create_video(self, url: str) -> tuple[dict[str, Any], float]:
        # Render's goal planner may click or type into real controls. Keep the
        # review question in inference only and capture the same desktop viewport
        # as the screenshot, without selectors, hidden overlays or navigation.
        body: dict[str, Any] = {
            "source": {"url": url},
            "viewport": {"width": 1440, "height": 900},
            "beats": [
                {"say": "First screen", "do": [{"kind": "wait", "ms": 2000}], "hold_ms": 800},
                {
                    "say": "Scroll down",
                    "do": [{"kind": "scroll", "by": {"x": 0, "y": 600}, "duration_ms": 1600}],
                    "hold_ms": 1200,
                },
                {
                    "say": "Return to the top",
                    "do": [{"kind": "scroll", "to": {"x": 0, "y": 0}, "duration_ms": 1200}],
                    "hold_ms": 900,
                },
            ],
            "voice": None,
            "camera": {"style": "off"},
            "captions": {"burn_in": "none", "sidecars": ["vtt"]},
            "formats": ["mp4", "gif", "poster"],
            "output": {"width": 1280, "height": 720, "fps": 24},
        }
        return await self._request("POST", "/v1/render/videos", stage="render", json_body=body)

    async def get_video(self, video_id: str) -> tuple[dict[str, Any], float]:
        return await self._request("GET", f"/v1/render/videos/{video_id}", stage="render")

    async def run_nightly_routine(self, url: str) -> tuple[dict[str, Any], float]:
        return await self._request(
            "POST",
            "/v1/routines/nightly-audit/runs",
            stage="routine",
            params={"wait": 60},
            json_body={"input": {"url": url}},
            timeout_s=75.0,
        )

    async def synthesize_report(
        self,
        *,
        url: str,
        goal: str,
        static_result: dict[str, Any],
        markdown_excerpt: str,
        render_meta: dict[str, Any],
        previous_audit: dict[str, Any] | None,
        desktop_screenshot_url: str | None = None,
    ) -> tuple[dict[str, Any], float]:
        schema = {
            "type": "object",
            "additionalProperties": False,
            "required": ["summary", "design_notes", "score_adjustment", "ai_findings"],
            "properties": {
                "summary": {"type": "string"},
                "design_notes": {"type": "string"},
                "score_adjustment": {"type": "integer", "minimum": -15, "maximum": 10},
                "ai_findings": {
                    "type": "array",
                    "maxItems": 6,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["severity", "category", "title", "detail", "fix"],
                        "properties": {
                            "severity": {"type": "string", "enum": ["Blocker", "Major", "Minor"]},
                            "category": {"type": "string"},
                            "title": {"type": "string"},
                            "detail": {"type": "string"},
                            "fix": {"type": "string"},
                        },
                    },
                },
            },
        }

        system_prompt = (
            "You are a principal design engineer and QA lead reviewing a web page capture. "
            "Produce a concise, concrete Visual QA & Design Review JSON object grounded strictly in the provided "
            "DOM metrics, deterministic findings, page content, screenshot (if provided), and prior audit baseline. "
            "NEVER repeat, rephrase, or duplicate any deterministic finding already present in static_result.findings — "
            "only emit genuinely new visual, hierarchy, spacing, contrast, or layout observations visible in the capture. "
            "Whenever deterministic findings include any Blocker (Blocker > 0) or the score is below 80, "
            "you MUST NEVER claim the page is 'ready for release', 'visually ready for release', or 'ship-ready' — "
            "explicitly state that release is blocked or not ready yet until blocking issues are resolved. "
            "Never invent defects not supported by evidence. Avoid marketing hype. Keep fixes specific and code-level."
        )

        prev_block = "None (first recorded baseline for this URL)."
        if previous_audit:
            prev_block = json.dumps(
                {
                    "previous_audit_id": previous_audit.get("id"),
                    "previous_score": previous_audit.get("score"),
                    "previous_counts": previous_audit.get("counts"),
                    "previous_finding_titles": [
                        f.get("title")
                        for f in (previous_audit.get("findings") or [])
                        if f.get("severity") != "Pass"
                    ][:10],
                },
                indent=2,
            )

        blockers_count = int((static_result.get("counts") or {}).get("Blocker") or 0)
        user_text = (
            f"Target URL: {url}\n"
            f"Review focus: {goal}\n"
            f"Deterministic Baseline Score: {static_result['score']}/100 ({static_result['grade']}) · {blockers_count} Blocker(s)\n"
            f"DOM Metrics: {json.dumps(static_result['metrics'])}\n"
            f"Deterministic Findings:\n{json.dumps([f for f in static_result['findings'] if f['severity'] != 'Pass'][:12], indent=2)}\n"
            f"Render Metadata: {json.dumps(render_meta)}\n"
            f"Previous Audit Baseline:\n{prev_block}\n\n"
            f"Page Markdown Excerpt:\n{markdown_excerpt[:3200]}\n\n"
            "Return JSON with:\n"
            "- summary: 1-2 direct, concise sentences summarizing release readiness and regression changes. "
            "If Blockers > 0 or score < 80, NEVER say 'ready for release' — state clearly that release is blocked until blockers are resolved.\n"
            "- design_notes: Address the review focus first. Use visible details about layout, legibility, and actions. "
            "Do not claim an interaction was tested. If the capture cannot answer the question, say so.\n"
            "- score_adjustment: integer between -15 and +10 adjusting the deterministic baseline for visual/UX quality.\n"
            "- ai_findings: 0 to 4 NEW visual/UX/content findings NOT already covered by the deterministic list."
        )

        def build_body(with_image: bool) -> dict[str, Any]:
            if with_image and desktop_screenshot_url and desktop_screenshot_url.startswith("http"):
                user_content: Any = [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {"url": desktop_screenshot_url}},
                ]
            else:
                user_content = user_text
            return {
                "model": self.settings.b3iq_model,
                "temperature": 0.1,
                "max_tokens": 900,
                "chat_template_kwargs": {"enable_thinking": False},
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "visual_qa_review",
                        "strict": True,
                        "schema": schema,
                    },
                },
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
            }

        use_vision = bool(desktop_screenshot_url and desktop_screenshot_url.startswith("http"))
        try:
            raw_resp, elapsed_ms = await self._request(
                "POST",
                "/v1/infer/chat/completions",
                stage="triage",
                json_body=build_body(use_vision),
                openai_compat=True,
            )
        except B3IQAPIError as exc:
            # If the routed model is text-only or upstream cannot fetch signed Render URLs, retry cleanly text-only.
            if use_vision and exc.status_code in {400, 415, 422, 500, 502}:
                raw_resp, elapsed_ms = await self._request(
                    "POST",
                    "/v1/infer/chat/completions",
                    stage="triage",
                    json_body=build_body(False),
                    openai_compat=True,
                )
            else:
                raise

        choices = raw_resp.get("choices") or []
        content = ""
        if choices and isinstance(choices[0], dict):
            content = str((choices[0].get("message") or {}).get("content") or "")
        try:
            parsed = _extract_json_object(content)
        except Exception as exc:
            raise B3IQAPIError(
                stage="triage",
                endpoint="/v1/infer/chat/completions",
                code="invalid_model_json",
                message="Inference model returned invalid JSON for Visual QA triage",
                detail=f"{exc}: {content[:240]}",
            ) from exc

        parsed["_meta"] = {
            "model": raw_resp.get("model") or self.settings.b3iq_model,
            "usage": raw_resp.get("usage") or {},
        }
        return parsed, elapsed_ms


class DemoB3IQClient(B3IQClient):
    """Explicit offline demo client active ONLY when DEMO_MODE=1."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings, http_client=None)
        self._video_polls: dict[str, int] = {}

    async def aclose(self) -> None:
        return None

    @staticmethod
    def _trial_button(width: int) -> dict[str, int]:
        # The sample finding compares this exact control on both viewports.
        if width <= 480:
            return {"x": 254, "y": 696, "width": 108, "height": 30}
        return {"x": 860, "y": 693, "width": 176, "height": 62}

    @staticmethod
    def _menu_button(width: int) -> dict[str, int]:
        # The icon-only control in both the sample markup and screenshot.
        return {"x": 322 if width <= 480 else 1314, "y": 17 if width <= 480 else 38,
                "width": 44, "height": 44}

    def _svg_data_uri(self, label: str, url: str, width: int, height: int) -> str:
        mobile = width <= 480
        w, h = (390, 844) if mobile else (1440, 900)
        cta = self._trial_button(width)
        menu = self._menu_button(width)
        cx = cta["x"] + cta["width"] // 2
        cy = cta["y"] + cta["height"] // 2
        plans = []
        for i, (name, price, detail) in enumerate((
            ("Starter", "$9", "1 workspace · 3 members"),
            ("Studio", "$29", "5 workspaces · 15 members"),
        )):
            x, y = (28, 202 + i * 202) if mobile else (188 + i * 548, 320)
            scale = 0.65 if mobile else 1
            plans.append(f"""
              <g transform="translate({x} {y}) scale({scale})">
                <rect width="516" height="280" rx="22" fill="white" stroke="#d4d4d8" stroke-width="2"/>
                <text x="36" y="63" font-size="32" font-weight="600">{name}</text>
                <text x="36" y="148" font-size="68" font-weight="700">{price}</text>
                <text x="178" y="145" font-size="25" fill="#52525b">/ month</text>
                <path d="M36 182h444" stroke="#e4e4e7" stroke-width="2"/>
                <path d="m39 228 8 8 14-17" stroke="#0c3eff" fill="none" stroke-width="4"/>
                <text x="77" y="236" font-size="25" fill="#3f3f46">{detail}</text>
              </g>""")
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"
            viewBox="0 0 {w} {h}" font-family="Arial, sans-serif" fill="#27272a">
          <rect width="{w}" height="{h}" fill="#fafafa"/>
          <path d="M0 {78 if mobile else 120}h{w}" stroke="#e4e4e7" stroke-width="2"/>
          <g transform="translate({28 if mobile else 82} {32 if mobile else 42}) scale({0.55 if mobile else 1})">
            <path d="M0 0h16v38H0zm24 0h16v38H24z" fill="#0c3eff"/>
            <text x="56" y="31" font-size="34" font-weight="700">Sample site</text>
            <text x="{390 if mobile else 938}" y="29" font-size="26" font-weight="600">Pricing</text>
            <text x="1056" y="29" font-size="26" fill="#52525b">Changelog</text>
          </g>
          <g transform="translate({menu['x']} {menu['y']})">
            <rect id="menu-toggle" width="44" height="44" rx="9" fill="#eeeef0"/>
            <path d="M11 15h22m-22 7h22m-22 7h22" stroke="#27272a" stroke-linecap="round" stroke-width="2.6"/>
          </g>
          <text x="{w//2}" y="{139 if mobile else 226}" text-anchor="middle" font-size="{32 if mobile else 65}" font-weight="700">Monthly plans</text>
          <text x="{w//2}" y="{170 if mobile else 276}" text-anchor="middle" fill="#52525b" font-size="{16 if mobile else 28}">Start with a 14-day trial.</text>
          {''.join(plans)}
          <rect x="{28 if mobile else 404}" y="{686 if mobile else 693}" width="{216 if mobile else 440}" height="{50 if mobile else 62}" rx="9" fill="white" stroke="#d4d4d8" stroke-width="2"/>
          <text x="{42 if mobile else 424}" y="{cy+5 if mobile else cy+8}" font-size="{16 if mobile else 24}" fill="#71717a">Work email</text>
          <rect x="{cta['x']}" y="{cta['y']}" width="{cta['width']}" height="{cta['height']}" rx="8" fill="#27272a"/>
          <text x="{cx}" y="{cy+5 if mobile else cy+8}" text-anchor="middle" fill="white" font-size="{15 if mobile else 24}" font-weight="600">Start trial</text>
        </svg>"""
        encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
        return f"data:image/svg+xml;base64,{encoded}"

    async def scrape(self, url: str, *, stealth: bool = False) -> tuple[dict[str, Any], float]:
        html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Demo Preview — {url}</title>
</head>
<body>
  <header><nav><a href="#pricing">Pricing</a><a href="#missing-anchor">Changelog</a></nav></header>
  <main id="pricing">
    <h1>Demo Staging Surface</h1>
    <h3>Monthly Plans</h3>
    <div style="width: 960px; color: #b8bcc8; background-color: #ffffff;">Fixed width comparison strip</div>
    <img src="/assets/hero-dashboard.png">
    <button id="menu-toggle"><svg aria-hidden="true"></svg></button>
    <form><input type="email" placeholder="Work email"><button type="submit">Start trial</button></form>
  </main>
</body>
</html>"""
        return (
            {
                "object": "scrape",
                "url": url,
                "final_url": url,
                "status_code": 200,
                "tier": "demo",
                "cache": {"state": "bypass", "age_s": 0},
                "markdown": f"# Demo Staging Surface\n\nPreview content for {url}.",
                "html": html,
                "links": [f"{url.rstrip('/')}/#pricing", f"{url.rstrip('/')}/#missing-anchor"],
                "metadata": {"title": f"Demo Preview — {url}", "language": "en"},
                "page_state": {"state": "ok"},
                "warnings": [],
            },
            18.4,
        )

    async def capture_screenshot(
        self,
        url: str,
        *,
        width: int = 1440,
        height: int = 900,
        img_format: str = "png",
        dpr: int = 1,
        wait_until: str = "networkidle",
        wait_for_ms: int = 2500,
        style: dict[str, str] | None = None,
    ) -> tuple[dict[str, Any], float]:
        label = "Mobile Capture" if width <= 480 else "Desktop Capture"
        image = self._svg_data_uri(label, url, width, height)
        return (
            {
                "id": f"shot_demo_{width}x{height}",
                "status": "succeeded",
                "status_code": 200,
                "final_url": url,
                "format": "svg",
                "page_state": {
                    "state": "ok",
                    "capture_bounds": {
                        "ai-design-1": self._trial_button(width),
                        "empty-button": self._menu_button(width),
                    },
                },
                "warnings": [],
                "artifacts": [
                    {
                        "id": f"art_demo_{width}",
                        "kind": "image",
                        "content_type": "image/svg+xml",
                        "width": width,
                        "height": height,
                        "bytes": len(base64.b64decode(image.partition(",")[2])),
                        "url": image,
                    }
                ],
            },
            24.0,
        )

    async def create_video(self, url: str) -> tuple[dict[str, Any], float]:
        vid = f"vid_demo_{int(time.time() * 1000) % 100000}"
        self._video_polls[vid] = 0
        return (
            {
                "id": vid,
                "status": "queued",
                "queue_position": 1,
            },
            12.5,
        )

    async def get_video(self, video_id: str) -> tuple[dict[str, Any], float]:
        step = self._video_polls.get(video_id, 0) + 1
        self._video_polls[video_id] = step
        if step == 1:
            return (
                {
                    "id": video_id,
                    "status": "running",
                    "phase": "compose",
                    "goal": {"beats": [{"say": "Inspect hero CTA and pricing navigation.", "do": []}]},
                },
                8.2,
            )
        return (
            {
                "id": video_id,
                "status": "succeeded",
                "phase": "done",
                "goal": {
                    "beats": [
                        {"title": "Hero & Navigation", "say": "Verify top navigation and hero CTA focus state."},
                        {"title": "Pricing Controls", "say": "Scroll to fixed-width comparison strip and email signup."},
                    ]
                },
                "result": {
                    "duration_s": 6.4,
                    "artifacts": [
                        {
                            "kind": "poster",
                            "url": self._svg_data_uri("Video Poster", "demo://repro", 1280, 720),
                        }
                    ],
                },
            },
            9.1,
        )

    async def run_nightly_routine(self, url: str) -> tuple[dict[str, Any], float]:
        return (
            {
                "id": "run_demo_nightly",
                "status": "succeeded",
                "result": {
                    "url": url,
                    "final_url": url,
                    "status_code": 200,
                    "title": f"Demo Preview — {url}",
                    "links_count": 2,
                    "desktop_screenshot_url": self._svg_data_uri("Desktop Routine", url, 1440, 900),
                    "mobile_screenshot_url": self._svg_data_uri("Mobile Routine", url, 390, 844),
                },
                "steps": [
                    {"id": "scrape_dom", "status": "succeeded", "duration_ms": 18.0},
                    {"id": "desktop_shot", "status": "succeeded", "duration_ms": 24.0},
                    {"id": "mobile_shot", "status": "succeeded", "duration_ms": 22.0},
                ],
            },
            35.0,
        )

    async def synthesize_report(
        self,
        *,
        url: str,
        goal: str,
        static_result: dict[str, Any],
        markdown_excerpt: str,
        render_meta: dict[str, Any],
        previous_audit: dict[str, Any] | None,
        desktop_screenshot_url: str | None = None,
    ) -> tuple[dict[str, Any], float]:
        return (
            {
                "summary": (
                    f"Sample pricing page · {static_result['score']}/100. "
                    "The comparison strip overflows on mobile and the icon button needs a name."
                ),
                "design_notes": (
                    "Let the comparison strip wrap on small screens. Label the email field and use a larger tap target for Start trial."
                ),
                "score_adjustment": 0,
                "ai_findings": [
                    {
                        "severity": "Minor",
                        "category": "Visual Hierarchy",
                        "title": "Start trial is only 30 px tall on mobile",
                        "detail": "The button shrinks from 62 px on desktop to 30 px on mobile, below the adjacent 50 px email field.",
                        "fix": "Set min-height: 44px on primary buttons and use responsive clamp() spacing.",
                    }
                ],
                "_meta": {"model": "demo/offline", "usage": {"prompt_tokens": 0, "completion_tokens": 0}},
            },
            15.0,
        )
