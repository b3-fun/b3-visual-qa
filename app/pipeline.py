"""Multi-stage Visual QA pipeline orchestrator with persisted SSE event streaming."""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from typing import Any

from app.analyzer import (
    analyze_page,
    build_deterministic_summary,
    compute_regression_diff,
    count_by_severity,
    reconcile_release_readiness_summary,
    score_to_grade,
    sort_findings,
)
from app.b3iq_client import B3IQAPIError, B3IQClient
from app.config import Settings
from app.db import AuditStore, utc_now_iso
from app.models import DEFAULT_WALKTHROUGH_GOAL, normalize_url


def _extract_screenshot_media(resp: dict[str, Any], *, label: str, width: int, height: int) -> dict[str, Any]:
    artifacts = resp.get("artifacts") or []
    primary = artifacts[0] if artifacts and isinstance(artifacts[0], dict) else {}
    return {
        "label": label,
        "id": resp.get("id"),
        "artifact_id": primary.get("id"),
        "url": primary.get("url"),
        "format": primary.get("format") or resp.get("format") or "png",
        "width": primary.get("width") or resp.get("width") or width,
        "height": primary.get("height") or resp.get("height") or height,
        "bytes": primary.get("bytes"),
        "expires_at": primary.get("expires_at") or primary.get("url_expires_at"),
        "status_code": resp.get("status_code"),
        "page_state": resp.get("page_state"),
        "warnings": resp.get("warnings") or [],
    }


def _extract_video_phase(resp: dict[str, Any], default: str) -> str:
    if resp.get("phase"):
        return str(resp["phase"])
    progress = resp.get("progress")
    if isinstance(progress, dict):
        done = progress.get("completed")
        total = progress.get("total")
        unit = progress.get("unit") or "steps"
        if isinstance(done, int) and isinstance(total, int) and total > 0:
            return f"{done}/{total} {unit}"
        if isinstance(done, int):
            return f"{done} {unit}"
    goal = resp.get("goal")
    if isinstance(goal, dict) and goal.get("state"):
        return str(goal["state"])
    return default


def _extract_video_artifacts(resp: dict[str, Any]) -> dict[str, Any]:
    result = resp.get("result") or {}
    artifacts = result.get("artifacts") or resp.get("artifacts") or []
    mp4_url = None
    gif_url = None
    poster_url = resp.get("poster_url")
    vtt_url = None
    for art in artifacts:
        if not isinstance(art, dict):
            continue
        kind = str(art.get("kind") or art.get("format") or "").lower()
        url = art.get("url")
        if not url:
            continue
        clean_path = str(url).lower().split("?")[0]
        if kind == "mp4" or (not mp4_url and clean_path.endswith(".mp4")):
            mp4_url = url
        elif kind == "gif" or (not gif_url and clean_path.endswith(".gif")):
            gif_url = url
        elif kind == "poster" or (not poster_url and kind in {"webp", "jpg", "jpeg", "png"}):
            poster_url = url
        elif kind in {"vtt", "captions", "srt"} or clean_path.endswith(".vtt"):
            vtt_url = url

    duration_s = result.get("duration_s")
    if duration_s is None and isinstance(result.get("duration_ms"), (int, float)):
        duration_s = round(float(result["duration_ms"]) / 1000.0, 2)

    goal_obj = resp.get("goal")
    planned_beats = goal_obj.get("beats") if isinstance(goal_obj, dict) and isinstance(goal_obj.get("beats"), list) else []

    return {
        "mp4_url": mp4_url,
        "gif_url": gif_url,
        "poster_url": poster_url,
        "vtt_url": vtt_url,
        "duration_s": duration_s,
        "planned_beats": planned_beats,
    }


class AuditPipeline:
    """Runs asynchronous multi-stage Visual QA audits and broadcasts live SSE events."""

    def __init__(self, settings: Settings, store: AuditStore, client: B3IQClient) -> None:
        self.settings = settings
        self.store = store
        self.client = client
        self._tasks: dict[str, asyncio.Task[Any]] = {}
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any] | None]]] = defaultdict(set)
        self._deleted_ids: set[str] = set()

    def start_audit(
        self,
        *,
        url: str,
        goal: str | None = None,
        include_video: bool = True,
        stealth: bool = False,
        scheduled: bool = False,
    ) -> dict[str, Any]:
        resolved_goal = (goal or "").strip() or DEFAULT_WALKTHROUGH_GOAL
        record = self.store.create_audit(
            url=url,
            normalized_url=normalize_url(url),
            goal=resolved_goal,
            include_video=include_video,
            stealth=stealth,
            scheduled=scheduled,
            demo_mode=self.settings.demo_mode,
        )
        audit_id = record["id"]
        task = asyncio.create_task(self._run_audit(audit_id), name=f"visual-qa-{audit_id}")
        self._tasks[audit_id] = task
        task.add_done_callback(lambda _t, aid=audit_id: self._tasks.pop(aid, None))
        return record

    def cancel_audit(self, audit_id: str) -> None:
        self._deleted_ids.add(audit_id)
        task = self._tasks.pop(audit_id, None)
        if task and not task.done():
            task.cancel()
        self._close_subscribers(audit_id)

    async def cancel_audit_async(self, audit_id: str) -> None:
        self._deleted_ids.add(audit_id)
        task = self._tasks.pop(audit_id, None)
        if task and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self._close_subscribers(audit_id)

    async def shutdown(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            try:
                await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=self.settings.drain_s)
            except asyncio.TimeoutError:
                pass
        for audit_id in list(self._subscribers.keys()):
            self._close_subscribers(audit_id)
        await self.client.aclose()

    def subscribe(self, audit_id: str) -> asyncio.Queue[dict[str, Any] | None]:
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(maxsize=128)
        self._subscribers[audit_id].add(queue)
        return queue

    def unsubscribe(self, audit_id: str, queue: asyncio.Queue[dict[str, Any] | None]) -> None:
        subs = self._subscribers.get(audit_id)
        if subs:
            subs.discard(queue)
            if not subs:
                self._subscribers.pop(audit_id, None)

    def _emit(
        self,
        audit_id: str,
        *,
        event_type: str,
        stage: str,
        message: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        if audit_id in self._deleted_ids:
            return None
        event = self.store.append_event(
            audit_id,
            event_type=event_type,
            stage=stage,
            message=message,
            payload=payload,
        )
        if event is None:
            return None
        for q in list(self._subscribers.get(audit_id, set())):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass
        return event

    def _close_subscribers(self, audit_id: str) -> None:
        for q in list(self._subscribers.get(audit_id, set())):
            try:
                q.put_nowait(None)
            except asyncio.QueueFull:
                pass

    async def _run_audit(self, audit_id: str) -> None:
        record = self.store.get_audit(audit_id)
        if record is None:
            return

        url = record["url"]
        goal = record["goal"]
        include_video = record["include_video"]
        stealth = record["stealth"]
        media: dict[str, Any] = record["media"]
        telemetry: dict[str, Any] = record["telemetry"]

        def log_call(endpoint: str, duration_ms: float, status: str, detail: str = "") -> None:
            telemetry.setdefault("calls", []).append(
                {
                    "endpoint": endpoint,
                    "duration_ms": duration_ms,
                    "status": status,
                    "detail": detail,
                }
            )

        try:
            # ------------------------------------------------------------------
            # Stage 1: Scrape DOM via B3IQ Vision
            # ------------------------------------------------------------------
            self.store.update_audit(audit_id, status="running", current_stage="scrape")
            self._emit(
                audit_id,
                event_type="stage_started",
                stage="scrape",
                message=f"Scraping DOM, HTML, and links via /v1/vision/scrape{' (stealth proxy)' if stealth else ''}...",
            )

            scrape_t0 = time.perf_counter()
            scrape_resp, scrape_ms = await self.client.scrape(url, stealth=stealth)
            scrape_total_ms = round((time.perf_counter() - scrape_t0) * 1000.0, 1)
            log_call("POST /v1/vision/scrape", scrape_ms, "ok", f"HTTP {scrape_resp.get('status_code', 200)}")

            final_url = str(scrape_resp.get("final_url") or url)
            http_status = int(scrape_resp.get("status_code") or 200)
            html = str(scrape_resp.get("html") or scrape_resp.get("raw_html") or "")
            markdown = str(scrape_resp.get("markdown") or "")
            links = scrape_resp.get("links") if isinstance(scrape_resp.get("links"), list) else []
            metadata = scrape_resp.get("metadata") if isinstance(scrape_resp.get("metadata"), dict) else {}
            page_state = scrape_resp.get("page_state") if isinstance(scrape_resp.get("page_state"), dict) else {"state": "ok"}

            telemetry["scrape_tier"] = scrape_resp.get("tier") or "browser"
            cache_raw = scrape_resp.get("cache")
            telemetry["cache_state"] = cache_raw.get("state") if isinstance(cache_raw, dict) else cache_raw
            telemetry["stages"]["scrape_ms"] = scrape_total_ms

            self.store.update_audit(
                audit_id,
                final_url=final_url,
                http_status=http_status,
                page_title=str(metadata.get("title") or "").strip() or None,
                telemetry=telemetry,
            )
            self._emit(
                audit_id,
                event_type="stage_completed",
                stage="scrape",
                message=f"Scraped {final_url} (HTTP {http_status}, {len(links)} links, {scrape_total_ms} ms)",
                payload={
                    "final_url": final_url,
                    "http_status": http_status,
                    "links_count": len(links),
                    "duration_ms": scrape_total_ms,
                    "tier": telemetry["scrape_tier"],
                },
            )

            # ------------------------------------------------------------------
            # Stage 2: Deterministic Static HTML / A11y / SEO / Layout Checks
            # ------------------------------------------------------------------
            self.store.update_audit(audit_id, current_stage="static_checks")
            self._emit(
                audit_id,
                event_type="stage_started",
                stage="static_checks",
                message="Running deterministic accessibility, DOM hierarchy, mobile layout, and error checks...",
            )

            static_t0 = time.perf_counter()
            static_result = analyze_page(
                url=final_url,
                html=html,
                markdown=markdown,
                links=links,
                metadata=metadata,
                http_status=http_status,
                page_state=page_state,
            )
            static_ms = round((time.perf_counter() - static_t0) * 1000.0, 1)
            telemetry["stages"]["static_checks_ms"] = static_ms

            self.store.update_audit(
                audit_id,
                page_title=static_result["page_title"] or metadata.get("title"),
                score=static_result["score"],
                grade=static_result["grade"],
                findings=static_result["findings"],
                static_checks=static_result["metrics"],
                telemetry=telemetry,
            )
            self._emit(
                audit_id,
                event_type="stage_completed",
                stage="static_checks",
                message=(
                    f"Static audit scored {static_result['score']}/100 "
                    f"({static_result['counts']['Blocker']} blocker, {static_result['counts']['Major']} major, "
                    f"{static_result['counts']['Minor']} minor)"
                ),
                payload={
                    "score": static_result["score"],
                    "counts": static_result["counts"],
                    "duration_ms": static_ms,
                },
            )

            # ------------------------------------------------------------------
            # Stage 3: B3IQ Render Screenshots (Desktop + Mobile) & MP4 Video
            # ------------------------------------------------------------------
            self.store.update_audit(audit_id, current_stage="render")
            self._emit(
                audit_id,
                event_type="stage_started",
                stage="render",
                message="Capturing desktop (1440×900) and mobile (390×844) PNG screenshots via /v1/render/screenshots...",
            )

            render_t0 = time.perf_counter()
            render_warnings: list[dict[str, Any]] = []

            async def _take_shot(label: str, w: int, h: int) -> tuple[str, dict[str, Any] | None, float, B3IQAPIError | None]:
                try:
                    resp, ms = await self.client.capture_screenshot(
                        final_url,
                        width=w,
                        height=h,
                        img_format="png",
                        wait_until="networkidle",
                        wait_for_ms=2500,
                    )
                    return label, resp, ms, None
                except B3IQAPIError as exc:
                    return label, None, 0.0, exc

            shot_results = await asyncio.gather(
                _take_shot("desktop", 1440, 900),
                _take_shot("mobile", 390, 844),
            )

            for label, resp, ms, err in shot_results:
                if err is not None:
                    log_call(f"POST /v1/render/screenshots ({label})", ms, "error", err.message)
                    telemetry.setdefault("warnings", []).append(err.to_dict())
                    self._emit(
                        audit_id,
                        event_type="stage_warning",
                        stage="render",
                        message=f"{label.title()} screenshot failed: {err.message}",
                        payload=err.to_dict(),
                    )
                elif resp is not None:
                    w, h = (1440, 900) if label == "desktop" else (390, 844)
                    shot_media = _extract_screenshot_media(resp, label=label, width=w, height=h)
                    media[f"{label}_screenshot"] = shot_media
                    log_call(f"POST /v1/render/screenshots ({label})", ms, "ok", f"{w}x{h} PNG")
                    for warn in shot_media.get("warnings") or []:
                        if isinstance(warn, dict):
                            render_warnings.append(warn)
                        elif isinstance(warn, str):
                            render_warnings.append({"code": warn, "message": warn})

            self.store.update_audit(audit_id, media=media, telemetry=telemetry)
            self._emit(
                audit_id,
                event_type="media_ready",
                stage="render",
                message="Desktop and mobile screenshots captured.",
                payload={
                    "desktop_screenshot": media.get("desktop_screenshot"),
                    "mobile_screenshot": media.get("mobile_screenshot"),
                },
            )

            # Re-run static analyzer with render warnings included if Render flagged visual defects
            if render_warnings:
                static_result = analyze_page(
                    url=final_url,
                    html=html,
                    markdown=markdown,
                    links=links,
                    metadata=metadata,
                    http_status=http_status,
                    page_state=page_state,
                    render_warnings=render_warnings,
                )

            # Optional MP4 walkthrough repro video via B3IQ Render
            if include_video:
                self._emit(
                    audit_id,
                    event_type="video_progress",
                    stage="render",
                    message=f"Queueing goal-planned MP4 walkthrough via /v1/render/videos...",
                    payload={"status": "queueing", "goal": goal},
                )
                try:
                    vid_create, create_ms = await self.client.create_video(final_url, goal=goal)
                    video_id = str(vid_create.get("id") or "")
                    vid_status = str(vid_create.get("status") or "queued").lower()
                    log_call("POST /v1/render/videos", create_ms, "ok", f"job={video_id} ({vid_status})")

                    media["video"].update(
                        {
                            "job_id": video_id,
                            "status": vid_status,
                            "queue_position": vid_create.get("queue_position"),
                            "phase": _extract_video_phase(vid_create, "queued"),
                        }
                    )
                    if vid_status in {"succeeded", "completed"}:
                        media["video"].update(_extract_video_artifacts(vid_create))
                        media["video"]["status"] = "succeeded"
                    self.store.update_audit(audit_id, media=media, telemetry=telemetry)

                    poll_deadline = time.monotonic() + self.settings.video_poll_timeout_s
                    while video_id and media["video"]["status"] not in {"succeeded", "failed", "canceled"}:
                        if time.monotonic() >= poll_deadline:
                            media["video"]["status"] = "timed_out"
                            media["video"]["error"] = (
                                f"Video job {video_id} did not finish within {int(self.settings.video_poll_timeout_s)}s"
                            )
                            self._emit(
                                audit_id,
                                event_type="stage_warning",
                                stage="render",
                                message=media["video"]["error"],
                                payload={"video_id": video_id, "status": "timed_out"},
                            )
                            break

                        await asyncio.sleep(self.settings.video_poll_interval_s)
                        vid_poll, poll_ms = await self.client.get_video(video_id)
                        polled_status = str(vid_poll.get("status") or "running").lower()
                        phase = _extract_video_phase(vid_poll, polled_status)
                        extracted = _extract_video_artifacts(vid_poll)

                        if polled_status in {"succeeded", "completed"}:
                            media["video"].update(extracted)
                            media["video"]["status"] = "succeeded"
                            media["video"]["phase"] = "done"
                            media["video"]["queue_position"] = None
                            log_call(f"GET /v1/render/videos/{video_id}", poll_ms, "ok", "succeeded")
                            self.store.update_audit(audit_id, media=media, telemetry=telemetry)
                            self._emit(
                                audit_id,
                                event_type="video_progress",
                                stage="render",
                                message="MP4 repro clip rendered and ready for playback.",
                                payload={"video": media["video"]},
                            )
                            break
                        elif polled_status in {"failed", "canceled"}:
                            err_obj = vid_poll.get("error")
                            err_msg = (
                                err_obj.get("message") or err_obj.get("reason") or str(err_obj)
                                if isinstance(err_obj, dict)
                                else str(err_obj or f"Video render {polled_status}")
                            )
                            media["video"]["status"] = polled_status
                            media["video"]["error"] = err_msg
                            media["video"]["phase"] = polled_status
                            log_call(f"GET /v1/render/videos/{video_id}", poll_ms, "error", err_msg)
                            self.store.update_audit(audit_id, media=media, telemetry=telemetry)
                            self._emit(
                                audit_id,
                                event_type="stage_warning",
                                stage="render",
                                message=f"MP4 repro video {polled_status}: {err_msg}",
                                payload={"video": media["video"]},
                            )
                            break
                        else:
                            media["video"]["status"] = polled_status
                            media["video"]["phase"] = phase
                            media["video"]["queue_position"] = vid_poll.get("queue_position")
                            if extracted["planned_beats"]:
                                media["video"]["planned_beats"] = extracted["planned_beats"]
                            self.store.update_audit(audit_id, media=media)
                            q_note = (
                                f" (queue #{vid_poll['queue_position']})"
                                if vid_poll.get("queue_position")
                                else ""
                            )
                            self._emit(
                                audit_id,
                                event_type="video_progress",
                                stage="render",
                                message=f"Rendering MP4 walkthrough — phase: {phase}{q_note}",
                                payload={"video": media["video"]},
                            )
                except B3IQAPIError as exc:
                    media["video"]["status"] = "failed"
                    media["video"]["error"] = exc.message
                    log_call("POST /v1/render/videos", 0.0, "error", exc.message)
                    telemetry.setdefault("warnings", []).append(exc.to_dict())
                    self.store.update_audit(audit_id, media=media, telemetry=telemetry)
                    self._emit(
                        audit_id,
                        event_type="stage_warning",
                        stage="render",
                        message=f"MP4 repro clip unavailable: {exc.message}",
                        payload=exc.to_dict(),
                    )

            render_ms = round((time.perf_counter() - render_t0) * 1000.0, 1)
            telemetry["stages"]["render_ms"] = render_ms
            self.store.update_audit(audit_id, media=media, telemetry=telemetry)
            self._emit(
                audit_id,
                event_type="stage_completed",
                stage="render",
                message=f"Render capture phase finished in {render_ms} ms.",
                payload={"duration_ms": render_ms, "media": media},
            )

            # ------------------------------------------------------------------
            # Stage 4: AI Visual QA & Design Review Synthesis + Regression Diff
            # ------------------------------------------------------------------
            self.store.update_audit(audit_id, current_stage="triage")
            self._emit(
                audit_id,
                event_type="stage_started",
                stage="triage",
                message=f"Synthesizing Visual QA scorecard via /v1/infer/chat/completions ({self.settings.b3iq_model})...",
            )

            triage_t0 = time.perf_counter()
            previous_audit = self.store.get_previous_completed_audit(
                record["normalized_url"],
                exclude_audit_id=audit_id,
                demo_mode=self.settings.demo_mode,
            )

            findings = list(static_result["findings"])
            score = int(static_result["score"])
            summary = ""
            design_notes = ""

            desktop_url = (media.get("desktop_screenshot") or {}).get("url")
            render_meta = {
                "desktop_captured": bool(desktop_url),
                "mobile_captured": bool((media.get("mobile_screenshot") or {}).get("url")),
                "video_status": (media.get("video") or {}).get("status"),
                "render_warnings": render_warnings,
            }

            try:
                ai_resp, infer_ms = await self.client.synthesize_report(
                    url=final_url,
                    goal=goal,
                    static_result=static_result,
                    markdown_excerpt=markdown,
                    render_meta=render_meta,
                    previous_audit=previous_audit,
                    desktop_screenshot_url=desktop_url,
                )
                ai_meta = ai_resp.get("_meta") or {}
                telemetry["model"] = ai_meta.get("model") or self.settings.b3iq_model
                telemetry["tokens"] = ai_meta.get("usage") or {}
                telemetry["ai_triage_status"] = "succeeded"
                log_call("POST /v1/infer/chat/completions", infer_ms, "ok", str(telemetry["model"]))

                summary = str(ai_resp.get("summary") or "").strip()
                design_notes = str(ai_resp.get("design_notes") or "").strip()
                adj = ai_resp.get("score_adjustment", 0)
                if isinstance(adj, (int, float)):
                    bounded_adj = max(-15, min(10, int(adj)))
                    score = max(0, min(100, score + bounded_adj))

                existing_titles = {str(f.get("title", "")).lower() for f in findings}
                existing_rule_ids = {str(f.get("rule_id", "")).lower() for f in findings}
                dup_topic_rules = (
                    ("missing-viewport", ("viewport",)),
                    ("empty-button", ("button", "unlabeled", "accessible name", "aria-label")),
                    ("missing-main-landmark", ("main landmark", "<main>")),
                    ("img-missing-alt", ("alt attribute", "missing alt")),
                    ("missing-h1", ("<h1>", "missing h1")),
                    ("missing-lang", ("lang attribute", "<html lang")),
                )
                for idx, raw_f in enumerate(ai_resp.get("ai_findings") or [], start=1):
                    if not isinstance(raw_f, dict):
                        continue
                    title = str(raw_f.get("title") or "").strip()
                    title_lc = title.lower()
                    if not title or title_lc in existing_titles:
                        continue
                    is_semantic_dup = any(
                        rule_id in existing_rule_ids and any(kw in title_lc for kw in kws)
                        for rule_id, kws in dup_topic_rules
                    )
                    if is_semantic_dup:
                        continue
                    sev = raw_f.get("severity")
                    if sev not in {"Blocker", "Major", "Minor"}:
                        sev = "Minor"
                    findings.append(
                        {
                            "rule_id": f"ai-design-{idx}",
                            "severity": sev,
                            "category": str(raw_f.get("category") or "Design Review").strip(),
                            "title": title,
                            "detail": str(raw_f.get("detail") or title).strip(),
                            "fix": str(raw_f.get("fix") or "Review and refine component implementation.").strip(),
                            "source": "ai",
                            "evidence": "",
                            "wcag": "",
                            "regression_status": "baseline",
                        }
                    )
            except B3IQAPIError as exc:
                telemetry["ai_triage_status"] = "failed"
                telemetry["ai_triage_error"] = exc.to_dict()
                telemetry.setdefault("warnings", []).append(exc.to_dict())
                log_call("POST /v1/infer/chat/completions", 0.0, "error", exc.message)
                self._emit(
                    audit_id,
                    event_type="stage_warning",
                    stage="triage",
                    message=f"AI synthesis unavailable ({exc.code}): showing deterministic findings transparently.",
                    payload=exc.to_dict(),
                )

            findings = sort_findings(findings)
            grade = score_to_grade(score)
            counts = count_by_severity(findings)
            regression_diff = compute_regression_diff(
                current_score=score,
                current_findings=findings,
                previous_audit=previous_audit,
            )

            if not summary:
                summary = build_deterministic_summary(
                    url=final_url,
                    score=score,
                    grade=grade,
                    counts=counts,
                    regression_diff=regression_diff,
                )
            else:
                summary = reconcile_release_readiness_summary(
                    summary=summary,
                    score=score,
                    grade=grade,
                    counts=counts,
                )

            triage_ms = round((time.perf_counter() - triage_t0) * 1000.0, 1)
            telemetry["stages"]["triage_ms"] = triage_ms
            telemetry["stages"]["total_ms"] = round(
                sum(v for k, v in telemetry["stages"].items() if k.endswith("_ms") and k != "total_ms"),
                1,
            )

            self.store.update_audit(
                audit_id,
                status="completed",
                current_stage="done",
                score=score,
                grade=grade,
                summary=summary,
                design_notes=design_notes or None,
                findings=findings,
                regression_diff=regression_diff,
                previous_audit_id=previous_audit["id"] if previous_audit else None,
                telemetry=telemetry,
                completed_at=utc_now_iso(),
            )
            self._emit(
                audit_id,
                event_type="stage_completed",
                stage="triage",
                message=f"Visual QA complete: {score}/100 ({grade}) · {regression_diff['trend']}.",
                payload={
                    "score": score,
                    "grade": grade,
                    "counts": counts,
                    "regression_diff": regression_diff,
                    "duration_ms": triage_ms,
                },
            )
            self._emit(
                audit_id,
                event_type="audit_completed",
                stage="done",
                message="Visual QA audit complete.",
                payload={"audit_id": audit_id, "score": score, "grade": grade},
            )

        except asyncio.CancelledError:
            if audit_id not in self._deleted_ids:
                self.store.update_audit(
                    audit_id,
                    status="failed",
                    current_stage="failed",
                    error={
                        "stage": "pipeline",
                        "code": "canceled",
                        "message": "Audit was canceled before completion.",
                    },
                )
            raise
        except B3IQAPIError as exc:
            if audit_id not in self._deleted_ids:
                err_dict = exc.to_dict()
                log_call(exc.endpoint, 0.0, "error", exc.message)
                self.store.update_audit(
                    audit_id,
                    status="failed",
                    current_stage="failed",
                    telemetry=telemetry,
                    error=err_dict,
                )
                self._emit(
                    audit_id,
                    event_type="audit_failed",
                    stage=exc.stage,
                    message=exc.message,
                    payload=err_dict,
                )
        except Exception as exc:
            if audit_id not in self._deleted_ids:
                err_dict = {
                    "stage": "pipeline",
                    "code": "internal_error",
                    "message": f"Unexpected audit error: {type(exc).__name__}: {exc}",
                }
                self.store.update_audit(
                    audit_id,
                    status="failed",
                    current_stage="failed",
                    telemetry=telemetry,
                    error=err_dict,
                )
                self._emit(
                    audit_id,
                    event_type="audit_failed",
                    stage="pipeline",
                    message=err_dict["message"],
                    payload=err_dict,
                )
        finally:
            self._deleted_ids.discard(audit_id)
            self._close_subscribers(audit_id)
