"""FastAPI entrypoint for b3-visual-qa — Visual QA Cinematographer."""

from __future__ import annotations

import asyncio
import hmac
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse

from app.analyzer import (
    analyze_page,
    build_deterministic_summary,
    compute_regression_diff,
    count_by_severity,
    render_issue_markdown,
    score_to_grade,
    sort_findings,
)
from app.b3iq_client import B3IQAPIError, B3IQClient, DemoB3IQClient
from app.config import Settings, load_settings
from app.db import AuditStore
from app.models import (
    DEFAULT_WALKTHROUGH_GOAL,
    CreateAuditRequest,
    EvalRequest,
    MonitorRequest,
    RoutineRunRequest,
)
from app.monitor import DailyMonitor, next_check
from app.pipeline import AuditPipeline

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
ROUTINE_PATH = Path(__file__).resolve().parent.parent / "routines" / "nightly-audit.yaml"


def _sse_frame(event_name: str, data: dict[str, Any], event_id: int | None = None) -> str:
    lines: list[str] = []
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event_name}")
    lines.append(f"data: {json.dumps(data, separators=(',', ':'))}")
    return "\n".join(lines) + "\n\n"


def create_app(
    settings: Settings | None = None,
    client_override: B3IQClient | None = None,
) -> FastAPI:
    cfg = settings or load_settings()
    store = AuditStore(cfg.db_path)
    client = client_override or (DemoB3IQClient(cfg) if cfg.demo_mode else B3IQClient(cfg))
    pipeline = AuditPipeline(cfg, store, client)
    monitor = DailyMonitor(cfg, store, pipeline)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        store.init()
        application.state.settings = cfg
        application.state.store = store
        application.state.client = client
        application.state.pipeline = pipeline
        application.state.monitor = monitor
        store.finish_interrupted_audits()
        monitor.start()
        watcher = asyncio.create_task(monitor.run()) if monitor.available else None
        try:
            yield
        finally:
            if watcher:
                watcher.cancel()
                await asyncio.gather(watcher, return_exceptions=True)
            await pipeline.shutdown()
            store.close()

    app = FastAPI(
        title="b3-visual-qa",
        description="Visual QA Cinematographer — autonomous browser QA, screenshots, MP4 repro clips, and regression tracking on B3IQ.",
        version="1.0.0",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def cache_control_middleware(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-cache"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

    # ------------------------------------------------------------------
    # Health & Static Web UI (relative paths safe under /sbx/<host>/<port>/<token>/)
    # ------------------------------------------------------------------

    @app.get("/healthz")
    async def healthz() -> JSONResponse:
        db_ok = store.health_check()
        payload = {
            "ok": db_ok,
            "app": "b3-visual-qa",
            "db": "ok" if db_ok else "error",
            "model": cfg.b3iq_model,
            "demo_mode": cfg.demo_mode,
            "in_sandbox": cfg.is_in_sandbox,
        }
        return JSONResponse(content=payload, status_code=200 if db_ok else 503)

    @app.get("/")
    async def serve_index() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "index.html",
            media_type="text/html; charset=utf-8",
            headers={"Cache-Control": "private, no-cache"},
        )

    @app.get("/b3iq-ui.css")
    async def serve_ui_kit() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "b3iq-ui.css",
            media_type="text/css; charset=utf-8",
            headers={"Cache-Control": "private, no-cache"},
        )

    @app.get("/b3iq-controls.css")
    async def b3iq_controls_css() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "b3iq-controls.css",
            media_type="text/css; charset=utf-8",
            headers={"Cache-Control": "private, no-cache"},
        )

    @app.get("/manrope.woff2")
    async def serve_manrope_font() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "manrope.woff2",
            media_type="font/woff2",
            headers={"Cache-Control": "private, no-cache"},
        )

    @app.get("/geist-mono.woff2")
    async def serve_geist_mono_font() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "geist-mono.woff2",
            media_type="font/woff2",
            headers={"Cache-Control": "private, no-cache"},
        )

    @app.get("/styles.css")
    async def serve_styles() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "styles.css",
            media_type="text/css; charset=utf-8",
            headers={"Cache-Control": "private, no-cache"},
        )

    @app.api_route("/favicon.ico", methods=["GET", "HEAD"], include_in_schema=False)
    async def serve_favicon() -> Response:
        return Response(status_code=204)

    @app.get("/b3iq-activity.js")
    async def b3iq_activity_js() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "b3iq-activity.js",
            media_type="application/javascript; charset=utf-8",
            headers={"Cache-Control": "private, no-cache"},
        )

    @app.get("/b3iq-controls.js")
    async def b3iq_controls_js() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "b3iq-controls.js",
            media_type="application/javascript; charset=utf-8",
            headers={"Cache-Control": "private, no-cache"},
        )

    @app.get("/app.js")
    async def serve_script() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "app.js",
            media_type="application/javascript; charset=utf-8",
            headers={"Cache-Control": "private, no-cache"},
        )

    # ------------------------------------------------------------------
    # Visual QA Audits API
    # ------------------------------------------------------------------

    @app.post("/api/audits", status_code=202)
    async def create_audit(req: CreateAuditRequest) -> dict[str, Any]:
        record = pipeline.start_audit(
            url=req.url,
            goal=req.goal,
            include_video=req.include_video,
            stealth=req.stealth,
        )
        record["stream_url"] = f"./api/audits/{record['id']}/stream"
        return record

    @app.get("/api/audits")
    async def list_audits(
        limit: int = Query(default=50, ge=1, le=200),
        q: str | None = Query(default=None, max_length=200),
    ) -> dict[str, Any]:
        items = store.list_audits(limit=limit, url_filter=q)
        return {"items": items, "total": len(items)}

    @app.get("/api/audits/{audit_id}")
    async def get_audit(audit_id: str) -> dict[str, Any]:
        record = store.get_audit(audit_id, include_events=True)
        if record is None:
            raise HTTPException(status_code=404, detail={"code": "not_found", "message": f"Audit {audit_id} not found"})
        record["issue_markdown"] = render_issue_markdown(record)
        return record

    @app.get("/api/audits/{audit_id}/stream")
    async def stream_audit(audit_id: str, request: Request) -> StreamingResponse:
        record = store.get_audit(audit_id)
        if record is None:
            raise HTTPException(status_code=404, detail={"code": "not_found", "message": f"Audit {audit_id} not found"})

        async def event_generator() -> AsyncIterator[str]:
            queue = pipeline.subscribe(audit_id)
            last_seq = 0
            try:
                # Replay persisted events first so late joiners never miss a stage
                backlog = store.list_events(audit_id, after_seq=0)
                for ev in backlog:
                    last_seq = max(last_seq, int(ev["seq"]))
                    yield _sse_frame(ev["event_type"], ev, event_id=ev["seq"])

                current = store.get_audit(audit_id)
                if current and current["status"] in {"completed", "failed"}:
                    return

                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
                        current = store.get_audit(audit_id)
                        if current and current["status"] in {"completed", "failed"}:
                            break
                        continue

                    if ev is None:
                        # Drain any remaining persisted events before closing
                        for tail_ev in store.list_events(audit_id, after_seq=last_seq):
                            last_seq = max(last_seq, int(tail_ev["seq"]))
                            yield _sse_frame(tail_ev["event_type"], tail_ev, event_id=tail_ev["seq"])
                        break

                    if int(ev["seq"]) <= last_seq:
                        continue
                    last_seq = int(ev["seq"])
                    yield _sse_frame(ev["event_type"], ev, event_id=ev["seq"])
                    if ev["event_type"] in {"audit_completed", "audit_failed"}:
                        break
            finally:
                pipeline.unsubscribe(audit_id, queue)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "private, no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/api/audits/{audit_id}/report.md")
    async def get_audit_markdown(audit_id: str) -> PlainTextResponse:
        record = store.get_audit(audit_id)
        if record is None:
            raise HTTPException(status_code=404, detail={"code": "not_found", "message": f"Audit {audit_id} not found"})
        md = render_issue_markdown(record)
        return PlainTextResponse(
            content=md,
            media_type="text/markdown; charset=utf-8",
            headers={
                "Cache-Control": "private, no-cache",
                "Content-Disposition": f'inline; filename="visual-qa-{audit_id}.md"',
            },
        )

    @app.delete("/api/audits/{audit_id}")
    async def delete_audit(audit_id: str) -> dict[str, Any]:
        if store.get_audit(audit_id) is None:
            raise HTTPException(status_code=404, detail={"code": "not_found", "message": f"Audit {audit_id} not found"})
        await pipeline.cancel_audit_async(audit_id)
        store.delete_audit(audit_id)
        return {"deleted": True, "id": audit_id}

    # ------------------------------------------------------------------
    # Daily monitor. The operator key never goes in a URL or the database.
    # ------------------------------------------------------------------

    def require_operator(request: Request) -> None:
        if cfg.demo_mode:
            return
        supplied = request.headers.get("X-QA-Monitor-Key", "")
        if not monitor.available or not hmac.compare_digest(supplied.encode(), cfg.monitor_key.encode()):
            raise HTTPException(status_code=403, detail="A valid operator key is required.")

    @app.get("/api/monitor")
    async def monitor_status() -> dict[str, Any]:
        return monitor.status()

    @app.put("/api/monitor")
    async def enable_monitor(req: MonitorRequest, request: Request) -> dict[str, Any]:
        require_operator(request)
        due = next_check(datetime.now(timezone.utc))
        store.enable_monitor(req.url, cfg.demo_mode, int(due.timestamp()))
        status = monitor.status()
        if status["url"] != req.url:
            raise HTTPException(status_code=409, detail="Stop the existing monitor before changing the URL.")
        return status

    @app.delete("/api/monitor")
    async def stop_monitor(request: Request) -> dict[str, Any]:
        require_operator(request)
        store.stop_monitor()
        return monitor.status()

    # ------------------------------------------------------------------
    # On-demand snapshot routine (legacy API, independent of the monitor)
    # ------------------------------------------------------------------

    @app.get("/api/routines/nightly-audit")
    async def get_nightly_routine_spec() -> dict[str, Any]:
        yaml_text = ROUTINE_PATH.read_text(encoding="utf-8") if ROUTINE_PATH.exists() else ""
        return {
            "name": "nightly-audit",
            "schedule": "Manual only",
            "file": "routines/nightly-audit.yaml",
            "definition": yaml_text,
        }

    @app.post("/api/routines/nightly-audit/run")
    async def trigger_nightly_routine(req: RoutineRunRequest) -> dict[str, Any]:
        try:
            resp, elapsed_ms = await client.run_nightly_routine(req.url)
            return {
                "ok": True,
                "routine": "nightly-audit",
                "duration_ms": elapsed_ms,
                "run": resp,
            }
        except B3IQAPIError as exc:
            raise HTTPException(status_code=exc.status_code or 502, detail=exc.to_dict()) from exc

    # ------------------------------------------------------------------
    # B3IQ Evals Endpoint (`POST /api/eval`)
    # ------------------------------------------------------------------

    @app.post("/api/eval")
    async def run_eval(req: EvalRequest) -> dict[str, Any]:
        html = req.html
        markdown = req.markdown or ""
        links = list(req.links)
        metadata = dict(req.metadata)
        http_status = req.http_status
        page_state = req.page_state

        if html is None:
            try:
                scrape_resp, _ = await client.scrape(req.url, stealth=False)
                html = str(scrape_resp.get("html") or "")
                markdown = str(scrape_resp.get("markdown") or "")
                links = scrape_resp.get("links") or []
                metadata = scrape_resp.get("metadata") or {}
                http_status = int(scrape_resp.get("status_code") or 200)
                page_state = scrape_resp.get("page_state")
            except B3IQAPIError as exc:
                raise HTTPException(status_code=exc.status_code or 502, detail=exc.to_dict()) from exc

        static_res = analyze_page(
            url=req.url,
            html=html,
            markdown=markdown,
            links=links,
            metadata=metadata,
            http_status=http_status,
            page_state=page_state,
            render_warnings=req.render_warnings,
        )

        findings = list(static_res["findings"])
        score = int(static_res["score"])
        summary = ""
        design_notes = ""

        if req.use_llm:
            try:
                ai_resp, _ = await client.synthesize_report(
                    url=req.url,
                    goal=req.goal or DEFAULT_WALKTHROUGH_GOAL,
                    static_result=static_res,
                    markdown_excerpt=markdown,
                    render_meta={"eval": True},
                    previous_audit=req.previous_audit,
                )
                summary = str(ai_resp.get("summary") or "").strip()
                design_notes = str(ai_resp.get("design_notes") or "").strip()
            except B3IQAPIError as exc:
                raise HTTPException(status_code=exc.status_code or 502, detail=exc.to_dict()) from exc

        findings = sort_findings(findings)
        grade = score_to_grade(score)
        counts = count_by_severity(findings)
        regression_diff = compute_regression_diff(
            current_score=score,
            current_findings=findings,
            previous_audit=req.previous_audit,
        )
        if not summary:
            summary = build_deterministic_summary(
                url=req.url,
                score=score,
                grade=grade,
                counts=counts,
                regression_diff=regression_diff,
            )

        report = {
            "id": "eval",
            "url": req.url,
            "final_url": req.url,
            "goal": req.goal or DEFAULT_WALKTHROUGH_GOAL,
            "http_status": http_status,
            "page_title": static_res["page_title"],
            "score": score,
            "grade": grade,
            "summary": summary,
            "design_notes": design_notes,
            "counts": counts,
            "detected_rule_ids": [f["rule_id"] for f in findings],
            "findings": findings,
            "static_checks": static_res["metrics"],
            "regression_diff": regression_diff,
            "telemetry": {"scrape_tier": "eval", "model": cfg.b3iq_model if req.use_llm else "deterministic"},
        }
        report["issue_markdown"] = render_issue_markdown(report)
        return report

    return app


app = create_app()
