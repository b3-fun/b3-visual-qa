/* Visual QA client controller — relative API paths safe under / and /sbx/<host>/<port>/<token>/ */

(() => {
  "use strict";

  const STAGE_ORDER = ["scrape", "static_checks", "render", "triage"];

  const ICONS = {
    checkCircle: (size = 12) =>
      `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/></svg>`,
    octagonAlert: (size = 12) =>
      `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="7.86 2 16.14 2 22 7.86 22 16.14 16.14 22 7.86 22 2 16.14 2 7.86 7.86 2"/><line x1="12" x2="12" y1="8" y2="12"/><line x1="12" x2="12.01" y1="16" y2="16"/></svg>`,
    alertTriangle: (size = 12) =>
      `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4"/><path d="M12 17h.01"/></svg>`,
    info: (size = 12) =>
      `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/></svg>`,
    trash: (size = 13) =>
      `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>`,
  };

  const state = {
    audits: [],
    activeAudit: null,
    activeMediaTab: "desktop",
    sevFilter: "All",
    launcherOpen: false,
    launching: false,
    health: { ok: true, demoMode: false, offline: false },
    eventSource: null,
    pollTimer: null,
    toastTimer: null,
    routineLoaded: false,
  };

  const $ = (id) => document.getElementById(id);
  const el = {
    rail: $("history-rail"),
    openRailBtn: $("open-rail-btn"),
    closeRailBtn: $("close-rail-btn"),
    railNewAuditBtn: $("rail-new-audit-btn"),
    healthStatus: $("health-status"),
    healthDot: $("health-dot"),
    healthText: $("health-text"),
    historyFilter: $("history-filter"),
    historyCount: $("history-count"),
    historyList: $("history-list"),
    themeToggleBtn: $("theme-toggle-btn"),
    openRoutineBtn: $("open-routine-btn"),
    openTraceBtn: $("open-trace-btn"),

    auditDomainTitle: $("audit-domain-title"),
    auditTargetLink: $("audit-target-link"),
    auditMetaInline: $("audit-meta-inline"),
    rerunBtn: $("rerun-btn"),

    launcherCard: $("launcher-card"),
    closeLauncherBtn: $("close-launcher-btn"),
    form: $("audit-form"),
    urlInput: $("url-input"),
    goalInput: $("goal-input"),
    videoToggle: $("video-toggle"),
    stealthToggle: $("stealth-toggle"),
    launchBtn: $("launch-btn"),
    launchSpinner: $("launch-spinner"),
    launchPlayIcon: $("launch-play-icon"),
    launchBtnText: $("launch-btn-text"),
    formError: $("form-error"),

    stepperBand: $("stepper-band"),
    stepperTraceBtn: $("stepper-trace-btn"),
    liveIndicator: $("live-indicator"),
    liveMessage: $("live-message"),

    emptyStage: $("empty-stage"),
    auditWorkspace: $("audit-workspace"),
    auditAlert: $("audit-alert"),

    kpiGrade: $("kpi-grade"),
    kpiScoreSub: $("kpi-score-sub"),
    kpiBlockersLabel: $("kpi-blockers-label"),
    kpiBlockers: $("kpi-blockers"),
    kpiBlockersSub: $("kpi-blockers-sub"),
    kpiWarnings: $("kpi-warnings"),
    kpiWarningsSub: $("kpi-warnings-sub"),
    kpiPassed: $("kpi-passed"),
    kpiPassedSub: $("kpi-passed-sub"),

    mediaPlaceholder: $("media-placeholder"),
    mediaPlaceholderTitle: $("media-placeholder-title"),
    mediaPlaceholderText: $("media-placeholder-text"),
    desktopFrame: $("desktop-frame"),
    desktopImg: $("desktop-img"),
    mobileFrame: $("mobile-frame"),
    mobileImg: $("mobile-img"),
    videoFrame: $("video-frame"),
    videoStatusBox: $("video-status-box"),
    videoStatusCode: $("video-status-code"),
    videoStatusMsg: $("video-status-msg"),
    videoMediaWrap: $("video-media-wrap"),
    reproVideo: $("repro-video"),
    reproVtt: $("repro-vtt"),
    beatsStrip: $("beats-strip"),
    openGifLink: $("open-gif-link"),
    openArtifactLink: $("open-artifact-link"),
    expandMediaBtn: $("expand-media-btn"),
    stageMetaFooter: $("stage-meta-footer"),

    exportMenu: $("export-menu"),
    openNotesBtn: $("open-notes-btn"),
    notesDialog: $("notes-dialog"),
    notesDialogSub: $("notes-dialog-sub"),
    auditSummaryLine: $("audit-summary-line"),
    auditSummaryFull: $("audit-summary-full"),
    designNotesWrap: $("design-notes-wrap"),
    auditDesignNotes: $("audit-design-notes"),
    diffColumns: $("diff-columns"),

    copyIssueBtn: $("copy-issue-btn"),
    copyIssueLabel: $("copy-issue-label"),
    downloadMdLink: $("download-md-link"),
    exportJsonBtn: $("export-json-btn"),

    findingsVisibleCount: $("findings-visible-count"),
    findingsList: $("findings-list"),

    traceDialog: $("trace-dialog"),
    traceDialogSub: $("trace-dialog-sub"),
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

  function formatCompactDuration(val) {
    if (typeof val !== "number" || !Number.isFinite(val)) return "";
    if (val >= 1000) return `${(val / 1000).toFixed(1)}s`;
    return `${Math.round(val)}ms`;
  }

  function formatMs(val) {
    if (typeof val !== "number" || !Number.isFinite(val)) return "—";
    if (val >= 1000) return `${(val / 1000).toFixed(1)} s`;
    return `${Math.round(val)} ms`;
  }

  function formatBytes(bytes) {
    if (typeof bytes !== "number" || !Number.isFinite(bytes) || bytes <= 0) return "";
    if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
    if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`;
    return `${bytes} B`;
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
  // Theme & Dialog Fallback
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
  // Health & Sidebar History
  // --------------------------------------------------------------------------

  function syncHealthStatusPill() {
    if (state.health.offline) {
      el.healthStatus.dataset.tone = "error";
      el.healthText.textContent = "Offline";
      return;
    }
    if (!state.health.ok) {
      el.healthStatus.dataset.tone = "error";
      el.healthText.textContent = "Degraded";
      return;
    }
    const a = state.activeAudit;
    if (a && (a.status === "queued" || a.status === "running")) {
      el.healthStatus.dataset.tone = "warning";
      el.healthText.textContent = "Running";
      return;
    }
    if (a && a.status === "failed") {
      el.healthStatus.dataset.tone = "error";
      el.healthText.textContent = "Failed";
      return;
    }
    if (state.health.demoMode) {
      el.healthStatus.dataset.tone = "warning";
      el.healthText.textContent = "Demo";
      return;
    }
    el.healthStatus.dataset.tone = "live";
    el.healthText.textContent = "Ready";
  }

  async function refreshHealth() {
    try {
      const data = await apiJson("./healthz");
      state.health = {
        ok: Boolean(data.ok),
        demoMode: Boolean(data.demo_mode),
        offline: false,
      };
    } catch {
      state.health = { ok: false, demoMode: false, offline: true };
    }
    syncHealthStatusPill();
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
    } catch {}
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
        const isLive = item.status === "running" || item.status === "queued";
        const scoreLabel =
          item.status === "failed"
            ? "Err"
            : item.score !== null && item.score !== undefined
            ? String(item.score)
            : "…";
        let deltaHtml = "";
        if (item.regression_trend === "improved") {
          deltaHtml = `<span class="history-delta up">+${item.score_delta}</span>`;
        } else if (item.regression_trend === "regressed") {
          deltaHtml = `<span class="history-delta down">${item.score_delta}</span>`;
        }
        const liveDot = isLive ? `<span class="b3-live-dot" aria-hidden="true"></span>` : "";
        const videoTag = item.has_video ? " · MP4" : "";
        return `
          <div class="history-item${selected}" role="button" tabindex="0" data-audit-id="${escapeHtml(item.id)}">
            <div class="history-item-main">
              <span class="history-host" title="${escapeHtml(item.url)}">${escapeHtml(formatHost(item.final_url || item.url))}</span>
              <span class="history-meta tabular-nums">
                ${liveDot}
                <span>${escapeHtml(formatRelTime(item.created_at))}${videoTag}</span>
                ${deltaHtml}
              </span>
            </div>
            <div class="history-right">
              <span class="b3-pill tabular-nums" data-tone="quiet">${escapeHtml(scoreLabel)}</span>
              <button type="button" class="history-del" data-delete-id="${escapeHtml(item.id)}" aria-label="Delete audit for ${escapeHtml(formatHost(item.url))}" title="Delete audit">
                ${ICONS.trash(13)}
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

  function syncLauncherVisibility() {
    const hasAudit = Boolean(state.activeAudit);
    const showLauncher = !hasAudit || state.launcherOpen;
    el.launcherCard.hidden = !showLauncher;
    el.closeLauncherBtn.hidden = !hasAudit;
    el.rerunBtn.hidden = !hasAudit;

    // Enforce ONE .b3-btn-brand primary CTA per view (always keeping 32px data-size="sm")
    if (hasAudit && state.launcherOpen) {
      el.rerunBtn.className = "b3-btn b3-btn-raised";
    } else {
      el.rerunBtn.className = "b3-btn b3-btn-brand";
    }
  }

  async function launchAudit(url, goal, includeVideo, stealth) {
    if (state.launching) return;
    state.launching = true;
    el.formError.hidden = true;
    el.launchBtn.disabled = true;
    el.rerunBtn.disabled = true;
    el.launchSpinner.hidden = false;
    el.launchPlayIcon.hidden = true;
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
      state.launcherOpen = false;
      renderActiveAudit();
      await refreshHistory(false);
      connectStream(created.id);
      el.rail.classList.remove("is-open");
    } catch (err) {
      const msg = err.message || "Failed to start Visual QA audit.";
      el.formError.textContent = msg;
      el.formError.hidden = false;
      if (!state.launcherOpen || el.launcherCard.hidden) {
        showToast(`Audit failed to start: ${msg}`);
      }
    } finally {
      state.launching = false;
      el.launchBtn.disabled = false;
      el.rerunBtn.disabled = false;
      el.launchSpinner.hidden = true;
      el.launchPlayIcon.hidden = false;
      el.launchBtnText.textContent = "Run visual QA";
    }
  }

  async function loadAudit(auditId) {
    closeStream();
    try {
      const data = await apiJson(`./api/audits/${encodeURIComponent(auditId)}`);
      state.activeAudit = data;
      state.launcherOpen = false;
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
        syncHealthStatusPill();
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
    } catch {}
  }

  // --------------------------------------------------------------------------
  // Rendering: Header, Stepper, Summary Strip, Media Stage & Findings Rows
  // --------------------------------------------------------------------------

  function renderActiveAudit() {
    const a = state.activeAudit;
    syncLauncherVisibility();
    syncHealthStatusPill();

    if (!a) {
      el.auditDomainTitle.textContent = "New audit";
      el.auditTargetLink.hidden = true;
      el.auditMetaInline.hidden = true;
      el.emptyStage.hidden = false;
      el.stepperBand.hidden = true;
      el.auditWorkspace.hidden = true;
      return;
    }

    el.auditTargetLink.hidden = false;
    el.auditMetaInline.hidden = false;
    el.emptyStage.hidden = true;
    el.auditWorkspace.hidden = false;

    renderPageHeader();
    renderStepper();
    renderAlert();
    renderSummaryStrip();
    renderMediaStage();
    renderFindingsList();
  }

  function renderPageHeader() {
    const a = state.activeAudit;
    const displayUrl = a.final_url || a.url;
    const hostLabel = formatHost(displayUrl);
    el.auditDomainTitle.textContent = hostLabel;
    el.auditDomainTitle.title = displayUrl;
    el.auditTargetLink.href = displayUrl;

    const httpPart = a.http_status ? `HTTP ${a.http_status}` : "HTTP —";
    const totalMs = a.telemetry?.stages?.total_ms;
    const durPart = totalMs != null ? formatCompactDuration(totalMs) : "";
    el.auditMetaInline.textContent = durPart ? `${httpPart} · ${durPart}` : httpPart;

    el.downloadMdLink.href = `./api/audits/${encodeURIComponent(a.id)}/report.md`;
    el.downloadMdLink.download = `visual-qa-${a.id}.md`;
  }

  function renderStepper() {
    const a = state.activeAudit;
    if (!a) return;

    // Collapse the 4-box pipeline stepper completely when completed!
    if (a.status === "completed") {
      el.stepperBand.hidden = true;
      return;
    }
    el.stepperBand.hidden = false;

    const currentIdx = STAGE_ORDER.indexOf(a.current_stage);
    const stagesTelemetry = a.telemetry?.stages || {};
    let failedStage = a.error?.stage;
    if (a.status === "failed" && !STAGE_ORDER.includes(failedStage)) {
      failedStage =
        STAGE_ORDER.find((s) => stagesTelemetry[`${s}_ms`] == null) ||
        STAGE_ORDER[STAGE_ORDER.length - 1];
    }

    document.querySelectorAll("#stepper-rail .step-node").forEach((node) => {
      const step = node.dataset.step;
      const idx = STAGE_ORDER.indexOf(step);
      let stateVal = "pending";
      if (a.status === "failed") {
        if (step === failedStage) stateVal = "failed";
        else if (stagesTelemetry[`${step}_ms`] != null) stateVal = "done";
      } else if (idx < currentIdx) {
        stateVal = "done";
      } else if (idx === currentIdx) {
        stateVal = "active";
      }
      node.dataset.state = stateVal;

      const idxBadge = node.querySelector(".step-index");
      if (idxBadge) {
        if (stateVal === "done") idxBadge.innerHTML = ICONS.checkCircle(12);
        else if (stateVal === "failed") idxBadge.innerHTML = ICONS.octagonAlert(12);
        else idxBadge.textContent = String(idx + 1);
      }

      const timingEl = node.querySelector(`[data-timing="${step}"]`);
      if (timingEl) {
        const ms = stagesTelemetry[`${step}_ms`];
        timingEl.textContent = ms != null ? formatMs(ms) : stateVal === "active" ? "running..." : "—";
      }
    });

    el.liveIndicator.hidden = a.status === "failed";
    const events = a.events || [];
    if (events.length > 0) {
      el.liveMessage.textContent = events[events.length - 1].message;
    } else if (a.status === "failed") {
      el.liveMessage.textContent = a.error?.message || "Audit failed";
    } else {
      el.liveMessage.textContent = "Running browser inspection...";
    }
  }

  function renderAlert() {
    const a = state.activeAudit;
    if (a.status === "failed" && a.error) {
      el.auditAlert.hidden = false;
      el.auditAlert.dataset.level = "error";
      el.auditAlert.innerHTML = `<strong>Audit failed (${escapeHtml(a.error.code || "error")}):</strong> ${escapeHtml(a.error.message || "Upstream call failed.")}`;
      return;
    }
    const aiErr = a.telemetry?.ai_triage_error;
    if (aiErr) {
      el.auditAlert.hidden = false;
      el.auditAlert.dataset.level = "warning";
      el.auditAlert.innerHTML = `<strong>AI triage warning:</strong> ${escapeHtml(aiErr.message)} Deterministic checks remain valid below.`;
      return;
    }
    el.auditAlert.hidden = true;
  }

  function formatVerdictLine(a, counts) {
    if (a.status === "failed") return "Audit stopped before scoring.";
    if (typeof a.score !== "number") return "Analyzing page DOM and visual captures…";
    const total = (a.findings || []).length;
    const blockers = counts.Blocker || 0;
    const majors = counts.Major || 0;
    const minors = counts.Minor || 0;
    const checksLabel = `${total} check${total === 1 ? "" : "s"}`;
    if (blockers > 0) {
      return `${blockers} release blocker${blockers === 1 ? "" : "s"} across ${checksLabel}`;
    }
    if (majors > 0) {
      return `${majors} major issue${majors === 1 ? "" : "s"} across ${checksLabel} · No blockers`;
    }
    if (minors > 0) {
      return `No blockers · ${minors} minor warning${minors === 1 ? "" : "s"} across ${checksLabel}`;
    }
    return `All ${checksLabel} passed · Ready for release`;
  }

  function renderSummaryStrip() {
    const a = state.activeAudit;
    const score = typeof a.score === "number" ? a.score : null;
    const counts = a.counts || { Blocker: 0, Major: 0, Minor: 0, Pass: 0 };
    const diff = a.regression_diff;

    const isFailedNoScore = score === null && a.status === "failed";
    const isPendingScore = score === null && a.status !== "failed";

    if (score !== null) {
      el.kpiGrade.textContent = `Grade ${a.grade || "—"}`;
      let subText = `${score} / 100`;
      let subCls = "kpi-sub tabular-nums";
      if (diff?.has_previous) {
        const sign = diff.score_delta > 0 ? "+" : "";
        subText = `${score} / 100 · ${sign}${diff.score_delta} pts`;
        if (diff.score_delta > 0) subCls = "kpi-sub tabular-nums up";
        else if (diff.score_delta < 0) subCls = "kpi-sub tabular-nums down";
      }
      el.kpiScoreSub.textContent = subText;
      el.kpiScoreSub.className = subCls;
    } else if (isFailedNoScore) {
      el.kpiGrade.textContent = "Failed";
      el.kpiScoreSub.textContent = a.error?.stage ? `Stopped at ${a.error.stage}` : "Audit failed";
      el.kpiScoreSub.className = "kpi-sub";
    } else {
      el.kpiGrade.textContent = "Auditing";
      el.kpiScoreSub.textContent = "Evaluating DOM & renders";
      el.kpiScoreSub.className = "kpi-sub";
    }

    if (isFailedNoScore) {
      el.kpiBlockersLabel.textContent = "Blockers";
      el.kpiBlockers.textContent = "—";
      el.kpiBlockers.className = "b3-kpi tone-muted";
      el.kpiBlockersSub.textContent = "Not evaluated";

      el.kpiWarnings.textContent = "—";
      el.kpiWarnings.className = "b3-kpi tone-muted";
      el.kpiWarningsSub.textContent = "Audit did not complete";

      el.kpiPassed.textContent = "—";
      el.kpiPassedSub.textContent = "Not evaluated";
    } else if (isPendingScore) {
      el.kpiBlockersLabel.textContent = "Blockers";
      el.kpiBlockers.textContent = "—";
      el.kpiBlockers.className = "b3-kpi tone-muted";
      el.kpiBlockersSub.textContent = "Pending static checks";

      el.kpiWarnings.textContent = "—";
      el.kpiWarnings.className = "b3-kpi tone-muted";
      el.kpiWarningsSub.textContent = "Evaluating...";

      el.kpiPassed.textContent = "—";
      el.kpiPassedSub.textContent = "Pending static checks";
    } else {
      const blockers = counts.Blocker || 0;
      el.kpiBlockersLabel.textContent = blockers === 1 ? "Blocker" : "Blockers";
      el.kpiBlockers.textContent = String(blockers);
      el.kpiBlockers.className = `b3-kpi ${blockers > 0 ? "tone-danger" : "tone-live"}`;
      el.kpiBlockersSub.textContent = blockers > 0 ? "Release blocking" : "None detected";

      const majors = counts.Major || 0;
      const minors = counts.Minor || 0;
      const warnings = majors + minors;
      el.kpiWarnings.textContent = String(warnings);
      // Warm amber if majors exist, neutral muted ink otherwise — NEVER brand blue
      el.kpiWarnings.className = `b3-kpi ${majors > 0 ? "tone-warn" : warnings > 0 ? "tone-muted" : ""}`.trim();
      el.kpiWarningsSub.textContent = `${majors} major · ${minors} minor`;

      const passed = counts.Pass || 0;
      el.kpiPassed.textContent = String(passed);
      el.kpiPassedSub.textContent = "DOM & visual checks";
    }

    // Crisp 1-line muted verdict in Findings pane; full notes + diff in Notes dialog
    el.auditSummaryLine.textContent = formatVerdictLine(a, counts);
    const summaryText =
      a.summary || (a.status === "failed" ? "Audit stopped before scoring." : "Analyzing page DOM and visual captures...");
    el.auditSummaryFull.textContent = summaryText;
    el.notesDialogSub.textContent = a.page_title
      ? `${formatHost(a.final_url || a.url)} · ${a.page_title}`
      : formatHost(a.final_url || a.url);

    if (a.design_notes) {
      el.designNotesWrap.hidden = false;
      el.auditDesignNotes.textContent = a.design_notes;
    } else {
      el.designNotesWrap.hidden = true;
    }

    if (diff?.has_previous && (diff.new_findings.length || diff.resolved_findings.length)) {
      el.diffColumns.hidden = false;
      const newList = diff.new_findings.length
        ? diff.new_findings.map((f) => `<li><strong>${escapeHtml(f.severity)}:</strong> ${escapeHtml(f.title)}</li>`).join("")
        : `<li>No new regressions</li>`;
      const resolvedList = diff.resolved_findings.length
        ? diff.resolved_findings.map((f) => `<li><strong>${escapeHtml(f.severity)}:</strong> ${escapeHtml(f.title)}</li>`).join("")
        : `<li>No newly resolved issues</li>`;
      el.diffColumns.innerHTML = `
        <div>
          <div class="diff-list-title" style="color:var(--hp4-danger)">New (${diff.new_findings.length})</div>
          <ul class="diff-list">${newList}</ul>
        </div>
        <div>
          <div class="diff-list-title" style="color:var(--hp4-live-text)">Resolved (${diff.resolved_findings.length})</div>
          <ul class="diff-list">${resolvedList}</ul>
        </div>
      `;
    } else {
      el.diffColumns.hidden = true;
    }
  }

  function renderMediaStage() {
    const a = state.activeAudit;
    const media = a.media || {};
    const desktop = media.desktop_screenshot;
    const mobile = media.mobile_screenshot;
    const video = media.video || {};

    document.querySelectorAll("[data-media-tab]").forEach((btn) => {
      const active = btn.dataset.mediaTab === state.activeMediaTab;
      btn.setAttribute("aria-selected", String(active));
      btn.classList.toggle("active", active);
    });

    el.mediaPlaceholder.hidden = true;
    el.desktopFrame.hidden = true;
    el.mobileFrame.hidden = true;
    el.videoFrame.hidden = true;
    el.openGifLink.hidden = true;
    el.openArtifactLink.hidden = true;
    el.expandMediaBtn.hidden = true;

    const showPlaceholder = (title, message) => {
      if (el.mediaPlaceholderTitle) el.mediaPlaceholderTitle.textContent = title;
      if (el.mediaPlaceholderText) el.mediaPlaceholderText.textContent = message;
      el.mediaPlaceholder.hidden = false;
    };

    if (state.activeMediaTab === "desktop") {
      if (desktop?.url) {
        el.desktopFrame.hidden = false;
        if (el.desktopImg.src !== desktop.url) el.desktopImg.src = desktop.url;
        el.openArtifactLink.href = desktop.url;
        el.openArtifactLink.hidden = false;
        el.expandMediaBtn.hidden = false;
        const sizePart = formatBytes(desktop.bytes);
        el.stageMetaFooter.textContent = sizePart
          ? `${desktop.width || 1440}×${desktop.height || 900} · ${sizePart}`
          : `${desktop.width || 1440}×${desktop.height || 900}`;
      } else {
        showPlaceholder(
          a.status === "failed" ? "Capture unavailable" : "Render capture",
          a.status === "failed"
            ? "Audit failed before desktop screenshot could be captured."
            : a.status === "completed"
            ? "No desktop screenshot was captured for this audit."
            : "Waiting for browser screenshot..."
        );
        el.stageMetaFooter.textContent = a.status === "failed" ? "1440×900 · Unavailable" : "1440×900 · Capturing…";
      }
    } else if (state.activeMediaTab === "mobile") {
      if (mobile?.url) {
        el.mobileFrame.hidden = false;
        if (el.mobileImg.src !== mobile.url) el.mobileImg.src = mobile.url;
        el.openArtifactLink.href = mobile.url;
        el.openArtifactLink.hidden = false;
        el.expandMediaBtn.hidden = false;
        const sizePart = formatBytes(mobile.bytes);
        el.stageMetaFooter.textContent = sizePart
          ? `${mobile.width || 390}×${mobile.height || 844} · ${sizePart}`
          : `${mobile.width || 390}×${mobile.height || 844}`;
      } else {
        showPlaceholder(
          a.status === "failed" ? "Capture unavailable" : "Render capture",
          a.status === "failed"
            ? "Audit failed before mobile screenshot could be captured."
            : a.status === "completed"
            ? "No mobile screenshot was captured for this audit."
            : "Waiting for browser screenshot..."
        );
        el.stageMetaFooter.textContent = a.status === "failed" ? "390×844 · Unavailable" : "390×844 · Capturing…";
      }
    } else {
      el.videoFrame.hidden = false;
      if (video.mp4_url) {
        el.videoStatusBox.hidden = true;
        el.videoMediaWrap.hidden = false;
        if (el.reproVideo.src !== video.mp4_url) {
          el.reproVideo.src = video.mp4_url;
        }
        if (video.poster_url) {
          el.reproVideo.poster = video.poster_url;
        } else {
          el.reproVideo.removeAttribute("poster");
        }
        if (video.vtt_url) {
          el.reproVtt.src = video.vtt_url;
        } else {
          el.reproVtt.removeAttribute("src");
        }
        if (video.gif_url) {
          el.openGifLink.href = video.gif_url;
          el.openGifLink.hidden = false;
        }
        el.openArtifactLink.href = video.mp4_url;
        el.openArtifactLink.hidden = false;
        el.stageMetaFooter.textContent =
          typeof video.duration_s === "number" ? `MP4 · ${video.duration_s.toFixed(1)}s · H.264` : "MP4 · Ready";
      } else {
        if (el.reproVideo.getAttribute("src")) {
          el.reproVideo.pause();
          el.reproVideo.removeAttribute("src");
          el.reproVideo.load();
        }
        el.reproVideo.removeAttribute("poster");
        el.reproVtt.removeAttribute("src");
        el.videoMediaWrap.hidden = true;
        el.videoStatusBox.hidden = false;
        if (!video.enabled || video.status === "skipped") {
          el.videoStatusCode.textContent = "Video skipped";
          el.videoStatusMsg.textContent = "MP4 walkthrough was disabled for this run. Enable it in New audit to record a clip.";
        } else if (a.status === "failed" && (!video.status || video.status === "pending")) {
          el.videoStatusCode.textContent = "Video unavailable";
          el.videoStatusMsg.textContent = "Audit failed before walkthrough video capture started.";
        } else if (video.status === "failed" || video.status === "timed_out" || video.status === "canceled") {
          el.videoStatusCode.textContent = `Video ${video.status}`;
          el.videoStatusMsg.textContent = video.error || "Walkthrough video could not be rendered for this page.";
        } else if (video.status === "succeeded" && video.poster_url) {
          el.videoStatusCode.textContent = "Demo poster";
          el.videoStatusMsg.textContent = "Demo mode completed without a binary MP4 stream.";
        } else {
          el.videoStatusCode.textContent = "Rendering video";
          const q = video.queue_position ? ` (queue #${video.queue_position})` : "";
          el.videoStatusMsg.textContent = `Planning and encoding walkthrough clip${q}...`;
        }
        el.stageMetaFooter.textContent = `MP4 · ${a.status === "failed" && video.status === "pending" ? "Unavailable" : video.status || "Pending"}`;
      }

      const beats = video.planned_beats || [];
      if (beats.length > 0) {
        el.beatsStrip.hidden = false;
        el.beatsStrip.innerHTML = beats
          .map(
            (b, i) => `
            <div class="beat-row">
              <span class="beat-num">0${i + 1}</span>
              <span>${escapeHtml(b.title ? `${b.title}: ` : "")}${escapeHtml(b.say || "Browser step")}</span>
            </div>`
          )
          .join("");
      } else {
        el.beatsStrip.hidden = true;
      }
    }
  }

  function severityPillHtml(severity) {
    if (severity === "Blocker") {
      return `<span class="b3-pill" data-tone="error">${ICONS.octagonAlert(12)}<span>Blocker</span></span>`;
    }
    if (severity === "Major") {
      return `<span class="b3-pill" data-tone="warning">${ICONS.alertTriangle(12)}<span>Major</span></span>`;
    }
    if (severity === "Minor") {
      return `<span class="b3-pill" data-tone="quiet">${ICONS.info(12)}<span>Minor</span></span>`;
    }
    return `<span class="b3-pill" data-tone="success">${ICONS.checkCircle(12)}<span>Pass</span></span>`;
  }

  function renderFindingsList() {
    const a = state.activeAudit;
    const all = a?.findings || [];

    const filtered = all.filter((f) => {
      if (state.sevFilter === "Warnings") {
        if (f.severity !== "Major" && f.severity !== "Minor") return false;
      } else if (state.sevFilter !== "All" && f.severity !== state.sevFilter) {
        return false;
      }
      return true;
    });

    el.findingsVisibleCount.textContent =
      filtered.length === all.length ? String(all.length) : `${filtered.length}/${all.length}`;

    if (!filtered.length) {
      el.findingsList.innerHTML = `<li class="finding-empty">No findings match the current filter.</li>`;
      return;
    }

    el.findingsList.innerHTML = filtered
      .map((f) => {
        const recText = f.severity === "Pass" ? (f.detail || "Check passed.") : (f.fix || f.detail || "");
        const evidenceHtml = f.evidence
          ? `<div class="finding-evidence">${escapeHtml(f.evidence)}</div>`
          : "";
        const wcagPill = f.wcag ? `<span class="b3-pill" data-tone="quiet">WCAG ${escapeHtml(f.wcag)}</span>` : "";
        const regPill =
          f.regression_status === "new"
            ? `<span class="b3-pill" data-tone="error">New</span>`
            : f.regression_status === "persisted"
            ? `<span class="b3-pill" data-tone="quiet">Persisted</span>`
            : "";

        return `
          <li class="finding-row-item">
            <details class="finding-disclosure">
              <summary class="finding-row-summary">
                <div class="finding-row-top">
                  ${severityPillHtml(f.severity)}
                  <span class="finding-title">${escapeHtml(f.title)}</span>
                  ${regPill}
                  <span class="finding-cat">${escapeHtml(f.category)}</span>
                </div>
                <div class="finding-rec">${escapeHtml(recText)}</div>
              </summary>
              <div class="finding-expanded-body">
                ${f.detail ? `<p class="finding-detail-text">${escapeHtml(f.detail)}</p>` : ""}
                ${evidenceHtml}
                <div class="finding-tags">
                  <span class="b3-pill mono" data-tone="quiet">${escapeHtml(f.rule_id || f.source || "check")}</span>
                  ${wcagPill}
                </div>
              </div>
            </details>
          </li>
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
      el.traceDialogSub.textContent = "Upstream calls and stage events";
      el.traceDialogBody.innerHTML = `<p class="modal-desc">Run or select an audit first to inspect API latencies and pipeline events.</p>`;
    } else {
      el.traceDialogSub.textContent = `Audit ${a.id} · ${a.telemetry?.model || "deterministic"} · ${a.telemetry?.scrape_tier || "browser"}`;
      const calls = a.telemetry?.calls || [];
      const events = a.events || [];
      const callsRows = calls.length
        ? calls
            .map(
              (c) => `
              <tr>
                <td><code>${escapeHtml(c.endpoint)}</code></td>
                <td>${escapeHtml(c.status)}</td>
                <td class="tabular-nums">${escapeHtml(formatMs(c.duration_ms))}</td>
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
                <td class="tabular-nums">#${ev.seq}</td>
                <td><code>${escapeHtml(ev.stage)}</code></td>
                <td><code>${escapeHtml(ev.event_type)}</code></td>
                <td>${escapeHtml(ev.message)}</td>
              </tr>`
            )
            .join("")
        : `<tr><td colspan="4">No SSE events recorded.</td></tr>`;

      el.traceDialogBody.innerHTML = `
        <div>
          <div class="b3-group-label" style="margin-bottom:8px">Upstream API calls (${calls.length})</div>
          <table class="trace-table">
            <thead><tr><th>Endpoint</th><th>Status</th><th>Latency</th><th>Detail</th></tr></thead>
            <tbody>${callsRows}</tbody>
          </table>
        </div>
        <div>
          <div class="b3-group-label" style="margin-bottom:8px">Pipeline events (${events.length})</div>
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
    el.routineUrlInput.value = el.urlInput.value.trim() || state.activeAudit?.url || "https://b3iq.org/";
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
    closeExportMenu();
    const a = state.activeAudit;
    if (!a) return;
    let md = a.issue_markdown;
    if (!md) {
      try {
        const res = await fetch(`./api/audits/${encodeURIComponent(a.id)}/report.md`);
        if (!res.ok) {
          showToast(`Could not load report (HTTP ${res.status})`);
          return;
        }
        md = await res.text();
      } catch (err) {
        showToast(`Could not load report: ${err.message || "network error"}`);
        return;
      }
    }
    try {
      await navigator.clipboard.writeText(md);
      el.copyIssueLabel.textContent = "Copied";
      showToast("GitHub issue Markdown copied to clipboard");
      setTimeout(() => {
        el.copyIssueLabel.textContent = "Copy summary";
      }, 1800);
    } catch {
      showToast("Clipboard blocked — use .md export instead");
    }
  }

  function closeExportMenu(restoreFocus = false) {
    if (el.exportMenu?.open) {
      el.exportMenu.open = false;
      if (restoreFocus) {
        el.exportMenu.querySelector("summary")?.focus();
      }
    }
  }

  function wireTablistKeyboard(container) {
    container.addEventListener("keydown", (e) => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
      const tabs = [...container.querySelectorAll('[role="tab"]')];
      const idx = tabs.indexOf(document.activeElement);
      if (idx < 0 || !tabs.length) return;
      e.preventDefault();
      const nextIdx =
        e.key === "Home"
          ? 0
          : e.key === "End"
            ? tabs.length - 1
            : (idx + (e.key === "ArrowLeft" ? -1 : 1) + tabs.length) % tabs.length;
      tabs[nextIdx].focus();
      tabs[nextIdx].click();
    });
  }

  // --------------------------------------------------------------------------
  // Event Wiring
  // --------------------------------------------------------------------------

  function setSeverityFilter(sev) {
    state.sevFilter = sev;
    document.querySelectorAll("[data-sev-filter]").forEach((b) => {
      const active = b.dataset.sevFilter === state.sevFilter;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", String(active));
    });
    renderFindingsList();
  }

  function bindEvents() {
    el.openRailBtn.addEventListener("click", () => el.rail.classList.add("is-open"));
    el.closeRailBtn.addEventListener("click", () => el.rail.classList.remove("is-open"));

    document.addEventListener("click", (e) => {
      if (!e.target.closest("details.b3-menu")) {
        closeExportMenu(false);
      }
    });

    document.querySelectorAll('[role="tablist"]').forEach(wireTablistKeyboard);

    const openNewAuditForm = () => {
      state.launcherOpen = true;
      syncLauncherVisibility();
      el.rail.classList.remove("is-open");
      el.urlInput.focus();
      el.urlInput.select();
    };

    el.railNewAuditBtn.addEventListener("click", openNewAuditForm);
    el.closeLauncherBtn.addEventListener("click", () => {
      state.launcherOpen = false;
      syncLauncherVisibility();
    });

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
          showToast("Audit deleted");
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
      if (e.target.closest(".history-del")) return;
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

    const handleShotError = (tabName, frameEl, dimsLabel) => {
      if (state.activeMediaTab !== tabName) return;
      frameEl.hidden = true;
      el.expandMediaBtn.hidden = true;
      if (el.mediaPlaceholderTitle) el.mediaPlaceholderTitle.textContent = "Screenshot unavailable";
      if (el.mediaPlaceholderText) {
        el.mediaPlaceholderText.textContent =
          "The signed screenshot URL expired or could not be loaded. Click Re-run to capture a fresh screenshot.";
      }
      el.mediaPlaceholder.hidden = false;
      el.stageMetaFooter.textContent = `${dimsLabel} · Expired / load failed`;
    };
    el.desktopImg.addEventListener("error", () => handleShotError("desktop", el.desktopFrame, "1440×900"));
    el.mobileImg.addEventListener("error", () => handleShotError("mobile", el.mobileFrame, "390×844"));
    el.lightboxImg.addEventListener("error", () => {
      if (el.lightboxDialog.open) el.lightboxDialog.close();
      showToast("Screenshot URL expired or could not be loaded — click Re-run to recapture");
    });
    el.reproVideo.addEventListener("error", () => {
      if (!el.reproVideo.getAttribute("src")) return;
      el.videoMediaWrap.hidden = true;
      el.videoStatusBox.hidden = false;
      el.videoStatusCode.textContent = "Video unavailable";
      el.videoStatusMsg.textContent =
        "The signed MP4 URL expired or could not be played. Click Re-run to capture a fresh clip.";
      el.stageMetaFooter.textContent = "MP4 · Load failed";
    });

    document.querySelectorAll("[data-sev-filter]").forEach((btn) => {
      btn.addEventListener("click", () => setSeverityFilter(btn.dataset.sevFilter));
    });

    document.querySelectorAll("[data-quick-sev]").forEach((tile) => {
      tile.addEventListener("click", () => {
        const sev = tile.dataset.quickSev;
        setSeverityFilter(state.sevFilter === sev ? "All" : sev);
      });
    });

    el.copyIssueBtn.addEventListener("click", copyGitHubIssue);

    el.downloadMdLink.addEventListener("click", () => {
      closeExportMenu(false);
    });

    el.exportJsonBtn.addEventListener("click", () => {
      closeExportMenu(false);
      if (!state.activeAudit) return;
      const blob = new Blob([JSON.stringify(state.activeAudit, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `visual-qa-${state.activeAudit.id}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });

    el.openNotesBtn.addEventListener("click", () => {
      closeExportMenu(false);
      if (!state.activeAudit) return;
      el.notesDialog.showModal();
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
    el.stepperTraceBtn.addEventListener("click", openTraceModal);
    el.openRoutineBtn.addEventListener("click", openRoutineModal);

    el.routineRunForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const url = el.routineUrlInput.value.trim();
      if (!url) return;
      el.routineRunBtn.disabled = true;
      el.routineRunBtn.textContent = "Running...";
      el.routineResult.hidden = false;
      el.routineResult.textContent = "Invoking nightly-audit routine...";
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
        el.routineRunBtn.textContent = "Run routine";
      }
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && el.exportMenu?.open) {
        closeExportMenu(true);
        return;
      }
      const tag = document.activeElement?.tagName;
      const typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && !el.launcherCard.hidden) {
        e.preventDefault();
        el.form.requestSubmit();
        return;
      }
      if (typing) return;
      if (e.key === "/") {
        e.preventDefault();
        openNewAuditForm();
      } else if (e.key === "c" || e.key === "C") {
        if (state.activeAudit) copyGitHubIssue();
      } else if (e.key === "t" || e.key === "T") {
        openTraceModal();
      }
    });
  }

  initTheme();
  initDialogLightDismissFallback();
  bindEvents();
  refreshHealth();
  refreshHistory(true);
})();
