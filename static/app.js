/* Visual QA client controller — relative API paths safe under / and /sbx/<host>/<port>/<token>/ */

(() => {
  "use strict";

  B3UI.mount();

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
    selectedIssue: null,
    activeMediaTab: "desktop",
    sevFilter: "All",
    launcherOpen: false,
    launching: false,
    health: { ok: true, demoMode: false, offline: false },
    eventSource: null,
    pollTimer: null,
    toastTimer: null,
    monitor: null,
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
    openMonitorBtn: $("open-monitor-btn"),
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
    monitorDialog: $("monitor-dialog"),
    monitorForm: $("monitor-form"),
    monitorUrl: $("monitor-url"),
    monitorKey: $("monitor-key"),
    monitorSubmit: $("monitor-submit"),
    monitorError: $("monitor-error"),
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

  function syncRecordingPlan() {
    $("plan-video").textContent = el.videoToggle.checked ? (state.health.demoMode ? "Sample poster" : "MP4") : "Off";
  }

  function setRecording(enabled) {
    el.videoToggle.checked = enabled;
    syncRecordingPlan();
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
    $("open-trace-btn").hidden = !state.activeAudit;
    if (state.health.demoMode) {
      $("audit-heading").textContent = "Find the mobile layout issue";
      $("audit-intro").textContent = "Sample pricing page. Changing the URL only changes its label.";
      if (!el.urlInput.value) el.urlInput.value = "https://example.com/pricing";
      document.querySelector("label[for=url-input]").textContent = "Sample URL";
      $("video-toggle-label").textContent = "Sample poster";
      el.launchBtnText.textContent = "Run sample audit";
      el.stealthToggle.closest("label").hidden = true;
      el.goalInput.closest(".field-group").hidden = true;
      document.querySelector(".preset-group").hidden = true;
      setRecording(true);
    }
  }

  // The list is shared. Only an explicit selection may open a saved audit.
  let historyTimer;
  let historyRead;
  async function refreshHistory() {
    clearTimeout(historyTimer);
    historyRead?.abort();
    const request = historyRead = new AbortController();
    try {
      const q = el.historyFilter.value.trim();
      const qs = q ? `?q=${encodeURIComponent(q)}&limit=60` : "?limit=60";
      const data = await apiJson(`./api/audits${qs}`, { signal: request.signal });
      if (request.signal.aborted) return;
      state.audits = data.items || [];
      renderHistoryList();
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
        if (item.score_delta > 0) {
          deltaHtml = `<span class="history-delta up">+${item.score_delta}</span>`;
        } else if (item.score_delta < 0) {
          deltaHtml = `<span class="history-delta down">${item.score_delta}</span>`;
        }
        const changes = [
          item.new_count ? `<span class="history-delta down">${item.new_count} new</span>` : "",
          item.resolved_count ? `<span class="history-delta up">${item.resolved_count} resolved</span>` : "",
        ].join("");
        const liveDot = isLive ? `<span class="b3-live-dot" aria-hidden="true"></span>` : "";
        const videoTag = item.scheduled ? " · Daily" : item.has_video ? " · MP4" : "";
        return `
          <div class="history-item${selected}" role="button" tabindex="0" data-audit-id="${escapeHtml(item.id)}">
            <div class="history-item-main">
              <span class="history-host" title="${escapeHtml(item.url)}">${item.demo_mode ? "Sample · " : ""}${escapeHtml(formatHost(item.final_url || item.url))}</span>
              <span class="history-meta tabular-nums">
                ${liveDot}
                <span>${escapeHtml(formatRelTime(item.created_at))}${videoTag}</span>
                ${deltaHtml}
              </span>
              ${changes ? `<span class="history-changes">${changes}</span>` : ""}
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

  // Only pass fixed tool labels and aggregate counts to the activity dock.
  // Replayed SSE events and polling snapshots can contain the same stage.
  function startActivity(title, mode) {
    const run = window.B3Activity?.start({ title, mode });
    const seen = new Set();
    let ended = false;
    let partial = false;
    return {
      mode,
      log(tool, label, tone = "info", detail = "") {
        const key = tool + "/" + label;
        if (ended || seen.has(key)) return;
        seen.add(key);
        if (tone === "warning") partial = true;
        run?.log(tool, label, { tone, detail });
      },
      end(label, tone) {
        if (ended) return;
        ended = true;
        run?.end(label, { tone: tone || (partial ? "warning" : "success") });
      },
    };
  }

  const auditStages = new Map([
    ["scrape", ["Browsers", "Reading the page", "Loading the sample page"]],
    ["static_checks", ["Checks", "Checking accessibility and layout"]],
    ["render", ["Render", "Capturing desktop and mobile", "Loading sample screenshots"]],
    ["triage", ["Inference", "Prioritizing findings", "Loading sample review"]],
  ]);

  function auditProgress(activity, event) {
    const { event_type: type, stage, payload = {} } = event;
    const demo = activity.mode === "demo";
    if (type === "stage_started" && auditStages.has(stage)) {
      const [tool, label, sample] = auditStages.get(stage);
      if (demo && sample) activity.log("Sample", sample);
      else activity.log(tool, label);
    } else if (type === "stage_completed" && stage === "static_checks") {
      const score = payload?.score;
      const detail = Number.isFinite(score) && score >= 0 && score <= 100 ? `Score ${score}/100` : "";
      activity.log("Checks", "Page checks complete", "success", detail);
    } else if (type === "media_ready") {
      const desktop = payload?.desktop_screenshot?.url;
      const mobile = payload?.mobile_screenshot?.url;
      if (desktop || mobile) activity.log(demo ? "Sample" : "Render",
        desktop && mobile ? "Both screenshots ready" : desktop ? "Desktop screenshot ready" : "Mobile screenshot ready",
        desktop && mobile ? "success" : "warning");
    } else if (type === "video_progress") {
      if (demo) activity.log("Sample", "Loading walkthrough preview");
      else if (payload?.status === "queueing") activity.log("Render", "Requesting walkthrough video");
      else if (payload?.video?.mp4_url) activity.log("Render", "Recording ready", "success");
    } else if (type === "stage_warning") {
      if (stage === "triage") activity.log("Checks", "Using static findings only", "warning");
      else if (payload?.video) activity.log(demo ? "Sample" : "Render", "Recording unavailable", "warning");
      else if (stage === "render") activity.log(demo ? "Sample" : "Render", "Some media unavailable", "warning");
    }
  }

  function closeStream() {
    state.auditActivity?.end("Tracking paused", "warning");
    state.auditActivity = null;
    state.auditRequest = null;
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
    el.launcherCard.parentElement.hidden = !showLauncher;
    el.emptyStage.hidden = !showLauncher;
    el.closeLauncherBtn.hidden = !hasAudit;
    el.rerunBtn.hidden = !hasAudit;

    el.rerunBtn.disabled = ["running", "queued"].includes(state.activeAudit?.status);
  }

  async function launchAudit(url, goal, includeVideo, stealth) {
    if (state.launching) return;
    state.launching = true;
    closeStream();
    const activity = startActivity("Visual audit", state.health.demoMode ? "demo" : "live");
    state.auditActivity = activity;
    activity.log("Audit", "Submitting page check");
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
      if (state.auditActivity !== activity) return;
      state.selectedIssue = null;
      state.activeAudit = created;
      state.activeMediaTab = "desktop";
      state.launcherOpen = false;
      // Live recording is opt-in per new audit. Re-runs use the saved request.
      if (!state.health.demoMode) setRecording(false);
      renderActiveAudit();
      connectStream(created.id, activity);
      void refreshHistory();
      el.rail.classList.remove("is-open");
    } catch (err) {
      if (state.auditActivity !== activity) return;
      activity.end("Could not start audit", "error");
      closeStream();
      const msg = err.message || "Failed to start Visual QA audit.";
      el.formError.textContent = msg;
      el.formError.hidden = false;
      if (!state.launcherOpen || el.launcherCard.hidden) {
        showToast(`Audit failed to start: ${msg}`);
      }
    } finally {
      state.launching = false;
      el.launchBtn.disabled = false;
      el.rerunBtn.disabled = ["running", "queued"].includes(state.activeAudit?.status);
      el.launchSpinner.hidden = true;
      el.launchPlayIcon.hidden = false;
      el.launchBtnText.textContent = state.health.demoMode ? "Run sample audit" : "Run visual QA";
    }
  }

  async function loadAudit(auditId) {
    closeStream();
    const request = state.auditRequest = {};
    try {
      const data = await apiJson(`./api/audits/${encodeURIComponent(auditId)}`);
      if (state.auditRequest !== request) return;
      if (state.activeAudit?.id !== data.id) state.selectedIssue = null;
      state.activeAudit = data;
      state.launcherOpen = false;
      renderActiveAudit();
      renderHistoryList();
      if (data.status === "queued" || data.status === "running") {
        const demo = data.telemetry?.demo_mode ?? state.health.demoMode;
        state.auditActivity = startActivity("Visual audit", demo ? "demo" : "live");
        connectStream(auditId, state.auditActivity);
      }
    } catch (err) {
      if (state.auditRequest !== request) return;
      showToast(`Could not load audit: ${err.message}`);
    }
  }

  function connectStream(auditId, activity) {
    const es = new EventSource(`./api/audits/${encodeURIComponent(auditId)}/stream`);
    state.eventSource = es;

    let fetching = false;
    let pending = false;
    let failures = 0;
    const current = () => state.eventSource === es && state.activeAudit?.id === auditId;
    // Collapse bursts of stage updates into one in-flight read and one trailing read.
    const syncAuditSnapshot = async () => {
      if (!current()) return;
      if (fetching) {
        pending = true;
        return;
      }
      fetching = true;
      try {
        const fresh = await apiJson(`./api/audits/${encodeURIComponent(auditId)}`);
        if (!current()) return;
        failures = 0;
        for (const event of fresh.events || []) auditProgress(activity, event);
        state.activeAudit = fresh;
        renderActiveAudit();
        if (fresh.status === "completed" || fresh.status === "failed") {
          if (fresh.status === "failed") activity.end("Audit failed", "error");
          else activity.end("Audit ready");
          closeStream();
          void refreshHistory();
        }
      } catch {
        if (current() && ++failures >= 4) {
          activity.end("Updates unavailable", "warning");
          closeStream();
          showToast("Reopen the audit to check its status.");
        }
      } finally {
        fetching = false;
        if (pending && current()) {
          pending = false;
          void syncAuditSnapshot();
        }
      }
    };

    const handleEvent = (ev) => {
      let data;
      try {
        data = JSON.parse(ev.data);
      } catch {
        return;
      }
      if (!current()) return;
      auditProgress(activity, data);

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
        void syncAuditSnapshot();
      } else {
        if (data.event_type === "audit_completed" || data.event_type === "audit_failed") es.close();
        void syncAuditSnapshot();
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
      if (!current()) return;
      es.close();
      activity.log("Updates", "Checking progress by polling");
      void syncAuditSnapshot();
    };

    state.pollTimer = setInterval(syncAuditSnapshot, 2500);
  }

  // --------------------------------------------------------------------------
  // Rendering: Header, Stepper, Summary Strip, Media Stage & Findings Rows
  // --------------------------------------------------------------------------

  function renderActiveAudit() {
    const a = state.activeAudit;
    syncLauncherVisibility();
    syncHealthStatusPill();
    $("open-trace-btn").hidden = !a;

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

    el.auditWorkspace.hidden = false;

    if (a.status === "completed" && state.reviewed !== a.id) {
      state.reviewed = a.id;
      state.selectedIssue = null;
      state.activeMediaTab = a.telemetry?.demo_mode && a.media?.mobile_screenshot?.url ? "mobile" : "desktop";
      state.sevFilter = "All";
      for (const tab of document.querySelectorAll("[data-sev-filter]")) {
        tab.classList.toggle("active", tab.dataset.sevFilter === "All");
        tab.setAttribute("aria-selected", String(tab.dataset.sevFilter === "All"));
      }
      el.findingsList.scrollTop = 0;
      state.located = null;
    }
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
    el.auditMetaInline.textContent = a.telemetry?.demo_mode ? "Sample · Simulated findings"
      : a.telemetry?.demo_mode == null ? "Unverified history" : durPart ? `${httpPart} · ${durPart}` : httpPart;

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
    return total ? `All ${checksLabel} passed` : "No checks recorded";
  }

  function renderSummaryStrip() {
    const a = state.activeAudit;
    const score = typeof a.score === "number" ? a.score : null;
    const counts = a.counts || { Blocker: 0, Major: 0, Minor: 0, Pass: 0 };
    const diff = a.regression_diff;

    $("view-changes").hidden = !diff?.has_previous;
    if (diff?.has_previous) {
      $("view-changes").textContent = changesText(diff.new_findings.length, diff.resolved_findings.length) + "  →";
    }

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
      el.kpiBlockers.className = B3UI.cn("b3-kpi", blockers > 0 ? "tone-danger" : "tone-live");
      el.kpiBlockersSub.textContent = blockers > 0 ? "Release blocking" : "None detected";

      const majors = counts.Major || 0;
      const minors = counts.Minor || 0;
      const warnings = majors + minors;
      el.kpiWarnings.textContent = String(warnings);
      // Warm amber if majors exist, neutral muted ink otherwise — NEVER brand blue
      el.kpiWarnings.className = B3UI.cn("b3-kpi", majors > 0 ? "tone-warn" : warnings > 0 && "tone-muted");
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
    const host = formatHost(a.final_url || a.url);
    const previous = diff?.previous_completed_at;
    $("notes-dialog-title").textContent = previous ? "Changes since last audit" : "Review notes";
    el.notesDialogSub.textContent = previous
      ? `${host} · Compared with ${new Date(previous).toLocaleString()}`
      : host;

    if (a.design_notes) {
      el.designNotesWrap.hidden = false;
      el.auditDesignNotes.textContent = a.design_notes;
    } else {
      el.designNotesWrap.hidden = true;
    }

    if (diff?.has_previous) {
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

  function videoUnavailable(message) {
    el.videoMediaWrap.hidden = true;
    el.videoStatusBox.hidden = false;
    el.videoStatusCode.textContent = "Video unavailable";
    el.videoStatusMsg.textContent = message;
    el.openArtifactLink.hidden = true;
    el.stageMetaFooter.textContent = "MP4 · Unavailable";
    const media = state.activeAudit?.media;
    const view = media?.desktop_screenshot?.url ? "desktop" : media?.mobile_screenshot?.url ? "mobile" : null;
    const fallback = $("video-fallback");
    fallback.hidden = !view;
    if (view) {
      fallback.textContent = `View ${view} screenshot`;
      fallback.onclick = () => {
        const tab = $("tab-" + view);
        tab.click();
        tab.focus({ preventScroll: true });
      };
    }
  }

  // Older saved audits may contain a stringified upstream error with page
  // text and selectors. Never display that payload, even as a fallback.
  function recordingMessage(video) {
    if (video.status === "timed_out") return "The recording took too long.";
    if (["canceled", "cancelled"].includes(video.status)) return "The recording was canceled.";
    const code = video.error_code || video.error?.code;
    if (code === "script_step_failed" || String(video.error).includes("script_step_failed")) {
      return "The page blocked a recording step.";
    }
    return "The recorder couldn’t capture this page.";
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
    $("sample-poster").hidden = true;
    $("video-fallback").hidden = true;
    if (state.activeMediaTab !== "video") el.reproVideo.pause();
    el.openGifLink.hidden = true;
    el.openArtifactLink.hidden = true;
    el.expandMediaBtn.hidden = true;

    const sample = Boolean(a.telemetry?.demo_mode);
    $("media-stage").classList.toggle("sample-media", sample);
    $("tab-video").textContent = sample ? "Poster" : "Video";
    $("tab-video").title = sample ? "Sample walkthrough poster" : "Walkthrough video";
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
        if (video.enabled === false || video.status === "skipped") {
          el.videoStatusCode.textContent = "Recording off";
          el.videoStatusMsg.textContent = "Enable recording in a new audit to capture a page scroll.";
          el.stageMetaFooter.textContent = "Skipped";
        } else if (sample && video.status === "succeeded" && video.poster_url) {
          el.videoStatusBox.hidden = true;
          $("sample-poster").src = video.poster_url;
          $("sample-poster").hidden = false;
          el.stageMetaFooter.textContent = "Sample poster";
        } else if (a.status === "failed" && (!video.status || video.status === "pending")) {
          videoUnavailable("The audit stopped before recording began.");
        } else if (a.status === "completed" || ["failed", "timed_out", "canceled", "cancelled", "succeeded"].includes(video.status)) {
          videoUnavailable(recordingMessage(video));
        } else {
          el.videoStatusCode.textContent = sample ? "Preparing poster" : "Recording desktop";
          const q = Number.isInteger(video.queue_position) ? ` · Queue #${video.queue_position}` : "";
          el.videoStatusMsg.textContent = sample ? "Loading the sample preview…" : "Capturing the first screen and a short scroll…";
          el.stageMetaFooter.textContent = (sample ? "Poster" : "MP4") + q;
        }
      }

      const beats = video.mp4_url ? video.planned_beats || [] : [];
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

  function issueBounds(issue) {
    // Only a capture with coordinates for the exact rule may be marked.
    // In live runs a source check alone cannot locate a control in a render.
    if (!issue || (issue.source === "static" && !state.activeAudit?.telemetry?.demo_mode)) return null;
    const view = state.activeMediaTab;
    const shot = state.activeAudit?.media?.[view + "_screenshot"];
    const bounds = shot?.page_state?.capture_bounds?.[issue.rule_id];
    const image = view === "mobile" ? el.mobileImg : el.desktopImg;
    if (view === "video" || !bounds || !shot?.url ||
        !image.complete || !image.naturalWidth || image.getAttribute("src") !== shot.url ||
        image.naturalWidth !== shot.width || image.naturalHeight !== shot.height) return null;
    const { x, y, width, height } = bounds;
    if (![x, y, width, height].every(Number.isFinite) || x < 0 || y < 0 || width <= 0 || height <= 0 ||
        x + width > shot.width || y + height > shot.height) return null;
    return { x, y, width, height, image, shot, view };
  }

  function issueSource(issue) {
    const sample = state.activeAudit?.telemetry?.demo_mode;
    return (sample ? "Sample · " : "") + (issue.source === "static" ? "DOM check" : "AI observation");
  }

  // A second view of the same pixels. No OCR or inference about the
  // control's coordinates, no canvas readback or third-party image fetch.
  function drawDetail(bounds) {
    const {image, shot, x, y, width, height, view} = bounds;
    const canvas = $("issue-zoom");
    const w = Math.min(shot.width, Math.max(width + 64, height * 4, 208));
    const h = Math.min(shot.height, Math.max(height + 42, w / 3));
    const left = Math.min(shot.width - w, Math.max(0, x + width/2 - w/2));
    const top = Math.min(shot.height - h, Math.max(0, y + height/2 - h/2));
    const scale = Math.min(4, 1140 / w, 380 / h);
    canvas.width = Math.round(w * scale);
    canvas.height = Math.round(h * scale);
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(image, left, top, w, h, 0, 0, canvas.width, canvas.height);
    ctx.lineWidth = 4;
    ctx.strokeStyle = "#0c3eff";
    ctx.strokeRect((x-left)*scale-3, (y-top)*scale-3, width*scale+6, height*scale+6);
    $("crop-label").textContent = `${view === "mobile" ? "Mobile" : "Desktop"} · ${width} × ${height} px · x ${x}, y ${y}`;
    $("detail-crop").hidden = false;
  }

  async function copyTicket(issue) {
    const audit = state.activeAudit;
    const b = issueBounds(issue);
    const evidence = b ? `${b.view} ${b.shot.width} × ${b.shot.height} px · x ${b.x}, y ${b.y} · ${b.width} × ${b.height} px` : "No marked location in this view";
    const text = [
      `## [${issue.severity}] ${issue.title}`,
      audit.telemetry?.demo_mode ? "Simulated audit · illustrative evidence" : null,
      "Page · " + audit.url,
      audit.final_url && audit.final_url !== audit.url ? "Redirected to · " + audit.final_url : null,
      "Check · " + issueSource(issue) + " · " + issue.rule_id + (issue.wcag ? " · WCAG " + issue.wcag : ""),
      "Capture · " + evidence,
      issue.detail,
      issue.evidence ? "Evidence · " + issue.evidence : null,
      issue.fix ? "Suggested fix · " + issue.fix : null,
      "Recheck the same URL after the change and compare findings.",
    ].filter(Boolean).join("\n\n");
    try {
      await navigator.clipboard.writeText(text);
      showToast("Ticket copied");
    } catch {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([text], {type:"text/plain"}));
      link.download = "visual-qa-ticket.txt";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 5000);
      showToast("Clipboard unavailable. Ticket downloaded.");
    }
  }

  function syncIssueSelection() {
    const context = $("issue-context");
    const selected = state.selectedIssue;
    const byRule = new Map((state.activeAudit?.findings || []).map(f => [f.rule_id, f]));
    const issue = byRule.get(selected);
    for (const row of el.findingsList.querySelectorAll("details")) {
      row.open = row.dataset.rule === selected;
      const finding = byRule.get(row.dataset.rule);
      const category = row.querySelector(".finding-cat");
      if (category && finding) category.textContent = issueBounds(finding) ? "On capture" : finding.category;
    }
    for (const pin of document.querySelectorAll(".issue-outline")) pin.remove();
    const located = state.activeAudit?.findings?.filter(issueBounds) || [];
    $("locate-issue").hidden = !located.length || (located.length === 1 && located[0].rule_id === selected);
    $("detail-crop").hidden = true;
    context.hidden = !issue;
    if (context.hidden) return;

    const bounds = issueBounds(issue);
    context.textContent = issueSource(issue) + " · No marked location";
    if (!bounds) return;
    const { x, y, width, height, image, shot, view } = bounds;
    const pin = document.createElement("span");
    pin.className = "issue-outline";
    pin.setAttribute("aria-hidden", "true");
    Object.assign(pin.style, {
      left: x * 100 / shot.width + "%", top: y * 100 / shot.height + "%",
      width: width * 100 / shot.width + "%", height: height * 100 / shot.height + "%",
    });
    image.parentElement.appendChild(pin);
    drawDetail(bounds);
    context.textContent = issue.title;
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

    // Prioritize release impact, then controls with an exact sample location.
    const order = {Blocker:0, Major:1, Minor:2, Pass:3};
    const mapped = f => Boolean(a.telemetry?.demo_mode && a.media?.mobile_screenshot?.page_state?.capture_bounds?.[f.rule_id]);
    filtered.sort((l,r) => order[l.severity] - order[r.severity] || Number(mapped(r)) - Number(mapped(l)));

    if (state.located && state.located === state.selectedIssue) {
      const position = filtered.findIndex(f => f.rule_id === state.located);
      if (position > 0) filtered.unshift(...filtered.splice(position, 1));
    }
    el.findingsVisibleCount.textContent =
      filtered.length === all.length ? String(all.length) : `${filtered.length}/${all.length}`;

    if (!filtered.some(f => f.rule_id === state.selectedIssue)) {
      state.selectedIssue = a.status === "completed" ? filtered[0]?.rule_id : null;
    }
    if (!filtered.length) {
      syncIssueSelection();
      el.findingsList.innerHTML = `<li class="finding-empty">No findings match the current filter.</li>`;
      return;
    }

    el.findingsList.innerHTML = filtered
      .map((f) => {
        const recText = f.severity === "Pass" ? (f.detail || "Check passed.") : (f.fix || f.detail || "");
        const hasLocation = Boolean(issueBounds(f));
        const evidenceHtml = f.evidence
          ? `<div class="finding-evidence">${escapeHtml(f.evidence)}</div>`
          : "";
        const wcagPill = f.wcag ? `<span class="b3-pill" data-tone="quiet">WCAG ${escapeHtml(f.wcag)}</span>` : "";
        const regPill =
          f.regression_status === "new"
            ? `<span class="b3-pill" data-tone="error">New</span>`
            : f.regression_status === "persisted"
            ? `<span class="b3-pill" data-tone="quiet">${f.source === "ai" ? "Title match" : "Rule match"}</span>`
            : "";

        return `
          <li class="finding-row-item">
            <details class="finding-disclosure" data-rule="${escapeHtml(f.rule_id)}">
              <summary class="finding-row-summary">
                <div class="finding-row-top">
                  ${severityPillHtml(f.severity)}
                  <span class="finding-title">${escapeHtml(f.title)}</span>
                  ${regPill}
                  <span class="finding-cat">${hasLocation ? "On capture" : escapeHtml(f.category)}</span>
                </div>
                <div class="finding-rec">${escapeHtml(recText)}</div>
              </summary>
              <div class="finding-expanded-body">
                ${f.detail ? `<p class="finding-detail-text">${escapeHtml(f.detail)}</p>` : ""}
                ${evidenceHtml}
                <div class="finding-tags">
                  <span class="b3-pill mono" data-tone="quiet">${escapeHtml(f.rule_id || f.source || "check")}</span>
                  <span class="b3-label">${issueSource(f)}</span>
                  ${wcagPill}
                </div>
                ${a.status === "completed" && f.severity !== "Pass" ? `<div class="ticket-actions">
                  <button type="button" class="b3-btn b3-btn-brand" data-ticket>Copy ticket</button>
                  <button type="button" class="b3-btn b3-btn-raised" data-recheck>Recheck</button>
                </div>` : ""}
              </div>
            </details>
          </li>
        `;
      })
      .join("");
    syncIssueSelection();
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

  function changesText(added, resolved) {
    return added || resolved ? `${added} new · ${resolved} resolved` : "No changes in findings";
  }

  function renderMonitor(data) {
    state.monitor = data;
    const { enabled, available, demo, latest } = data;
    el.openMonitorBtn.classList.toggle("active", enabled);
    $("monitor-label").textContent = enabled ? "Daily on" : "Monitor";
    $("monitor-status").textContent = enabled ? "On · Every day at 06:00 UTC" : "Off · No checks scheduled";
    el.monitorForm.hidden = false;
    $("monitor-target").hidden = enabled;
    el.monitorUrl.disabled = enabled;
    $("monitor-summary").hidden = !enabled;
    $("monitor-auth").hidden = demo || !available;
    el.monitorKey.required = !demo && available;
    el.monitorKey.value = "";
    el.monitorSubmit.hidden = !available;
    el.monitorSubmit.textContent = enabled ? "Stop daily checks" : "Start daily checks";
    el.monitorSubmit.className = enabled ? "b3-btn b3-btn-raised stop" : "b3-btn b3-btn-brand";
    $("monitor-once").disabled = ["queued", "running"].includes(latest?.status);
    $("monitor-once").textContent = enabled ? "Check now" : "Check once";
    $("monitor-once").className = available ? "b3-btn b3-btn-raised" : "b3-btn b3-btn-brand";
    if (enabled) {
      $("monitor-page").textContent = data.url;
      const due = new Date(data.next_run_at);
      $("monitor-next").textContent = "Next check " + due.toLocaleString(undefined, {
        month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short",
      });
      $("monitor-skipped").hidden = !data.last_skip;
      $("monitor-skipped").textContent = data.last_skip || "";
      $("monitor-latest").hidden = !latest;
      if (latest) {
        const result = latest.status !== "completed" ? latest.status
          : latest.regression_trend === "baseline" ? "Baseline"
          : changesText(latest.new_count, latest.resolved_count);
        $("monitor-latest").textContent = `${result} · ${formatRelTime(latest.created_at)} →`;
      }
    }
    $("monitor-info").textContent = !available
      ? "Daily checks are off for this deployment. The operator can enable scheduling by setting QA_MONITOR_KEY. A single check uses credits."
      : (demo ? "Demo uses sample pages. " : "Each check uses credits for screenshots, page analysis and AI review. ")
        + (enabled ? "Stopping keeps reports and lets active checks finish."
          : "Compare findings daily starting at the next 06:00 UTC. No video.");
  }

  async function refreshMonitor() {
    try {
      renderMonitor(await apiJson("./api/monitor"));
    } catch {
      $("monitor-status").textContent = "Schedule unavailable. Reopen to try again.";
    }
  }

  async function openMonitor() {
    el.monitorForm.hidden = true;
    el.monitorError.hidden = true;
    $("monitor-status").textContent = "Checking schedule…";
    el.monitorUrl.value = (state.launcherOpen && el.urlInput.value.trim()) || state.activeAudit?.url || el.urlInput.value.trim();
    el.monitorDialog.showModal();
    await refreshMonitor();
  }

  async function saveMonitor(event) {
    event.preventDefault();
    if (el.monitorSubmit.disabled || !state.monitor?.available) return;
    const stopping = state.monitor.enabled;
    el.monitorSubmit.disabled = true;
    el.monitorError.hidden = true;
    try {
      const data = await apiJson("./api/monitor", {
        method: stopping ? "DELETE" : "PUT",
        headers: el.monitorKey.value ? { "X-QA-Monitor-Key": el.monitorKey.value.trim() } : {},
        body: stopping ? undefined : JSON.stringify({ url: el.monitorUrl.value.trim() }),
      });
      if (stopping) el.monitorUrl.value = state.monitor.url;
      renderMonitor(data);
      if (stopping) {
        el.monitorDialog.close();
        showToast("Daily checks stopped");
      }
    } catch (err) {
      el.monitorError.textContent = err.status === 422
        ? "Enter a public web domain without credentials or custom ports." : err.message;
      el.monitorError.hidden = false;
    } finally {
      el.monitorKey.value = "";
      el.monitorSubmit.disabled = false;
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
    el.findingsList.scrollTop = 0;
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

    el.historyFilter.addEventListener("input", () => {
      clearTimeout(historyTimer);
      historyRead?.abort();
      if (!el.historyFilter.value.trim()) return void refreshHistory();
      historyTimer = setTimeout(refreshHistory, 180);
    });

    el.historyList.addEventListener("click", async (e) => {
      const delBtn = e.target.closest("[data-delete-id]");
      if (delBtn) {
        e.stopPropagation();
        const id = delBtn.dataset.deleteId;
        if (!await B3UI.confirm({
          title: "Delete this audit?",
          description: "The findings and saved captures will be removed from this workspace.",
          confirmLabel: "Delete audit",
          cancelLabel: "Cancel",
          destructive: true,
        })) return;
        try {
          await apiJson(`./api/audits/${encodeURIComponent(id)}`, { method: "DELETE" });
          if (state.activeAudit?.id === id) {
            closeStream();
            state.activeAudit = null;
            renderActiveAudit();
          }
          await refreshHistory();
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
        syncIssueSelection();
      });
    });

    $("locate-issue").addEventListener("click", () => {
      const mapped = state.activeAudit?.findings?.filter(issueBounds) || [];
      if (!mapped.length) return;
      const current = mapped.findIndex(issue => issue.rule_id === state.selectedIssue);
      state.selectedIssue = mapped[(current + 1) % mapped.length].rule_id;
      state.located = state.selectedIssue;
      setSeverityFilter("All");
      // Keep the crop and selected ticket together, including on phones.
      el.findingsList.scrollTop = 0;
    });
    el.findingsList.addEventListener("click", async event => {
      const action = event.target.closest("button");
      if (action) {
        const audit = state.activeAudit;
        const issue = audit?.findings?.find(f => f.rule_id === state.selectedIssue);
        if (!issue || audit.status !== "completed" || state.launching) return;
        if (action.hasAttribute("data-ticket")) return copyTicket(issue);
        if (action.hasAttribute("data-recheck")) {
          if (!state.health.demoMode && audit.telemetry?.demo_mode === false &&
              !await B3UI.confirm({title:"Recheck this page?", description:"A new full audit uses credits and repeats the saved capture settings.", confirmLabel:"Run audit"})) return;
          if (audit === state.activeAudit) el.rerunBtn.click();
        }
        return;
      }
      const summary = event.target.closest("summary");
      if (!summary) return;
      event.preventDefault();
      const row = summary.parentElement;
      state.selectedIssue = row.open ? null : row.dataset.rule;
      syncIssueSelection();
      row.scrollIntoView({ block: "nearest" });
    });
    el.desktopImg.addEventListener("load", syncIssueSelection);
    el.mobileImg.addEventListener("load", syncIssueSelection);
    el.videoToggle.addEventListener("change", syncRecordingPlan);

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
      const src = el.reproVideo.getAttribute("src");
      if (state.activeMediaTab !== "video" || !src || src !== state.activeAudit?.media?.video?.mp4_url) return;
      videoUnavailable("The clip expired or couldn’t be played.");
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
      setRecording(Boolean(a.include_video));
      el.stealthToggle.checked = Boolean(a.stealth);
      if (!state.health.demoMode && a.telemetry?.demo_mode !== false) {
        openNewAuditForm();
        return;
      }
      launchAudit(a.url, a.goal || "", Boolean(a.include_video), Boolean(a.stealth));
    });

    el.openTraceBtn.addEventListener("click", openTraceModal);
    el.stepperTraceBtn.addEventListener("click", openTraceModal);
    $("view-changes").addEventListener("click", () => el.notesDialog.showModal());
    el.openMonitorBtn.addEventListener("click", openMonitor);
    el.monitorDialog.addEventListener("close", () => { el.monitorKey.value = ""; });
    el.monitorForm.addEventListener("submit", saveMonitor);
    $("monitor-latest").addEventListener("click", () => {
      el.monitorDialog.close();
      loadAudit(state.monitor.latest.id);
    });
    $("monitor-once").addEventListener("click", () => {
      if (!el.monitorUrl.reportValidity()) return;
      const url = state.monitor.url || el.monitorUrl.value.trim();
      el.monitorDialog.close();
      el.urlInput.value = url;
      launchAudit(url, "", false, false);
    });

    document.addEventListener("keydown", (e) => {
      if (e.defaultPrevented || e.target.closest?.('[role="alertdialog"], [role="listbox"], [role="combobox"]')) return;
      if (document.querySelector("dialog[open]")) return;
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
  refreshMonitor();
  refreshHistory();
})();
