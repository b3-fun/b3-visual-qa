/* b3-visual-qa client controller — relative API paths safe under / and /sbx/<host>/<port>/<token>/ */

(() => {
  "use strict";

  const STAGE_ORDER = ["scrape", "static_checks", "render", "triage"];
  const GAUGE_CIRCUMFERENCE = 2 * Math.PI * 46; // r=46

  const state = {
    audits: [],
    activeAudit: null,
    activeMediaTab: "desktop",
    sevFilter: "All",
    searchQuery: "",
    eventSource: null,
    pollTimer: null,
    toastTimer: null,
    routineLoaded: false,
  };

  // DOM refs
  const $ = (id) => document.getElementById(id);
  const el = {
    rail: $("history-rail"),
    openRailBtn: $("open-rail-btn"),
    closeRailBtn: $("close-rail-btn"),
    healthDot: $("health-dot"),
    healthText: $("health-text"),
    modePill: $("mode-pill"),
    historyFilter: $("history-filter"),
    historyCount: $("history-count"),
    historyList: $("history-list"),
    themeToggleBtn: $("theme-toggle-btn"),
    openRoutineBtn: $("open-routine-btn"),
    openTraceBtn: $("open-trace-btn"),

    form: $("audit-form"),
    urlInput: $("url-input"),
    goalInput: $("goal-input"),
    videoToggle: $("video-toggle"),
    stealthToggle: $("stealth-toggle"),
    launchBtn: $("launch-btn"),
    launchSpinner: $("launch-spinner"),
    launchBtnText: $("launch-btn-text"),
    formError: $("form-error"),

    stepperBand: $("stepper-band"),
    liveIndicator: $("live-indicator"),
    liveMessage: $("live-message"),
    liveAuditId: $("live-audit-id"),

    emptyStage: $("empty-stage"),
    auditWorkspace: $("audit-workspace"),
    auditAlert: $("audit-alert"),

    mediaPlaceholder: $("media-placeholder"),
    desktopFrame: $("desktop-frame"),
    desktopImg: $("desktop-img"),
    mobileFrame: $("mobile-frame"),
    mobileImg: $("mobile-img"),
    videoFrame: $("video-frame"),
    videoStatusBox: $("video-status-box"),
    videoStatusCode: $("video-status-code"),
    videoStatusMsg: $("video-status-msg"),
    reproVideo: $("repro-video"),
    reproVtt: $("repro-vtt"),
    beatsStrip: $("beats-strip"),
    openGifLink: $("open-gif-link"),
    openArtifactLink: $("open-artifact-link"),
    expandMediaBtn: $("expand-media-btn"),
    stageMetaLeft: $("stage-meta-left"),
    stageMetaRight: $("stage-meta-right"),

    gaugeArc: $("gauge-arc"),
    scoreValue: $("score-value"),
    scoreGrade: $("score-grade"),
    auditTargetLink: $("audit-target-link"),
    auditHttpPill: $("audit-http-pill"),
    auditPageTitle: $("audit-page-title"),
    diffBadge: $("diff-badge"),
    diffMeta: $("diff-meta"),
    countBlocker: $("count-blocker"),
    countMajor: $("count-major"),
    countMinor: $("count-minor"),
    countPass: $("count-pass"),
    auditSummary: $("audit-summary"),
    designNotesWrap: $("design-notes-wrap"),
    auditDesignNotes: $("audit-design-notes"),
    diffDetails: $("diff-details"),
    diffColumns: $("diff-columns"),

    copyIssueBtn: $("copy-issue-btn"),
    copyIssueLabel: $("copy-issue-label"),
    downloadMdLink: $("download-md-link"),
    exportJsonBtn: $("export-json-btn"),
    rerunBtn: $("rerun-btn"),

    findingsVisibleCount: $("findings-visible-count"),
    findingsSearch: $("findings-search"),
    findingsTbody: $("findings-tbody"),

    traceDialog: $("trace-dialog"),
    traceDialogBody: $("trace-dialog-body"),
    routineDialog: $("routine-dialog"),
    routineRunForm: $("routine-run-form"),
    routineUrlInput: $("routine-url-input"),
    routineRunBtn: $("routine-run-btn"),
    routineResult: $("routine-result"),
    routineYamlPre: $("routine-yaml-pre"),
    lightboxDialog: $("lightbox-dialog"),
    lightboxTitle: $("lightbox-title"),
    lightboxImg: $("lightbox-img"),
    toast: $("toast"),
  };

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(msg) {
    if (state.toastTimer) clearTimeout(state.toastTimer);
    el.toast.textContent = msg;
    el.toast.hidden = false;
    state.toastTimer = setTimeout(() => {
      el.toast.hidden = true;
    }, 2800);
  }

  function formatHost(urlStr) {
    try {
      const u = new URL(urlStr);
      const path = u.pathname === "/" ? "" : u.pathname;
      return `${u.host}${path}`;
    } catch {
      return urlStr;
    }
  }

  function formatRelTime(iso) {
    if (!iso) return "";
    const diffS = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 1000));
    if (diffS < 60) return `${diffS}s ago`;
    if (diffS < 3600) return `${Math.floor(diffS / 60)}m ago`;
    if (diffS < 86400) return `${Math.floor(diffS / 3600)}h ago`;
    return `${Math.floor(diffS / 86400)}d ago`;
  }

  function formatMs(val) {
    if (typeof val !== "number" || !Number.isFinite(val)) return "—";
    if (val >= 1000) return `${(val / 1000).toFixed(2)}s`;
    return `${Math.round(val)} ms`;
  }

  async function apiJson(path, opts = {}) {
    const res = await fetch(path, {
      ...opts,
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        ...(opts.headers || {}),
      },
    });
    const text = await res.text();
    let data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      data = { detail: text };
    }
    if (!res.ok) {
      const msg =
        data?.detail?.message ||
        (typeof data?.detail === "string" ? data.detail : null) ||
        data?.message ||
        `HTTP ${res.status}`;
      const err = new Error(msg);
      err.status = res.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  // --------------------------------------------------------------------------
  // Theme toggle (data-theme + meta[name="color-scheme"] + localStorage)
  // --------------------------------------------------------------------------

  function initTheme() {
    const meta = document.querySelector('meta[name="color-scheme"]');
    const applyTheme = (mode) => {
      const normalized = mode === "dark" ? "dark" : "light";
      document.documentElement.dataset.theme = normalized;
      if (meta) meta.content = normalized;
    };
    applyTheme(document.documentElement.dataset.theme || "light");
    el.themeToggleBtn.addEventListener("click", () => {
      const current = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
      const next = current === "dark" ? "light" : "dark";
      applyTheme(next);
      try {
        localStorage.setItem("b3vqa-color-scheme", next);
      } catch {}
    });
    window.addEventListener("storage", (e) => {
      if (e.key === "b3vqa-color-scheme" && (e.newValue === "light" || e.newValue === "dark")) {
        applyTheme(e.newValue);
      }
    });
  }

  // Light-dismiss fallback for browsers without <dialog closedby="any">
  function initDialogLightDismissFallback() {
    if ("closedBy" in HTMLDialogElement.prototype) return;
    const isOutside = (e, dlg) => {
      const r = dlg.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    document.querySelectorAll('dialog[closedby="any"]').forEach((dlg) => {
      let downOutside = false;
      dlg.addEventListener("pointerdown", (e) => {
        downOutside = isOutside(e, dlg);
      });
      dlg.addEventListener("pointerup", (e) => {
        if (downOutside && isOutside(e, dlg)) dlg.close();
      });
    });
  }

  // --------------------------------------------------------------------------
  // Health & History Rail
  // --------------------------------------------------------------------------

  async function refreshHealth() {
    try {
      const data = await apiJson("./healthz");
      if (data.demo_mode) {
        el.healthDot.dataset.state = "demo";
        el.healthText.textContent = "Offline demo preview";
        el.modePill.textContent = "DEMO";
      } else if (data.ok) {
        el.healthDot.dataset.state = "ok";
        el.healthText.textContent = data.in_sandbox ? "B3IQ Sandbox Ready" : "B3IQ API Ready";
        el.modePill.textContent = data.in_sandbox ? "0 keys" : data.model;
      } else {
        el.healthDot.dataset.state = "error";
        el.healthText.textContent = "Database error";
      }
    } catch {
      el.healthDot.dataset.state = "error";
      el.healthText.textContent = "Service unreachable";
    }
  }

  async function refreshHistory(selectFirstIfEmpty = false) {
    try {
      const q = el.historyFilter.value.trim();
      const qs = q ? `?q=${encodeURIComponent(q)}&limit=60` : "?limit=60";
      const data = await apiJson(`./api/audits${qs}`);
      state.audits = data.items || [];
      renderHistoryList();
      if (selectFirstIfEmpty && !state.activeAudit && state.audits.length > 0) {
        const preferred = state.audits.find((item) => item.status === "completed") || state.audits[0];
        await loadAudit(preferred.id);
      }
    } catch {
      // keep existing list
    }
  }

  function renderHistoryList() {
    el.historyCount.textContent = String(state.audits.length);
    if (!state.audits.length) {
      el.historyList.innerHTML = `<div class="history-empty">No audits recorded yet.</div>`;
      return;
    }
    const activeId = state.activeAudit?.id;
    el.historyList.innerHTML = state.audits
      .map((item) => {
        const selected = item.id === activeId ? " is-selected" : "";
        const scoreLabel =
          item.status === "failed"
            ? "ERR"
            : item.score !== null && item.score !== undefined
            ? String(item.score)
            : "…";
        let deltaHtml = "";
        if (item.regression_trend === "improved") {
          deltaHtml = `<span class="history-delta">▲+${item.score_delta}</span>`;
        } else if (item.regression_trend === "regressed") {
          deltaHtml = `<span class="history-delta">▼${item.score_delta}</span>`;
        }
        const videoDot = item.has_video ? " · MP4" : "";
        return `
          <div class="history-item${selected}" role="button" tabindex="0" data-audit-id="${escapeHtml(item.id)}">
            <div class="history-item-main">
              <span class="history-host" title="${escapeHtml(item.url)}">${escapeHtml(formatHost(item.final_url || item.url))}</span>
              <span class="history-meta tabular">
                <span>${escapeHtml(formatRelTime(item.created_at))}${videoDot}</span>
                ${deltaHtml}
              </span>
            </div>
            <div class="history-right">
              <span class="history-score tabular">${escapeHtml(scoreLabel)}</span>
              <button type="button" class="history-del" data-delete-id="${escapeHtml(item.id)}" aria-label="Delete audit ${escapeHtml(item.id)}" title="Delete run">
                <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                  <path d="M4.5 4.5l7 7M11.5 4.5l-7 7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                </svg>
              </button>
            </div>
          </div>
        `;
      })
      .join("");
  }

  // --------------------------------------------------------------------------
  // Audit Execution & SSE Streaming
  // --------------------------------------------------------------------------

  function closeStream() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  async function launchAudit(url, goal, includeVideo, stealth) {
    el.formError.hidden = true;
    el.launchBtn.disabled = true;
    el.launchSpinner.hidden = false;
    el.launchBtnText.textContent = "Launching...";

    try {
      const created = await apiJson("./api/audits", {
        method: "POST",
        body: JSON.stringify({
          url,
          goal: goal || null,
          include_video: includeVideo,
          stealth,
        }),
      });
      state.activeAudit = created;
      state.activeMediaTab = "desktop";
      renderActiveAudit();
      await refreshHistory(false);
      connectStream(created.id);
      el.rail.classList.remove("is-open");
    } catch (err) {
      el.formError.textContent = err.message || "Failed to start Visual QA audit.";
      el.formError.hidden = false;
    } finally {
      el.launchBtn.disabled = false;
      el.launchSpinner.hidden = true;
      el.launchBtnText.textContent = "Run Visual QA";
    }
  }

  async function loadAudit(auditId) {
    closeStream();
    try {
      const data = await apiJson(`./api/audits/${encodeURIComponent(auditId)}`);
      state.activeAudit = data;
      renderActiveAudit();
      renderHistoryList();
      if (data.status === "queued" || data.status === "running") {
        connectStream(auditId);
      }
    } catch (err) {
      showToast(`Could not load audit: ${err.message}`);
    }
  }

  function connectStream(auditId) {
    closeStream();
    const es = new EventSource(`./api/audits/${encodeURIComponent(auditId)}/stream`);
    state.eventSource = es;

    const handleEvent = async (ev) => {
      let data;
      try {
        data = JSON.parse(ev.data);
      } catch {
        return;
      }
      if (!state.activeAudit || state.activeAudit.id !== auditId) return;

      el.liveMessage.textContent = data.message || "";
      if (data.event_type === "stage_started") {
        state.activeAudit.current_stage = data.stage;
        state.activeAudit.status = "running";
        renderStepper();
      } else if (data.event_type === "stage_completed") {
        if (data.payload?.duration_ms != null) {
          state.activeAudit.telemetry = state.activeAudit.telemetry || { stages: {} };
          state.activeAudit.telemetry.stages = state.activeAudit.telemetry.stages || {};
          state.activeAudit.telemetry.stages[`${data.stage}_ms`] = data.payload.duration_ms;
        }
        await syncAuditSnapshot(auditId);
      } else if (data.event_type === "media_ready" || data.event_type === "video_progress" || data.event_type === "stage_warning") {
        await syncAuditSnapshot(auditId);
      } else if (data.event_type === "audit_completed" || data.event_type === "audit_failed") {
        closeStream();
        await syncAuditSnapshot(auditId);
        await refreshHistory(false);
      }
    };

    [
      "stage_started",
      "stage_completed",
      "stage_warning",
      "media_ready",
      "video_progress",
      "audit_completed",
      "audit_failed",
    ].forEach((type) => es.addEventListener(type, handleEvent));

    es.onerror = () => {
      if (state.activeAudit && (state.activeAudit.status === "completed" || state.activeAudit.status === "failed")) {
        closeStream();
      }
    };

    // Lightweight polling fallback so live runs never stall if a proxy buffers or drops SSE
    state.pollTimer = setInterval(() => {
      if (!state.activeAudit || state.activeAudit.id !== auditId) {
        closeStream();
        return;
      }
      if (state.activeAudit.status === "completed" || state.activeAudit.status === "failed") {
        closeStream();
        return;
      }
      syncAuditSnapshot(auditId);
    }, 2500);
  }

  async function syncAuditSnapshot(auditId) {
    try {
      const fresh = await apiJson(`./api/audits/${encodeURIComponent(auditId)}`);
      if (state.activeAudit && state.activeAudit.id === auditId) {
        const wasActive = state.activeAudit.status === "queued" || state.activeAudit.status === "running";
        state.activeAudit = fresh;
        renderActiveAudit();
        if (fresh.status === "completed" || fresh.status === "failed") {
          closeStream();
          if (wasActive) {
            await refreshHistory(false);
          }
        }
      }
    } catch {
      // ignore transient poll glitch
    }
  }

  // --------------------------------------------------------------------------
  // Rendering: Stepper, Media Stage, Scorecard, Findings Table
  // --------------------------------------------------------------------------

  function renderActiveAudit() {
    const a = state.activeAudit;
    if (!a) {
      el.emptyStage.hidden = false;
      el.stepperBand.hidden = true;
      el.auditWorkspace.hidden = true;
      return;
    }

    el.emptyStage.hidden = true;
    el.stepperBand.hidden = false;
    el.auditWorkspace.hidden = false;

    renderStepper();
    renderAlert();
    renderMediaStage();
    renderScorecard();
    renderFindingsTable();
  }

  function renderStepper() {
    const a = state.activeAudit;
    if (!a) return;

    const currentIdx = STAGE_ORDER.indexOf(a.current_stage);
    const stagesTelemetry = a.telemetry?.stages || {};

    document.querySelectorAll("#stepper-rail .step-node").forEach((node) => {
      const step = node.dataset.step;
      const idx = STAGE_ORDER.indexOf(step);
      let stateVal = "pending";
      if (a.status === "completed" || a.current_stage === "done") {
        stateVal = "done";
      } else if (a.status === "failed") {
        const errStage = a.error?.stage;
        if (step === errStage) stateVal = "failed";
        else if (stagesTelemetry[`${step}_ms`] != null) stateVal = "done";
      } else if (idx < currentIdx) {
        stateVal = "done";
      } else if (idx === currentIdx) {
        stateVal = "active";
      }
      node.dataset.state = stateVal;

      const timingEl = node.querySelector(`[data-timing="${step}"]`);
      if (timingEl) {
        const ms = stagesTelemetry[`${step}_ms`];
        timingEl.textContent = ms != null ? formatMs(ms) : stateVal === "active" ? "running..." : "—";
      }
    });

    el.liveIndicator.dataset.status = a.status;
    el.liveAuditId.textContent = a.id;
    const events = a.events || [];
    if (events.length > 0) {
      el.liveMessage.textContent = events[events.length - 1].message;
    } else if (a.status === "completed") {
      el.liveMessage.textContent = `Completed in ${formatMs(stagesTelemetry.total_ms)}`;
    } else if (a.status === "failed") {
      el.liveMessage.textContent = a.error?.message || "Audit failed";
    }
  }

  function renderAlert() {
    const a = state.activeAudit;
    if (a.status === "failed" && a.error) {
      el.auditAlert.hidden = false;
      el.auditAlert.dataset.level = "error";
      el.auditAlert.innerHTML = `<strong>Audit Failed (${escapeHtml(a.error.code || "error")}):</strong> ${escapeHtml(a.error.message || "Upstream B3IQ call failed.")}`;
      return;
    }
    const aiErr = a.telemetry?.ai_triage_error;
    if (aiErr) {
      el.auditAlert.hidden = false;
      el.auditAlert.dataset.level = "warning";
      el.auditAlert.innerHTML = `<strong>AI Triage Warning (${escapeHtml(aiErr.code || "upstream_error")}):</strong> ${escapeHtml(aiErr.message)} Deterministic DOM &amp; Render results remain valid below.`;
      return;
    }
    el.auditAlert.hidden = true;
  }

  function renderMediaStage() {
    const a = state.activeAudit;
    const media = a.media || {};
    const desktop = media.desktop_screenshot;
    const mobile = media.mobile_screenshot;
    const video = media.video || {};

    document.querySelectorAll("[data-media-tab]").forEach((btn) => {
      btn.setAttribute("aria-selected", String(btn.dataset.mediaTab === state.activeMediaTab));
    });

    el.mediaPlaceholder.hidden = true;
    el.desktopFrame.hidden = true;
    el.mobileFrame.hidden = true;
    el.videoFrame.hidden = true;
    el.openGifLink.hidden = true;
    el.openArtifactLink.hidden = true;
    el.expandMediaBtn.hidden = true;

    if (state.activeMediaTab === "desktop") {
      if (desktop?.url) {
        el.desktopFrame.hidden = false;
        if (el.desktopImg.src !== desktop.url) el.desktopImg.src = desktop.url;
        el.openArtifactLink.href = desktop.url;
        el.openArtifactLink.hidden = false;
        el.expandMediaBtn.hidden = false;
        el.stageMetaLeft.textContent = `Desktop · ${desktop.width || 1440}×${desktop.height || 900} ${(desktop.format || "png").toUpperCase()}`;
        el.stageMetaRight.textContent = desktop.bytes ? `${Math.round(desktop.bytes / 1024)} KB` : "B3IQ Render";
      } else {
        el.mediaPlaceholder.hidden = false;
        el.stageMetaLeft.textContent = "Desktop 1440×900";
        el.stageMetaRight.textContent = a.status === "failed" ? "Unavailable" : "Capturing...";
      }
    } else if (state.activeMediaTab === "mobile") {
      if (mobile?.url) {
        el.mobileFrame.hidden = false;
        if (el.mobileImg.src !== mobile.url) el.mobileImg.src = mobile.url;
        el.openArtifactLink.href = mobile.url;
        el.openArtifactLink.hidden = false;
        el.expandMediaBtn.hidden = false;
        el.stageMetaLeft.textContent = `Mobile · ${mobile.width || 390}×${mobile.height || 844} ${(mobile.format || "png").toUpperCase()}`;
        el.stageMetaRight.textContent = mobile.bytes ? `${Math.round(mobile.bytes / 1024)} KB` : "B3IQ Render";
      } else {
        el.mediaPlaceholder.hidden = false;
        el.stageMetaLeft.textContent = "Mobile 390×844";
        el.stageMetaRight.textContent = a.status === "failed" ? "Unavailable" : "Capturing...";
      }
    } else {
      el.videoFrame.hidden = false;
      if (video.mp4_url) {
        el.videoStatusBox.hidden = true;
        el.reproVideo.hidden = false;
        if (el.reproVideo.src !== video.mp4_url) {
          el.reproVideo.src = video.mp4_url;
          if (video.poster_url) el.reproVideo.poster = video.poster_url;
        }
        if (video.vtt_url) {
          el.reproVtt.src = video.vtt_url;
        }
        if (video.gif_url) {
          el.openGifLink.href = video.gif_url;
          el.openGifLink.hidden = false;
        }
        el.openArtifactLink.href = video.mp4_url;
        el.openArtifactLink.hidden = false;
        el.stageMetaLeft.textContent = `MP4 Walkthrough · ${video.job_id || "render"}`;
        el.stageMetaRight.textContent =
          typeof video.duration_s === "number" ? `${video.duration_s.toFixed(1)}s · H.264` : "Ready";
      } else {
        el.reproVideo.hidden = true;
        el.videoStatusBox.hidden = false;
        if (!video.enabled || video.status === "skipped") {
          el.videoStatusCode.textContent = "VIDEO SKIPPED";
          el.videoStatusMsg.textContent = "MP4 repro clip was disabled for this run. Enable 'MP4 Repro Clip' and re-run to record a narrated walkthrough.";
        } else if (video.status === "failed" || video.status === "timed_out" || video.status === "canceled") {
          el.videoStatusCode.textContent = `VIDEO ${video.status.toUpperCase()}`;
          el.videoStatusMsg.textContent = video.error || "B3IQ Render could not plan or render an MP4 clip for this page.";
        } else if (video.status === "succeeded" && video.poster_url) {
          el.videoStatusCode.textContent = "PREVIEW POSTER";
          el.videoStatusMsg.textContent = "Demo mode completed without binary MP4 stream. Disable DEMO_MODE to record live H.264 MP4 clips on B3IQ Render.";
        } else {
          el.videoStatusCode.textContent = (video.phase || video.status || "RENDERING").toUpperCase();
          const q = video.queue_position ? ` (queue position #${video.queue_position})` : "";
          el.videoStatusMsg.textContent = `B3IQ Render is planning and encoding the walkthrough video${q}...`;
        }
        el.stageMetaLeft.textContent = `MP4 Repro · ${video.status || "pending"}`;
        el.stageMetaRight.textContent = video.job_id || "—";
      }

      const beats = video.planned_beats || [];
      if (beats.length > 0) {
        el.beatsStrip.hidden = false;
        el.beatsStrip.innerHTML = beats
          .map(
            (b, i) => `
            <div class="beat-row">
              <span class="beat-num">0${i + 1}</span>
              <span>${escapeHtml(b.title ? `${b.title}: ` : "")}${escapeHtml(b.say || "Browser action step")}</span>
            </div>`
          )
          .join("");
      } else {
        el.beatsStrip.hidden = true;
      }
    }
  }

  function renderScorecard() {
    const a = state.activeAudit;
    const score = typeof a.score === "number" ? a.score : null;
    const counts = a.counts || { Blocker: 0, Major: 0, Minor: 0, Pass: 0 };

    if (score !== null) {
      el.scoreValue.textContent = String(score);
      el.scoreGrade.textContent = `Grade ${a.grade || "-"}`;
      const offset = GAUGE_CIRCUMFERENCE * (1 - score / 100);
      el.gaugeArc.style.strokeDashoffset = String(offset);
      el.gaugeArc.dataset.band = score >= 85 ? "good" : score >= 65 ? "warn" : "bad";
    } else {
      el.scoreValue.textContent = "—";
      el.scoreGrade.textContent = a.status === "failed" ? "Failed" : "Auditing";
      el.gaugeArc.style.strokeDashoffset = String(GAUGE_CIRCUMFERENCE);
      delete el.gaugeArc.dataset.band;
    }

    const displayUrl = a.final_url || a.url;
    el.auditTargetLink.href = displayUrl;
    el.auditTargetLink.textContent = formatHost(displayUrl);
    el.auditHttpPill.textContent = a.http_status ? `HTTP ${a.http_status}` : "HTTP —";
    el.auditPageTitle.textContent = a.page_title || (a.status === "running" ? "Scraping page..." : "Untitled document");

    // Regression diff badge
    const diff = a.regression_diff;
    if (diff?.has_previous) {
      const sign = diff.score_delta > 0 ? "+" : "";
      el.diffBadge.dataset.trend = diff.trend;
      const arrow = diff.trend === "improved" ? "▲ " : diff.trend === "regressed" ? "▼ " : "= ";
      el.diffBadge.textContent = `${arrow}${sign}${diff.score_delta} pts vs prev`;
      el.diffMeta.textContent = `${diff.new_findings.length} new · ${diff.resolved_findings.length} resolved`;

      if (diff.new_findings.length || diff.resolved_findings.length) {
        el.diffDetails.hidden = false;
        const newList = diff.new_findings.length
          ? diff.new_findings.map((f) => `<li><strong>[${escapeHtml(f.severity)}]</strong> ${escapeHtml(f.title)}</li>`).join("")
          : `<li>No new regressions</li>`;
        const resolvedList = diff.resolved_findings.length
          ? diff.resolved_findings.map((f) => `<li><strong>[${escapeHtml(f.severity)}]</strong> ${escapeHtml(f.title)}</li>`).join("")
          : `<li>No newly resolved issues</li>`;
        el.diffColumns.innerHTML = `
          <div>
            <div class="diff-list-title" style="color:var(--sev-blocker)">New Regressions (${diff.new_findings.length})</div>
            <ul class="diff-list">${newList}</ul>
          </div>
          <div>
            <div class="diff-list-title" style="color:var(--sev-pass)">Resolved Since Previous (${diff.resolved_findings.length})</div>
            <ul class="diff-list">${resolvedList}</ul>
          </div>
        `;
      } else {
        el.diffDetails.hidden = true;
      }
    } else {
      el.diffBadge.dataset.trend = "baseline";
      el.diffBadge.textContent = "Baseline run";
      el.diffMeta.textContent = "Future audits of this URL will diff against this run";
      el.diffDetails.hidden = true;
    }

    el.countBlocker.textContent = String(counts.Blocker || 0);
    el.countMajor.textContent = String(counts.Major || 0);
    el.countMinor.textContent = String(counts.Minor || 0);
    el.countPass.textContent = String(counts.Pass || 0);

    el.auditSummary.textContent =
      a.summary || (a.status === "failed" ? "Audit stopped before scoring." : "Analyzing page DOM and visual captures...");

    if (a.design_notes) {
      el.designNotesWrap.hidden = false;
      el.auditDesignNotes.textContent = a.design_notes;
    } else {
      el.designNotesWrap.hidden = true;
    }

    el.downloadMdLink.href = `./api/audits/${encodeURIComponent(a.id)}/report.md`;
    el.downloadMdLink.download = `visual-qa-${a.id}.md`;
  }

  function renderFindingsTable() {
    const a = state.activeAudit;
    const all = a?.findings || [];
    const q = state.searchQuery.trim().toLowerCase();

    const filtered = all.filter((f) => {
      if (state.sevFilter !== "All" && f.severity !== state.sevFilter) return false;
      if (q) {
        const hay = `${f.rule_id} ${f.category} ${f.title} ${f.detail} ${f.fix} ${f.evidence || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    el.findingsVisibleCount.textContent = `${filtered.length} of ${all.length}`;

    if (!filtered.length) {
      el.findingsTbody.innerHTML = `<tr><td colspan="5" class="table-empty">No findings match the current filter.</td></tr>`;
      return;
    }

    el.findingsTbody.innerHTML = filtered
      .map((f) => {
        const evidenceHtml = f.evidence
          ? `<div class="finding-evidence">${escapeHtml(f.evidence)}</div>`
          : "";
        const wcagPill = f.wcag ? `<span class="pill pill-mono">WCAG ${escapeHtml(f.wcag)}</span>` : "";
        const regPill =
          f.regression_status === "new"
            ? `<span class="pill pill-mono tag-new">NEW</span>`
            : f.regression_status === "persisted"
            ? `<span class="pill pill-mono">Persisted</span>`
            : "";
        return `
          <tr>
            <td><span class="sev-badge" data-sev="${escapeHtml(f.severity)}">${escapeHtml(f.severity)}</span></td>
            <td>${escapeHtml(f.category)}</td>
            <td>
              <div class="finding-title">${escapeHtml(f.title)}</div>
              <div class="finding-detail">${escapeHtml(f.detail)}</div>
              ${evidenceHtml}
            </td>
            <td class="finding-fix">${escapeHtml(f.fix)}</td>
            <td>
              <div class="meta-stack">
                <span class="pill pill-mono">${escapeHtml(f.source || "static")} · ${escapeHtml(f.rule_id)}</span>
                ${wcagPill}
                ${regPill}
              </div>
            </td>
          </tr>
        `;
      })
      .join("");
  }

  // --------------------------------------------------------------------------
  // Modals: Trace Inspector & Nightly Routine
  // --------------------------------------------------------------------------

  function openTraceModal() {
    const a = state.activeAudit;
    if (!a) {
      el.traceDialogBody.innerHTML = `<p class="modal-desc">Run or select an audit first to inspect B3IQ API calls and SSE events.</p>`;
    } else {
      const calls = a.telemetry?.calls || [];
      const events = a.events || [];
      const callsRows = calls.length
        ? calls
            .map(
              (c) => `
              <tr>
                <td><code>${escapeHtml(c.endpoint)}</code></td>
                <td>${escapeHtml(c.status)}</td>
                <td class="tabular">${escapeHtml(formatMs(c.duration_ms))}</td>
                <td>${escapeHtml(c.detail || "")}</td>
              </tr>`
            )
            .join("")
        : `<tr><td colspan="4">No upstream calls recorded yet.</td></tr>`;

      const eventRows = events.length
        ? events
            .map(
              (ev) => `
              <tr>
                <td class="tabular">#${ev.seq}</td>
                <td><code>${escapeHtml(ev.stage)}</code></td>
                <td><code>${escapeHtml(ev.event_type)}</code></td>
                <td>${escapeHtml(ev.message)}</td>
              </tr>`
            )
            .join("")
        : `<tr><td colspan="4">No SSE events recorded.</td></tr>`;

      el.traceDialogBody.innerHTML = `
        <div>
          <div class="block-label" style="margin-bottom:8px">B3IQ Upstream API Calls (${escapeHtml(a.id)})</div>
          <table class="trace-table">
            <thead><tr><th>Endpoint</th><th>Status</th><th>Latency</th><th>Detail</th></tr></thead>
            <tbody>${callsRows}</tbody>
          </table>
        </div>
        <div>
          <div class="block-label" style="margin-bottom:8px">SSE Pipeline Events (${events.length})</div>
          <table class="trace-table">
            <thead><tr><th>Seq</th><th>Stage</th><th>Event</th><th>Message</th></tr></thead>
            <tbody>${eventRows}</tbody>
          </table>
        </div>
      `;
    }
    el.traceDialog.showModal();
  }

  async function openRoutineModal() {
    el.routineUrlInput.value = el.urlInput.value.trim() || state.activeAudit?.url || "https://demo.b3os.io/";
    el.routineDialog.showModal();
    if (!state.routineLoaded) {
      try {
        const data = await apiJson("./api/routines/nightly-audit");
        el.routineYamlPre.textContent = data.definition || "# routines/nightly-audit.yaml";
        state.routineLoaded = true;
      } catch (err) {
        el.routineYamlPre.textContent = `# Error loading routine: ${err.message}`;
      }
    }
  }

  async function copyGitHubIssue() {
    const a = state.activeAudit;
    if (!a) return;
    let md = a.issue_markdown;
    if (!md) {
      const res = await fetch(`./api/audits/${encodeURIComponent(a.id)}/report.md`);
      md = await res.text();
    }
    try {
      await navigator.clipboard.writeText(md);
      el.copyIssueLabel.textContent = "Copied Markdown!";
      showToast("GitHub Issue Markdown copied to clipboard");
      setTimeout(() => {
        el.copyIssueLabel.textContent = "Copy Issue Markdown";
      }, 1800);
    } catch {
      showToast("Clipboard blocked — use Export .md instead");
    }
  }

  // --------------------------------------------------------------------------
  // Event Wiring
  // --------------------------------------------------------------------------

  function bindEvents() {
    el.openRailBtn.addEventListener("click", () => el.rail.classList.add("is-open"));
    el.closeRailBtn.addEventListener("click", () => el.rail.classList.remove("is-open"));

    el.form.addEventListener("submit", (e) => {
      e.preventDefault();
      const url = el.urlInput.value.trim();
      if (!url) {
        el.formError.textContent = "Enter a valid http:// or https:// URL to audit.";
        el.formError.hidden = false;
        el.urlInput.focus();
        return;
      }
      launchAudit(url, el.goalInput.value.trim(), el.videoToggle.checked, el.stealthToggle.checked);
    });

    document.querySelectorAll(".preset-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        el.urlInput.value = btn.dataset.url || "";
        el.goalInput.value = btn.dataset.goal || "";
        el.urlInput.focus();
      });
    });

    el.historyFilter.addEventListener("input", () => refreshHistory(false));

    el.historyList.addEventListener("click", async (e) => {
      const delBtn = e.target.closest("[data-delete-id]");
      if (delBtn) {
        e.stopPropagation();
        const id = delBtn.dataset.deleteId;
        try {
          await apiJson(`./api/audits/${encodeURIComponent(id)}`, { method: "DELETE" });
          if (state.activeAudit?.id === id) {
            closeStream();
            state.activeAudit = null;
            renderActiveAudit();
          }
          await refreshHistory(true);
          showToast(`Deleted audit ${id}`);
        } catch (err) {
          showToast(`Delete failed: ${err.message}`);
        }
        return;
      }
      const item = e.target.closest("[data-audit-id]");
      if (item) {
        await loadAudit(item.dataset.auditId);
        el.rail.classList.remove("is-open");
      }
    });

    el.historyList.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        const item = e.target.closest("[data-audit-id]");
        if (item) {
          e.preventDefault();
          loadAudit(item.dataset.auditId);
        }
      }
    });

    document.querySelectorAll("[data-media-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.activeMediaTab = btn.dataset.mediaTab;
        renderMediaStage();
      });
    });

    const openLightbox = () => {
      const a = state.activeAudit;
      if (!a) return;
      const media = a.media || {};
      const shot = state.activeMediaTab === "mobile" ? media.mobile_screenshot : media.desktop_screenshot;
      if (!shot?.url) return;
      el.lightboxTitle.textContent = `${state.activeMediaTab === "mobile" ? "Mobile (390×844)" : "Desktop (1440×900)"} — ${formatHost(a.final_url || a.url)}`;
      el.lightboxImg.src = shot.url;
      el.lightboxDialog.showModal();
    };

    el.expandMediaBtn.addEventListener("click", openLightbox);
    el.desktopImg.addEventListener("click", openLightbox);
    el.mobileImg.addEventListener("click", openLightbox);

    document.querySelectorAll("[data-sev-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.sevFilter = btn.dataset.sevFilter;
        document.querySelectorAll("[data-sev-filter]").forEach((b) => {
          b.classList.toggle("is-active", b.dataset.sevFilter === state.sevFilter);
        });
        renderFindingsTable();
      });
    });

    document.querySelectorAll("[data-quick-sev]").forEach((tile) => {
      tile.addEventListener("click", () => {
        const sev = tile.dataset.quickSev;
        state.sevFilter = state.sevFilter === sev ? "All" : sev;
        document.querySelectorAll("[data-sev-filter]").forEach((b) => {
          b.classList.toggle("is-active", b.dataset.sevFilter === state.sevFilter);
        });
        renderFindingsTable();
      });
    });

    el.findingsSearch.addEventListener("input", (e) => {
      state.searchQuery = e.target.value;
      renderFindingsTable();
    });

    el.copyIssueBtn.addEventListener("click", copyGitHubIssue);

    el.exportJsonBtn.addEventListener("click", () => {
      if (!state.activeAudit) return;
      const blob = new Blob([JSON.stringify(state.activeAudit, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `visual-qa-${state.activeAudit.id}.json`;
      a.click();
      URL.revokeObjectURL(url);
    });

    el.rerunBtn.addEventListener("click", () => {
      if (!state.activeAudit) return;
      const a = state.activeAudit;
      el.urlInput.value = a.url;
      el.goalInput.value = a.goal || "";
      el.videoToggle.checked = Boolean(a.include_video);
      el.stealthToggle.checked = Boolean(a.stealth);
      launchAudit(a.url, a.goal || "", Boolean(a.include_video), Boolean(a.stealth));
    });

    el.openTraceBtn.addEventListener("click", openTraceModal);
    el.openRoutineBtn.addEventListener("click", openRoutineModal);

    el.routineRunForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const url = el.routineUrlInput.value.trim();
      if (!url) return;
      el.routineRunBtn.disabled = true;
      el.routineRunBtn.textContent = "Running...";
      el.routineResult.hidden = false;
      el.routineResult.textContent = "Invoking POST /v1/routines/nightly-audit/runs?wait=60 ...";
      try {
        const res = await apiJson("./api/routines/nightly-audit/run", {
          method: "POST",
          body: JSON.stringify({ url }),
        });
        el.routineResult.textContent = JSON.stringify(res.run, null, 2);
        showToast("Nightly routine completed");
      } catch (err) {
        el.routineResult.textContent = `Routine run failed: ${err.message}`;
      } finally {
        el.routineRunBtn.disabled = false;
        el.routineRunBtn.textContent = "Run Routine Now";
      }
    });

    // Keyboard shortcuts
    document.addEventListener("keydown", (e) => {
      const tag = document.activeElement?.tagName;
      const typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
        e.preventDefault();
        el.form.requestSubmit();
        return;
      }
      if (typing) return;
      if (e.key === "/") {
        e.preventDefault();
        el.urlInput.focus();
        el.urlInput.select();
      } else if (e.key === "c" || e.key === "C") {
        if (state.activeAudit) copyGitHubIssue();
      } else if (e.key === "t" || e.key === "T") {
        openTraceModal();
      }
    });
  }

  // Bootstrap
  initTheme();
  initDialogLightDismissFallback();
  bindEvents();
  refreshHealth();
  refreshHistory(true);
})();
