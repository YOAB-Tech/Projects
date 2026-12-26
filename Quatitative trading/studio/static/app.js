(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

  const SCORE_OPTIONS = [
    ["config", "Current config.py score"],
    ["total_return", "Total return"],
    ["sharpe", "Sharpe ratio"],
    ["sortino", "Sortino ratio"],
    ["calmar", "Calmar ratio"],
    ["return_drawdown", "Return - 0.5 × abs(max drawdown)"],
    ["profit_drawdown", "Profit rate - 3 × abs(max drawdown)"],
  ];

  const SOURCE_LABELS = {
    search: "SEARCH",
    replay: "REPLAY",
    studio: "QUICK",
    legacy: "LEGACY",
  };

  const WORKSPACE_LABELS = {
    home: "Home",
    library: "Library",
    market: "Market lab",
    backtests: "Backtests",
    research: "Research Lab",
    compare: "Run comparison",
    strategies: "Strategy library",
    datasets: "Dataset explorer",
    forward: "Forward testing",
  };

  const DEFAULT_PREFERENCES = {
    interface_font: "system",
    data_font: "cascadia",
    workspace_backdrop: "solid",
    theme: "oled", jobs_position: "bottom", jobs_wrap: true, jobs_font_size: 13, accent_glow: true,
    text_scale: 1.36,
    style_version: 3,
    density: "comfortable",
    gain_loss_colors: "international",
    start_workspace: "home",
    chart_grid: true,
    reduce_motion: false,
    show_hints: true,
    chart_font_size: 11,
    table_font_size: 11,
    number_size: 18,
    accent_color: "#35B8B0",
    profit_color: "#39C98A",
    loss_color: "#F0646C",
    chart_background: "#11151D",
    chart_line_width: 2,
    panel_spacing: 12,
    sidebar_width: 278,
    date_format: "iso",
    number_format: "full",
    timezone: "local",
    show_volume: true,
    show_trade_markers: true,
    default_timeframe: "6m",
    chart_precision: 2,
  };

  const state = {
    runs: [],
    products: [],
    strategies: [],
    defaults: null,
    selectedRun: null,
    detail: null,
    equity: null,
    operations: [],
    candidate: null,
    view: "inspector",
    sourceFilter: "all",
    runQuery: "",
    runSort: "newest",
    tradeQuery: "",
    tradeSide: "all",
    fillsPage: 0,
    jobs: [],
    selectedJobId: null,
    drawerOpen: false,
    knownJobStates: new Map(),
    charts: [],
    observers: [],
    equityChartRefs: null,
    preferences: { ...DEFAULT_PREFERENCES },
    preferenceDefaults: { ...DEFAULT_PREFERENCES },
    settingsSnapshot: null,
    activeWorkspace: "home",
    market: null,
    marketSeries: null,
    marketKey: "工业富联",
    marketRange: "6m",
    marketSearch: "",
    marketSort: "return_20d",
    sectorFilter: null,
    marketCharts: [],
    marketObservers: [],
    marketChartRefs: null,
    compareSelected: new Set(),
    compareQuery: "",
    compareData: null,
    compareCharts: [],
    compareObservers: [],
    strategyQuery: "",
    strategyType: "all",
    commandItems: [],
    commandIndex: 0,
    analytics: null,
    selectedTradeId: null,
    derivedTradeQuery: "",
    derivedTradeFilter: "all",
    replayIndex: 0,
    replayTimer: null,
    replayRunning: false,
    analyticsCharts: [],
    analyticsObservers: [],
    datasets: null,
    datasetQuery: "",
    datasetFilter: "all",
    presets: [],
    savedLayouts: [],
    research: null,
    researchRunKey: "",
    researchTab: "robustness",
    researchPeriod: "yearly",
    researchStore: { collections: [], notebook: [], lineage: [] },
    researchCharts: [],
    researchObservers: [],
    notebookEditingId: null,
  };

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function escapeAttr(value) {
    return escapeHtml(value).replaceAll("\n", "&#10;");
  }

  function isNumber(value) {
    return typeof value === "number" && Number.isFinite(value);
  }

  function finiteNumber(value) {
    if (value === null || value === undefined || value === "") return null;
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
  }

  function numberValue(value, fallback = 0) {
    const number = Number(value);
    return Number.isFinite(number) ? number : fallback;
  }

  const numberFormats = new Map();
  const integerFormat = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
  const moneyFormat = new Intl.NumberFormat("en-US", { style: "currency", currency: "CNY" });

  function formatNumber(value, digits = 2) {
    const number = finiteNumber(value);
    if (number === null) return "—";
    const compact = state.preferences.number_format === "compact" && Math.abs(number) >= 10_000;
    const key = `${digits}:${compact}`;
    if (!numberFormats.has(key)) {
      numberFormats.set(key, new Intl.NumberFormat("en-US", compact
        ? { notation: "compact", maximumFractionDigits: Math.max(1, digits - 1) }
        : { minimumFractionDigits: digits, maximumFractionDigits: digits }));
    }
    return numberFormats.get(key).format(number);
  }

  function formatInteger(value) {
    const number = finiteNumber(value);
    if (number === null) return "—";
    return integerFormat.format(number);
  }

  function formatPct(value, digits = 2, signed = false) {
    const numeric = finiteNumber(value);
    if (numeric === null) return "—";
    const number = numeric * 100;
    const sign = signed && number > 0 ? "+" : "";
    return `${sign}${number.toFixed(digits)}%`;
  }

  function formatMoney(value, compact = false) {
    const number = finiteNumber(value);
    if (number === null) return "—";
    if (compact && Math.abs(number) >= 1_000_000) {
      return `¥${(number / 1_000_000).toFixed(2)}m`;
    }
    if (compact && Math.abs(number) >= 100_000) {
      return `¥${(number / 1000).toFixed(1)}k`;
    }
    return moneyFormat.format(number);
  }

  function formatDate(value, includeTime = false) {
    if (!value) return "—";
    const date = new Date(String(value).replace(" ", "T"));
    if (Number.isNaN(date.getTime())) return String(value);
    const locale = state.preferences.date_format === "us"
      ? "en-US"
      : "en-GB";
    const timeZone = state.preferences.timezone === "local"
      ? undefined
      : state.preferences.timezone;
    return new Intl.DateTimeFormat(locale, {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      ...(timeZone ? { timeZone } : {}),
      ...(includeTime ? { hour: "2-digit", minute: "2-digit", hour12: false } : {}),
    }).format(date);
  }

  function tone(value) {
    const number = finiteNumber(value);
    if (number === null) return "neutral";
    if (number > 0) return "positive";
    if (number < 0) return "negative";
    return "neutral";
  }

  function statusLabel(status) {
    const value = String(status || "unknown").toLowerCase();
    if (value === "completed") return "Completed";
    if (value === "running") return "Running · registry";
    if (value === "interrupted") return "Interrupted";
    if (value === "failed") return "Failed";
    if (value === "queued") return "Queued";
    return "Unknown";
  }

  function showToast(message, type = "") {
    const node = document.createElement("div");
    node.className = `toast ${type}`;
    node.textContent = message;
    $("#toastRegion").append(node);
    window.setTimeout(() => node.remove(), 5200);
  }

  async function api(path, options = {}) {
    let response;
    try {
      response = await fetch(path, options);
    } catch (error) {
      setConnection(false);
      throw new Error("The local studio server is not responding.");
    }
    let payload = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    if (!response.ok) {
      const error = new Error(payload?.error || `Request failed (${response.status})`);
      error.missingDirectories = payload?.missing_directories;
      throw error;
    }
    setConnection(true);
    return payload;
  }

  function setConnection(online) {
    const node = $("#connectionState");
    node.classList.toggle("is-online", online);
    node.classList.toggle("is-offline", !online);
    $("span", node).textContent = online ? "Local · online" : "Server offline";
  }

  function updateClock() {
    $("#marketClock").textContent = new Intl.DateTimeFormat("en-GB", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    }).format(new Date());
  }

  function setActiveNav(view) {
    $$(".nav-item").forEach((button) => {
      button.classList.toggle("is-active", button.dataset.nav === view);
    });
  }

  const activeJob = (job) => ["queued", "running", "cancellation_requested"].includes(job.status);
  const executionSettings = createExecutionSettings(api);

  function showInspectorView() {
    document.body.dataset.backtestView = "analysis";
    state.view = "inspector";
    showWorkspace("backtests", { preserveLab: true });
    setActiveNav("inspector");
    const run = state.selectedRun;
    const hash = run
      ? `#run/${encodeURIComponent(run.source)}/${encodeURIComponent(run.id)}`
      : "#backtests";
    history.replaceState(null, "", `${location.pathname}${location.search}${hash}`);
    $("#formView").hidden = true;
    if (state.detail) {
      $("#inspector").hidden = false;
      $("#emptyState").hidden = true;
    } else {
      $("#inspector").hidden = true;
      $("#emptyState").hidden = false;
    }
  }

  const librarySelected = new Set();

  function refreshCompareSelection() {
    const count = librarySelected.size;
    const button = $("#compareSelectedRuns");
    button.textContent = `Compare selected (${count})`;
    button.disabled = count < 2;
    $("#trashSelected").disabled = count === 0;
  }

  function renderRuns() {
    const query = state.runQuery.trim().toLowerCase();
    const runs = state.runs.filter((run) => {
      const metadata = run.metadata || {};
      if (metadata.archived && state.sourceFilter !== "archived") return false;
      if (state.sourceFilter === "favorites" && !metadata.favorite) return false;
      if (state.sourceFilter === "archived" && !metadata.archived) return false;
      if (!["all", "favorites", "archived"].includes(state.sourceFilter) && run.source !== state.sourceFilter) return false;
      if (!query) return true;
      const haystack = [
        run.id,
        run.source,
        run.kind,
        run.status,
        run.best_strategy,
        run.best_run,
      ].join(" ").toLowerCase();
      return haystack.includes(query);
    });
    runs.sort((left, right) => {
      if (state.runSort === "score") return (finiteNumber(right.best_score) ?? -Infinity) - (finiteNumber(left.best_score) ?? -Infinity);
      if (state.runSort === "return") return (finiteNumber(right.best_total_return) ?? -Infinity) - (finiteNumber(left.best_total_return) ?? -Infinity);
      if (state.runSort === "drawdown") return (finiteNumber(right.best_max_drawdown) ?? -Infinity) - (finiteNumber(left.best_max_drawdown) ?? -Infinity);
      if (state.runSort === "strategy") return String(left.best_strategy || "").localeCompare(String(right.best_strategy || ""));
      return (Date.parse(right.created_at) || 0) - (Date.parse(left.created_at) || 0);
    });

    $("#runCount").textContent = String(state.runs.length);
    refreshCompareSelection();
    const list = $("#runList");
    if (!runs.length) {
      list.innerHTML = '<div class="no-results">No saved runs match this filter.</div>';
      return;
    }
    list.innerHTML = runs.map((run) => {
      const active = state.selectedRun
        && state.selectedRun.source === run.source
        && state.selectedRun.id === run.id;
      const status = String(run.status || "unknown").toLowerCase();
      const key = compareKey(run);
      return `
        <div class="v5-run-row">
        <input type="checkbox" data-library-select="${escapeAttr(key)}" aria-label="Compare run ${escapeAttr(run.id)}" ${librarySelected.has(key) ? "checked" : ""} ${status !== "completed" || run.metadata?.archived ? "disabled" : ""}>
        <button class="run-item${active ? " is-active" : ""}" type="button"
          data-run-source="${escapeAttr(run.source)}" data-run-id="${escapeAttr(run.id)}">
          <span class="v5-run-name"><b>${escapeHtml(run.id)}</b><small>${escapeHtml(SOURCE_LABELS[run.source] || run.source)}</small></span>
          <span class="v5-run-strategy" title="${escapeAttr(run.best_strategy || "")}">${escapeHtml(run.source === "replay" ? `Top-N · winner #${run.best_run}` : (run.best_strategy || run.kind).replaceAll("Strategy", "").replaceAll("+", " · "))}</span>
          <span class="v5-run-date">${escapeHtml(formatDate(run.created_at))}</span>
          <span class="v5-run-return ${tone(run.best_total_return)}">${escapeHtml(formatPct(run.best_total_return, 2, true))}</span>
          <span class="v5-run-drawdown">${escapeHtml(formatPct(run.best_max_drawdown))}</span>
          <span class="v5-run-state status-dot ${escapeAttr(status)}">${escapeHtml(statusLabel(status))}</span>
          <span class="run-favorite${run.metadata?.favorite ? " is-active" : ""}" data-favorite-run="${escapeAttr(`${run.source}|${run.id}`)}" title="Favorite">${run.metadata?.favorite ? "★" : "☆"}</span>
        </button></div>`;
    }).join("");
  }

  async function loadRuns(selectNewest = false) {
    const payload = await api("/api/runs");
    state.runs = payload.runs || [];
    const comparable = new Set(comparableRuns().map(compareKey));
    for (const key of librarySelected) if (!comparable.has(key)) librarySelected.delete(key);
    renderRuns();
    renderHomeDashboard();
    renderComparePicker();
    if (selectNewest && !state.selectedRun && state.runs.length) {
      await openRun(state.runs[0].source, state.runs[0].id);
    }
  }

  async function updateRunMetadata(changes) {
    const run = state.detail?.run || state.selectedRun;
    if (!run) return;
    const payload = await api("/api/run-meta", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source: run.source, id: run.id, changes }),
    });
    const listRun = state.runs.find((item) => item.source === run.source && item.id === run.id);
    if (listRun) listRun.metadata = payload.metadata;
    if (state.detail?.run) state.detail.run.metadata = payload.metadata;
    renderRuns();
    return payload.metadata;
  }

  function candidateForRow(source, row) {
    if (!row) return null;
    if (source === "search") return row.run ?? null;
    if (source === "replay") return row.custom_rank ?? row.rank ?? null;
    return null;
  }

  let runRequest = 0;
  async function openRun(source, runId, candidate = null) {
    const request = ++runRequest;
    const inspector = $("#inspector");
    inspector.setAttribute("aria-busy", "true");
    inspector.inert = true;
    try {
      const query = candidate == null ? "" : `?candidate=${encodeURIComponent(candidate)}`;
      const url = `/api/runs/${encodeURIComponent(source)}/${encodeURIComponent(runId)}`;
      const {detail, equity, operations, analytics} = await api(url + "/inspection" + query);
      if (request !== runRequest) return;
      state.selectedRun = {source, id: runId};
      state.detail = detail;
      state.candidate = detail.candidate ?? candidate;
      state.equity = equity;
      state.operations = operations;
      state.analytics = analytics;
      state.selectedTradeId = null;
      state.fillsPage = 0;
      $("#tradeDetail").hidden = true;
      $("#runDetails").hidden = true;
      $("#toggleRunDetails").setAttribute("aria-expanded", "false");
      resetReplay();
      renderRuns();
      renderInspector();
      if ($("#pane-analytics").classList.contains("is-active")) renderAnalyticsCharts(analytics);
    } catch (error) {
      if (request !== runRequest) return;
      if (state.detail) renderCandidateSelector(state.detail);
      showToast(error.message, "error");
    } finally {
      if (request === runRequest) {
        inspector.removeAttribute("aria-busy");
        inspector.inert = false;
      }
    }
  }

  function selectCandidate(value) {
    const {source, id} = state.detail.run;
    return openRun(source, id, value === "" ? null : Number(value));
  }

  function renderInspector() {
    const detail = state.detail;
    if (!detail) return;
    showInspectorView();
    const run = detail.run;
    const metrics = detail.metrics || detail.best_strategy?.record || {};
    const best = detail.best_strategy || {};
    const strategyName = best.record?.strategy
      || metrics.strategy
      || run.best_strategy
      || (run.source === "replay" ? "Top-N saved configurations" : "Quick backtest");

    $("#runSourceLabel").textContent = `${SOURCE_LABELS[run.source] || run.source} RUN`;
    $("#runStatusLabel").textContent = String(run.status || "unknown").toUpperCase();
    $("#runTitle").textContent = strategyName.replaceAll("Strategy", "").replaceAll("+", " · ");
    $("#runTitle").title = strategyName;
    $("#replayThisRun").hidden = run.source !== "search";
    $("#newQuickFromRun").hidden = run.source === "legacy";
    $("#candidateIdentity").textContent = run.source === "replay"
      ? `Replay #${metrics.custom_rank} · source #${metrics.source_run} · original rank ${metrics.source_rank}`
      : run.source === "search" ? `Search candidate #${metrics.run}` : run.kind;
    $("#candidateSlot").append($("#candidateControl"));
    $("#derivedTradesEmpty").textContent = state.analytics.fills_unavailable
      ? "Only the winning search candidate has saved fills. Replay this configuration to inspect trades."
      : "No closed trades recorded.";
    renderRisk();
    $("#runId").textContent = run.id;
    const candidateCount = detail.leaderboard?.total ?? run.total_candidates;
    $("#runSubtitle").textContent = [
      candidateCount != null ? `${formatInteger(candidateCount)} candidates` : null,
      run.created_at ? `created ${formatDate(run.created_at, true)}` : null,
      detail.files?.length != null ? `${detail.files.length} artifacts` : null,
    ].filter(Boolean).join(" · ");

    renderKpis(metrics, run);
    renderCandidateSelector(detail);
    renderTrades();
    renderDerivedTradeInspector();
    renderDerivedMetrics();
    renderOptimizationResults(detail);
    renderReplaySummary();
    renderLeaderboard(detail);
    renderConfiguration(detail);
    renderFiles(detail);
    renderDossier(detail, metrics, strategyName);
    panels.open();
    renderEquityCharts(state.equity);
    $("#tradeCount").textContent = String(state.operations.length);
    $("#derivedTradeCount").textContent = String(state.analytics?.trades?.length || 0);
    $("#leaderboardCount").textContent = String(detail.leaderboard?.total || 0);
  }

  function renderKpis(metrics, run) {
    const kpis = [
      {
        label: "Selection score",
        value: formatNumber(metrics.score ?? run.best_score, 3),
        sub: detailScoreName(),
        cls: "",
      },
      {
        label: "Net return",
        value: formatPct(metrics.total_return ?? run.best_total_return, 2, true),
        sub: `profit ${formatMoney(metrics.final_profit, true)}`,
        cls: tone(metrics.total_return ?? run.best_total_return),
      },
      {
        label: "Final equity",
        value: formatMoney(metrics.final_value, true),
        sub: `start ${formatMoney(metrics.initial_cash ?? state.detail?.run_config?.engine_settings?.cash, true)}`,
        cls: "",
      },
      {
        label: "Max drawdown",
        value: formatPct(metrics.max_drawdown ?? run.best_max_drawdown, 2),
        sub: "peak to trough",
        cls: "negative",
      },
      {
        label: "Sharpe",
        value: formatNumber(metrics.sharpe, 2),
        sub: "risk-adjusted",
        cls: "",
      },
    ];
    $("#kpiStrip").innerHTML = kpis.map((item) => `
      <div class="kpi">
        <span>${escapeHtml(item.label)}</span>
        <b class="${item.cls}">${escapeHtml(item.value)}</b>
        <small>${escapeHtml(item.sub)}</small>
      </div>`).join("");
  }

  function detailScoreName() {
    const description = state.detail?.best_strategy?.selection_metric
      || state.detail?.run_config?.selection_metric
      || state.detail?.run_config?.settings?.score_description
      || "saved score";
    return String(description).slice(0, 46);
  }

  function renderCandidateSelector(detail) {
    const control = $("#candidateControl");
    const select = $("#candidateSelect");
    const rows = detail.leaderboard?.rows || [];
    const source = detail.run.source;
    if (!rows.length || !["search", "replay"].includes(source)) {
      control.hidden = true;
      return;
    }
    const options = source === "replay" ? [] : ['<option value="">Saved best curve</option>'];
    rows.forEach((row, index) => {
      const candidate = candidateForRow(source, row);
      if (candidate == null) return;
      const score = row.score == null ? "—" : formatNumber(row.score, 3);
      const label = source === "search"
        ? `#${formatInteger(row.run)} · ${row.strategy || "candidate"} · ${score}`
        : `rank ${row.custom_rank || index + 1} · source #${row.source_run ?? "—"} · ${score}`;
      const missing = source === "search" && !detail.files.includes("equity_curves/run_" + String(candidate).padStart(5, "0") + ".csv");
      const unavailable = missing || Boolean(row.error);
      options.push(`<option value="${escapeAttr(candidate)}" ${unavailable ? "disabled" : ""}>${escapeHtml(label)}${unavailable ? " · no curve" : ""}</option>`);
    });
    select.innerHTML = options.join("");
    select.value = state.candidate == null ? "" : String(state.candidate);
    control.hidden = false;
  }

  function disposeCharts() {
    state.observers.forEach((observer) => observer.disconnect());
    state.charts.forEach((chart) => {
      try { chart.remove(); } catch { /* already removed */ }
    });
    state.observers = [];
    state.charts = [];
    state.equityChartRefs = null;
  }

  function cssColor(name, fallback = "#f47a3d") {
    const value = getComputedStyle(document.documentElement)
      .getPropertyValue(name)
      .trim();
    return value || fallback;
  }

  function strategyColor(strategyId) {
    const palette = [
      "#4c9aff",
      "#e6ac54",
      "#47c7d5",
      "#a98cf0",
      "#e58ab5",
      "#74b9ff",
      "#d5a55d",
      "#70d6c4",
    ];
    const key = String(strategyId || "unattributed");
    let hash = 0;
    for (let index = 0; index < key.length; index += 1) {
      hash = ((hash << 5) - hash + key.charCodeAt(index)) | 0;
    }
    return palette[Math.abs(hash) % palette.length];
  }

  function chartOptions(container, showTime) {
    const background = state.preferences.chart_background || cssColor("--bg", "#080605");
    const gridColor = state.preferences.chart_grid
      ? cssColor("--chart-grid-color", "rgba(126, 93, 72, .22)")
      : "rgba(0, 0, 0, 0)";
    const border = cssColor("--line", "#2b1f19");
    const muted = cssColor("--muted", "#8f7d72");
    const soft = cssColor("--text-soft", "#c7b9ae");
    const crosshairLabel = cssColor("--chart-crosshair-label", soft);
    const fontSize = numberValue(state.preferences.chart_font_size, 11);
    return {
      width: Math.max(100, container.clientWidth),
      height: Math.max(40, container.clientHeight),
      layout: {
        background: { color: background },
        textColor: muted,
        fontFamily: cssColor("--mono", '"Cascadia Mono", Consolas, monospace'),
        fontSize,
      },
      grid: {
        vertLines: { color: gridColor },
        horzLines: { color: gridColor },
      },
      crosshair: {
        mode: 1,
        vertLine: { color: state.preferences.crosshair_color, width: 1, style: 3, labelBackgroundColor: crosshairLabel },
        horzLine: { color: state.preferences.crosshair_color, width: 1, style: 3, labelBackgroundColor: crosshairLabel },
      },
      rightPriceScale: {
        borderColor: border,
        scaleMargins: { top: 0.12, bottom: 0.1 },
      },
      timeScale: {
        borderColor: border,
        visible: showTime,
        timeVisible: false,
        rightOffset: 2,
        minBarSpacing: 0.15,
      },
      handleScroll: { mouseWheel: true, pressedMouseMove: true },
      handleScale: { mouseWheel: true, pinch: true, axisPressedMouseMove: true },
      localization: { locale: "en-GB" },
    };
  }

  function renderEquityCharts(payload) {
    disposeCharts();
    const equityElement = $("#equityChart");
    const drawdownElement = $("#drawdownChart");
    const points = payload?.points || [];
    $("#equityReadout b").textContent = "—";
    if (!points.length || !window.LightweightCharts) {
      equityElement.innerHTML = '<div class="chart-empty">No saved equity curve is available for this selection.</div>';
      drawdownElement.innerHTML = "";
      $("#chartRange").textContent = "";
      return;
    }
    equityElement.innerHTML = "";
    drawdownElement.innerHTML = "";

    try {
      const equityChart = LightweightCharts.createChart(equityElement, chartOptions(equityElement, false));
      const drawdownChart = LightweightCharts.createChart(drawdownElement, chartOptions(drawdownElement, true));
      const accent = cssColor("--cyan", "#f47a3d");
      const downColor = cssColor("--down", "#f0646c");
      const equitySeries = equityChart.addAreaSeries({
        lineColor: accent,
        lineWidth: numberValue(state.preferences.chart_line_width, 2),
        topColor: state.preferences.theme === "ember"
          ? "rgba(244, 122, 61, .19)"
          : "rgba(67, 198, 220, .18)",
        bottomColor: state.preferences.theme === "ember"
          ? "rgba(244, 122, 61, .008)"
          : "rgba(67, 198, 220, .008)",
        priceLineVisible: false,
        lastValueVisible: true,
        crosshairMarkerVisible: true,
        crosshairMarkerRadius: 3,
        priceFormat: { type: "price", precision: 2, minMove: 0.01 },
      });
      const drawdownSeries = drawdownChart.addAreaSeries({
        lineColor: downColor,
        lineWidth: 1,
        topColor: "rgba(240, 100, 108, .015)",
        bottomColor: "rgba(240, 100, 108, .24)",
        priceLineVisible: false,
        lastValueVisible: true,
        crosshairMarkerVisible: true,
        crosshairMarkerRadius: 2,
        priceFormat: {
          type: "custom",
          minMove: 0.001,
          formatter: (value) => `${(Number(value) * 100).toFixed(1)}%`,
        },
      });

      let peak = -Infinity;
      const lookup = new Map();
      const equityData = [];
      const drawdownData = [];
      points.forEach((point) => {
        const value = Number(point.portfolio_value);
        if (!point.date || !Number.isFinite(value)) return;
        peak = Math.max(peak, value);
        const drawdown = peak > 0 ? value / peak - 1 : 0;
        equityData.push({ time: point.date, value });
        drawdownData.push({ time: point.date, value: drawdown });
        lookup.set(point.date, { ...point, drawdown });
      });
      equitySeries.setData(equityData);
      drawdownSeries.setData(drawdownData);
      equityChart.timeScale().fitContent();
      drawdownChart.timeScale().fitContent();

      let syncing = false;
      function syncRange(source, target) {
        source.timeScale().subscribeVisibleLogicalRangeChange(range => {
          if (syncing || !range) return;
          syncing = true;
          try { target.timeScale().setVisibleLogicalRange(range); }
          finally { syncing = false; }
        });
      }
      syncRange(equityChart, drawdownChart);
      syncRange(drawdownChart, equityChart);
      equityChart.subscribeCrosshairMove((param) => {
        const readout = $("#equityReadout b");
        if (!param.time || !param.point) {
          readout.textContent = "—";
          return;
        }
        const item = lookup.get(String(param.time));
        readout.textContent = item ? formatMoney(item.portfolio_value) : "—";
      });
      $("#chartRange").textContent = `${points[0].date} → ${points[points.length - 1].date}`;
      state.charts = [equityChart, drawdownChart];
      state.equityChartRefs = {
        equityChart,
        drawdownChart,
        equitySeries,
        drawdownSeries,
      };

      updateEquityChartAppearance();
      let needsFit = true;
      if (window.ResizeObserver) {
        const resize = () => {
          if (!equityElement.clientWidth) return;
          equityChart.resize(equityElement.clientWidth, equityElement.clientHeight);
          drawdownChart.resize(drawdownElement.clientWidth, drawdownElement.clientHeight);
          if (needsFit) {
            needsFit = false;
            equityChart.timeScale().fitContent();
            drawdownChart.timeScale().fitContent();
          }
        };
        const observer = new ResizeObserver(resize);
        observer.observe(equityElement);
        state.observers.push(observer);
      }
    } catch (error) {
      equityElement.innerHTML = `<div class="chart-empty">${escapeHtml(error.message)}</div>`;
    }
  }

  function updateEquityChartAppearance() {
    const refs = state.equityChartRefs;
    const equityElement = $("#equityChart");
    const drawdownElement = $("#drawdownChart");
    if (!refs || !equityElement || !drawdownElement) {
      if (state.equity) renderEquityCharts(state.equity);
      return;
    }
    const {layout, grid, crosshair} = chartOptions(equityElement, false);
    refs.equityChart.applyOptions({layout, grid, crosshair});
    refs.drawdownChart.applyOptions({layout, grid, crosshair});
    const accent = cssColor("--cyan", "#35b8b0");
    const down = cssColor("--down", "#f0646c");
    refs.equitySeries.applyOptions({
      lineColor: accent,
      topColor: state.preferences.area_fill ? accent + "35" : "transparent",
      bottomColor: "transparent",
      lineWidth: numberValue(state.preferences.chart_line_width, 2),
    });
    refs.drawdownSeries.applyOptions({
      topColor: "transparent", bottomColor: state.preferences.area_fill ? down + "45" : "transparent",
      lineColor: down,
    });
  }

  function renderDerivedTradeInspector() {
    const trades = state.analytics?.trades || [];
    const query = state.derivedTradeQuery.trim().toLowerCase();
    const rows = trades.filter((trade) => {
      const pnl = finiteNumber(trade.net_pnl) || 0;
      if (state.derivedTradeFilter === "win" && pnl <= 0) return false;
      if (state.derivedTradeFilter === "loss" && pnl >= 0) return false;
      if (!query) return true;
      return [trade.symbol, trade.entry_date, trade.exit_date, trade.trade_id]
        .join(" ")
        .toLowerCase()
        .includes(query);
    });
    const body = $("#derivedTradesTable tbody");
    if (!body) return;
    body.innerHTML = rows.map((trade) => `
      <tr class="derived-trade-row${Number(state.selectedTradeId) === trade.trade_id ? " is-selected" : ""}" data-derived-trade-id="${trade.trade_id}">
        <td>${escapeHtml(trade.trade_id)}</td>
        <td>${escapeHtml(String(trade.symbol).toUpperCase())}</td>
        <td>${escapeHtml(trade.entry_date || "—")}</td>
        <td>${escapeHtml(trade.exit_date || "—")}</td>
        <td title="${escapeAttr(trade.entry_strategy_name || "Attribution unavailable")}">${escapeHtml(trade.entry_strategy_name || "Unavailable")}</td>
        <td title="${escapeAttr(trade.exit_strategy_name || "Attribution unavailable")}">${escapeHtml(trade.exit_strategy_name || "Unavailable")}</td>
        <td class="num">${escapeHtml(formatInteger(trade.quantity))}</td>
        <td class="num">${escapeHtml(formatNumber(trade.entry_price, 3))}</td>
        <td class="num">${escapeHtml(formatNumber(trade.exit_price, 3))}</td>
        <td class="num ${tone(trade.net_pnl)}">${escapeHtml(formatMoney(trade.net_pnl, true))}</td>
        <td class="num ${tone(trade.return)}">${escapeHtml(formatPct(trade.return, 2, true))}</td>
        <td class="num">${escapeHtml(formatInteger(trade.holding_days))}</td>
      </tr>`).join("");
    $("#derivedTradesEmpty").hidden = rows.length !== 0;
    $("#derivedTradeCount").textContent = String(trades.length);
    if (state.selectedTradeId == null) $("#tradeDetail").hidden = true;
  }

  function showTradeDetail(tradeId) {
    const trades = state.analytics?.trades || [];
    const index = trades.findIndex((trade) => trade.trade_id === Number(tradeId));
    if (index < 0) return;
    const trade = trades[index];
    const entryAttribution = trade.entry_attributions?.length
      ? trade.entry_attributions.map((item) => `${item.strategy_name || item.strategy_id || "Unknown"} (${formatInteger(item.quantity)})`).join(", ")
      : trade.entry_strategy_name
        || "Attribution unavailable";
    const exitAttribution = trade.exit_strategy_name
      ? `${trade.exit_strategy_name}${trade.exit_strategy_version ? ` v${trade.exit_strategy_version}` : ""}`
      : "Attribution unavailable";
    state.selectedTradeId = trade.trade_id;
    $$(".derived-trade-row").forEach((row) => {
      row.classList.toggle("is-selected", Number(row.dataset.derivedTradeId) === trade.trade_id);
    });
    const detail = $("#tradeDetail");
    detail.hidden = false;
    panels.focusTrade(trade);
    $("#tradeChartTitle").textContent = `${String(trade.symbol).toUpperCase()} · trade price`;
    detail.innerHTML = `
      <div class="trade-detail-head"><div><span class="eyebrow">TRADE ${escapeHtml(trade.trade_id)} · ${escapeHtml($("#candidateIdentity").textContent)}</span><h3>${escapeHtml(String(trade.symbol).toUpperCase())} · LONG</h3></div><div class="trade-nav"><button class="small-button" data-close-trade type="button" aria-label="Close trade">×</button><button class="small-button" data-trade-nav="-1" type="button" ${index === 0 ? "disabled" : ""}>←</button><button class="small-button" data-trade-nav="1" type="button" ${index === trades.length - 1 ? "disabled" : ""}>→</button></div></div>
      <div class="trade-detail-price"><strong class="${tone(trade.net_pnl)}">${escapeHtml(formatMoney(trade.net_pnl, true))}</strong><span class="${tone(trade.return)}">${escapeHtml(formatPct(trade.return, 2, true))}</span></div>
      <dl class="trade-detail-facts">
        <div><dt>Entry</dt><dd>${escapeHtml(trade.entry_date)} · ${escapeHtml(formatNumber(trade.entry_price, 3))}</dd></div>
        <div><dt>Exit</dt><dd>${escapeHtml(trade.exit_date)} · ${escapeHtml(formatNumber(trade.exit_price, 3))}</dd></div>
        <div><dt>Quantity</dt><dd>${escapeHtml(formatInteger(trade.quantity))}</dd></div>
        <div><dt>Entry strategy</dt><dd title="${escapeAttr(entryAttribution)}">${escapeHtml(entryAttribution)}</dd></div>
        <div><dt>Exit strategy</dt><dd title="${escapeAttr(exitAttribution)}">${escapeHtml(exitAttribution)}</dd></div>
        <div><dt>Exit execution</dt><dd>${escapeHtml(trade.exit_execution_id || "Unavailable")}</dd></div>
        <div><dt>Gross P&amp;L</dt><dd>${escapeHtml(formatMoney(trade.gross_pnl, true))}</dd></div>
        <div><dt>Entry costs</dt><dd>${escapeHtml(formatMoney(trade.entry_fees))}</dd></div>
        <div><dt>Exit costs</dt><dd>${escapeHtml(formatMoney(trade.fees, true))}</dd></div>
        <div><dt>Holding</dt><dd>${escapeHtml(formatInteger(trade.holding_days))} calendar days</dd></div>
      </dl>
      <p class="derived-note">Average-cost closed trade derived from saved fills, run commission and stamp settings. Exit reason is unavailable in the current output schema.</p>`;
    const fills = trade.entry_fills || [];
    detail.insertAdjacentHTML("beforeend", `<h4>Entry fills · original quantities</h4>${fills.map(fill =>
      `<p>${escapeHtml(fill.date)} · ${formatInteger(fill.volume)} × ${formatNumber(fill.price, 4)}<br>${escapeHtml(fill.strategy_name || "Unavailable")} · ${escapeHtml(fill.execution_id || "ID unavailable")}</p>`
    ).join("")}`);
    const selected = $(".derived-trade-row.is-selected");
    if (selected) selected.closest(".table-scroll").scrollTop = Math.max(0, selected.offsetTop - 45);
    $("#tradeChartPanel").scrollIntoView({block:"nearest"});
  }

  function renderRisk() {
    const episodes = state.analytics.drawdown_episodes || [];
    const totals = state.analytics.symbol_pnl || [];
    $("#pane-risk").innerHTML = `<div class="risk-layout"><section><h3>Drawdown episodes</h3>
      <table class="data-table"><thead><tr><th>Peak</th><th>Trough</th><th>Depth</th><th>Recovery</th></tr></thead><tbody>
      ${episodes.map(row => `<tr><td>${row.peak}</td><td>${row.trough}</td><td class="negative">${formatPct(row.depth,2)}</td><td>${row.recovery || "Open"}</td></tr>`).join("")}
      </tbody></table></section><section><h3>Realized net P&amp;L by stock</h3>
      ${totals.map(row => `<button class="v5-link-row" data-pnl-symbol="${escapeAttr(row.symbol)}"><span>${escapeHtml(row.symbol)}</span><span class="${tone(row.net_pnl)}">${formatMoney(row.net_pnl)}</span></button>`).join("") || "No saved closed trades."}</section></div>`;
  }

  function renderDerivedMetrics() {
    const host = $("#derivedMetricStrip");
    if (!host) return;
    const metrics = state.analytics?.derived_metrics || {};
    const items = [
      ["Closed trades", formatInteger(metrics.trade_count)],
      ["Trade win rate", formatPct(metrics.trade_win_rate, 1)],
      ["Expectancy", formatMoney(metrics.expectancy, true)],
      ["Avg win", formatMoney(metrics.average_winning_trade, true)],
      ["Avg loss", formatMoney(metrics.average_losing_trade, true)],
      ["Avg holding", metrics.average_holding_days == null ? "—" : `${formatNumber(metrics.average_holding_days, 1)}d`],
      ["Volatility", formatPct(metrics.volatility, 2)],
      ["Transaction costs", formatMoney(metrics.transaction_costs, true)],
    ];
    host.innerHTML = `<div class="derived-metric-title"><span class="eyebrow">DERIVED METRICS</span><small>Calculated from saved results, not original backend output</small></div>${items.map(([label, value]) => `<div class="derived-metric"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`).join("")}`;
  }

  function disposeAnalyticsCharts() {
    (state.analyticsObservers || []).forEach((observer) => observer.disconnect());
    (state.analyticsCharts || []).forEach((chart) => {
      try { chart.remove(); } catch { /* already removed */ }
    });
    state.analyticsObservers = [];
    state.analyticsCharts = [];
  }

  function renderAnalyticsCharts(data = state.analytics) {
    if (!data) return;
    disposeAnalyticsCharts();
    const up = cssColor("--up", "#39c98a");
    const down = cssColor("--down", "#f0646c");
    const accent = cssColor("--cyan", "#f47a3d");
    const second = "#7e9ddd";
    const third = "#efb84f";
    const chart = (id, build) => {
      const host = $(`#${id}`);
      if (!host || !host.clientWidth || !window.LightweightCharts) return;
      host.innerHTML = "";
      const options = chartOptions(host, true);
      options.height = Math.max(170, host.clientHeight);
      options.timeScale.timeVisible = false;
      const instance = LightweightCharts.createChart(host, options);
      build(instance);
      instance.timeScale().fitContent();
      state.analyticsCharts.push(instance);
    };
    chart("benchmarkChart", (instance) => {
      const portfolio = instance.addLineSeries({ color: accent, lineWidth: numberValue(state.preferences.chart_line_width, 2), priceLineVisible: false });
      const benchmark = instance.addLineSeries({ color: second, lineWidth: 1.5, priceLineVisible: false });
      portfolio.setData((data.normalized_portfolio || []).map((point) => ({ time: point.date, value: point.portfolio })));
      benchmark.setData((data.benchmark || []).map((point) => ({ time: point.date, value: point.value })));
    });
    chart("rollingChart", (instance) => {
      const twenty = instance.addLineSeries({ color: third, lineWidth: 1.5, priceLineVisible: false, priceFormat: { type: "custom", minMove: 0.001, formatter: (value) => `${(value * 100).toFixed(1)}%` } });
      const sixty = instance.addLineSeries({ color: accent, lineWidth: 1.5, priceLineVisible: false, priceFormat: { type: "custom", minMove: 0.001, formatter: (value) => `${(value * 100).toFixed(1)}%` } });
      twenty.setData((data.rolling || []).filter((point) => point.return_20d != null).map((point) => ({ time: point.date, value: point.return_20d })));
      sixty.setData((data.rolling || []).filter((point) => point.return_60d != null).map((point) => ({ time: point.date, value: point.return_60d })));
    });
    chart("exposureChart", (instance) => {
      const series = instance.addAreaSeries({ lineColor: up, topColor: `${up}33`, bottomColor: `${up}08`, lineWidth: 1.5, priceLineVisible: false, priceFormat: { type: "custom", minMove: 0.01, formatter: (value) => `${(value * 100).toFixed(0)}%` } });
      series.setData((data.exposure || []).filter((point) => point.value != null).map((point) => ({ time: point.date, value: point.value })));
    });
    renderMonthlyHeatmap(data.monthly_returns || []);
    renderYearBars(data.yearly_returns || []);
    renderDistribution("dailyDistribution", data.daily_return_histogram || []);
    renderDistribution("tradeDistribution", data.trade_pnl_histogram || []);
  }

  function renderMonthlyHeatmap(rows) {
    const host = $("#monthlyHeatmap");
    if (!host) return;
    const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const byYear = new Map();
    rows.forEach((row) => {
      if (!byYear.has(row.year)) byYear.set(row.year, new Map());
      byYear.get(row.year).set(row.month, row.return);
    });
    const years = [...byYear.keys()].sort();
    host.innerHTML = `<div class="heatmap-row heatmap-header"><span></span>${months.map((month) => `<i>${month}</i>`).join("")}<i>Year</i></div>${years.map((year) => {
      const annual = state.analytics.yearly_returns.find(row => row.year === year)?.return;
      return `<div class="heatmap-row"><b>${year}</b>${months.map((_, index) => {
        const value = byYear.get(year).get(index + 1);
        const strength = value == null ? 0 : Math.min(80, Math.abs(value) * 420 + 8);
        return `<span class="${value < 0 ? "loss" : "gain"}" style="--heat:${strength}%" title="${escapeAttr(value == null ? "No data" : formatPct(value, 2, true))}">${escapeHtml(formatPct(value, 1, true))}</span>`;
      }).join("")}<strong class="${tone(annual)}">${escapeHtml(formatPct(annual, 1, true))}</strong></div>`;
    }).join("")}`;
  }

  function renderYearBars(rows) {
    const host = $("#yearlyReturns");
    if (!host) return;
    const max = Math.max(...rows.map((row) => Math.abs(row.return || 0)), 0.01);
    host.innerHTML = rows.map((row) => `
      <div class="year-bar-row"><span>${row.year}</span><div class="year-track"><i class="${row.return < 0 ? "loss" : "gain"}" style="width:${Math.max(2, Math.abs(row.return || 0) / max * 100)}%"></i></div><strong class="${tone(row.return)}">${escapeHtml(formatPct(row.return, 2, true))}</strong></div>`).join("");
  }

  function renderDistribution(id, rows) {
    const host = $(`#${id}`);
    if (!host) return;
    const max = Math.max(...rows.map((row) => row.count), 1);
    host.innerHTML = rows.map((row) => `
      <div class="distribution-row"><span>${escapeHtml(row.label)}</span><div><i style="width:${row.count / max * 100}%"></i></div><strong>${row.count}</strong></div>`).join("");
  }

  function resetReplay() {
    if (state.replayTimer) window.clearInterval(state.replayTimer);
    state.replayTimer = null;
    state.replayRunning = false;
    state.replayIndex = 0;
    const play = $("#replayPlay");
    if (play) play.textContent = "Play";
  }

  function renderReplaySummary() {
    const timeline = state.analytics?.replay?.timeline || [];
    const slider = $("#replaySlider");
    if (!slider) return;
    slider.max = String(Math.max(0, timeline.length - 1));
    slider.value = String(state.replayIndex);
    setReplayIndex(Math.min(state.replayIndex, Math.max(0, timeline.length - 1)));
  }

  function setReplayIndex(index) {
    const timeline = state.analytics?.replay?.timeline || [];
    if (!timeline.length) {
      $("#replayState").textContent = "No saved daily snapshots are available for this run.";
      $("#replayFills").innerHTML = "";
      return;
    }
    const last = timeline.length - 1;
    state.replayIndex = Math.max(0, Math.min(last, Number(index) || 0));
    $("#replaySlider").value = String(state.replayIndex);
    const point = timeline[state.replayIndex];
    $("#replayState").innerHTML = `<span><small>DATE</small><b>${escapeHtml(point.date)}</b></span><span><small>PORTFOLIO</small><b>${escapeHtml(formatMoney(point.portfolio_value, true))}</b></span><span><small>CASH</small><b>${escapeHtml(formatMoney(point.cash, true))}</b></span><span><small>POSITIONS</small><b>${escapeHtml(formatMoney(point.position_value, true))}</b></span><span><small>DRAWDOWN</small><b class="negative">${escapeHtml(formatPct(point.drawdown, 2))}</b></span>`;
    const visibleOperations = (state.operations || []).filter((operation) => String(operation.date) <= point.date);
    const latest = visibleOperations.slice(-8).reverse();
    $("#replayFills").innerHTML = latest.length
      ? latest.map((operation) => `<span class="${operation.buy ? "side-buy" : "side-sell"}">${operation.date} · ${operation.buy ? "BUY" : "SELL"} ${escapeHtml(String(operation.name).toUpperCase())} × ${formatInteger(operation.volume)} @ ${formatNumber(operation.price, 2)}</span>`).join("")
      : '<span class="muted">No fills at or before this date.</span>';
  }

  function toggleReplay(force) {
    const timeline = state.analytics?.replay?.timeline || [];
    if (!timeline.length) return;
    const shouldRun = force ?? !state.replayRunning;
    if (state.replayTimer) window.clearInterval(state.replayTimer);
    state.replayRunning = shouldRun;
    $("#replayPlay").textContent = shouldRun ? "Pause" : "Play";
    if (!shouldRun) return;
    if (state.replayIndex >= timeline.length - 1) setReplayIndex(0);
    const speed = numberValue($("#replaySpeed").value, 1);
    const delay = Math.max(30, Math.round(650 / speed));
    state.replayTimer = window.setInterval(() => {
      if (state.replayIndex >= timeline.length - 1) {
        toggleReplay(false);
        return;
      }
      setReplayIndex(state.replayIndex + 1);
    }, delay);
  }

  function renderOptimizationResults(detail) {
    const render = (payload, tableId, countId) => {
      const table = $(`#${tableId}`);
      if (!table) return;
      const rows = payload?.rows || [];
      $(`#${countId}`).textContent = `${rows.length} rows`;
      if (!rows.length) {
        $("thead", table).innerHTML = "";
        $("tbody", table).innerHTML = '<tr><td class="table-empty">No saved optimization rows for this run.</td></tr>';
        return;
      }
      const columns = Object.keys(rows[0]).filter((key) => !["configuration_json"].includes(key)).slice(0, 10);
      $("thead", table).innerHTML = `<tr>${columns.map((column) => `<th>${escapeHtml(column.replaceAll("_", " "))}</th>`).join("")}</tr>`;
      $("tbody", table).innerHTML = rows.map((row) => `<tr>${columns.map((column) => {
        const value = row[column];
        const shown = ["total_return", "max_drawdown", "best_total_return", "best_max_drawdown"].includes(column)
          ? formatPct(value, 2, true)
          : ["score", "best_score"].includes(column) ? formatNumber(value, 3)
            : typeof value === "number" ? formatNumber(value, 2) : value;
        return `<td title="${escapeAttr(shown)}">${escapeHtml(shown ?? "—")}</td>`;
      }).join("")}</tr>`).join("");
    };
    render(detail.subset_ranking, "subsetRankingTable", "subsetCount");
    render(detail.exhaustive_summary, "exhaustiveTable", "exhaustiveCount");
  }

  function renderTrades() {
    const query = state.tradeQuery.trim().toLowerCase();
    const rows = state.operations.filter((row) => {
      if (state.tradeSide === "buy" && !row.buy) return false;
      if (state.tradeSide === "sell" && row.buy) return false;
      return !query || String(row.name || "").toLowerCase().includes(query);
    });
    const pageSize = 100;
    const lastPage = Math.max(0, Math.ceil(rows.length / pageSize) - 1);
    state.fillsPage = Math.min(lastPage, Math.max(0, state.fillsPage));
    const first = state.fillsPage * pageSize;
    const page = rows.slice(first, first + pageSize);
    $("#fillsPagination").hidden = rows.length <= pageSize;
    $("#fillsPrevious").disabled = state.fillsPage === 0;
    $("#fillsNext").disabled = state.fillsPage === lastPage;
    $("#fillsRange").textContent = page.length ? `${first + 1}–${first + page.length} of ${rows.length}` : "";
    const body = $("#tradesTable tbody");
    body.innerHTML = page.map((row) => `
      <tr>
        <td>${escapeHtml(row.date || "—")}</td>
        <td><span class="${row.buy ? "side-buy" : "side-sell"}">${row.buy ? "BUY" : "SELL"}</span></td>
        <td>${escapeHtml(String(row.name || "—").toUpperCase())}</td>
        <td title="${escapeAttr(row.strategy_id || "Attribution unavailable")}">${escapeHtml(row.strategy_name || "Attribution unavailable")}</td>
        <td class="num">${escapeHtml(formatNumber(row.price, 3))}</td>
        <td class="num">${escapeHtml(formatInteger(row.volume))}</td>
        <td class="num">${escapeHtml(formatMoney(row.totalprice))}</td>
      </tr>`).join("");
    $("#tradesEmpty").hidden = rows.length !== 0;
    if (!rows.length) {
      $("#tradesEmpty").textContent = state.operations.length
        ? "No executions match this filter."
        : "No saved executions for this selection.";
    }
  }

  function leaderboardColumns(detail, rows) {
    const available = new Set(Object.keys(rows[0] || {}));
    const source = detail.run.source;
    const preferred = source === "replay"
      ? ["custom_rank", "source_run", "strategy_label", "score", "total_return", "max_drawdown", "final_profit", "operations", "sharpe", "error"]
      : ["run", "phase", "strategy", "score", "total_return", "max_drawdown", "final_profit", "operations", "sharpe", "error"];
    const aliases = {
      custom_rank: "#",
      source_run: "Source",
      strategy_label: "Strategy",
      run: "Run",
      phase: "Phase",
      strategy: "Strategy",
      score: "Score",
      total_return: "Return",
      max_drawdown: "Max DD",
      final_profit: "Profit",
      operations: "Trades",
      sharpe: "Sharpe",
      error: "Error",
    };
    return preferred
      .filter((column) => available.has(column))
      .map((column) => ({ key: column, label: aliases[column] || column }));
  }

  function leaderboardCell(column, value) {
    if (value == null && !["error"].includes(column)) return "—";
    if (["total_return", "max_drawdown"].includes(column)) {
      return `<span class="${column === "max_drawdown" ? "negative" : tone(value)}">${escapeHtml(formatPct(value, 2, column === "total_return"))}</span>`;
    }
    if (column === "final_profit") return escapeHtml(formatMoney(value, true));
    if (column === "score") return escapeHtml(formatNumber(value, 3));
    if (column === "sharpe") return escapeHtml(formatNumber(value, 2));
    if (["run", "custom_rank", "source_run", "operations"].includes(column)) {
      return escapeHtml(formatInteger(value));
    }
    return escapeHtml(value ?? "");
  }

  function renderLeaderboard(detail) {
    const rows = detail.leaderboard?.rows || [];
    const table = $("#leaderboardTable");
    const empty = $("#leaderboardEmpty");
    if (!rows.length) {
      $("thead", table).innerHTML = "";
      $("tbody", table).innerHTML = "";
      empty.hidden = false;
      return;
    }
    empty.hidden = true;
    const columns = leaderboardColumns(detail, rows);
    const numeric = new Set(["score", "total_return", "max_drawdown", "final_profit", "operations", "sharpe"]);
    $("thead", table).innerHTML = `<tr>${columns.map((column) => `
      <th class="${numeric.has(column.key) ? "num" : ""}">${escapeHtml(column.label)}</th>`).join("")}</tr>`;
    $("tbody", table).innerHTML = rows.map((row) => {
      const candidate = candidateForRow(detail.run.source, row);
      const selected = String(candidate) === String(state.candidate ?? detail.run.best_run);
      const clickable = detail.run.source === "search" || detail.run.source === "replay";
      return `<tr class="leaderboard-row${selected ? " is-selected" : ""}" data-candidate="${escapeAttr(candidate ?? "")}" data-clickable="${clickable && candidate != null}">
        ${columns.map((column) => {
          const extra = column.key === "error"
            ? " secondary"
            : numeric.has(column.key) ? " num" : "";
          return `<td class="${extra.trim()}" title="${escapeAttr(row[column.key] ?? "")}">${leaderboardCell(column.key, row[column.key])}</td>`;
        }).join("")}
      </tr>`;
    }).join("");
  }

  function prettyJson(value) {
    if (value == null) return "Not saved for this run.";
    try {
      return JSON.stringify(value, null, 2);
    } catch {
      return String(value);
    }
  }

  function renderConfiguration(detail) {
    const best = detail.best_strategy?.configuration
      || detail.best_strategy?.record?.configuration
      || (detail.run.source === "studio" ? detail.best_strategy?.configuration : null);
    const runConfig = detail.run_config;
    $("#bestConfigView").textContent = prettyJson(best);
    $("#runConfigView").textContent = prettyJson(runConfig);
  }

  function renderFiles(detail) {
    const files = detail.files || [];
    $("#fileManifest").innerHTML = files.length
      ? files.map((file) => `<div class="file-entry" title="${escapeAttr(file)}"><span>${escapeHtml(file)}</span></div>`).join("")
      : '<div class="no-results">No files reported for this run.</div>';
  }

  function engineSettingsFor(detail) {
    return detail.run_config?.engine_settings
      || detail.run_config?.settings?.engine_settings
      || detail.run_config?.current_config?.engine_settings
      || {};
  }

  function renderDossier(detail, metrics, strategyName) {
    const run = detail.run;
    const record = detail.best_strategy?.record || {};
    const facts = [
      ["Source", SOURCE_LABELS[run.source] || run.source],
      ["Status", run.status || "unknown"],
      ["Created", formatDate(run.created_at, true)],
      ["Completed", formatDate(run.completed_at, true)],
      ["Candidates", formatInteger(detail.leaderboard?.total ?? run.total_candidates)],
      ["Best run", record.run ?? run.best_run ?? "—"],
      ["Saved artifacts", String(detail.files?.length || 0)],
      ["Output folder", detail.directory || run.directory || "—"],
    ];
    $("#dossierFacts").innerHTML = facts.map(([label, value]) => `
      <div><dt>${escapeHtml(label)}</dt><dd${label === "Output folder" ? ' class="storage-path"' : ""} title="${escapeAttr(value)}">${escapeHtml(value)}</dd></div>`).join("");
    const status = String(run.status || "unknown").toLowerCase();
    const chip = $("#dossierStatus");
    chip.textContent = status;
    chip.className = `status-chip ${status}`;

    const exits = new Set(state.strategies.filter((item) => item.mandatory_exit).map((item) => item.class_name));
    const names = strategyName.includes("+") && strategyName !== "Top-N saved configurations"
      ? strategyName.split("+")
      : [strategyName];
    $("#strategyStack").innerHTML = names.map((name) => `
      <div class="strategy-token${exits.has(name) ? " exit" : ""}">${escapeHtml(name)}</div>`).join("");

    const engine = engineSettingsFor(detail);
    const fields = [
      ["Capital", formatMoney(engine.cash, true)],
      ["Mode", engine.mode ?? "—"],
      ["Commission", engine.commission == null ? "—" : formatPct(engine.commission, 3)],
      ["Stamp duty", engine.stamp == null ? "—" : formatPct(engine.stamp, 3)],
      ["Slippage", engine.slippage == null ? "—" : formatPct(engine.slippage, 3)],
      ["Window", engine.start_date || engine.end_date ? `${engine.start_date || "…"} → ${engine.end_date || "…"}` : (engine.timespan || "—")],
      ["Products", formatInteger(
        detail.run_config?.products
          ? Object.keys(detail.run_config.products).length
          : detail.run_config?.stocks
            ? Object.keys(detail.run_config.stocks).length
            : detail.run_config?.settings?.product_count,
      )],
    ];
    $("#engineFacts").innerHTML = fields.map(([label, value]) => `
      <div><dt>${escapeHtml(label)}</dt><dd title="${escapeAttr(value)}">${escapeHtml(value)}</dd></div>`).join("");
    const metadata = run.metadata || {};
    $("#runTagsInput").value = (metadata.tags || []).join(", ");
    $("#runNotesInput").value = metadata.notes || "";
    $("#archiveRun").textContent = metadata.archived ? "Restore" : "Archive";
  }

  function scoreOptions(selected = "config") {
    return SCORE_OPTIONS.map(([value, label]) => `
      <option value="${escapeAttr(value)}"${value === selected ? " selected" : ""}>${escapeHtml(label)}</option>`).join("");
  }

  function scoreDescription() {
    return state.defaults?.score_description || "Calculated by SCORE_FUNCTION in config.py.";
  }

  const editor = createRunEditor({state, api, applyPresetToForm, showToast, escapeHtml, renderQuickSummary});

  const stockManager = createStockManager({state, api, editor, showToast, openModal, closeModal, trackJob,
    renderDatasetExplorer, openDatasetsWorkspace, formatInteger, formatPct, escapeHtml});

  function productSelector(kind, selectedAll = true) {
    const selected = new Set(selectedAll ? state.products.map((item) => item.key) : []);
    return `
      <div class="product-toolbar" data-product-tools="${escapeAttr(kind)}">
        <select aria-label="Saved stock universe" data-stock-universe="${escapeAttr(kind)}">${stockUniverseOptions(state)}</select>
        <label class="mini-search">
          <svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5"/><path d="m13 13 4 4"/></svg>
          <input type="search" data-product-search placeholder="Filter name, symbol or industry">
        </label>
        <button class="small-button" type="button" data-products="all">Select all</button>
        <button class="small-button" type="button" data-products="none">Clear</button>
        ${kind === "history" ? "" : '<button class="small-button" type="button" data-full-history>Force refresh history…</button>'}
        <span class="selection-count" data-selection-count>${selected.size} / ${state.products.length} selected</span>
      </div>
      <div class="product-grid" data-product-grid="${escapeAttr(kind)}">
        ${state.products.map((item) => `
          <label class="product-option${selected.has(item.key) ? " is-selected" : ""}"
            data-product-option data-search="${escapeAttr(`${item.key} ${item.name} ${item.theme} ${item.canonical} ${item.category} ${item.tags.join(" ")}`.toLowerCase())}">
            <input type="checkbox" data-product="${escapeAttr(item.key)}"${selected.has(item.key) ? " checked" : ""}>
            <span class="product-code">${escapeHtml(item.ticker)}</span>
            <span class="product-label">
              <b>${escapeHtml(item.name)}</b>
              <small>${escapeHtml(item.theme)} · ${escapeHtml(item.canonical)}</small>
            </span>
          </label>`).join("")}
      </div>`;
  }

  function engineFields(kind) {
    const engine = state.defaults?.engine || {};
    const cash = engine.cash ?? 100000;
    const commission = engine.commission ?? 0;
    const stamp = engine.stamp ?? 0;
    const slippage = engine.slippage ?? 0;
    return `
      <div class="field-grid cols-4">
        <label class="field">
          <span>Initial capital (CNY)</span>
          <input data-engine="cash" type="number" min="1" step="any" value="${escapeAttr(cash)}">
        </label>
        <label class="field">
          <span>Commission</span>
          <input data-engine="commission" type="number" min="0" max="1" step="0.00001" value="${escapeAttr(commission)}">
        </label>
        <label class="field">
          <span>Stamp duty</span>
          <input data-engine="stamp" type="number" min="0" max="1" step="0.00001" value="${escapeAttr(stamp)}">
        </label>
        <label class="field">
          <span>Slippage</span>
          <input data-engine="slippage" type="number" min="0" max="1" step="0.0001" value="${escapeAttr(slippage)}">
        </label>
        <label class="field">
          <span>Timespan</span>
          <input data-engine="timespan" type="text" placeholder="2y or blank" value="${escapeAttr(engine.timespan ?? "")}">
        </label>
        <label class="field">
          <span>Start date</span>
          <input data-engine="start_date" type="date" value="${escapeAttr(engine.start_date ?? "")}">
        </label>
        <label class="field">
          <span>End date</span>
          <input data-engine="end_date" type="date" value="${escapeAttr(engine.end_date ?? "")}">
        </label>
        <label class="field">
          <span>Execution mode</span>
          <select data-engine="mode">
            <option value="t+1"${engine.mode === "t+1" ? " selected" : ""}>T+1</option>
            <option value="t+0"${engine.mode === "t+0" ? " selected" : ""}>T+0</option>
          </select>
        </label>
      </div>
      <div style="margin-top:10px">
        <label class="check-field">
          <input data-engine="refresh" type="checkbox"${engine.refresh ? " checked" : ""}>
          <span>Refresh market data <small>Extend the cached date range. To replace existing prices, use Force refresh history in the stock selector.</small></span>
        </label>
      </div>`;
  }

  function strategySelector(kind, selectedNames) {
    const selected = new Set(selectedNames);
    const factor = state.strategies.filter((item) => !item.mandatory_exit);
    const exits = state.strategies.filter((item) => item.mandatory_exit);
    return `
      <div class="strategy-grid" data-strategy-grid="${escapeAttr(kind)}">
        ${factor.map((item) => `
          <label class="strategy-option${selected.has(item.class_name) ? " is-selected" : ""}">
            <input type="checkbox" data-strategy="${escapeAttr(item.class_name)}"${selected.has(item.class_name) ? " checked" : ""}>
            <span>
              <b>${escapeHtml(item.class_name)}</b>
              <small>${escapeHtml((item.doc || `${item.phase || "entry"} signal at ${item.juncture || "market"}`).split("\n")[0])}</small>
            </span>
          </label>`).join("")}
      </div>
      <div class="mandatory-row">
        ${exits.map((item) => `<span class="mandatory-token">${escapeHtml(item.class_name)}</span>`).join("")}
      </div>`;
  }

  function scoringPanel(kind) {
    return `
      <div class="field wide">
        <label for="${escapeAttr(kind)}-score" class="field-label">Score preset</label>
        <select id="${escapeAttr(kind)}-score" data-score-preset>${scoreOptions("config")}</select>
        <div class="score-description" data-score-description>${escapeHtml(scoreDescription())}</div>
      </div>
      <div class="notice" style="margin-top:12px;margin-bottom:0">
        <strong>${escapeHtml(kind === "replay" ? "Scoring only affects replay ranking." : "Scoring becomes the selection metric.")}</strong>
        The saved <code>config.py</code> score remains the default. No Python expression is entered or evaluated by the browser.
      </div>`;
  }

  function completedSearchRuns() {
    return state.runs.filter((run) => run.source === "search" && (run.has_leaderboard || run.status === "completed"));
  }

  function renderDesk(kind) {
    document.body.dataset.backtestView = "form";
    state.view = kind;
    showWorkspace("backtests", { preserveLab: true });
    if (location.hash !== `#${kind}`) {
      history.replaceState(
        null,
        "",
        `${location.pathname}${location.search}#${kind}`,
      );
    }
    setActiveNav(kind);
    $("#inspector").hidden = true;
    $("#emptyState").hidden = true;
    $("#formView").hidden = false;

    const meta = {
      quick: {
        eyebrow: "SINGLE BACKTEST",
        title: "Quick backtest",
        subtitle: "Run one explicit strategy configuration against a selected product universe and execution model.",
      },
      replay: {
        eyebrow: "SAVED CONFIGURATION REPLAY",
        title: "Top-N replay",
        subtitle: "Re-test saved high-scoring search configurations under new products, dates, costs or a different score.",
      },
      search: {
        eyebrow: "TWO-STAGE SEARCH",
        title: "Strategy search",
        subtitle: "Run Stage 1 subset ranking followed by Stage 2 parameter tuning in a dedicated result directory.",
      },
    }[kind];
    $("#deskEyebrow").textContent = meta.eyebrow;
    $("#deskTitle").textContent = meta.title;
    $("#deskSubtitle").textContent = meta.subtitle;

    const basic = state.defaults?.basic_strategies || state.defaults?.factor_strategies || [];
    const allFactors = state.defaults?.factor_strategies || [];
    if (kind === "quick") {
      $("#deskBody").innerHTML = `
        <form id="deskForm" data-kind="quick">
          <div class="desk-config-tools">
            <div class="previous-run"><select id="loadPastRun" aria-label="Load past configuration">
              <option value="">Load a past run…</option></select><small id="configOrigin">Project defaults</small></div>
            <div class="preset-tools">
              <select data-preset-select aria-label="Saved configuration presets"><option value="">Load saved preset…</option>${presetOptions("quick")}</select>
              <input data-preset-name type="text" maxlength="80" placeholder="Preset name">
              <button class="small-button" data-save-preset type="button">Save preset</button>
              <button class="small-button" data-export-preset type="button">Export JSON</button>
              <button class="small-button" data-import-preset type="button">Import JSON</button>
              <input data-preset-file type="file" accept="application/json,.json" hidden>
            </div>
          </div>
          <div class="desk-grid">
            <div class="desk-column">
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">UNIVERSE</span><h2>Products</h2></div>
                  <p>Price cache: data/stocks.db</p>
                </div>
                <div class="form-panel-body">${productSelector("quick", true)}</div>
              </section>
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">SIGNAL STACK</span><h2>Entry strategies</h2></div>
                  <p>Mandatory exits always attached</p>
                </div>
                <div class="form-panel-body">${strategySelector("quick", basic)}</div>
              </section>
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">SIMULATION</span><h2>Execution model</h2></div>
                  <p>Defaults loaded from config.py at server start</p>
                </div>
                <div class="form-panel-body">${engineFields("quick")}</div>
              </section>
            </div>
            <div class="desk-column">
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">RANKING</span><h2>Score & parameters</h2></div>
                </div>
                <div class="form-panel-body"><div class="field-grid">${scoringPanel("quick")}</div></div>
              </section>
              <section class="form-panel config-summary-panel">
                <div class="form-panel-head"><div><span class="eyebrow">PRE-FLIGHT</span><h2>Configuration summary</h2></div><p>Validated by the existing worker</p></div>
                <div class="form-panel-body"><div id="deskSummary" class="config-summary"></div></div>
              </section>
              <div class="form-actions">
                <p>Review the setup and output folder before starting.</p>
                <div class="form-action-buttons">
                  <button class="button secondary" type="button" data-desk-cancel>Cancel</button>
                  <button class="button primary" type="submit">Run quick backtest</button>
                </div>
              </div>
            </div>
          </div>
        </form>`;
    } else if (kind === "replay") {
      const sources = completedSearchRuns();
      const preferred = state.selectedRun?.source === "search"
        ? state.selectedRun.id
        : (sources[0]?.id || "");
      const sourceOptions = sources.length
        ? sources.map((run) => `<option value="${escapeAttr(run.id)}"${run.id === preferred ? " selected" : ""}>${escapeHtml(run.id)} · score ${escapeHtml(formatNumber(run.best_score, 3))}</option>`).join("")
        : '<option value="">No completed search with a leaderboard</option>';
      $("#deskBody").innerHTML = `
        <form id="deskForm" data-kind="replay">
          <div class="desk-grid">
            <div class="desk-column">
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">SOURCE RUN</span><h2>Saved configurations</h2></div>
                  <p>Original result remains read-only</p>
                </div>
                <div class="form-panel-body">
                  <div class="field-grid">
                    <label class="field wide">
                      <span>Search run</span>
                      <select id="replay-source" data-replay-source>${sourceOptions}</select>
                    </label>
                    <label class="field">
                      <span>Top configurations</span>
                      <input data-replay="top_n" type="number" min="1" max="100" step="1" value="10">
                    </label>
                    <label class="field" style="justify-content:end">
                      <span>Deduplication</span>
                      <span class="check-field"><input data-replay="unique" type="checkbox" checked><span>Skip duplicate configurations</span></span>
                    </label>
                  </div>
                </div>
              </section>
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">REPLAY UNIVERSE</span><h2>Products</h2></div>
                </div>
                <div class="form-panel-body">${productSelector("replay", true)}</div>
              </section>
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">SIMULATION</span><h2>Execution model</h2></div>
                </div>
                <div class="form-panel-body">${engineFields("replay")}</div>
              </section>
            </div>
            <div class="desk-column">
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">RANKING</span><h2>Replay score</h2></div>
                </div>
                <div class="form-panel-body"><div class="field-grid">${scoringPanel("replay")}</div></div>
              </section>
              <div class="form-actions">
                <p>A replay stores its own leaderboard, curves and operations below <code>backtest_results/custom_replays</code>.</p>
                <div class="form-action-buttons">
                  <button class="button secondary" type="button" data-desk-cancel>Cancel</button>
                  <button class="button primary" type="submit"${sources.length ? "" : " disabled"}>Start top-N replay</button>
                </div>
              </div>
            </div>
          </div>
        </form>`;
    } else {
      $("#deskBody").innerHTML = `
        <form id="deskForm" data-kind="search">
          <div class="desk-grid">
            <div class="desk-column">
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">SEARCH SPACE</span><h2>Universe & strategies</h2></div>
                  <p>Both exits are always mandatory</p>
                </div>
                <div class="form-panel-body">
                  ${productSelector("search", true)}
                  <div style="height:14px"></div>
                  ${strategySelector("search", allFactors)}
                </div>
              </section>
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">SIMULATION</span><h2>Execution model</h2></div>
                </div>
                <div class="form-panel-body">${engineFields("search")}</div>
              </section>
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">SEARCH CONTROL</span><h2>Stage parameters</h2></div>
                  <p>Mirrors config.py orchestration values</p>
                </div>
                <div class="form-panel-body">
                  <div class="field-grid cols-3">
                    <label class="field">
                      <span>Random trials / subset</span>
                      <input data-search="random_configurations" type="number" min="0" max="50" step="1" value="${escapeAttr(state.defaults?.random_configurations_per_subset ?? 3)}">
                      <small>0 uses stage defaults.</small>
                    </label>
                    <label class="field">
                      <span>Top subsets to tune</span>
                      <input data-search="top_subsets" type="number" min="1" max="10" step="1" value="${escapeAttr(state.defaults?.top_subset_count ?? 3)}">
                    </label>
                    <label class="field">
                      <span>Saved equity curves</span>
                      <input data-search="saved_equities" type="number" min="0" max="100" step="1" value="${escapeAttr(state.defaults?.saved_equity_count ?? 10)}">
                    </label>
                    <label class="field">
                      <span>Random seed</span>
                      <input data-search="random_seed" type="number" min="0" step="1" value="${escapeAttr(state.defaults?.random_seed ?? 20110923)}">
                    </label>
                    <div class="field wide" style="grid-column:span 2">
                      <span>Stage 1 configuration mode</span>
                      <label class="check-field">
                        <input data-stage-one type="checkbox" ${state.defaults.stage1_activated ? "checked" : ""}>
                        <span>Run stage 1 subset screening</span></label>
                      <label class="check-field">
                        <input data-search="stage1_defaults" type="checkbox"${state.defaults?.stage1_use_default_configurations ? " checked" : ""}>
                        <span>Use strategy class defaults for each subset once</span>
                      </label>
                    </div>
                  </div>
                </div>
              </section>
            </div>
            <div class="desk-column">
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">RANKING</span><h2>Selection score</h2></div>
                </div>
                <div class="form-panel-body"><div class="field-grid">${scoringPanel("search")}</div></div>
              </section>
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">COMMIT</span><h2>Start a new search</h2></div>
                </div>
                <div class="form-panel-body">
                  <div class="notice warning">
                    <strong>This is the long-running workflow.</strong> Runtime depends on the selected strategy count, random trials and exhaustive grids. It starts a separate search directory and leaves all existing runs untouched.
                  </div>
                  <label class="check-field confirm-row">
                    <input data-search-confirm type="checkbox">
                    <span>I understand this can run for a long time and want to start the new search.</span>
                  </label>
                </div>
                <div class="form-actions">
                  <p>Progress and candidate metrics stream to the Activity console.</p>
                  <div class="form-action-buttons">
                    <button class="button secondary" type="button" data-desk-cancel>Cancel</button>
                    <button class="button danger" type="submit" disabled>Start full search</button>
                  </div>
                </div>
              </section>
            </div>
          </div>
        </form>`;
    }
    executionSettings.mountRunOutput($("#deskForm"), kind);
    if (kind === "quick") {
      const form = $("#deskForm");
      const [market, strategy, execution, scoring] = $$(".form-panel:not(.config-summary-panel)", form);
      market.before(strategy);
      for (const [panel, label] of [
        [market, "Market and data"],
        [execution, "Capital and execution"],
        [scoring, "Selection score"],
      ]) {
        const disclosure = document.createElement("details");
        disclosure.dataset.deskDisclosure = "";
        disclosure.className = "v5-desk-disclosure";
        const summary = document.createElement("summary");
        summary.textContent = label;
        panel.replaceWith(disclosure);
        disclosure.append(summary, panel);
      }
      const parameterPanel = document.createElement("section");
      parameterPanel.className = "form-panel param-panel";
      parameterPanel.innerHTML = '<div class="form-panel-head"><h2>Strategy parameters</h2><small>Edited values are highlighted</small></div><div id="parameterEditor"></div>';
      $(".desk-column:last-child", form).prepend(parameterPanel);
    }
    editor.mount($("#deskForm"), kind);
    renderQuickSummary();
  }

  function openDesk(kind) {
    renderDesk(kind);
  }

  function selectedProducts(kind) {
    return $$(`[data-product-grid="${CSS.escape(kind)}"] input[data-product]:checked`)
      .map((input) => input.dataset.product);
  }

  function selectedStrategies(kind) {
    return $$(`[data-strategy-grid="${CSS.escape(kind)}"] input[data-strategy]:checked`)
      .map((input) => input.dataset.strategy);
  }

  function collectEngine(form) {
    const engine = {};
    $$("[data-engine]", form).forEach((element) => {
      const key = element.dataset.engine;
      if (element.type === "checkbox") {
        engine[key] = element.checked;
      } else if (element.value !== "") {
        engine[key] = element.value;
      } else {
        engine[key] = null;
      }
    });
    return engine;
  }

  function collectScore(form) {
    return $("[data-score-preset]", form)?.value || "config";
  }

  function formPayload(form) {
    const kind = form.dataset.kind;
    if (kind === "quick") {
      return {
        ...editor.collect(form),
        benchmark_index_weights: form.benchmark,
        products: selectedProducts(kind),
        strategies: selectedStrategies(kind),
        engine: collectEngine(form),
        score_preset: collectScore(form),
        strategy_parameters: editor.readParameters(form),
      };
    }
    if (kind === "replay") {
      const source = $("[data-replay-source]", form)?.value;
      if (!source) throw new Error("Select a completed source search.");
      return {
        ...editor.collect(form),
        source_run: source,
        top_n: numberValue($('[data-replay="top_n"]', form)?.value, 10),
        unique: Boolean($('[data-replay="unique"]', form)?.checked),
        products: selectedProducts(kind),
        engine: collectEngine(form),
        score_preset: collectScore(form),
      };
    }
    const confirmed = Boolean($("[data-search-confirm]", form)?.checked);
    if (!confirmed) throw new Error("Confirm the full-search warning before starting.");
    return {
      ...editor.collect(form),
      confirmed,
      stage1_activated: $("[data-stage-one]", form).checked,
      products: selectedProducts(kind),
      strategies: selectedStrategies(kind),
      engine: collectEngine(form),
      score_preset: collectScore(form),
      random_configurations: numberValue($('[data-search="random_configurations"]', form)?.value, 3),
      top_subsets: numberValue($('[data-search="top_subsets"]', form)?.value, 3),
      saved_equities: numberValue($('[data-search="saved_equities"]', form)?.value, 10),
      random_seed: $('[data-search="random_seed"]', form)?.value,
      stage1_defaults: Boolean($('[data-search="stage1_defaults"]', form)?.checked),
    };
  }

  async function submitDesk(form, submitButton) {
    const kind = form.dataset.kind;
    let options;
    try {
      options = formPayload(form);
      options.output_directory = $("[data-output-kind]", form)?.value.trim() || "";
      if (!options.products?.length) throw new Error("Select at least one product.");
      if (kind !== "replay" && !options.strategies?.length) {
        throw new Error("Select at least one entry strategy.");
      }
    } catch (error) {
      showToast(error.message, "error");
      return;
    }
    const originalText = submitButton.textContent;
    submitButton.disabled = true;
    submitButton.textContent = "Starting worker…";
    try {
      if (!(await executionSettings.ensureDirectory(options.output_directory))) return;
      await submitJob(kind, options);
    } catch (error) {
      showToast(error.message, "error");
    } finally {
      submitButton.disabled = false;
      submitButton.textContent = originalText;
    }
  }

  async function submitJob(kind, options) {
    const {job} = await api(`/api/jobs/${kind}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({options}),
    });
    await trackJob(job);
  }

  async function trackJob(job) {
    const kind = job.kind;
    state.jobs.unshift(job);
    state.knownJobStates.set(job.job_id, job.status);
    state.selectedJobId = job.job_id;
    if (kind === "refresh") {
      closeModal("historyModal");
      $("#logConsole").open = true;
    }
    openActivity(true);
    renderActivity();
    await loadSelectedLog();
    showToast(`${job.label} submitted.`, "success");
    await refreshJobs();
  }

  function selectedHistoryBenchmarks() {
    return $("#historyBenchmarks").checked ? Object.keys(state.defaults.history_benchmarks || {}) : [];
  }

  function openHistoryRefresh(button) {
    const desk = button.closest("#deskForm");
    const initial = desk ? selectedProducts(desk.dataset.kind)
      : state.activeWorkspace === "market" ? [state.marketKey] : stockManager.selected();
    $("#historyProvider").value = desk?.querySelector("[data-provider]")?.value
      || (state.activeWorkspace === "datasets" && state.datasets?.provider) || editor.defaults().data_provider;
    const benchmarks = Object.entries(state.defaults.history_benchmarks || {});
    const names = {szzs: "上证指数", szcz: "深证成指"};
    $("#historyBenchmarkField").hidden = !benchmarks.length;
    $("#historyBenchmarks").checked = true;
    $("#historyBenchmarkNames").textContent = benchmarks
      .map(([key, symbol]) => `${names[key] || key} (${symbol})`).join(" · ");
    $("#historyProducts").innerHTML = productSelector("history", false);
    for (const input of $$("#historyProducts [data-product]")) {
      input.checked = initial.includes(input.dataset.product);
      input.closest(".product-option").classList.toggle("is-selected", input.checked);
    }
    updateProductCount("history");
    openModal("historyModal");
  }

  function updateProductCount(kind) {
    const root = $(`[data-product-tools="${CSS.escape(kind)}"]`);
    if (!root) return;
    const count = selectedProducts(kind).length;
    $("[data-selection-count]", root).textContent = `${count} / ${state.products.length} selected`;
    if (kind === "history") {
      const start = $("#startHistoryRefresh");
      start.disabled = !count;
      const benchmarks = selectedHistoryBenchmarks().length;
      const extra = benchmarks ? ` + ${benchmarks} benchmark${benchmarks === 1 ? "" : "s"}` : "";
      start.textContent = count ? `Refresh ${count} stock${count === 1 ? "" : "s"}${extra}` : "Refresh history";
      const notice = $("#historyNotice");
      notice.classList.remove("negative");
      notice.textContent = count
        ? "Runs as a separate job. Prices are saved together after all downloads succeed. Dates without a valid replacement keep their cached prices."
        : "Select one or more stocks to refresh.";
    }
  }

  function handleProductToolbar(target) {
    const tools = target.closest("[data-product-tools]");
    if (!tools) return;
    const kind = tools.dataset.productTools;
    if (target.matches("[data-products]")) {
      const select = target.dataset.products === "all";
      $("[data-stock-universe]", tools).value = "";
      $$(`[data-product-grid="${CSS.escape(kind)}"] input[data-product]`).forEach((input) => {
        input.checked = select;
        input.closest(".product-option")?.classList.toggle("is-selected", select);
      });
      updateProductCount(kind);
      renderQuickSummary();
    }
  }

  const jobsDock = createJobsDock({state, api, showToast});
  function setDrawer(open) {
    state.drawerOpen = Boolean(open);
    const drawer = $("#activityDrawer");
    drawer.classList.toggle("is-open", state.drawerOpen);
    drawer.setAttribute("aria-hidden", String(!state.drawerOpen));
    $("#activityButton").setAttribute("aria-expanded", String(state.drawerOpen));
    drawer.inert = !state.drawerOpen;
    jobsDock.layout();
    if (state.drawerOpen) {
      if ($("#logConsole").open) void loadSelectedLog();
      else $("#logConsole").open = true;
    }
  }

  function openActivity(force = false) {
    if (force || !state.drawerOpen) setDrawer(true);
  }

  function jobElapsed(job) {
    if (isNumber(job.elapsed_seconds)) return `${job.elapsed_seconds.toFixed(1)} s`;
    const started = job.started_at || job.created_at;
    const date = started ? new Date(started) : null;
    if (!date || Number.isNaN(date.getTime())) return "";
    if (!activeJob(job)) return "";
    return `${Math.max(0, Math.round((Date.now() - date.getTime()) / 1000))} s elapsed`;
  }

  const pendingStops = new Set();

  function renderActivity() {
    const list = $("#activityList");
    const active = state.jobs.filter((job) => activeJob(job)).length;
    const badge = $("#activeJobCount");
    badge.hidden = active === 0;
    badge.textContent = String(active);
    $("#activityButton > span").textContent = active ? "Active jobs" : "Jobs";
    if (!state.jobs.length) {
      list.innerHTML = '<div class="activity-empty">No studio jobs yet. Configure a backtest from one of the desks above.</div>';
      renderLogEmpty();
      return;
    }
    if (!state.selectedJobId || !state.jobs.some((job) => job.job_id === state.selectedJobId)) {
      state.selectedJobId = state.jobs[0].job_id;
    }
    list.innerHTML = state.jobs.map((job) => `
      <div class="v5-job-row"><button class="job-item${job.job_id === state.selectedJobId ? " is-selected" : ""}" type="button" data-job-id="${escapeAttr(job.job_id)}">
        <div class="job-item-top">
          <span class="job-kind">${escapeHtml(job.label || job.kind)}</span>
          <span class="job-state ${escapeAttr(job.status)}">${escapeHtml(job.status.replaceAll("_", " "))}</span>
        </div>
        <div class="job-item-meta">${escapeHtml([job.stage, jobElapsed(job)].filter(Boolean).join(" · ") || formatDate(job.created_at))}${job.run_id ? ` · run ${escapeHtml(job.run_id)}` : ""}</div>
      </button>
      ${job.cancellable ? `<button type="button" class="button v5-stop" data-cancel-job="${escapeAttr(job.job_id)}" aria-label="Stop ${escapeAttr(job.label)} ${escapeAttr(job.job_id)}" ${pendingStops.has(job.job_id) ? "disabled" : ""}>Stop</button>` : ""}
      ${job.status === "completed" && job.run_id ? `<button type="button" class="text-button" data-run-source="${job.kind === "quick" ? "studio" : escapeAttr(job.kind)}" data-run-id="${escapeAttr(job.run_id)}">Open result</button>` : ""}
      </div>`).join("");
  }

  let logView = null;

  function renderLogEmpty() {
    if (logView) {
      // A Page Up animation can outlive the job it started on.
      const output = $("#logOutput");
      output.replaceWith(output.cloneNode(false));
    }
    logView = null;
    $("#logLatest").hidden = true;
    $("#logJobLabel").textContent = "No job selected";
    $("#logStatus").textContent = "";
    $("#logStage").textContent = "No active stage";
    $("#logDirectory").textContent = "";
    const retry = $("#retryJob");
    if (retry) retry.hidden = true;
  }

  function extractStage(log) {
    const lines = String(log || "").split(/\r?\n/).filter(Boolean);
    for (let index = lines.length - 1; index >= 0; index -= 1) {
      const line = lines[index].trim();
      if (/^\[(STAGE|PREPARE|QUICK|REPLAY|SEARCH|STUDIO|DONE|RUN)/i.test(line)) {
        return line.slice(0, 180);
      }
    }
    return "Worker starting";
  }

  function followLog() {
    if (!logView) return;
    logView.following = true;
    $("#logLatest").hidden = true;
    const output = $("#logOutput");
    output.scrollTop = output.scrollHeight;
    void loadSelectedLog();
  }

  async function onLogScroll(event) {
    const view = logView;
    const output = event.currentTarget;
    if (!view || !output.clientHeight) return;
    if (output.scrollHeight - output.scrollTop - output.clientHeight <= 2) {
      if (!view.following) followLog();
      return;
    }
    view.following = false;
    $("#logLatest").hidden = false;
    if (output.scrollTop > 48 || !view.start || view.loadingEarlier) return;
    view.loadingEarlier = true;
    try {
      const page = await api(`/api/jobs/${encodeURIComponent(view.jobId)}/log?before=${view.start}`);
      if (view !== logView || view.following || !output.clientHeight) return;
      const height = output.scrollHeight;
      const top = output.scrollTop;
      output.prepend(document.createTextNode(page.log));
      view.start = page.log_start;
      output.scrollTop = top + output.scrollHeight - height;
    } catch (error) {
      if (view === logView) showToast(error.message, "error");
    } finally {
      view.loadingEarlier = false;
    }
  }

  async function loadSelectedLog() {
    const job = state.jobs.find((item) => item.job_id === state.selectedJobId);
    if (!job) {
      renderLogEmpty();
      return;
    }
    if (logView?.jobId !== job.job_id) {
      renderLogEmpty();
      logView = { jobId: job.job_id, following: true, start: 0, loadingEarlier: false };
      $("#logOutput").addEventListener("scroll", onLogScroll);
    }
    const view = logView;
    const output = $("#logOutput");
    $("#logJobLabel").textContent = `${job.label || job.kind} · ${job.job_id}`;
    $("#logStatus").textContent = job.status;
    try {
      const payload = await api(`/api/jobs/${encodeURIComponent(job.job_id)}/log`);
      if (view !== logView || state.selectedJobId !== job.job_id) return;
      const latest = payload.job || job;
      $("#logDirectory").textContent = [
        latest.output_directory && `Run output: ${latest.output_directory}`,
        latest.log_file && `Log: ${latest.log_file}`,
      ].filter(Boolean).join("\n");
      $("#logStatus").textContent = latest.status;
      const retry = $("#retryJob");
      if (retry) retry.hidden = !["failed", "cancelled", "interrupted"].includes(latest.status);
      $("#logStage").textContent = latest.error || latest.stage || extractStage(payload.log);
      // The live tail can slide forward on every poll. Keep the reader's page intact.
      if (!view.following) return;
      const text = payload.log || (
        latest.status === "queued"
          ? "The worker is queued."
          : "The worker has not written output yet."
      );
      if (output.textContent !== text) output.textContent = text;
      view.start = payload.log_start || 0;
      output.scrollTop = output.scrollHeight;
    } catch (error) {
      if (view !== logView) return;
      $("#logStatus").textContent = "unavailable";
      if (!output.textContent) output.textContent = error.message;
    }
  }

  let jobsPolling = false;
  async function refreshJobs() {
    if (jobsPolling) return;
    jobsPolling = true;
    try {
      const payload = await api("/api/jobs");
      const previous = state.knownJobStates;
      let completedNew = false;
      let completedJob = null;
      let historyUpdated = false;
      (payload.jobs || []).forEach((job) => {
        const old = previous.get(job.job_id);
        if (old && old !== job.status) {
          if (job.status === "completed") {
            showToast(`${job.label} completed${job.run_id ? ` · ${job.run_id}` : ""}.`, "success");
            if (job.kind === "refresh") {
              historyUpdated = true;
            } else {
              completedNew = true;
              if (job.job_id === state.selectedJobId) completedJob = job;
            }
          } else if (job.status === "cancelled") {
            showToast(`${job.label} cancelled.`, "success");
          } else if (["failed", "interrupted"].includes(job.status)) {
            showToast(`${job.label} failed: ${job.error || "check Activity log"}`, "error");
          }
        }
        previous.set(job.job_id, job.status);
      });
      state.jobs = payload.jobs || [];
      renderActivity();
      renderHomeDashboard();
      if (state.drawerOpen && $("#logConsole").open) await loadSelectedLog();
      if (historyUpdated) {
        await stockManager.sync();
        state.market = state.marketSeries = state.datasets = null;
        if (state.activeWorkspace === "market") await openMarketWorkspace();
        if (state.activeWorkspace === "datasets") await openDatasetsWorkspace();
      }
      if (completedNew) {
        await loadRuns();
        if (completedJob?.run_id && state.activeWorkspace === "backtests" && ["quick", "replay", "search"].includes(state.view) && completedJob.job_id === state.selectedJobId) {
          const source = completedJob.kind === "quick"
            ? "studio"
            : completedJob.kind === "replay"
              ? "replay"
              : "search";
          await openRun(source, completedJob.run_id);
        }
      }
    } catch {
      // The connection indicator already reports server failures.
    } finally {
      jobsPolling = false;
    }
  }

  const SETTINGS_PRESETS = {
    compact: {
      text_scale: 1,
      density: "compact",
      chart_font_size: 10,
      table_font_size: 10,
      number_size: 15,
      panel_spacing: 8,
      sidebar_width: 246,
    },
    comfortable: {
      text_scale: 1.36,
      density: "comfortable",
      chart_font_size: 12,
      table_font_size: 12,
      number_size: 19,
      panel_spacing: 14,
      sidebar_width: 286,
    },
    large: {
      text_scale: 1.4,
      density: "comfortable",
      chart_font_size: 13,
      table_font_size: 13,
      number_size: 21,
      panel_spacing: 16,
      sidebar_width: 320,
    },
  };

  function preferencesFromForm(form) {
    const data = new FormData(form);
    const additional = {};
    for (const [key, value] of Object.entries(state.preferenceDefaults)) {
      const input = form.elements[key];
      if (!input) continue;
      additional[key] = typeof value === "boolean" ? input.checked
        : typeof value === "number" ? Number(input.value) : input.value;
    }
    return {
      ...additional,
      style_version: 3,
      theme: String(data.get("theme") || "ember"),
      interface_font: String(data.get("interface_font") || DEFAULT_PREFERENCES.interface_font),
      data_font: String(data.get("data_font") || DEFAULT_PREFERENCES.data_font),
      workspace_backdrop: String(data.get("workspace_backdrop") || DEFAULT_PREFERENCES.workspace_backdrop),
      text_scale: Number(data.get("text_scale") || 1.24),
      density: String(data.get("density") || "comfortable"),
      gain_loss_colors: String(data.get("gain_loss_colors") || "international"),
      start_workspace: String(data.get("start_workspace") || "home"),
      chart_grid: form.elements.chart_grid.checked,
      reduce_motion: form.elements.reduce_motion.checked,
      show_hints: form.elements.show_hints.checked,
      chart_font_size: numberValue(data.get("chart_font_size"), 11),
      table_font_size: numberValue(data.get("table_font_size"), 11),
      number_size: numberValue(data.get("number_size"), 18),
      accent_color: String(data.get("accent_color") || "#F47A3D").toUpperCase(),
      profit_color: String(data.get("profit_color") || "#39C98A").toUpperCase(),
      loss_color: String(data.get("loss_color") || "#F0646C").toUpperCase(),
      chart_background: String(data.get("chart_background") || "#080605").toUpperCase(),
      chart_line_width: numberValue(data.get("chart_line_width"), 2),
      panel_spacing: numberValue(data.get("panel_spacing"), 12),
      sidebar_width: numberValue(data.get("sidebar_width"), 278),
      date_format: String(data.get("date_format") || "iso"),
      number_format: String(data.get("number_format") || "full"),
      timezone: String(data.get("timezone") || "local"),
      show_volume: form.elements.show_volume.checked,
      show_trade_markers: form.elements.show_trade_markers.checked,
      default_timeframe: String(data.get("default_timeframe") || "6m"),
      chart_precision: numberValue(data.get("chart_precision"), 2),
    };
  }

  function installPanelCollapseButtons() {
    $$(".panel-heading").forEach((heading) => {
      if ($("[data-collapse-panel]", heading)) return;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "panel-collapse-button";
      button.dataset.collapsePanel = "";
      button.title = "Collapse or expand panel";
      button.setAttribute("aria-label", "Collapse or expand panel");
      button.textContent = "−";
      heading.append(button);
    });
  }

  function fillSettingsForm(preferences) {
    const form = $("#settingsForm");
    if (!form) return;
    Object.keys(state.preferenceDefaults).forEach((name) => {
      const inputs = $$(`[name="${name}"]`, form);
      if (!inputs.length) return;
      const value = preferences[name] ?? state.preferenceDefaults[name] ?? DEFAULT_PREFERENCES[name];
      inputs.forEach((input) => {
        if (input.type === "radio") input.checked = input.value === String(value);
        else if (input.type === "checkbox") input.checked = Boolean(value);
        else input.value = String(value);
      });
    });
    const current = $(".preset-current", form);
    if (current) current.textContent = "Custom";
  }

  const SYSTEM_FONT = '"Inter", "Segoe UI Variable", "Segoe UI", system-ui, sans-serif';
  const INTERFACE_FONTS = {
    system: SYSTEM_FONT,
    segoe: '"Segoe UI", system-ui, sans-serif',
    bahnschrift: 'Bahnschrift, "Segoe UI", system-ui, sans-serif',
    arial: "Arial, Helvetica, sans-serif",
    verdana: "Verdana, Geneva, sans-serif",
    calibri: 'Calibri, "Segoe UI", system-ui, sans-serif',
    corbel: 'Corbel, Calibri, system-ui, sans-serif',
    tahoma: 'Tahoma, "Segoe UI", system-ui, sans-serif',
    trebuchet: '"Trebuchet MS", "Segoe UI", system-ui, sans-serif',
    "century-gothic": '"Century Gothic", "Segoe UI", system-ui, sans-serif',
    georgia: 'Georgia, "Times New Roman", serif',
    cambria: 'Cambria, Georgia, serif',
    palatino: '"Palatino Linotype", Palatino, Georgia, serif',
    "noto-sans-sc": '"Noto Sans SC", "Microsoft YaHei UI", system-ui, sans-serif',
    yahei: '"Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans SC", system-ui, sans-serif',
    dengxian: 'DengXian, "Microsoft YaHei UI", "Noto Sans SC", system-ui, sans-serif',
    simsun: 'SimSun, "Noto Serif SC", serif',
  };
  const DATA_FONTS = {
    cascadia: '"Cascadia Mono", "JetBrains Mono", Consolas, monospace',
    "cascadia-code": '"Cascadia Code", "Cascadia Mono", Consolas, monospace',
    consolas: "Consolas, monospace",
    courier: '"Courier New", Courier, monospace',
    "lucida-console": '"Lucida Console", Consolas, monospace',
    "lucida-typewriter": '"Lucida Sans Typewriter", "Courier New", monospace',
    "ms-gothic": '"MS Gothic", Consolas, monospace',
    system: SYSTEM_FONT,
    calibri: INTERFACE_FONTS.calibri,
    "noto-sans-sc": INTERFACE_FONTS["noto-sans-sc"],
  };

  function applyPreferences(preferences, persistLocal = true) {
    state.preferences = { ...state.preferenceDefaults, ...preferences };
    const p = state.preferences;
    const colors = {
      bg: p.background, "bg-raised": p.surface, panel: p.surface, "panel-3": p.selection_color,
      line: p.border_color, text: p.text_color, "chart-grid-color": p.grid_color,
      "studio-radius": p.radius + "px", "studio-nav-width": p.nav_width + "px",
      "row-height": p.row_height + "px",
    };
    for (const [key, value] of Object.entries(colors)) document.documentElement.style.setProperty("--" + key, value);
    const root = document.documentElement;
    root.dataset.theme = state.preferences.theme;
    root.dataset.glow = String(p.accent_glow);
    root.dataset.hints = String(p.show_hints);
    jobsDock.apply(p);
    root.dataset.gainColors = state.preferences.gain_loss_colors;
    root.dataset.density = state.preferences.density;
    root.dataset.reduceMotion = String(Boolean(state.preferences.reduce_motion));
    root.dataset.backdrop = state.preferences.workspace_backdrop;
    const uiFont = INTERFACE_FONTS[state.preferences.interface_font] || SYSTEM_FONT;
    const dataFont = DATA_FONTS[state.preferences.data_font] || DATA_FONTS.cascadia;
    root.style.setProperty("--studio-font", uiFont);
    root.style.setProperty("--sans", uiFont);
    root.style.setProperty("--mono", dataFont);
    root.style.setProperty("--text-scale", String(state.preferences.text_scale));
    root.style.setProperty("--reading-scale", String(state.preferences.text_scale));
    root.style.setProperty("--chart-font-size", `${state.preferences.chart_font_size}px`);
    root.style.setProperty("--table-font-size", `${state.preferences.table_font_size}px`);
    root.style.setProperty("--number-size", `${state.preferences.number_size}px`);
    root.style.setProperty("--panel-gap", `${state.preferences.panel_spacing}px`);
    root.style.setProperty("--sidebar-width", `${state.preferences.sidebar_width}px`);
    root.style.setProperty("--chart-background", state.preferences.chart_background);
    root.style.setProperty("--chart-line-width", String(state.preferences.chart_line_width));
    root.style.setProperty("--cyan", state.preferences.accent_color);
    root.style.setProperty("--accent", state.preferences.accent_color);
    const positiveColor = state.preferences.gain_loss_colors === "china"
      ? state.preferences.loss_color
      : state.preferences.profit_color;
    const negativeColor = state.preferences.gain_loss_colors === "china"
      ? state.preferences.profit_color
      : state.preferences.loss_color;
    root.style.setProperty("--up", positiveColor);
    root.style.setProperty("--down", negativeColor);
    root.style.setProperty("--profit-color", positiveColor);
    root.style.setProperty("--loss-color", negativeColor);
    $$(".workspace-note").forEach((hint) => { hint.hidden = !state.preferences.show_hints; });
    if (persistLocal) {
      try {
        localStorage.setItem("quantStudioPreferences", JSON.stringify(state.preferences));
      } catch { /* Local persistence is optional. */ }
    }
    if (state.equity && state.equityChartRefs) {
      updateEquityChartAppearance();
    }
    if (state.marketSeries && state.activeWorkspace === "market") {
      updateMarketChartAppearance();
    }
    const chartSurfaces = [
      ...((state.tradeCharts || []).map((chart) => [chart, "#tradePriceChart"])),
      ...state.compareCharts.map((chart, index) => [chart, index ? "#compareDrawdownChart" : "#compareChart"]),
    ];
    for (const [chart, selector] of chartSurfaces) {
      const host = $(selector);
      if (host?.clientWidth) {
        const { layout, grid, crosshair } = chartOptions(host, true);
        chart.applyOptions({ layout, grid, crosshair });
      }
    }
    panels.appearance();
    for (const chart of state.analyticsCharts || []) {
      const {layout, grid, crosshair} = chartOptions($("#benchmarkChart"), true);
      chart.applyOptions({layout, grid, crosshair});
    }
  }

  function previewSettingsForm() {
    const form = $("#settingsForm");
    if (!form) return;
    applyPreferences(preferencesFromForm(form), false);
    const current = $(".preset-current", form);
    if (current) current.textContent = "Custom";
  }

  function openModal(id) {
    const modal = $(`#${id}`);
    if (!modal) return;
    modal.hidden = false;
    const focusable = $("input, select, button", modal);
    if (focusable) window.setTimeout(() => focusable.focus(), 0);
  }

  function closeModal(id, restoreSettings = true) {
    const modal = $(`#${id}`);
    if (!modal) return;
    if (id === "settingsModal" && restoreSettings && state.settingsSnapshot) {
      applyPreferences(state.settingsSnapshot, false);
    }
    modal.hidden = true;
    if (id === "settingsModal") state.settingsSnapshot = null;
  }

  function renderSavedLayouts() {
    const select = $("#savedLayouts");
    if (!select) return;
    select.innerHTML = `<option value="">Load saved theme…</option>${state.savedLayouts.map((layout) => `<option value="${escapeAttr(layout.id)}">${escapeHtml(layout.name)}</option>`).join("")}`;
  }

  function persistSavedLayouts() {
    try {
      localStorage.setItem("quantStudioLayouts", JSON.stringify(state.savedLayouts));
    } catch { /* Browser storage is optional. */ }
    renderSavedLayouts();
  }

  function applyPalette(name) {
    const palettes = {
      oled: ["#000000","#121212","#0a0e27","#1f2937","#39ff14"],
      navy: ["#080e1c","#111b2e","#1c2940","#24344d","#38bdf8"],
      obsidian: ["#09090b","#131316","#27272e","#303038","#a699ff"],
      modern: ["#131517","#1a1d21","#2b3037","#30353c","#35b8b0"],
      ember: ["#100d0b","#1b1613","#30231d","#40302a","#f47a3d"],
      midnight: ["#030609","#0e151f","#1a2832","#223546","#32c5de"],
      graphite: ["#151618","#202124","#323438","#383b40","#d8dee9"],
    };
    if (!Object.hasOwn(palettes, name)) return;
    const [background, surface, selection_color, border_color, accent_color] = palettes[name];
    fillSettingsForm({...preferencesFromForm($("#settingsForm")), background, surface, selection_color,
      border_color, accent_color, chart_background:background, grid_color:border_color,
      text_color:name === "oled" ? "#e5e7eb" : "#e2e8f0",
      ...(name === "oled" ? {workspace_backdrop:"solid", profit_color:"#39ff14",loss_color:"#ff687c"} : {})});
  }

  function installThemes() {
    const select = $("#savedLayouts");
    const form = $("#settingsForm");
    select.onchange = () => {
      const theme = state.savedLayouts.find(item => item.id === select.value);
      if (theme) {
        fillSettingsForm(theme.preferences);
        previewSettingsForm();
      }
    };
    $("#renameTheme").onclick = () => {
      const theme = state.savedLayouts.find(item => item.id === select.value);
      if (!theme) return showToast("Select a saved theme first.", "error");
      const name = prompt("Theme name", theme.name)?.trim();
      if (name) { theme.name = name; persistSavedLayouts(); select.value = theme.id; }
    };
    $("#exportTheme").onclick = () => {
      const link = document.createElement("a");
      link.download = "studio-theme.json";
      link.href = URL.createObjectURL(new Blob([JSON.stringify(preferencesFromForm(form), null, 2)], {type:"application/json"}));
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    };
    $("#importTheme").onclick = () => $("#themeFile").click();
    $("#themeFile").onchange = async event => {
      try {
        const file = event.target.files[0];
        if (!file) return;
        const values = JSON.parse(await file.text());
        if (!values?.theme || Object.keys(values).some(key => !Object.hasOwn(state.preferenceDefaults, key))) throw new Error("Invalid Studio theme.");
        fillSettingsForm(values);
        previewSettingsForm();
        $("#layoutName").value = file.name.replace(/\.json$/i, "");
      } catch (error) { showToast(error.message, "error"); }
      finally { event.target.value = ""; }
    };
    form.addEventListener("input", event => {
      if (event.target.matches("input[type=color],input[type=range]")) previewSettingsForm();
    });
  }

  function openSettings() {
    state.settingsSnapshot = { ...state.preferences };
    fillSettingsForm(state.preferences);
    const app = state.defaults?.application || {};
    const runtime = $("#runtimeEnvironment");
    if (runtime) {
      runtime.innerHTML = [
        ["Project root", app.project_root || "—"],
        ["Trading package", app.package || "quant_trading"],
        ["Data directory", app.database_path || "data/stocks.db"],
        ["Results directory", app.results_root || "backtest_results"],
        ["Backend adapter", app.connection?.adapter || "local loopback HTTP"],
        ["Engine status", app.connection?.engine_import || "available"],
        ["Basic entry", app.entry_points?.basic || "python -m quant_trading basic"],
        ["Search entry", app.entry_points?.search || "python -m quant_trading search"],
      ].map(([label, value]) => `<div><span>${escapeHtml(label)}</span><code>${escapeHtml(value)}</code></div>`).join("");
    }
    renderSavedLayouts();
    executionSettings.selectPage("personal");
    openModal("settingsModal");
  }

  const forwardWorkspace = createForwardWorkspace({
    api, escapeHtml, formatMoney, formatNumber, formatInteger,
    ensureDirectory: executionSettings.ensureDirectory,
    editor, state,
  });

  function showWorkspace(name, options = {}) {
    if (!WORKSPACE_LABELS[name]) name = "home";
    if (name === "backtests" && !options.preserveLab) {
      document.body.dataset.backtestView = "library";
      state.view = "inspector";
      setActiveNav("inspector");
      const form = $("#formView");
      if (form) form.hidden = true;
      const inspector = $("#inspector");
      const empty = $("#emptyState");
      if (inspector) inspector.hidden = !state.detail;
      if (empty) empty.hidden = Boolean(state.detail);
    }
    state.activeWorkspace = name;
    document.body.dataset.workspace = name;
    $$(".rail-item[data-workspace]").forEach((button) => {
      const primary = ["market", "strategies", "datasets"].includes(name) ? "library" : name === "compare" ? "research" : name;
      button.classList.toggle("is-active", button.dataset.workspace === primary);
      if (button.dataset.workspace === primary) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    });
    $$(".workspace-page").forEach((page) => {
      page.hidden = page.id !== `${name}Page`;
    });
    $("#workspaceCaption").textContent = WORKSPACE_LABELS[name];
    if (!options.preserveLab) {
      const hash = name === "home" ? "" : `#${name}`;
      history.replaceState(null, "", `${location.pathname}${location.search}${hash}`);
    }
    if (name === "home") {
      renderHomeDashboard();
      void loadHomeForward();
    }
    if (name === "market") openMarketWorkspace();
    if (name === "compare") openCompareWorkspace();
    if (name === "strategies") renderStrategyLibrary();
    if (name === "datasets") openDatasetsWorkspace();
    if (name === "research") openResearchWorkspace();
    if (name === "forward") {
      forwardWorkspace.open(state.strategies, state.products);
    }
  }

  function renderHomeDashboard() {
    if (state.activeWorkspace !== "home") return;
    const completed = state.runs.filter((run) => run.status === "completed" && !run.metadata?.archived);
    const active = state.jobs.filter(activeJob);
    const work = active;
    $("#homeWork").innerHTML = work.map((job) => `<button type="button" class="v5-link-row" data-home-job="${escapeAttr(job.job_id)}"><span>${escapeHtml(job.label)}</span><small>${escapeHtml(job.status.replaceAll("_", " "))}</small><span aria-hidden="true">→</span></button>`).join("")
      || '<p class="muted">No active jobs</p>';
    $("#homeRecentRuns").innerHTML = completed.slice(0, 7).map((run) => `
      <button class="recent-item" type="button" data-run-source="${escapeAttr(run.source)}" data-run-id="${escapeAttr(run.id)}">
        <span><strong>${escapeHtml(run.source === "replay" ? `Top-N replay · winner #${run.best_run}` : (run.best_strategy || run.kind || run.id).replaceAll("Strategy", "").replaceAll("+", " · "))}</strong><small>${escapeHtml(run.id)} · ${escapeHtml(formatDate(run.created_at))}</small></span>
        <span class="recent-return ${tone(run.best_total_return)}">${escapeHtml(formatPct(run.best_total_return, 2, true))}</span>
      </button>`).join("") || '<p class="muted">No completed runs yet</p>';
  }

  async function loadHomeForward() {
    const status = $("#homeForwardStatus");
    try {
      const { instances } = await api("/api/forward-tests");
      const active = instances.filter((instance) => instance.status === "active").length;
      status.textContent = active ? `${active} active` : "None active";
    } catch {
      status.textContent = "Unavailable";
    }
  }

  function sparklineSvg(values, positive = true) {
    const numbers = (values || []).map(Number).filter(Number.isFinite);
    if (numbers.length < 2) return '<span class="muted">—</span>';
    const width = 70;
    const height = 25;
    const low = Math.min(...numbers);
    const high = Math.max(...numbers);
    const range = high - low || 1;
    const points = numbers.map((value, index) => {
      const x = 1 + (index / (numbers.length - 1)) * (width - 2);
      const y = height - 2 - ((value - low) / range) * (height - 4);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");
    return `<svg class="mini-spark${positive ? "" : " down"}" viewBox="0 0 ${width} ${height}" aria-hidden="true"><polyline points="${points}" fill="none" stroke="currentColor"/></svg>`;
  }

  async function openMarketWorkspace() {
    const provider = stockManager.provider();
    if (state.market?.provider !== provider) {
      $("#marketSnapshot").textContent = `Reading ${provider} cache…`;
      try {
        state.market = {...await api(`/api/market/overview?provider=${provider}`), provider};
      } catch (error) {
        showToast(error.message, "error");
        return;
      }
    }
    renderMarketOverview();
    const known = state.market.stocks.some((item) => item.key === state.marketKey)
      || state.market.benchmarks.some((item) => item.key === state.marketKey);
    if (!known) state.marketKey = state.market.stocks[0]?.key || "工业富联";
    await loadMarketSeries(state.marketKey, state.marketRange);
  }

  function renderMarketOverview() {
    const market = state.market;
    if (!market) return;
    $("#marketSnapshot").textContent = `${market.stock_count} stocks · snapshot ${market.snapshot_date}`;
    $("#benchmarkStrip").innerHTML = market.benchmarks.map((item) => `
      <button class="benchmark-card" type="button" data-market-key="${escapeAttr(item.key)}">
        <span><strong>${escapeHtml(item.name)}</strong><small>${escapeHtml(item.ticker)} · ${escapeHtml(item.date)}</small></span>
        <b>${escapeHtml(formatNumber(item.close, 2))}</b>
        <span class="quote-chip${(item.change_1d || 0) < 0 ? " down" : ""}">${escapeHtml(formatPct(item.change_1d, 2, true))}</span>
      </button>`).join("");
    renderMarketWatchlist();
    renderSectorHeatmap();
    renderSectorStrength();
  }

  function marketVisibleStocks() {
    if (!state.market) return [];
    const query = state.marketSearch.trim().toLowerCase();
    const rows = state.market.stocks.filter((item) => {
      if (state.sectorFilter && item.sector !== state.sectorFilter) return false;
      if (!query) return true;
      return [item.key, item.ticker, item.name, item.theme]
        .join(" ")
        .toLowerCase()
        .includes(query);
    });
    const sortKey = state.marketSort;
    return rows.sort((left, right) => {
      if (sortKey === "name") {
        return String(left.name).localeCompare(String(right.name), "zh-CN");
      }
      const a = finiteNumber(left[sortKey]);
      const b = finiteNumber(right[sortKey]);
      if (a === null && b === null) return 0;
      if (a === null) return 1;
      if (b === null) return -1;
      return b - a;
    });
  }

  function renderMarketWatchlist() {
    const host = $("#marketWatchlist");
    if (!host || !state.market) return;
    const rows = marketVisibleStocks();
    $("#marketStockCount").textContent = state.sectorFilter
      ? `${rows.length} · ${state.sectorFilter}`
      : `${rows.length} stocks`;
    if (!rows.length) {
      host.innerHTML = '<div class="no-results">No instruments match this filter.</div>';
      return;
    }
    host.innerHTML = rows.map((item) => `
      <button class="watch-row${item.key === state.marketKey ? " is-active" : ""}" type="button" data-market-key="${escapeAttr(item.key)}">
        <span class="watch-name"><strong>${escapeHtml(item.name)}</strong><small>${escapeHtml(item.key.toUpperCase())} · ${escapeHtml(item.theme)}</small></span>
        <span class="watch-price">${escapeHtml(formatNumber(item.close, 2))}</span>
        <span class="watch-change${(item.change_1d || 0) < 0 ? " down" : ""}">${escapeHtml(formatPct(item.change_1d, 2, true))}</span>
        ${sparklineSvg(item.sparkline, (item.change_1d || 0) >= 0)}
      </button>`).join("");
  }

  function renderSectorHeatmap() {
    const host = $("#sectorHeatmap");
    if (!host || !state.market) return;
    const sectors = state.market.sectors.slice(0, 24);
    host.innerHTML = sectors.map((sector) => {
      const return20 = numberValue(sector.average_20d, 0);
      const strength = Math.min(82, Math.max(10, Math.abs(return20) * 420 + 10));
      return `
        <button class="sector-tile${return20 < 0 ? " negative" : ""}" type="button" data-sector="${escapeAttr(sector.sector)}" style="--tile-strength:${strength.toFixed(1)}">
          <span><strong>${escapeHtml(sector.sector)}</strong><small>${escapeHtml(formatInteger(sector.count))} stocks · breadth ${escapeHtml(formatPct(sector.breadth_20d, 0))}</small></span>
          <b>${escapeHtml(formatPct(sector.average_20d, 2, true))}</b>
        </button>`;
    }).join("");
  }

  function renderSectorStrength() {
    if (!state.market) return;
    const body = $("#sectorStrengthTable tbody");
    if (!body) return;
    body.innerHTML = state.market.sectors.map((sector) => `
      <tr data-sector="${escapeAttr(sector.sector)}">
        <td>${escapeHtml(sector.sector)}</td>
        <td class="num ${tone(sector.average_1d)}">${escapeHtml(formatPct(sector.average_1d, 2, true))}</td>
        <td class="num ${tone(sector.average_20d)}">${escapeHtml(formatPct(sector.average_20d, 2, true))}</td>
        <td class="num ${tone(sector.average_60d)}">${escapeHtml(formatPct(sector.average_60d, 2, true))}</td>
        <td class="num">${escapeHtml(formatPct(sector.breadth_20d, 0))}</td>
        <td class="leader-cell"><strong>${escapeHtml(sector.leader_name)}</strong><small>${escapeHtml(String(sector.leader_key).toUpperCase())} · ${escapeHtml(formatPct(sector.leader_return_20d, 1, true))}</small></td>
      </tr>`).join("");
  }

  async function loadMarketSeries(key, rangeName = state.marketRange) {
    state.marketKey = key;
    state.marketRange = rangeName;
    try {
      const payload = await api(`/api/market/series?key=${encodeURIComponent(key)}&range=${encodeURIComponent(rangeName)}&provider=${state.market.provider}`);
      if (state.marketKey !== key || state.marketRange !== rangeName) return;
      state.marketSeries = payload;
      renderMarketSeries(payload);
      renderMarketWatchlist();
    } catch (error) {
      showToast(error.message, "error");
    }
  }

  function renderMarketSeries(payload) {
    if (!payload) return;
    $("#marketSymbolAvatar").textContent = String(payload.key).slice(0, 3).toUpperCase();
    $("#marketSymbolTheme").textContent = `${payload.ticker} · ${payload.theme}`;
    $("#marketSymbolName").textContent = payload.name;
    const precision = numberValue(state.preferences.chart_precision, 2);
    $("#marketSymbolPrice").textContent = formatNumber(payload.latest, precision);
    const change = $("#marketSymbolChange");
    change.textContent = formatPct(payload.change_1d, 2, true);
    change.classList.toggle("down", numberValue(payload.change_1d, 0) < 0);
    $("#marketChartRange").textContent = `${payload.start_date} → ${payload.end_date} · range ${formatPct(payload.return_range, 2, true)}`;
    $$("#marketRangeButtons button").forEach((button) => {
      button.classList.toggle("is-active", button.dataset.marketRange === payload.range);
    });
    renderMarketChart(payload);
  }

  function disposeMarketCharts() {
    state.marketObservers.forEach((observer) => observer.disconnect());
    state.marketCharts.forEach((chart) => {
      try { chart.remove(); } catch { /* already removed */ }
    });
    state.marketObservers = [];
    state.marketCharts = [];
    state.marketChartRefs = null;
  }

  function renderMarketChart(payload) {
    const host = $("#marketChart");
    if (!host || !payload || !window.LightweightCharts) return;
    disposeMarketCharts();
    host.innerHTML = "";
    if (!payload.candles?.length) {
      host.innerHTML = '<div class="chart-empty">No cached chart rows are available.</div>';
      return;
    }
    const options = chartOptions(host, true);
    options.height = Math.max(300, host.clientHeight);
    options.timeScale.timeVisible = true;
    options.timeScale.timeVisible = false;
    options.rightPriceScale.scaleMargins = { top: 0.08, bottom: 0.26 };
    const chart = LightweightCharts.createChart(host, options);
    const up = cssColor("--up", "#39c98a");
    const down = cssColor("--down", "#f0646c");
    const precision = numberValue(state.preferences.chart_precision, 2);
    const candleSeries = chart.addCandlestickSeries({
      upColor: up,
      downColor: down,
      borderVisible: false,
      wickUpColor: up,
      wickDownColor: down,
      priceLineVisible: false,
      lastValueVisible: true,
      priceFormat: {
        type: "price",
        precision,
        minMove: 10 ** -precision,
      },
    });
    const volumeSeries = chart.addHistogramSeries({
      priceScaleId: "",
      priceFormat: { type: "volume" },
      lastValueVisible: false,
      priceLineVisible: false,
    });
    if (!state.preferences.show_volume) {
      volumeSeries.applyOptions({ visible: false });
    }
    volumeSeries.priceScale().applyOptions({
      scaleMargins: { top: 0.82, bottom: 0 },
      borderVisible: false,
    });
    const sma20Series = chart.addLineSeries({
      color: "#efb84f",
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
      crosshairMarkerVisible: false,
    });
    const sma50Series = chart.addLineSeries({
      color: "#9188db",
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
      crosshairMarkerVisible: false,
    });
    candleSeries.setData(payload.candles);
    volumeSeries.setData(payload.volume.map((point) => ({
      ...point,
      color: `${point.up ? up : down}55`,
    })));
    sma20Series.setData(payload.sma20 || []);
    sma50Series.setData(payload.sma50 || []);
    chart.timeScale().fitContent();
    const lookup = new Map(payload.candles.map((item) => [item.time, item]));
    const volumes = new Map(payload.volume.map((item) => [item.time, item.value]));
    chart.subscribeCrosshairMove((parameter) => {
      const readout = $("#marketChartReadout");
      if (!parameter.time || !parameter.point) {
        readout.textContent = "Move across the chart to inspect OHLCV";
        return;
      }
      const candle = lookup.get(String(parameter.time));
      if (!candle) return;
      const volume = volumes.get(candle.time);
      readout.innerHTML = `${escapeHtml(candle.time)}
        <b>O</b>${escapeHtml(formatNumber(candle.open, 2))}
        <b>H</b>${escapeHtml(formatNumber(candle.high, 2))}
        <b>L</b>${escapeHtml(formatNumber(candle.low, 2))}
        <b>C</b>${escapeHtml(formatNumber(candle.close, 2))}
        <b>V</b>${escapeHtml(formatInteger(volume))}`;
    });
    state.marketCharts = [chart];
    state.marketChartRefs = {
      chart,
      candleSeries, volumeSeries, sma20Series, sma50Series,
    };
    updateMarketChartAppearance();
    if (window.ResizeObserver) {
      const observer = new ResizeObserver(() => {
        chart.applyOptions({ width: Math.max(140, host.clientWidth) });
      });
      observer.observe(host);
      state.marketObservers.push(observer);
    }
  }

  function updateMarketChartAppearance() {
    const refs = state.marketChartRefs;
    const host = $("#marketChart");
    if (!refs || !host || !host.clientWidth) {
      return;
    }
    const options = chartOptions(host, true);
    options.height = Math.max(300, host.clientHeight);
    options.timeScale.timeVisible = false;
    options.rightPriceScale.scaleMargins = { top: 0.08, bottom: 0.26 };
    refs.chart.applyOptions({layout:options.layout, grid:options.grid, crosshair:options.crosshair});
    const up = cssColor("--up", "#39c98a");
    const down = cssColor("--down", "#f0646c");
    const precision = numberValue(state.preferences.chart_precision, 2);
    refs.sma20Series.applyOptions({visible:state.preferences.indicators});
    refs.sma50Series.applyOptions({visible:state.preferences.indicators});
    refs.candleSeries.applyOptions({
      upColor: state.preferences.candle_up, downColor: state.preferences.candle_down,
      wickUpColor: state.preferences.wick_up, wickDownColor: state.preferences.wick_down,
      priceFormat: {
        type: "price",
        precision,
        minMove: 10 ** -precision,
      },
    });
    refs.volumeSeries.applyOptions({
      visible: Boolean(state.preferences.show_volume),
    });
  }

  function comparableRuns() {
    return state.runs.filter((run) => ["completed", "unknown"].includes(String(run.status || "unknown").toLowerCase()));
  }

  function compareKey(run) {
    return `${run.source}:${run.id}`;
  }

  function renderComparePicker() {
    const host = $("#comparePicker");
    if (!host) return;
    const available = new Map(comparableRuns().map((run) => [compareKey(run), run]));
    [...state.compareSelected].forEach((key) => {
      if (!available.has(key)) state.compareSelected.delete(key);
    });
    const query = state.compareQuery.trim().toLowerCase();
    const rows = [...available.values()].filter((run) => !query
      || [run.id, run.best_strategy, run.source, run.status].join(" ").toLowerCase().includes(query));
    $("#compareSelectionCount").textContent = `${state.compareSelected.size} selected`;
    host.innerHTML = rows.length
      ? rows.map((run) => {
        const key = compareKey(run);
        return `
          <label class="compare-option${state.compareSelected.has(key) ? " is-selected" : ""}" data-compare-option="${escapeAttr(key)}">
            <input type="checkbox" data-compare-key="${escapeAttr(key)}"${state.compareSelected.has(key) ? " checked" : ""}>
            <span><strong>${escapeHtml(SOURCE_LABELS[run.source] || run.source)} · ${escapeHtml(run.id)}</strong><small>${escapeHtml(run.best_strategy || run.kind)} · score ${escapeHtml(formatNumber(run.best_score, 3))} · ${escapeHtml(formatPct(run.best_total_return, 2, true))}</small></span>
          </label>`;
      }).join("")
      : '<div class="no-results">No completed runs match this filter.</div>';
  }

  function openCompareWorkspace() {
    if (state.compareSelected.size === 0) {
      comparableRuns().slice(0, 2).forEach((run) => state.compareSelected.add(compareKey(run)));
    }
    renderComparePicker();
    if (!state.compareData && state.compareSelected.size >= 2) {
      runComparison();
    } else if (state.compareData) {
      renderCompareResults(state.compareData);
    }
  }

  function toggleCompareSelection(key, selected) {
    if (selected && state.compareSelected.size >= 6) {
      showToast("A comparison can contain at most six saved runs.", "error");
      renderComparePicker();
      return;
    }
    if (selected) state.compareSelected.add(key);
    else state.compareSelected.delete(key);
    renderComparePicker();
  }

  async function runComparison() {
    const selections = [...state.compareSelected].map((key) => {
      const separator = key.indexOf(":");
      return { source: key.slice(0, separator), id: key.slice(separator + 1) };
    });
    if (selections.length < 2) {
      showToast("Select at least two saved runs to compare.", "error");
      return;
    }
    const button = $("#compareRunButton");
    const original = button.textContent;
    button.disabled = true;
    button.textContent = "Comparing…";
    try {
      const payload = await api("/api/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ runs: selections }),
      });
      state.compareData = payload;
      renderCompareResults(payload);
    } catch (error) {
      showToast(error.message, "error");
    } finally {
      button.disabled = false;
      button.textContent = original;
    }
  }

  function disposeCompareCharts() {
    state.compareObservers.forEach((observer) => observer.disconnect());
    state.compareCharts.forEach((chart) => {
      try { chart.remove(); } catch { /* already removed */ }
    });
    state.compareObservers = [];
    state.compareCharts = [];
  }

  function comparePalette() {
    if (state.preferences.theme === "oled") return ["#39ff14","#52acff","#ffd700","#cc86ff","#ff687c","#53f1ff"];
    if (state.preferences.theme === "midnight") {
      return ["#43c6dc", "#f0a74a", "#9984e8", "#44cd8e", "#ed6a86", "#c5ccd4"];
    }
    if (state.preferences.theme === "graphite") {
      return ["#f0ece7", "#e2ad69", "#9b96e1", "#79c8a6", "#df7e87", "#aeb6bd"];
    }
    return ["#f47a3d", "#7e9ddd", "#39c98a", "#efb84f", "#b987df", "#d4c6b8"];
  }

  function renderCompareResults(payload) {
    const host = $("#compareChart");
    if (!host || !payload?.runs?.length) return;
    disposeCompareCharts();
    host.innerHTML = "";
    const options = chartOptions(host, true);
    options.height = Math.max(320, host.clientHeight);
    options.timeScale.timeVisible = true;
    options.rightPriceScale.scaleMargins = { top: 0.1, bottom: 0.1 };
    const chart = LightweightCharts.createChart(host, options);
    const colors = comparePalette();
    const legend = [];
    payload.runs.forEach((run, index) => {
      const color = colors[index % colors.length];
      const series = chart.addLineSeries({
        color,
        lineWidth: numberValue(state.preferences.chart_line_width, 2),
        priceLineVisible: false,
        lastValueVisible: true,
        crosshairMarkerRadius: 3,
      });
      series.setData(run.points.map((point) => ({
        time: point.date,
        value: point.value,
      })));
      legend.push(`<span><i style="background:${color}"></i>${escapeHtml(SOURCE_LABELS[run.source] || run.source)} · ${escapeHtml(run.id)}</span>`);
    });
    chart.timeScale().fitContent();
    $("#compareLegend").innerHTML = legend.join("");
    const drawdownHost = $("#compareDrawdownChart");
    drawdownHost.innerHTML = "";
    const drawdownOptions = chartOptions(drawdownHost, true);
    drawdownOptions.height = Math.max(180, drawdownHost.clientHeight);
    drawdownOptions.rightPriceScale.scaleMargins = { top: 0.08, bottom: 0.08 };
    const drawdownChart = LightweightCharts.createChart(drawdownHost, drawdownOptions);
    payload.runs.forEach((run, index) => {
      const series = drawdownChart.addAreaSeries({
        color: comparePalette()[index % comparePalette().length],
        lineColor: comparePalette()[index % comparePalette().length],
        topColor: "rgba(0,0,0,0)",
        bottomColor: `${comparePalette()[index % comparePalette().length]}18`,
        lineWidth: 1.5,
        priceLineVisible: false,
        priceFormat: { type: "custom", minMove: 0.001, formatter: (value) => `${(value * 100).toFixed(1)}%` },
      });
      let peak = -Infinity;
      series.setData(run.points.map((point) => {
        peak = Math.max(peak, point.value);
        return { time: point.date, value: peak ? point.value / peak - 1 : 0 };
      }));
    });
    drawdownChart.timeScale().fitContent();
    state.compareCharts = [chart, drawdownChart];
    if (window.ResizeObserver) {
      const observer = new ResizeObserver(() => {
        chart.applyOptions({ width: Math.max(200, host.clientWidth) });
        drawdownChart.applyOptions({ width: Math.max(200, drawdownHost.clientWidth) });
      });
      observer.observe(host);
      state.compareObservers.push(observer);
    }
    renderCompareMetrics(payload.runs);
    $("#compareConfigs").innerHTML = payload.runs.map((run, index) => {
      const diff = run.configuration_diff_from_first || [];
      const diffTable = index === 0
        ? '<div class="research-card-body"><p class="derived-note">Baseline for structured configuration differences.</p></div>'
        : `<div class="research-scroll"><table class="data-table"><thead><tr><th>Path</th><th>Status</th><th>Baseline</th><th>This run</th></tr></thead><tbody>${diff.length ? diff.map((row) => `<tr><td title="${escapeAttr(row.path)}">${escapeHtml(row.path)}</td><td>${escapeHtml(row.status)}</td><td>${escapeHtml(JSON.stringify(row.left))}</td><td>${escapeHtml(JSON.stringify(row.right))}</td></tr>`).join("") : '<tr><td colspan="4">No configuration differences detected.</td></tr>'}</tbody></table></div>`;
      return `<div class="compare-config-card"><div class="pane-caption"><span>${escapeHtml(SOURCE_LABELS[run.source] || run.source)} · ${escapeHtml(run.id)}</span></div>${diffTable}<details><summary class="text-button">Raw configuration JSON</summary><pre class="code-view">${escapeHtml(JSON.stringify(run.configuration || {}, null, 2))}</pre></details></div>`;
    }).join("");
  }

  function renderCompareMetrics(runs) {
    const table = $("#compareMetrics");
    const metrics = [
      ["score", "Selection score"],
      ["total_return", "Total return"],
      ["annualized_return", "Annualized return"],
      ["max_drawdown", "Max drawdown"],
      ["sharpe", "Sharpe"],
      ["sortino", "Sortino"],
      ["win_day_rate", "Win-day rate"],
      ["final_profit", "Final profit"],
      ["operations", "Executions"],
    ];
    $("thead", table).innerHTML = `<tr><th>Metric</th>${runs.map((run) => `<th class="num">${escapeHtml(SOURCE_LABELS[run.source] || run.source)} · ${escapeHtml(run.id)}</th>`).join("")}</tr>`;
    const formatValue = (key, value) => {
      if (["total_return", "annualized_return", "max_drawdown", "win_day_rate"].includes(key)) {
        return escapeHtml(formatPct(value, 2, key !== "max_drawdown"));
      }
      if (key === "final_profit") return escapeHtml(formatMoney(value, true));
      if (key === "operations") return escapeHtml(formatInteger(value));
      return escapeHtml(formatNumber(value, 3));
    };
    $("tbody", table).innerHTML = metrics.map(([key, label]) => `
      <tr><td>${escapeHtml(label)}</td>${runs.map((run) => `<td class="num ${["total_return", "annualized_return", "max_drawdown", "win_day_rate"].includes(key) ? tone(run.metrics?.[key]) : ""}">${formatValue(key, run.metrics?.[key])}</td>`).join("")}</tr>`).join("");
  }

  function renderStrategyLibrary() {
    const host = $("#strategyCards");
    if (!host) return;
    const query = state.strategyQuery.trim().toLowerCase();
    const entries = state.strategies.filter((item) => !item.mandatory_exit);
    const exits = state.strategies.filter((item) => item.mandatory_exit);
    $("#strategySummary").innerHTML = `<span><b>${entries.length}</b>entry factors</span><span><b>${exits.length}</b>mandatory exits</span><span><b>${state.strategies.length}</b>total strategies</span>`;
    const rows = state.strategies.filter((item) => {
      if (state.strategyType === "entry" && item.mandatory_exit) return false;
      if (state.strategyType === "exit" && !item.mandatory_exit) return false;
      if (!query) return true;
      return [item.class_name, item.name, item.doc, item.phase, item.juncture]
        .join(" ")
        .toLowerCase()
        .includes(query);
    });
    host.innerHTML = rows.length
      ? rows.map((item) => {
        const defaults = JSON.stringify({
          sizerparameter: item.sizer_defaults,
          functionparameter: item.function_defaults,
        }, null, 2);
        const ranges = JSON.stringify(item.ranges || {}, null, 2);
        const doc = String(item.doc || `${item.phase || "entry"} signal at ${item.juncture || "market"}.`)
          .replace(/\s+/g, " ")
          .slice(0, 260);
        return `
          <article class="strategy-card">
            <header class="strategy-card-head">
              <div><h3>${escapeHtml(item.class_name)}</h3><p>${escapeHtml(item.name || item.class_name)}</p></div>
              <span class="strategy-badge${item.mandatory_exit ? " exit" : ""}">${item.mandatory_exit ? "Mandatory exit" : "Entry factor"}</span>
            </header>
            <div class="strategy-card-body">
              <p class="strategy-description">${escapeHtml(doc)}</p>
              <p class="strategy-provenance"><span>ID</span> ${escapeHtml(item.strategy_id || item.class_name)} <span>Version</span> ${escapeHtml(item.version || "1")} <span>Source</span> ${escapeHtml(item.source || "quant_trading/strategies.py")} <span>Market</span> ${escapeHtml((item.supported_markets || ["Configured A-share universe"]).join(", "))} <span>Timeframe</span> ${escapeHtml((item.supported_timeframes || ["1d"]).join(", "))} <span>Indicators</span> not separately declared <span>Modified</span> ${escapeHtml(item.source_modified ? formatDate(item.source_modified, true) : "—")}</p>
              <div class="strategy-meta-grid">
                <div><small>Phase</small><strong>${escapeHtml(item.phase || "—")}</strong></div>
                <div><small>Juncture</small><strong>${escapeHtml(item.juncture || "—")}</strong></div>
                <div><small>Priority</small><strong>${escapeHtml(formatInteger(item.priority))}</strong></div>
              </div>
              <pre class="strategy-parameters" title="Configured class defaults">${escapeHtml(defaults)}</pre>
              <details style="margin-top:8px">
                <summary class="text-button">Show search ranges</summary>
                <pre class="strategy-parameters" style="margin-top:7px">${escapeHtml(ranges)}</pre>
              </details>
            </div>
            <footer class="strategy-card-footer"><span>${item.mandatory_exit ? "Always attached to quick tests and searches" : "Select this factor in a quick backtest or search"}</span>${item.mandatory_exit ? "" : `<button class="text-button" type="button" data-use-strategy="${escapeAttr(item.class_name)}">Use in quick test →</button>`}</footer>
          </article>`;
      }).join("")
      : '<div class="panel-skeleton">No strategies match this filter.</div>';
  }

  async function openDatasetsWorkspace() {
    const provider = stockManager.provider();
    $("#datasetProvider").value = provider;
    if (state.datasets?.provider !== provider) {
      $("#datasetSummary").textContent = `Auditing ${provider} cache…`;
      try {
        const data = await api(`/api/datasets?provider=${provider}`);
        if (provider !== stockManager.provider()) return;
        state.datasets = {...data, provider};
      } catch (error) {
        showToast(error.message, "error");
        return;
      }
    }
    renderDatasetExplorer();
  }

  function renderDatasetExplorer() {
    const data = state.datasets;
    if (!data) return;
    const bytes = data.file_size_bytes || 0;
    const sizeLabel = bytes >= 1_048_576 ? `${(bytes / 1_048_576).toFixed(2)} MB` : `${(bytes / 1024).toFixed(1)} KB`;
    $("#datasetSummary").textContent = `${data.name} · ${data.timeframe} · ${sizeLabel}`;
    const reviewCount = data.items.filter((item) => item.quality === "review").length;
    const rows = data.items.reduce((sum, item) => sum + item.row_count, 0);
    $("#datasetKpis").innerHTML = [
      ["Active stocks", data.stock_count],
      ["Benchmarks", data.benchmark_count],
      ["Total rows", formatInteger(rows)],
      ["File size", sizeLabel],
      ["Timeframe", data.timeframe],
      ["Quality review", reviewCount],
    ].map(([label, value]) => `<div><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`).join("");
    stockManager.render(data);
  }

  function presetOptions(kind) {
    return (state.presets || [])
      .filter((preset) => preset.kind === kind)
      .map((preset) => `<option value="${escapeAttr(preset.id)}">${escapeHtml(preset.name)}</option>`)
      .join("");
  }

  function applyPresetToForm(form, options) {
    const kind = form.dataset.kind;
    const saved = form.querySelector("[data-stock-universe]");
    if (saved) saved.value = "";
    const optionProducts = new Set(options.products || []);
    $$(`[data-product-grid="${CSS.escape(kind)}"] input[data-product]`).forEach((input) => {
      input.checked = optionProducts.has(input.dataset.product);
      input.closest(".product-option")?.classList.toggle("is-selected", input.checked);
    });
    updateProductCount(kind);
    if (options.strategies) {
      const selected = new Set(options.strategies);
      $$(`[data-strategy-grid="${CSS.escape(kind)}"] input[data-strategy]`).forEach((input) => {
        input.checked = selected.has(input.dataset.strategy);
        input.closest(".strategy-option")?.classList.toggle("is-selected", input.checked);
      });
    }
    Object.entries(options.engine || {}).forEach(([key, value]) => {
      const input = $(`[data-engine="${CSS.escape(key)}"]`, form);
      if (!input) return;
      if (input.type === "checkbox") input.checked = Boolean(value);
      else input.value = value ?? "";
    });
    const score = $("[data-score-preset]", form);
    if (score && options.score_preset) score.value = options.score_preset;
    editor.apply(form, options);
    score?.dispatchEvent(new Event("change", {bubbles:true}));
    if (options.source_run) {
      const source = $("[data-replay-source]", form);
      if (source) source.value = options.source_run;
    }
    if (options.top_n != null) {
      const top = $('[data-replay="top_n"]', form);
      if (top) top.value = options.top_n;
    }
    renderQuickSummary();
  }

  async function exportFile(filename, content, type = "application/json") {
    try {
      const saved = await api("/api/storage/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename, content }),
      });
      showToast(`Saved to ${saved.path}`, "success");
    } catch (error) {
      showToast(`Download available. Studio could not save a copy: ${error.message}`, "error");
    }
    const blob = new Blob([content], { type });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.append(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  function rowsToCsv(rows, columns) {
    const escape = (value) => `"${String(value ?? "").replaceAll('"', '""')}"`;
    return [columns.map(escape).join(","), ...rows.map((row) => columns.map((column) => escape(row[column])).join(","))].join("\n");
  }

  function renderQuickSummary() {
    const form = $("#deskForm");
    const host = $("#deskSummary");
    if (!form || !host || form.dataset.kind !== "quick") return;
    editor.update(form);
    let payload;
    try { payload = formPayload(form); } catch { return; }
    const engine = payload.engine || {};
    host.innerHTML = `
      <dl class="compact-facts">
        <div><dt>Products</dt><dd>${escapeHtml(payload.products.length)} / ${escapeHtml(state.products.length)}</dd></div>
        <div><dt>Entry factors</dt><dd>${escapeHtml(payload.strategies.length)} + 2 mandatory exits</dd></div>
        <div><dt>Score</dt><dd>${escapeHtml(payload.score_preset)}</dd></div>
        <div><dt>Capital</dt><dd>${escapeHtml(formatMoney(engine.cash, true))}</dd></div>
        <div><dt>Settlement</dt><dd>${escapeHtml(engine.mode || "—")}</dd></div>
        <div><dt>Window</dt><dd>${escapeHtml(engine.start_date || engine.end_date ? `${engine.start_date || "…"} → ${engine.end_date || "…"}` : engine.timespan || "—")}</dd></div>
        <div><dt>Costs</dt><dd>${escapeHtml(formatPct(engine.commission || 0, 3))} / ${escapeHtml(formatPct(engine.stamp || 0, 3))}</dd></div>
      </dl>`;
  }

  function researchKey(source, id) {
    return `${source}:${id}`;
  }

  function researchCompletedRuns() {
    return state.runs.filter(
      (run) => run.status === "completed" && !run.metadata?.archived,
    );
  }

  async function openResearchWorkspace() {
    const allRuns = researchCompletedRuns();
    const searchRuns = allRuns.filter((run) => run.source === "search");
    const runs = searchRuns.length ? [...searchRuns, ...allRuns.filter((run) => run.source !== "search")] : allRuns;
    const select = $("#researchRunSelect");
    if (!runs.length) {
      select.innerHTML = '<option value="">No completed runs</option>';
      $("#researchContext").innerHTML = '<span class="panel-skeleton">No completed saved runs are available.</span>';
      return;
    }
    const selected = state.selectedRun
      ? researchKey(state.selectedRun.source, state.selectedRun.id)
      : state.researchRunKey;
    if (!state.researchRunKey || !runs.some((run) => researchKey(run.source, run.id) === state.researchRunKey)) {
      state.researchRunKey = runs.some((run) => researchKey(run.source, run.id) === selected)
        ? selected
        : researchKey(runs[0].source, runs[0].id);
    }
    select.innerHTML = runs.map((run) => {
      const key = researchKey(run.source, run.id);
      return `<option value="${escapeAttr(key)}"${key === state.researchRunKey ? " selected" : ""}>${escapeHtml(SOURCE_LABELS[run.source] || run.source)} · ${escapeHtml(run.id)} · ${escapeHtml(run.best_strategy || run.kind)}</option>`;
    }).join("");
    if (!state.research || researchKey(state.research.source, state.research.run_id) !== state.researchRunKey) {
      await loadResearchRun(state.researchRunKey);
    } else {
      renderResearchWorkspace();
    }
  }

  async function loadResearchRun(key) {
    const separator = String(key).indexOf(":");
    const source = key.slice(0, separator);
    const id = key.slice(separator + 1);
    $("#researchContext").innerHTML = '<span class="panel-skeleton">Calculating derived diagnostics from saved results…</span>';
    const start = $("#researchStartDate").value;
    const end = $("#researchEndDate").value;
    const query = new URLSearchParams();
    if (start) query.set("start_date", start);
    if (end) query.set("end_date", end);
    const suffix = query.toString() ? `?${query}` : "";
    try {
      state.research = await api(
        `/api/runs/${encodeURIComponent(source)}/${encodeURIComponent(id)}/research${suffix}`,
      );
      state.researchRunKey = key;
      renderResearchWorkspace();
    } catch (error) {
      $("#researchContext").innerHTML = `<div class="research-unsupported">${escapeHtml(error.message)}</div>`;
      showToast(error.message, "error");
    }
  }

  function renderResearchWorkspace() {
    const data = state.research;
    if (!data) return;
    const run = state.runs.find((item) => researchKey(item.source, item.id) === state.researchRunKey);
    const strategy = String(run?.best_strategy || "saved best strategy");
    const shortStrategy = strategy.length > 90 ? `${strategy.slice(0, 90)}…` : strategy;
    $("#researchContext").innerHTML = `<strong>${escapeHtml(SOURCE_LABELS[data.source] || data.source)} · ${escapeHtml(data.run_id)}</strong> · <span title="${escapeAttr(strategy)}">${escapeHtml(shortStrategy)}</span> · all calculations below are <strong>derived</strong> from immutable saved equity, fills and cached benchmark data unless identified as saved results.`;
    $$("#researchTabs button").forEach((button) => button.classList.toggle("is-active", button.dataset.researchTab === state.researchTab));
    $$(".research-pane").forEach((pane) => pane.classList.toggle("is-active", pane.id === `research-pane-${state.researchTab}`));
    const renderers = {
      robustness: renderResearchRobustness,
      subperiods: renderResearchSubperiods,
      trades: renderResearchTrades,
      risk: renderResearchRisk,
      experiments: renderResearchExperiments,
      notebook: renderResearchNotebook,
      reproducibility: renderResearchReproducibility,
    };
    renderers[state.researchTab]?.();
  }

  function researchTable(columns, rows, empty = "No data.") {
    if (!rows.length) return `<div class="table-empty">${escapeHtml(empty)}</div>`;
    return `<div class="research-scroll"><table class="data-table"><thead><tr>${columns.map((column) => `<th class="${column.numeric ? "num" : ""}">${escapeHtml(column.label)}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${columns.map((column) => `<td class="${column.numeric ? "num" : ""}">${escapeHtml(column.value(row))}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  }

  function researchCard(title, subtitle, body, wide = false) {
    return `<section class="research-card${wide ? " wide" : ""}"><header class="research-card-head"><h2>${escapeHtml(title)}</h2><span>${escapeHtml(subtitle)}</span></header>${body}</section>`;
  }

  function renderResearchRobustness() {
    const data = state.research;
    const base = data.base_metrics || {};
    const concentration = data.concentration || {};
    const warnings = data.warnings || [];
    const highWarnings = warnings.filter((warning) => warning.severity === "high").length;
    const costVariants = data.cost_scenarios?.variants || [];
    const parameterRows = (data.parameter_sensitivity?.rows || []).slice(0, 80);
    $("#research-pane-robustness").innerHTML = `
      <div class="research-kpis">
        <div><span>Closed trades</span><strong>${escapeHtml(formatInteger(base.trade_count))}</strong><small>Derived average cost</small></div>
        <div><span>Expectancy</span><strong>${escapeHtml(formatMoney(base.expectancy, true))}</strong><small>Per closed trade</small></div>
        <div><span>Top 5 trade share</span><strong>${escapeHtml(formatPct(concentration.top_5_positive_trade_share, 1))}</strong><small>Positive trade contribution</small></div>
        <div><span>Warnings</span><strong>${warnings.length}</strong><small>${highWarnings} high-priority</small></div>
      </div>
      <div class="research-grid" style="margin-top:12px">
        ${researchCard("Research diagnostics", "Evidence, not a robustness verdict", `<div class="warning-list">${warnings.map((warning) => `<div class="research-warning ${escapeAttr(warning.severity)}"><b>${escapeHtml(warning.severity)}</b><span><strong>${escapeHtml(warning.code.replaceAll("_", " "))}</strong> — ${escapeHtml(warning.message)}</span></div>`).join("")}</div>`, true)}
        ${researchCard("Transaction-cost scenarios", "Executed by existing replay worker", `<div class="scenario-list">${costVariants.map((variant) => `<div class="scenario-card"><span><strong>${escapeHtml(variant.label)}</strong><small>fee ${formatPct(variant.engine.commission, 3)} · stamp ${formatPct(variant.engine.stamp, 3)} · slip ${formatPct(variant.engine.slippage, 3)}</small></span><button class="small-button" type="button" data-research-cost="${escapeAttr(variant.id)}" ${data.cost_scenarios?.source_run ? "" : "disabled"}>Launch</button></div>`).join("")}</div><p class="derived-note" style="padding:0 10px 10px">${escapeHtml(data.cost_scenarios?.note || "")} ${data.cost_scenarios?.source_run ? "" : "A full-search source run is required for top-configuration replay."}</p>`)}
        ${researchCard("Observed parameter sensitivity", "Saved leaderboard groups", researchTable([
          { label: "Parameter", value: (row) => row.parameter },
          { label: "Value", value: (row) => row.value },
          { label: "Samples", numeric: true, value: (row) => formatInteger(row.samples) },
          { label: "Mean score", numeric: true, value: (row) => formatNumber(row.mean_score, 3) },
          { label: "Best score", numeric: true, value: (row) => formatNumber(row.best_score, 3) },
        ], parameterRows, data.parameter_sensitivity?.reason || "No parameter groups reached minimum sample size."), true)}
        ${researchCard("Walk-forward", "Backend capability audit", `<div class="research-card-body"><div class="research-unsupported"><strong>Unsupported by the current saved backend format.</strong> ${escapeHtml(data.unsupported?.walk_forward || "")}</div></div>`, true)}
      </div>`;
  }

  function renderResearchSubperiods() {
    const data = state.research;
    const periods = data.subperiods || {};
    const selected = state.researchPeriod || "yearly";
    const rows = periods[selected] || [];
    const columns = [
      { label: "Period", value: (row) => row.label },
      { label: "Start", value: (row) => row.start_date },
      { label: "End", value: (row) => row.end_date },
      { label: "Return", numeric: true, value: (row) => formatPct(row.return, 2, true) },
      { label: "Trades", numeric: true, value: (row) => formatInteger(row.trade_count) },
      { label: "Win rate", numeric: true, value: (row) => formatPct(row.win_rate, 1) },
      { label: "Max DD", numeric: true, value: (row) => formatPct(row.max_drawdown, 2) },
      { label: "Sharpe", numeric: true, value: (row) => formatNumber(row.sharpe, 2) },
      { label: "Observations", numeric: true, value: (row) => formatInteger(row.observations) },
    ];
    const custom = periods.custom;
    $("#research-pane-subperiods").innerHTML = `
      <div class="research-card">
        <header class="research-card-head"><h2>Subperiod analysis</h2><div class="segmented" id="researchPeriodTabs"><button class="${selected === "monthly" ? "is-active" : ""}" data-research-period="monthly" type="button">Monthly</button><button class="${selected === "quarterly" ? "is-active" : ""}" data-research-period="quarterly" type="button">Quarterly</button><button class="${selected === "yearly" ? "is-active" : ""}" data-research-period="yearly" type="button">Yearly</button></div></header>
        <div class="research-card-body"><div class="year-bars">${(rows || []).slice(-12).map((row) => `<div class="year-bar-row"><span>${escapeHtml(row.label)}</span><div class="year-track"><i class="${(row.return || 0) < 0 ? "loss" : "gain"}" style="width:${Math.max(2, Math.min(100, Math.abs(row.return || 0) * 250))}%"></i></div><strong class="${tone(row.return)}">${escapeHtml(formatPct(row.return, 2, true))}</strong></div>`).join("")}</div></div>
      </div>
      <div class="research-grid" style="margin-top:12px">
        ${researchCard(`${selected[0].toUpperCase()}${selected.slice(1)} periods`, "Returns and transaction activity", researchTable(columns, rows, "No periods are available."), true)}
        ${researchCard("Custom date range", "Derived from daily saved equity", custom ? `<div class="research-card-body"><p class="derived-note">${escapeHtml(custom.start_date)} → ${escapeHtml(custom.end_date)}</p><div class="research-kpis" style="grid-template-columns:repeat(4,1fr)"><div><span>Return</span><strong>${escapeHtml(formatPct(custom.return, 2, true))}</strong></div><div><span>Trades</span><strong>${escapeHtml(formatInteger(custom.trade_count))}</strong></div><div><span>Max DD</span><strong>${escapeHtml(formatPct(custom.max_drawdown, 2))}</strong></div><div><span>Sharpe</span><strong>${escapeHtml(formatNumber(custom.sharpe, 2))}</strong></div></div>${custom.warning ? `<div class="research-unsupported" style="margin-top:10px">${escapeHtml(custom.warning)}</div>` : ""}<p class="derived-note">Set dates in the Research Lab header and click Analyze run.</p></div>` : '<div class="research-card-body"><p class="derived-note">Choose custom start and end dates above, then click Analyze run.</p></div>', true)}
      </div>`;
  }

  function renderResearchTrades() {
    const data = state.research;
    const trade = data.trade_analytics || {};
    const distribution = trade.distribution || {};
    const mae = data.mae_mfe || {};
    $("#research-pane-trades").innerHTML = `
      <div class="research-kpis">
        <div><span>Closed trades</span><strong>${escapeHtml(formatInteger(state.research.base_metrics?.trade_count))}</strong><small>Average-cost derived</small></div>
        <div><span>Median trade P&amp;L</span><strong>${escapeHtml(formatMoney(distribution.median, true))}</strong><small>Q1 ${escapeHtml(formatMoney(distribution.q1, true))}</small></div>
        <div><span>Maximum winning streak</span><strong>${escapeHtml(formatInteger(trade.maximum_winning_streak))}</strong><small>Consecutive closes</small></div>
        <div><span>Maximum losing streak</span><strong>${escapeHtml(formatInteger(trade.maximum_losing_streak))}</strong><small>Consecutive closes</small></div>
        <div><span>Average MAE</span><strong>${escapeHtml(formatPct(mae.average_mae, 2))}</strong><small>Daily low convention</small></div>
        <div><span>Average MFE</span><strong>${escapeHtml(formatPct(mae.average_mfe, 2))}</strong><small>Daily high convention</small></div>
      </div>
      <div class="research-grid" style="margin-top:12px">
        ${researchCard("Largest winners", "Net P&L", researchTable([{label:"#",value:r=>r.trade_id},{label:"Symbol",value:r=>String(r.symbol).toUpperCase()},{label:"Exit",value:r=>r.exit_date},{label:"Net P&L",numeric:true,value:r=>formatMoney(r.net_pnl,true)},{label:"Return",numeric:true,value:r=>formatPct(r.return,2,true)}], trade.largest_winners || []))}
        ${researchCard("Largest losers", "Net P&L", researchTable([{label:"#",value:r=>r.trade_id},{label:"Symbol",value:r=>String(r.symbol).toUpperCase()},{label:"Exit",value:r=>r.exit_date},{label:"Net P&L",numeric:true,value:r=>formatMoney(r.net_pnl,true)},{label:"Return",numeric:true,value:r=>formatPct(r.return,2,true)}], trade.largest_losers || []))}
        ${researchCard("Exit weekday behavior", "Saved exit date only", researchTable([{label:"Weekday",value:r=>r.label},{label:"Trades",numeric:true,value:r=>formatInteger(r.trades)},{label:"Net P&L",numeric:true,value:r=>formatMoney(r.net_pnl,true)}], trade.exit_weekday || []), true)}
        ${researchCard("MAE / MFE analysis", mae.available ? `${escapeHtml(mae.sample_size)} daily-bar observations` : "Unavailable", mae.available ? `${researchTable([{label:"#",value:r=>r.trade_id},{label:"Symbol",value:r=>String(r.symbol).toUpperCase()},{label:"MAE",numeric:true,value:r=>formatPct(r.mae,2)},{label:"MFE",numeric:true,value:r=>formatPct(r.mfe,2)},{label:"Net return",numeric:true,value:r=>formatPct(r.net_return,2,true)},{label:"MFE giveback",numeric:true,value:r=>formatPct(r.mfe_giveback,2)}], mae.trades.slice(0,120), "No overlapping price rows.")}<div class="research-card-body"><p class="derived-note">${escapeHtml(mae.convention)}</p></div>` : `<div class="research-card-body"><div class="research-unsupported">${escapeHtml(mae.reason || "Not available.")}</div></div>`, true)}
        ${researchCard("Unsupported trade dimensions", "Backend output limits", `<div class="research-card-body"><div class="research-unsupported">${escapeHtml(data.unsupported?.intraday_mae_mfe)} ${escapeHtml(data.unsupported?.long_short)} ${escapeHtml(data.unsupported?.exit_reason)}</div></div>`, true)}
      </div>`;
  }

  function renderResearchRisk() {
    const risk = state.research.risk || {};
    const benchmark = risk.benchmark || {};
    const regimes = state.research.regimes || {};
    $("#research-pane-risk").innerHTML = `
      <div class="research-kpis">
        <div><span>Volatility</span><strong>${escapeHtml(formatPct(risk.annualized_volatility, 2))}</strong><small>Annualized daily σ</small></div>
        <div><span>Downside deviation</span><strong>${escapeHtml(formatPct(risk.downside_deviation, 2))}</strong><small>Negative returns only</small></div>
        <div><span>CVaR 95</span><strong>${escapeHtml(formatPct(risk.cvar_95, 2))}</strong><small>Tail average daily loss</small></div>
        <div><span>Longest underwater</span><strong>${escapeHtml(formatInteger(risk.longest_underwater_observations))}</strong><small>Trading observations</small></div>
        <div><span>Beta</span><strong>${escapeHtml(formatNumber(benchmark.beta, 3))}</strong><small>vs saved benchmark</small></div>
        <div><span>Correlation</span><strong>${escapeHtml(formatNumber(benchmark.correlation, 3))}</strong><small>Daily returns</small></div>
      </div>
      <div class="research-grid" style="margin-top:12px">
        ${researchCard("Underwater equity curve", risk.definitions?.cvar_95 ? "Drawdown from running peak" : "Derived", '<div id="researchUnderwaterChart" class="research-chart"></div>', true)}
        ${researchCard("Rolling volatility", "20-session annualized", '<div id="researchRollingVolChart" class="research-chart"></div>', true)}
        ${researchCard("Benchmark risk", "Documented methodology", `<div class="research-card-body"><dl class="compact-facts"><div><dt>Beta</dt><dd>${escapeHtml(formatNumber(benchmark.beta, 3))}</dd></div><div><dt>Correlation</dt><dd>${escapeHtml(formatNumber(benchmark.correlation, 3))}</dd></div><div><dt>Tracking error</dt><dd>${escapeHtml(formatPct(benchmark.tracking_error, 2))}</dd></div><div><dt>Alpha</dt><dd>${escapeHtml(formatPct(benchmark.alpha_annualized, 2, true))}</dd></div></dl><p class="derived-note">${escapeHtml(benchmark.methodology || "Insufficient common benchmark observations.")}</p></div>`)}
        ${researchCard("Tail and recovery metrics", "Derived definitions", `<div class="research-card-body"><dl class="compact-facts"><div><dt>Tail loss 95</dt><dd>${escapeHtml(formatPct(risk.tail_loss_95, 2))}</dd></div><div><dt>CVaR 95</dt><dd>${escapeHtml(formatPct(risk.cvar_95, 2))}</dd></div><div><dt>Maximum recovery</dt><dd>${escapeHtml(formatInteger(risk.maximum_recovery_days))} calendar days</dd></div><div><dt>Average exposure</dt><dd>${escapeHtml(formatPct(risk.exposure_average, 1))}</dd></div></dl><p class="derived-note">${escapeHtml(risk.definitions?.downside_deviation || "")}</p></div>`)}
        ${researchCard("Market regime performance", regimes.available ? "Trailing benchmark classifications" : "Unavailable", regimes.available ? `${researchTable([{label:"Family",value:r=>r.family},{label:"Regime",value:r=>r.regime},{label:"Observations",numeric:true,value:r=>formatInteger(r.observations)},{label:"Avg day",numeric:true,value:r=>formatPct(r.average_daily_return,3,true)},{label:"Sharpe",numeric:true,value:r=>formatNumber(r.annualized_sharpe,2)},{label:"Win days",numeric:true,value:r=>formatPct(r.win_day_rate,1)},{label:"Max DD",numeric:true,value:r=>formatPct(r.max_drawdown,2)}], regimes.rows, "No regime rows.")}<div class="research-card-body"><p class="derived-note">${escapeHtml(Object.values(regimes.definitions || {}).join(" "))}</p></div>` : `<div class="research-card-body"><div class="research-unsupported">${escapeHtml(regimes.reason || "Unavailable.")}</div></div>`, true)}
      </div>`;
    renderResearchRiskCharts(risk);
  }

  function disposeResearchCharts() {
    state.researchObservers.forEach((observer) => observer.disconnect());
    state.researchObservers = [];
    state.researchCharts.forEach((chart) => { try { chart.remove(); } catch { /* removed */ } });
    state.researchCharts = [];
  }

  function renderResearchRiskCharts(risk) {
    disposeResearchCharts();
    if (!window.LightweightCharts) return;
    const build = (hostId, points, color) => {
      const host = $(`#${hostId}`);
      if (!host || !host.clientWidth) return;
      const options = chartOptions(host, true);
      options.height = Math.max(230, host.clientHeight);
      const chart = LightweightCharts.createChart(host, options);
      const series = chart.addAreaSeries({
        lineColor: color,
        topColor: `${color}20`,
        bottomColor: `${color}04`,
        lineWidth: 1.5,
        priceLineVisible: false,
        priceFormat: { type: "custom", minMove: 0.001, formatter: (value) => `${(value * 100).toFixed(1)}%` },
      });
      series.setData(points.map((point) => ({ time: point.date, value: point.value })));
      chart.timeScale().fitContent();
      state.researchCharts.push(chart);
    };
    build("researchUnderwaterChart", risk.underwater_curve || [], cssColor("--down", "#f0646c"));
    build("researchRollingVolChart", risk.rolling_volatility || [], cssColor("--cyan", "#f47a3d"));
  }

  function renderResearchExperiments() {
    const store = state.researchStore || { collections: [], notebook: [], lineage: [] };
    const runOptions = researchCompletedRuns().map((run) => {
      const key = researchKey(run.source, run.id);
      return `<option value="${escapeAttr(key)}">${escapeHtml(SOURCE_LABELS[run.source] || run.source)} · ${escapeHtml(run.id)}</option>`;
    }).join("");
    const collectionCards = (store.collections || []).map((item) => `
      <article class="collection-card"><div class="collection-card-head"><div><h3>${escapeHtml(item.name)}</h3><span class="eyebrow">${escapeHtml(formatDate(item.updated_at, true))}</span></div><button class="text-button" type="button" data-delete-research="collections" data-research-id="${escapeAttr(item.id)}">Delete</button></div><p>${escapeHtml(item.description || "No description.")}</p><div class="collection-runs">${(item.run_keys || []).map((key) => `<span>${escapeHtml(key)}</span>`).join("")}</div><div style="margin-top:7px">${(item.tags || []).map((tag) => `<span class="tag-chip">${escapeHtml(tag)}</span>`).join(" ")}</div></article>`).join("") || '<div class="table-empty">No experiment collections yet.</div>';
    const edges = store.lineage || [];
    const tree = edges.length ? edges.map((edge) => `<div class="lineage-node">${escapeHtml(edge.parent)}</div><div class="lineage-edge">└─ ${escapeHtml(edge.relationship)} → ${escapeHtml(edge.rationale || "no rationale")}</div><div class="lineage-node child">${escapeHtml(edge.child)} <button class="text-button" type="button" data-delete-research="lineage" data-research-id="${escapeAttr(edge.id)}">remove</button></div>`).join("") : '<div class="table-empty">No lineage links recorded.</div>';
    $("#research-pane-experiments").innerHTML = `
      <div class="research-grid">
        ${researchCard("Experiment collections", "Named research groups", `<form class="collection-form" id="collectionForm"><label><span>Name</span><input name="name" required placeholder="Momentum experiments"></label><label><span>Current run</span><select name="runKey"><option value="">None</option>${runOptions}</select></label><label><span>Tags</span><input name="tags" placeholder="momentum, quality"></label><button class="button primary" type="submit">Save collection</button><label style="grid-column:1/-1"><span>Description</span><input name="description" placeholder="Research question and inclusion rule"></label></form><div class="collection-cards">${collectionCards}</div>`, true)}
        ${researchCard("Experiment lineage", "Parent → derived run", `<form class="lineage-form" id="lineageForm"><label><span>Parent</span><select name="parent">${runOptions}</select></label><label><span>Child</span><select name="child">${runOptions}</select></label><label><span>Relationship</span><input name="relationship" value="derived_from"></label><button class="button primary" type="submit">Link</button><label style="grid-column:1/-1"><span>Rationale / changed assumptions</span><input name="rationale" placeholder="Changed commission and date window"></label></form><div class="lineage-tree">${tree}</div>`, true)}
        ${researchCard("Configuration diff", "Compare workspace", '<div class="research-card-body"><p class="derived-note">The Compare workspace now returns structured parameter paths with added, removed and changed values for every compared run against the first selected run.</p><button class="button secondary" type="button" data-workspace="compare">Open comparison</button></div>', true)}
      </div>`;
  }

  function markdownPreview(source) {
    const escaped = escapeHtml(String(source || ""));
    return escaped
      .replace(/^### (.+)$/gm, "<h3>$1</h3>")
      .replace(/^## (.+)$/gm, "<h2>$1</h2>")
      .replace(/^# (.+)$/gm, "<h1>$1</h1>")
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/^- (.+)$/gm, "• $1")
      .replace(/\n/g, "<br>");
  }

  function renderResearchNotebook(editing = null) {
    const store = state.researchStore || { notebook: [] };
    const entry = editing || store.notebook.find((item) => item.id === state.notebookEditingId) || {};
    const combinedMarkdown = [
      entry.question && `## Question\n${entry.question}`,
      entry.hypothesis && `## Hypothesis\n${entry.hypothesis}`,
      entry.observations && `## Observations\n${entry.observations}`,
      entry.conclusion && `## Conclusion\n${entry.conclusion}`,
    ].filter(Boolean).join("\n\n");
    $("#research-pane-notebook").innerHTML = `
      <div class="notebook-layout">
        <section class="research-card">
          <header class="research-card-head"><h2>${escapeHtml(entry.title || "New research note")}</h2><span>Markdown-supported local notebook</span></header>
          <form class="notebook-form" id="notebookForm">
            <input type="hidden" name="id" value="${escapeAttr(entry.id || "")}">
            <label class="wide"><span>Title</span><input name="title" required value="${escapeAttr(entry.title || "")}" placeholder="Does increasing lookback improve robustness?"></label>
            <label><span>Research question</span><textarea name="question">${escapeHtml(entry.question || "")}</textarea></label>
            <label><span>Hypothesis</span><textarea name="hypothesis">${escapeHtml(entry.hypothesis || "")}</textarea></label>
            <label><span>Experiment objective</span><textarea name="objective">${escapeHtml(entry.objective || "")}</textarea></label>
            <label><span>Linked run</span><select name="runKey"><option value="">None</option>${researchCompletedRuns().map((run) => { const key = researchKey(run.source, run.id); return `<option value="${escapeAttr(key)}"${(entry.run_keys || []).includes(key) ? " selected" : ""}>${escapeHtml(key)}</option>`; }).join("")}</select></label>
            <label class="wide"><span>Observations</span><textarea name="observations">${escapeHtml(entry.observations || "")}</textarea></label>
            <label class="wide"><span>Conclusion</span><textarea name="conclusion">${escapeHtml(entry.conclusion || "")}</textarea></label>
            <div class="wide"><button class="button primary" type="submit">Save note</button> <button class="button secondary" id="clearNotebookForm" type="button">New note</button></div>
          </form>
        </section>
        <section class="research-card">
          <header class="research-card-head"><h2>Markdown preview</h2><span>Unsafe HTML is escaped</span></header>
          <div class="markdown-preview" id="notebookPreview">${markdownPreview(combinedMarkdown) || '<span class="muted">Start typing to preview headings, lists, strong text and inline code.</span>'}</div>
          <header class="research-card-head"><h2>Saved notes</h2><span>${store.notebook.length} entries</span></header>
          <div class="research-note-list">${store.notebook.map((item) => `<div class="research-note-row"><span><strong>${escapeHtml(item.title)}</strong><small>${escapeHtml(formatDate(item.updated_at, true))} · ${escapeHtml((item.run_keys || []).join(", ") || "no linked run")}</small></span><button class="text-button" type="button" data-edit-note="${escapeAttr(item.id)}">Edit</button><button class="text-button" type="button" data-delete-research="notebook" data-research-id="${escapeAttr(item.id)}">Delete</button></div>`).join("") || '<div class="table-empty">No research notes saved.</div>'}</div>
        </section>
      </div>`;
  }

  function renderResearchReproducibility() {
    const repro = state.research.reproducibility || {};
    const dataset = repro.dataset || {};
    const missing = repro.missing || [];
    $("#research-pane-reproducibility").innerHTML = `
      <div class="research-grid">
        ${researchCard("Reproducibility manifest", "Available saved metadata", `<div class="research-card-body"><dl class="compact-facts"><div><dt>Run</dt><dd>${escapeHtml(repro.source)}:${escapeHtml(repro.run_id)}</dd></div><div><dt>Strategy</dt><dd>${escapeHtml(repro.strategy || "—")}</dd></div><div><dt>Engine/package version</dt><dd>${escapeHtml(repro.engine_version)}</dd></div><div><dt>Timeframe</dt><dd>${escapeHtml(repro.timeframe)}</dd></div><div><dt>Random seed</dt><dd>${escapeHtml(repro.random_seed ?? "not stored for this run")}</dd></div><div><dt>Executed</dt><dd>${escapeHtml(repro.execution_timestamp || "—")}</dd></div></dl><div style="margin-top:10px"><button class="button primary" id="exportReproManifest" type="button">Export reproducibility manifest</button></div></div>`)}
        ${researchCard("Dataset fingerprint", dataset.identifier || "Unavailable", `<div class="research-card-body"><dl class="compact-facts"><div><dt>SHA-256</dt><dd title="${escapeAttr(dataset.sha256 || "")}">${escapeHtml((dataset.sha256 || "—").slice(0, 24))}…</dd></div><div><dt>Bytes</dt><dd>${escapeHtml(formatInteger(dataset.bytes))}</dd></div><div><dt>Modified</dt><dd>${escapeHtml(dataset.modified_at || "—")}</dd></div></dl><p class="derived-note">Fingerprint is computed from the current local cache. It cannot prove that an older data snapshot was identical when the run executed.</p></div>`)}
        ${researchCard("Saved assumptions", "Engine configuration snapshot", `<div class="research-card-body"><pre class="code-view">${escapeHtml(JSON.stringify(repro.assumptions || {}, null, 2))}</pre></div>`)}
        ${researchCard("Transparency warnings", missing.length ? `${missing.length} missing field(s)` : "No missing snapshot fields detected", `<div class="research-card-body"><div class="research-unsupported"><strong>Not a full reproducibility claim.</strong> ${escapeHtml(repro.limitation || "")}</div>${missing.length ? `<div class="warning-list">${missing.map((item) => `<div class="research-warning high"><b>Missing</b><span>${escapeHtml(item)}</span></div>`).join("")}</div>` : ""}</div>`)}
        ${researchCard("Unsupported research backend features", "Smallest required extension", `<div class="research-card-body"><div class="research-unsupported"><strong>Walk-forward:</strong> ${escapeHtml(state.research.unsupported?.walk_forward || "")}<br><br><strong>Intraday MAE/MFE:</strong> ${escapeHtml(state.research.unsupported?.intraday_mae_mfe || "")}<br><br><strong>Exit reason:</strong> ${escapeHtml(state.research.unsupported?.exit_reason || "")}</div></div>`, true)}
      </div>`;
  }

  async function reloadResearchStore() {
    const payload = await api("/api/research-store");
    state.researchStore = payload;
  }

  function commandCatalog() {
    const commands = [
      { group: "Workspace", icon: "⌂", title: "Open Overview", subtitle: "Research dashboard", action: "workspace", value: "home" },
      { group: "Workspace", icon: "⌁", title: "Open Market lab", subtitle: "Charts, watchlist and industry strength", action: "workspace", value: "market" },
      { group: "Workspace", icon: "▤", title: "Open Backtest library", subtitle: "Inspect saved runs", action: "workspace", value: "backtests" },
      { group: "Workspace", icon: "≋", title: "Compare saved runs", subtitle: "Normalize curves to 100", action: "workspace", value: "compare" },
      { group: "Workspace", icon: "{ }", title: "Open Strategy library", subtitle: "Read strategy logic and ranges", action: "workspace", value: "strategies" },
      { group: "Workspace", icon: "DB", title: "Open Dataset explorer", subtitle: "Inspect database coverage and quality", action: "workspace", value: "datasets" },
      { group: "Workspace", icon: "R", title: "Open Research Lab", subtitle: "Robustness, regimes, notebook and reproducibility", action: "workspace", value: "research" },
      { group: "Workspace", icon: "L", title: "Open Library", subtitle: "Strategies, datasets and Market Lab", action: "workspace", value: "library" },
      { group: "Workspace", icon: "F", title: "Open Forward testing", subtitle: "Paper accounts, sessions and fills", action: "workspace", value: "forward" },
      { group: "Action", icon: "01", title: "New quick backtest", subtitle: "Run one explicit setup", action: "desk", value: "quick" },
      { group: "Action", icon: "02", title: "New top-N replay", subtitle: "Retest saved configurations", action: "desk", value: "replay" },
      { group: "Action", icon: "03", title: "New full strategy search", subtitle: "Two-stage search with confirmation", action: "desk", value: "search" },
      { group: "Studio", icon: "⚙", title: "Open settings", subtitle: "Theme, reading size and layout", action: "settings", value: "" },
      { group: "Studio", icon: "?", title: "Open operating guide", subtitle: "Workspace instructions and shortcuts", action: "help", value: "" },
    ];
    commands.push(...state.runs.map((run) => ({
      group: "Saved runs",
      icon: SOURCE_LABELS[run.source]?.slice(0, 2) || "RT",
      title: `${SOURCE_LABELS[run.source] || run.source} · ${run.id}`,
      subtitle: `${run.best_strategy || run.kind} · score ${formatNumber(run.best_score, 3)} · ${formatPct(run.best_total_return, 2, true)}`,
      action: "run",
      value: `${run.source}|${run.id}`,
    })));
    commands.push(...state.products.map((item) => ({
      group: "Market symbols",
      icon: item.key.slice(0, 2).toUpperCase(),
      title: `${item.name} · ${item.key.toUpperCase()}`,
      subtitle: `${item.theme} · ${item.ticker}`,
      action: "market",
      value: item.key,
    })));
    commands.push(
      ...(state.researchStore?.notebook || []).map((note) => ({
        group: "Research notes",
        icon: "N",
        title: note.title,
        subtitle: String(note.question || note.observations || "").slice(0, 90),
        action: "workspace",
        value: "research",
        tab: "notebook",
      })),
      ...(state.researchStore?.collections || []).map((collection) => ({
        group: "Experiment collections",
        icon: "C",
        title: collection.name,
        subtitle: (collection.tags || []).join(", ") || "Research collection",
        action: "workspace",
        value: "research",
        tab: "experiments",
      })),
    );
    return commands;
  }

  function renderCommandResults(query = "") {
    const needle = query.trim().toLowerCase();
    const items = commandCatalog().filter((item) => !needle
      || [item.group, item.title, item.subtitle, item.value].join(" ").toLowerCase().includes(needle));
    state.commandItems = items.slice(0, 40);
    state.commandIndex = Math.min(state.commandIndex, Math.max(0, state.commandItems.length - 1));
    const host = $("#commandResults");
    if (!state.commandItems.length) {
      host.innerHTML = '<div class="panel-skeleton">No command, run or symbol matches that search.</div>';
      return;
    }
    let lastGroup = "";
    host.innerHTML = state.commandItems.map((item, index) => {
      const label = item.group !== lastGroup ? `<span class="command-group-label">${escapeHtml(item.group)}</span>` : "";
      lastGroup = item.group;
      return `${label}
        <button class="command-result${index === state.commandIndex ? " is-active" : ""}" type="button" data-command-index="${index}">
          <i>${escapeHtml(item.icon)}</i>
          <span><strong>${escapeHtml(item.title)}</strong><small>${escapeHtml(item.subtitle)}</small></span>
          <span>${item.group === "Market symbols" ? "open chart" : "↵"}</span>
        </button>`;
    }).join("");
  }

  function openCommandPalette() {
    openModal("commandModal");
    const input = $("#commandInput");
    input.value = "";
    state.commandIndex = 0;
    renderCommandResults();
    window.setTimeout(() => input.focus(), 0);
  }

  function executeCommand(item) {
    closeModal("commandModal");
    if (!item) return;
    if (item.action === "workspace") {
      showWorkspace(item.value);
      if (item.tab) {
        state.researchTab = item.tab;
        renderResearchWorkspace();
      }
    }
    if (item.action === "desk") openDesk(item.value);
    if (item.action === "settings") openSettings();
    if (item.action === "help") openModal("helpModal");
    if (item.action === "run") {
      const separator = item.value.indexOf("|");
      openRun(item.value.slice(0, separator), item.value.slice(separator + 1));
    }
    if (item.action === "market") {
      state.marketKey = item.value;
      state.sectorFilter = null;
      showWorkspace("market");
    }
  }

  const panels = createPanels({state, api, openRun, showToast, chartOptions, strategyColor,
    formatMoney, formatNumber, escapeHtml, loadRuns, librarySelected, compareKey, showWorkspace,
    showTradeDetail, openActivity});

  function bindEvents() {
    $("#historyBenchmarks").addEventListener("change", () => updateProductCount("history"));
    $("#startHistoryRefresh").addEventListener("click", async event => {
      const products = selectedProducts("history");
      if (!products.length) return;
      const start = event.currentTarget;
      start.disabled = true;
      try {
        await submitJob("refresh", {products, benchmarks: selectedHistoryBenchmarks(),
          data_provider: $("#historyProvider").value, confirmed:true});
      } catch (error) {
        $("#historyNotice").textContent = error.message;
        $("#historyNotice").classList.add("negative");
      } finally {
        start.disabled = !selectedProducts("history").length;
      }
    });
    document.addEventListener("click", async (event) => {
      const target = event.target;
      const historyButton = target.closest("[data-full-history]");
      if (historyButton) {
        openHistoryRefresh(historyButton);
        return;
      }
      const settingsButton = target.closest("[data-open-settings]");
      if (settingsButton) {
        openSettings();
        return;
      }
      const helpButton = target.closest("[data-open-help]");
      if (helpButton) {
        openModal("helpModal");
        return;
      }
      const closeButton = target.closest("[data-close-modal]");
      if (closeButton) {
        closeModal(closeButton.dataset.closeModal);
        return;
      }
      if (target.classList.contains("modal-layer")) {
        closeModal(target.id);
        return;
      }
      const collapseButton = target.closest("[data-collapse-panel]");
      if (collapseButton) {
        const panel = collapseButton.closest(".panel");
        if (panel) {
          const collapsed = panel.classList.toggle("is-collapsed");
          collapseButton.textContent = collapsed ? "+" : "−";
        }
        return;
      }
      // Navigation controls only. The body also carries data-workspace so CSS
      // can react to the active page; matching every descendant of that body
      // would swallow unrelated clicks before later delegated handlers run.
      const workspaceButton = target.closest(
        "button[data-workspace], a[data-workspace]",
      );
      if (target.closest("#compareSelectedRuns") && librarySelected.size >= 2) {
        state.compareSelected = new Set(librarySelected);
        state.compareData = null;
        showWorkspace("compare");
        return;
      }
      if (workspaceButton) {
        showWorkspace(workspaceButton.dataset.workspace);
        return;
      }
      const nav = target.closest("[data-nav]");
      if (nav) {
        if (nav.dataset.nav === "inspector") showInspectorView();
        else openDesk(nav.dataset.nav);
        return;
      }
      if (target.closest("#commandTrigger")) {
        openCommandPalette();
        return;
      }
      const commandResult = target.closest("[data-command-index]");
      if (commandResult) {
        executeCommand(state.commandItems[Number(commandResult.dataset.commandIndex)]);
        return;
      }
      if (target.closest("#compareRunButton")) {
        await runComparison();
        return;
      }
      if (target.closest("#exportComparisonCsv")) {
        if (!state.compareData?.runs?.length) {
          showToast("Run a comparison before exporting.", "error");
          return;
        }
        const metrics = ["score", "total_return", "annualized_return", "max_drawdown", "sharpe", "sortino", "win_day_rate", "final_profit", "operations"];
        const rows = metrics.map((metric) => ({
          metric,
          ...Object.fromEntries(state.compareData.runs.map((run) => [`${run.source}_${run.id}`, run.metrics?.[metric]])),
        }));
        await exportFile("quant-comparison.csv", rowsToCsv(rows, ["metric", ...state.compareData.runs.map((run) => `${run.source}_${run.id}`)]), "text/csv;charset=utf-8");
        return;
      }
      if (target.closest("#researchAnalyze")) {
        await loadResearchRun($("#researchRunSelect").value);
        return;
      }
      const researchTab = target.closest("[data-research-tab]");
      if (researchTab) {
        state.researchTab = researchTab.dataset.researchTab;
        renderResearchWorkspace();
        return;
      }
      const researchPeriod = target.closest("[data-research-period]");
      if (researchPeriod) {
        state.researchPeriod = researchPeriod.dataset.researchPeriod;
        renderResearchSubperiods();
        return;
      }
      if (target.closest("#clearNotebookForm")) {
        state.notebookEditingId = null;
        renderResearchNotebook({});
        return;
      }
      const editNote = target.closest("[data-edit-note]");
      if (editNote) {
        state.notebookEditingId = editNote.dataset.editNote;
        renderResearchNotebook();
        return;
      }
      const deleteResearch = target.closest("[data-delete-research]");
      if (deleteResearch) {
        try {
          await api("/api/research/delete", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              store: deleteResearch.dataset.deleteResearch,
              id: deleteResearch.dataset.researchId,
            }),
          });
          await reloadResearchStore();
          renderResearchWorkspace();
          showToast("Research item removed.", "success");
        } catch (error) {
          showToast(error.message, "error");
        }
        return;
      }
      const costButton = target.closest("[data-research-cost]");
      if (costButton) {
        const scenario = state.research?.cost_scenarios;
        const variant = scenario?.variants?.find(
          (item) => item.id === costButton.dataset.researchCost,
        );
        if (!variant || !scenario.source_run) {
          showToast("Cost variants require a full-search source run.", "error");
          return;
        }
        costButton.disabled = true;
        costButton.textContent = "Starting…";
        try {
          const payload = await api("/api/jobs/replay", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              options: {
                source_run: scenario.source_run,
                top_n: 1,
                unique: true,
                products: null,
                engine: variant.engine,
                score_preset: "config",
              },
            }),
          });
          state.jobs.unshift(payload.job);
          state.selectedJobId = payload.job.job_id;
          renderActivity();
          openActivity(true);
          await loadSelectedLog();
          showToast(`${variant.label} replay started with the existing worker.`, "success");
        } catch (error) {
          showToast(error.message, "error");
          costButton.disabled = false;
          costButton.textContent = "Launch";
        }
        return;
      }
      if (target.closest("#exportReproManifest")) {
        if (!state.research) return;
        const manifest = {
          exported_at: new Date().toISOString(),
          ...state.research.reproducibility,
          derived_evidence: {
            warnings: state.research.warnings,
            warning_thresholds: state.research.warning_thresholds,
            unsupported: state.research.unsupported,
          },
        };
        await exportFile(
          `quant-reproducibility-${state.research.source}-${state.research.run_id}.json`,
          JSON.stringify(manifest, null, 2),
        );
        return;
      }
      if (target.closest("#resetSettings")) {
        fillSettingsForm(state.preferenceDefaults);
        previewSettingsForm();
        return;
      }
      if (target.closest("#saveLayout")) {
        const name = $("#layoutName").value.trim();
        if (!name) {
          showToast("Enter a theme name first.", "error");
          return;
        }
        const existing = state.savedLayouts.find((layout) => layout.name.toLowerCase() === name.toLowerCase());
        const layout = {
          id: existing?.id || `theme_${Date.now()}`,
          name,
          preferences: preferencesFromForm($("#settingsForm")),
        };
        if (existing) Object.assign(existing, layout);
        else state.savedLayouts.push(layout);
        persistSavedLayouts();
        $("#layoutName").value = "";
        showToast(`Theme “${name}” saved in this browser.`, "success");
        return;
      }
      if (target.closest("#deleteLayout")) {
        const id = $("#savedLayouts").value;
        if (!id) return;
        state.savedLayouts = state.savedLayouts.filter((layout) => layout.id !== id);
        persistSavedLayouts();
        showToast("Saved theme removed.", "success");
        return;
      }
      const settingsPreset = target.closest("[data-settings-preset]");
      if (settingsPreset) {
        const form = $("#settingsForm");
        const values = {
          ...preferencesFromForm(form),
          ...SETTINGS_PRESETS[settingsPreset.dataset.settingsPreset],
        };
        fillSettingsForm(values);
        applyPreferences(values, false);
        const current = $(".preset-current", form);
        if (current) current.textContent = settingsPreset.textContent;
        return;
      }
      if (target.closest("[data-save-preset]")) {
        const form = $("#deskForm");
        const name = $("[data-preset-name]", form)?.value.trim();
        if (!name) {
          showToast("Enter a preset name first.", "error");
          return;
        }
        try {
          const payload = await api("/api/presets", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name, kind: form.dataset.kind, options: formPayload(form) }),
          });
          const list = await api("/api/presets");
          state.presets = list.presets || [];
          const select = $("[data-preset-select]", form);
          if (select) select.innerHTML = `<option value="">Load saved preset…</option>${presetOptions(form.dataset.kind)}`;
          showToast(`Preset “${payload.preset.name}” saved.`, "success");
        } catch (error) {
          showToast(error.message, "error");
        }
        return;
      }
      if (target.closest("[data-export-preset]")) {
        const form = $("#deskForm");
        try {
          await exportFile(`quant-backtest-${form.dataset.kind}-preset.json`, JSON.stringify({ version: 1, kind: form.dataset.kind, options: formPayload(form) }, null, 2));
        } catch (error) {
          showToast(error.message, "error");
        }
        return;
      }
      if (target.closest("[data-import-preset]")) {
        $("[data-preset-file]", target.closest("form"))?.click();
        return;
      }
      if (target.closest("#exportRunJson")) {
        if (!state.detail) return;
        const report = {
          exported_at: new Date().toISOString(),
          run: state.detail.run,
          candidate: state.candidate,
          equity_file: state.equity.file,
          metrics: state.detail.metrics,
          configuration: state.detail.best_strategy?.configuration || {},
          run_config: state.detail.run_config,
          derived_metrics: state.analytics?.derived_metrics || {},
          trades: state.analytics?.trades || [],
          operations: state.operations || [],
        };
        await exportFile(`quant-run-${state.detail.run.source}-${state.detail.run.id}-${state.candidate ?? "best"}.json`, JSON.stringify(report, null, 2));
        return;
      }
      if (target.closest("#exportTradesCsv")) {
        const trades = state.analytics?.trades || [];
        if (!trades.length) {
          showToast("No derived closed trades are available to export.", "error");
          return;
        }
        const columns = ["run_id", "candidate", "source_run", "trade_id", "symbol", "direction", "entry_date", "exit_date", "entry_price", "exit_price", "quantity", "entry_strategy_id", "entry_strategy_name", "entry_strategy_version", "exit_strategy_id", "exit_strategy_name", "exit_strategy_version", "exit_signal_id", "exit_order_id", "exit_execution_id", "gross_pnl", "net_pnl", "return", "entry_fees", "fees", "holding_days"];
        const rows = trades.map(trade => ({...trade, run_id: state.detail.run.id, candidate: state.candidate, source_run: state.detail.metrics.source_run}));
        await exportFile(`quant-trades-${state.detail.run.id}-${state.candidate ?? "best"}.csv`, rowsToCsv(rows, columns), "text/csv;charset=utf-8");
        return;
      }
      if (target.closest("#retryJob")) {
        if (!state.selectedJobId) return;
        const job = state.jobs.find(item => item.job_id === state.selectedJobId);
        if (job?.kind === "refresh" && !window.confirm(
          `Refresh the same ${job.product_count} stocks and ${job.benchmark_count || 0} benchmarks using ${job.data_provider}?`
        )) return;
        try {
          const payload = await api(`/api/jobs/${encodeURIComponent(state.selectedJobId)}/retry`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: "{}",
          });
          state.jobs.unshift(payload.job);
          state.selectedJobId = payload.job.job_id;
          renderActivity();
          await loadSelectedLog();
          showToast("Job retry started.", "success");
        } catch (error) {
          showToast(error.message, "error");
        }
        return;
      }
      const strategyButton = target.closest("[data-use-strategy]");
      if (strategyButton) {
        const strategy = strategyButton.dataset.useStrategy;
        openDesk("quick");
        const input = $(`[data-strategy-grid="quick"] [data-strategy="${CSS.escape(strategy)}"]`);
        if (input) {
          input.checked = true;
          input.closest(".strategy-option")?.classList.add("is-selected");
        }
        return;
      }
      const stop = target.closest("[data-cancel-job]");
      if (stop) {
        const id = stop.dataset.cancelJob;
        const job = state.jobs.find((item) => item.job_id === id);
        if (!job?.cancellable || pendingStops.has(id)) return;
        if (!window.confirm(`Stop ${job.label} (${id}) at its next safe checkpoint?`)) return;
        pendingStops.add(id);
        stop.disabled = true;
        try {
          const result = await api(`/api/jobs/${encodeURIComponent(id)}/cancel`, { method: "POST" });
          state.jobs = state.jobs.map((item) => item.job_id === id ? result.job : item);
        } catch (error) {
          showToast(error.message, "error");
        } finally {
          pendingStops.delete(id);
          renderActivity();
        }
        return;
      }
      const homeJob = target.closest("[data-home-job]");
      if (homeJob || target.closest("#homeJobs")) {
        if (homeJob) state.selectedJobId = homeJob.dataset.homeJob;
        renderActivity();
        openActivity(true);
        return;
      }
      if (target.closest("#toggleRunDetails, [data-close-run-details]")) {
        const details = $("#runDetails");
        details.hidden = !details.hidden;
        $("#toggleRunDetails").setAttribute("aria-expanded", String(!details.hidden));
        return;
      }
      if (target.closest("[data-close-trade]")) {
        state.selectedTradeId = null;
        panels.clearTrade();
        $("#tradeDetail").hidden = true;
        renderDerivedTradeInspector();
        return;
      }
      const favorite = target.closest("[data-favorite-run]");
      if (favorite) {
        event.preventDefault();
        const [source, id] = favorite.dataset.favoriteRun.split("|");
        const run = state.runs.find((item) => item.source === source && item.id === id);
        try {
          const payload = await api("/api/run-meta", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ source, id, changes: { favorite: !(run?.metadata?.favorite) } }),
          });
          if (run) run.metadata = payload.metadata;
          if (state.detail?.run?.source === source && state.detail.run.id === id) state.detail.run.metadata = payload.metadata;
          renderRuns();
        } catch (error) {
          showToast(error.message, "error");
        }
        return;
      }
      if (target.closest("#saveRunMetadata")) {
        try {
          await updateRunMetadata({
            tags: $("#runTagsInput").value.split(",").map((item) => item.trim()).filter(Boolean),
            notes: $("#runNotesInput").value,
          });
          showToast("Research notes saved separately from the result.", "success");
        } catch (error) {
          showToast(error.message, "error");
        }
        return;
      }
      if (target.closest("#archiveRun")) {
        const archived = !state.detail?.run?.metadata?.archived;
        try {
          await updateRunMetadata({ archived });
          $("#archiveRun").textContent = archived ? "Restore" : "Archive";
          showToast(archived ? "Run archived in the studio index; files were not moved." : "Run restored to the archive.", "success");
        } catch (error) {
          showToast(error.message, "error");
        }
        return;
      }
      const runItem = target.closest(".run-item, .recent-item");
      if (runItem) {
        await openRun(runItem.dataset.runSource, runItem.dataset.runId);
        return;
      }
      const marketSymbol = target.closest("[data-market-key]");
      if (marketSymbol) {
        const key = marketSymbol.dataset.marketKey;
        state.sectorFilter = null;
        await loadMarketSeries(key, state.marketRange);
        return;
      }
      const rangeButton = target.closest("[data-market-range]");
      if (rangeButton) {
        await loadMarketSeries(state.marketKey, rangeButton.dataset.marketRange);
        return;
      }
      const datasetFilter = target.closest("#datasetQualityFilter button");
      if (datasetFilter) {
        state.datasetFilter = datasetFilter.dataset.datasetFilter;
        $$("#datasetQualityFilter button").forEach((button) => button.classList.toggle("is-active", button === datasetFilter));
        renderDatasetExplorer();
        return;
      }
      const datasetOpen = target.closest("[data-open-dataset]");
      if (datasetOpen) {
        state.marketKey = datasetOpen.dataset.openDataset;
        state.marketRange = "all";
        state.sectorFilter = null;
        showWorkspace("market");
        return;
      }
      const sector = target.closest("[data-sector]");
      if (sector) {
        const value = sector.dataset.sector;
        state.sectorFilter = state.sectorFilter === value ? null : value;
        renderMarketWatchlist();
        if (state.sectorFilter) $(".watchlist-panel")?.scrollIntoView({ block: "nearest", behavior: "smooth" });
        return;
      }
      const sourceButton = target.closest("#sourceTabs button");
      if (sourceButton) {
        state.sourceFilter = sourceButton.dataset.source;
        $$("#sourceTabs button").forEach((button) => button.classList.toggle("is-active", button === sourceButton));
        renderRuns();
        return;
      }
      const strategyTypeButton = target.closest("#strategyTypeFilter button");
      if (strategyTypeButton) {
        state.strategyType = strategyTypeButton.dataset.strategyType;
        $$("#strategyTypeFilter button").forEach((button) => {
          button.classList.toggle("is-active", button === strategyTypeButton);
        });
        renderStrategyLibrary();
        return;
      }
      const symbol = target.closest("[data-pnl-symbol]");
      if (symbol) {
        $("#derivedTradeSearch").value = symbol.dataset.pnlSymbol;
        $("#derivedTradeSearch").dispatchEvent(new Event("input", {bubbles:true}));
        $('[data-derived-trade="all"]').click();
        $('[data-tab="trades"]').click();
        return;
      }
      const tabButton = target.closest("#dataTabs [data-tab]");
      if (tabButton) {
        panels.expand("Blotter");
        $$("#dataTabs button").forEach((button) => button.classList.toggle("is-active", button === tabButton));
        $$(".tab-pane").forEach((pane) => pane.classList.toggle("is-active", pane.id === `pane-${tabButton.dataset.tab}`));
        if (tabButton.dataset.tab === "analytics") renderAnalyticsCharts(state.analytics);
        return;
      }
      const derivedTrade = target.closest("[data-derived-trade-id]");
      if (derivedTrade) {
        showTradeDetail(Number(derivedTrade.dataset.derivedTradeId));
        return;
      }
      const tradeNav = target.closest("[data-trade-nav]");
      if (tradeNav) {
        const trades = state.analytics?.trades || [];
        const index = trades.findIndex((trade) => trade.trade_id === Number(state.selectedTradeId));
        const next = trades[index + Number(tradeNav.dataset.tradeNav)];
        if (next) showTradeDetail(next.trade_id);
        return;
      }
      const derivedFilter = target.closest("[data-derived-trade]");
      if (derivedFilter) {
        state.derivedTradeFilter = derivedFilter.dataset.derivedTrade;
        $$("[data-derived-trade]").forEach((button) => button.classList.toggle("is-active", button === derivedFilter));
        renderDerivedTradeInspector();
        return;
      }
      if (target.closest("#replayPlay")) {
        toggleReplay();
        return;
      }
      if (target.closest("#replayJumpStart")) { toggleReplay(false); setReplayIndex(0); return; }
      if (target.closest("#replayJumpEnd")) { toggleReplay(false); setReplayIndex((state.analytics?.replay?.timeline?.length || 1) - 1); return; }
      if (target.closest("#replayStepBack")) { toggleReplay(false); setReplayIndex(state.replayIndex - 1); return; }
      if (target.closest("#replayStepForward")) { toggleReplay(false); setReplayIndex(state.replayIndex + 1); return; }
      const fillsPageButton = target.closest("[data-fills-page]");
      if (fillsPageButton) {
        state.fillsPage += Number(fillsPageButton.dataset.fillsPage);
        renderTrades();
        return;
      }
      const sideButton = target.closest("#tradeSideFilter button");
      if (sideButton) {
        state.tradeSide = sideButton.dataset.side;
        state.fillsPage = 0;
        $$("#tradeSideFilter button").forEach((button) => button.classList.toggle("is-active", button === sideButton));
        renderTrades();
        return;
      }
      const leaderRow = target.closest(".leaderboard-row");
      if (leaderRow && leaderRow.dataset.clickable === "true") {
        await selectCandidate(leaderRow.dataset.candidate);
        $$("#dataTabs button").forEach((button) => button.classList.toggle("is-active", button.dataset.tab === "trades"));
        $$(".tab-pane").forEach((pane) => pane.classList.toggle("is-active", pane.id === "pane-trades"));
        if (window.matchMedia("(max-width: 900px)").matches) {
          $(".chart-panel").scrollIntoView({ behavior: "smooth", block: "start" });
        }
        return;
      }
      const copyButton = target.closest("[data-copy]");
      if (copyButton) {
        const source = copyButton.dataset.copy === "bestConfig" ? $("#bestConfigView").textContent : $("#runConfigView").textContent;
        try {
          await navigator.clipboard.writeText(source);
          showToast("Configuration copied.", "success");
        } catch {
          showToast("Clipboard access was unavailable.", "error");
        }
        return;
      }
      const cancel = target.closest("[data-desk-cancel], #deskCancel");
      if (cancel) {
        if (state.detail) showInspectorView();
        else showWorkspace("backtests");
        return;
      }
      const productAction = target.closest("[data-products]");
      if (productAction) {
        handleProductToolbar(productAction);
        return;
      }
      const jobItem = target.closest(".job-item");
      if (jobItem) {
        state.selectedJobId = jobItem.dataset.jobId;
        renderActivity();
        if ($("#logConsole").open) await loadSelectedLog();
        else $("#logConsole").open = true;
      }
    });

    document.addEventListener("change", (event) => {
      const target = event.target;
      if (target.matches("[data-library-select]")) {
        const key = target.dataset.librarySelect;
        if (!target.checked) librarySelected.delete(key);
        else if (librarySelected.size < 6) librarySelected.add(key);
        else {
          target.checked = false;
          showToast("Select up to six runs.", "error");
        }
        refreshCompareSelection();
        return;
      }
      if (target.id === "savedLayouts" || target.id === "themeFile") return;
      if (target.closest("#settingsForm")) {
        if (target.name === "theme") applyPalette(target.value);
        previewSettingsForm();
        return;
      }
      if (target.matches("[data-stock-universe]")) {
        const kind = target.dataset.stockUniverse;
        const universe = state.defaults.organization.universes[target.value];
        if (!universe?.available) return;
        const selected = new Set(universe.keys);
        $$(`[data-product-grid="${CSS.escape(kind)}"] [data-product]`).forEach(input => {
          input.checked = selected.has(input.dataset.product);
          input.closest(".product-option").classList.toggle("is-selected", input.checked);
        });
        updateProductCount(kind);
        renderQuickSummary();
        return;
      }
      if (target.matches("[data-product]")) {
        target.closest(".product-option")?.classList.toggle("is-selected", target.checked);
        const grid = target.closest("[data-product-grid]");
        if (grid) {
          $(`[data-stock-universe="${CSS.escape(grid.dataset.productGrid)}"]`).value = "";
          updateProductCount(grid.dataset.productGrid);
        }
        renderQuickSummary();
        return;
      }
      if (target.matches("[data-strategy]")) {
        target.closest(".strategy-option")?.classList.toggle("is-selected", target.checked);
        renderQuickSummary();
        return;
      }
      if (target.matches("[data-preset-select]")) {
        const form = target.closest("form");
        const preset = state.presets.find((item) => item.id === target.value);
        if (preset) {
          applyPresetToForm(form, preset.options || {});
          const name = $("[data-preset-name]", form);
          if (name) name.value = preset.name;
          showToast(`Loaded preset “${preset.name}”.`, "success");
        }
        return;
      }
      if (target.matches("[data-preset-file]")) {
        const file = target.files?.[0];
        if (!file) return;
        const form = target.closest("form");
        file.text().then((text) => {
          const imported = JSON.parse(text);
          const options = imported.options || imported;
          if (!options || typeof options !== "object") throw new Error("Preset file has no configuration object.");
          applyPresetToForm(form, options);
          showToast("Preset JSON imported.", "success");
        }).catch((error) => showToast(`Import failed: ${error.message}`, "error"));
        target.value = "";
        return;
      }
      if (target.matches("[data-compare-key]")) {
        toggleCompareSelection(target.dataset.compareKey, target.checked);
        return;
      }
      if (target.id === "marketSort") {
        state.marketSort = target.value;
        renderMarketWatchlist();
        return;
      }
      if (target.id === "runSort") {
        state.runSort = target.value;
        renderRuns();
        return;
      }
      if (target.id === "researchRunSelect") {
        loadResearchRun(target.value);
        return;
      }
      if (target.id === "replaySpeed" && state.replayRunning) {
        toggleReplay(false);
        toggleReplay(true);
        return;
      }
      if (target.matches("[data-score-preset]")) {
        const form = target.closest("form");
        const node = $("[data-score-description]", form);
        if (node) {
          const label = SCORE_OPTIONS.find(([value]) => value === target.value)?.[1];
          node.textContent = target.value === "config"
            ? scoreDescription()
            : label || target.value;
        }
        return;
      }
      if (target.matches("[data-search-confirm]")) {
        const button = target.closest("form")?.querySelector('button[type="submit"]');
        if (button) button.disabled = !target.checked;
        return;
      }
      if (target.closest("#deskForm")) renderQuickSummary();
      if (target.matches("#candidateSelect")) {
        selectCandidate(target.value);
      }
    });

    document.addEventListener("input", (event) => {
      const target = event.target;
      if (target.id === "runSearch") {
        state.runQuery = target.value;
        renderRuns();
        return;
      }
      if (target.id === "tradeSearch") {
        state.tradeQuery = target.value;
        state.fillsPage = 0;
        renderTrades();
        return;
      }
      if (target.id === "derivedTradeSearch") {
        state.derivedTradeQuery = target.value;
        renderDerivedTradeInspector();
        return;
      }
      if (target.id === "datasetSearch") {
        state.datasetQuery = target.value;
        renderDatasetExplorer();
        return;
      }
      if (target.id === "replaySlider") {
        toggleReplay(false);
        setReplayIndex(target.value);
        return;
      }
      if (target.closest("#deskForm") && !target.matches("[data-preset-file]")) {
        renderQuickSummary();
      }
      if (target.id === "marketStockSearch") {
        state.marketSearch = target.value;
        renderMarketWatchlist();
        return;
      }
      if (target.id === "compareSearch") {
        state.compareQuery = target.value;
        renderComparePicker();
        return;
      }
      if (target.id === "strategyLibrarySearch") {
        state.strategyQuery = target.value;
        renderStrategyLibrary();
        return;
      }
      if (target.closest("#notebookForm")) {
        const form = target.closest("#notebookForm");
        const data = new FormData(form);
        const preview = [
          data.get("question") && `## Question\n${data.get("question")}`,
          data.get("hypothesis") && `## Hypothesis\n${data.get("hypothesis")}`,
          data.get("observations") && `## Observations\n${data.get("observations")}`,
          data.get("conclusion") && `## Conclusion\n${data.get("conclusion")}`,
        ].filter(Boolean).join("\n\n");
        const host = $("#notebookPreview");
        if (host) {
          host.innerHTML = markdownPreview(preview)
            || '<span class="muted">Start typing to preview.</span>';
        }
        return;
      }
      if (target.id === "commandInput") {
        state.commandIndex = 0;
        renderCommandResults(target.value);
        return;
      }
      if (target.matches("[data-product-search]")) {
        const tools = target.closest("[data-product-tools]");
        const kind = tools?.dataset.productTools;
        const query = target.value.trim().toLowerCase();
        $$(`[data-product-grid="${CSS.escape(kind || "")}"] [data-product-option]`).forEach((option) => {
          option.classList.toggle("is-hidden", Boolean(query) && !option.dataset.search.includes(query));
        });
      }
    });

    document.addEventListener("submit", async (event) => {
      const collectionForm = event.target.closest("#collectionForm");
      if (collectionForm) {
        event.preventDefault();
        const data = new FormData(collectionForm);
        try {
          await api("/api/research/collection", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              name: data.get("name"),
              description: data.get("description"),
              tags: String(data.get("tags") || "")
                .split(",")
                .map((item) => item.trim())
                .filter(Boolean),
              run_keys: data.get("runKey") ? [data.get("runKey")] : [],
            }),
          });
          await reloadResearchStore();
          renderResearchExperiments();
          showToast("Experiment collection saved.", "success");
        } catch (error) {
          showToast(error.message, "error");
        }
        return;
      }
      const lineageForm = event.target.closest("#lineageForm");
      if (lineageForm) {
        event.preventDefault();
        const data = new FormData(lineageForm);
        try {
          await api("/api/research/lineage", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              parent: data.get("parent"),
              child: data.get("child"),
              relationship: data.get("relationship"),
              rationale: data.get("rationale"),
            }),
          });
          await reloadResearchStore();
          renderResearchExperiments();
          showToast("Experiment lineage linked.", "success");
        } catch (error) {
          showToast(error.message, "error");
        }
        return;
      }
      const notebookForm = event.target.closest("#notebookForm");
      if (notebookForm) {
        event.preventDefault();
        const data = new FormData(notebookForm);
        try {
          await api("/api/research/notebook", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              id: data.get("id") || undefined,
              title: data.get("title"),
              question: data.get("question"),
              hypothesis: data.get("hypothesis"),
              objective: data.get("objective"),
              observations: data.get("observations"),
              conclusion: data.get("conclusion"),
              run_keys: data.get("runKey") ? [data.get("runKey")] : [],
            }),
          });
          await reloadResearchStore();
          state.notebookEditingId = null;
          renderResearchNotebook({});
          showToast("Research note saved locally.", "success");
        } catch (error) {
          showToast(error.message, "error");
        }
        return;
      }
      const settingsForm = event.target.closest("#settingsForm");
      if (settingsForm) {
        event.preventDefault();
        const button = settingsForm.querySelector('button[type="submit"]');
        button.disabled = true;
        try {
          const payload = await api("/api/preferences", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ preferences: preferencesFromForm(settingsForm) }),
          });
          state.preferenceDefaults = payload.defaults || state.preferenceDefaults;
          applyPreferences(payload.preferences, true);
          state.settingsSnapshot = null;
          closeModal("settingsModal", false);
          showToast("Studio settings saved.", "success");
        } catch (error) {
          showToast(error.message, "error");
        } finally {
          button.disabled = false;
        }
        return;
      }
      const form = event.target.closest("#deskForm");
      if (!form) return;
      event.preventDefault();
      const button = form.querySelector('button[type="submit"]');
      await submitDesk(form, button);
    });

    document.addEventListener(
      "invalid",
      (event) => {
        const form = event.target.closest?.("#deskForm");
        if (!form || !event.target.validationMessage) return;
        const label =
          event.target.closest(".field")?.querySelector("span")?.textContent
          || event.target.dataset.engine
          || event.target.name
          || "field";
        showToast(`${label}: ${event.target.validationMessage}`, "error");
      },
      true,
    );

    $("#activityButton").addEventListener("click", () => setDrawer(!state.drawerOpen));
    $("#closeActivity").addEventListener("click", () => setDrawer(false));
    installThemes();
    $("#settingsSearch").addEventListener("input", (event) => {
      const query = event.target.value.trim().toLowerCase();
      $$("#appearanceSettings .setting-section").forEach((section) => {
        section.hidden = !section.textContent.toLowerCase().includes(query);
      });
      if (query) $(".settings-advanced").open = true;
    });
    $("#logConsole").addEventListener("toggle", () => { if ($("#logConsole").open) void loadSelectedLog(); });
    window.addEventListener("resize", () => {
      const output = $("#logOutput");
      if (logView?.following && output.clientHeight) output.scrollTop = output.scrollHeight;
    });
    $("#logLatest").addEventListener("click", () => {
      $("#logOutput").focus({ preventScroll: true });
      followLog();
    });
    const sidebarResizer = $("#sidebarResizer");
    let resizingSidebar = false;
    sidebarResizer?.addEventListener("pointerdown", (event) => {
      resizingSidebar = true;
      sidebarResizer.classList.add("is-dragging");
      sidebarResizer.setPointerCapture?.(event.pointerId);
      event.preventDefault();
    });
    document.addEventListener("pointermove", (event) => {
      if (!resizingSidebar) return;
      const width = Math.max(220, Math.min(380, event.clientX));
      document.documentElement.style.setProperty("--sidebar-width", `${width}px`);
      state.preferences.sidebar_width = width;
    });
    document.addEventListener("pointerup", async () => {
      if (!resizingSidebar) return;
      resizingSidebar = false;
      sidebarResizer?.classList.remove("is-dragging");
      try {
        const payload = await api("/api/preferences", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ preferences: state.preferences }),
        });
        applyPreferences(payload.preferences, true);
      } catch {
        applyPreferences(state.preferences, true);
      }
    });
    $("#refreshRuns").addEventListener("click", async () => {
      try {
        await loadRuns();
        showToast("Saved run archive refreshed.", "success");
      } catch (error) {
        showToast(error.message, "error");
      }
    });
    $("#replayThisRun").addEventListener("click", () => openDesk("replay"));
    $("#newForwardFromRun").addEventListener("click", () => {
      const detail = state.detail;
      showWorkspace("forward");
      $("#forwardCreatePanel").open = true;
      try { forwardWorkspace.fromRun(detail); }
      catch (error) { showToast(error.message, "error"); }
      $("#forwardCreatePanel").scrollIntoView({block:"start"});
      $("#forwardSource").focus({preventScroll:true});
    });
    $("#newQuickFromRun").addEventListener("click", () => {
      const detail = state.detail;
      openDesk("quick");
      try { editor.fromRun($("#deskForm"), detail); }
      catch (error) { showToast(error.message, "error"); }
    });
    window.addEventListener("hashchange", () => {
      const [view, subview = "", id = ""] = location.hash.slice(1).split("/");
      if (view === "run" && SOURCE_LABELS[subview] && id) {
        void openRun(subview, decodeURIComponent(id));
        return;
      }
      if (["quick", "replay", "search"].includes(view)) openDesk(view);
      else if (WORKSPACE_LABELS[view]) {
        if (
          view === "research"
          && [
            "robustness",
            "subperiods",
            "trades",
            "risk",
            "experiments",
            "notebook",
            "reproducibility",
          ].includes(subview)
        ) {
          state.researchTab = subview;
        }
        showWorkspace(view);
      }
      else showWorkspace(state.preferences.start_workspace);
    });
    document.addEventListener("keydown", (event) => {
      const commandModal = !$("#commandModal").hidden;
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        openCommandPalette();
        return;
      }
      if ((event.ctrlKey || event.metaKey) && event.key === ",") {
        event.preventDefault();
        openSettings();
        return;
      }
      if ((event.ctrlKey || event.metaKey) && !event.shiftKey) {
        const key = event.key.toLowerCase();
        if (key === "n") {
          event.preventDefault();
          openDesk("quick");
          return;
        }
        if (key === "1") {
          event.preventDefault();
          showWorkspace("home");
          return;
        }
        if (key === "2") {
          event.preventDefault();
          showWorkspace("backtests");
          return;
        }
        if (key === "3") {
          event.preventDefault();
          showWorkspace("research");
          return;
        }
        if (key === "s") {
          event.preventDefault();
          const notebook = $("#notebookForm");
          if (
            state.activeWorkspace === "research"
            && state.researchTab === "notebook"
            && notebook
            && document.activeElement?.closest("#notebookForm")
          ) {
            notebook.requestSubmit();
          } else {
            api("/api/preferences", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ preferences: state.preferences }),
            })
              .then((payload) => {
                applyPreferences(payload.preferences, true);
                showToast("Workspace settings saved.", "success");
              })
              .catch((error) => showToast(error.message, "error"));
          }
          return;
        }
      }
      if (commandModal && ["ArrowDown", "ArrowUp"].includes(event.key)) {
        event.preventDefault();
        const step = event.key === "ArrowDown" ? 1 : -1;
        state.commandIndex = Math.max(0, Math.min(state.commandItems.length - 1, state.commandIndex + step));
        renderCommandResults($("#commandInput").value);
        $(".command-result.is-active")?.scrollIntoView({ block: "nearest" });
        return;
      }
      if (commandModal && event.key === "Enter") {
        event.preventDefault();
        executeCommand(state.commandItems[state.commandIndex]);
        return;
      }
      if (event.key === "Escape") {
        const openModalNode = $$(".modal-layer").find((node) => !node.hidden);
        if (openModalNode) {
          closeModal(openModalNode.id);
          return;
        }
        if (state.drawerOpen) {
          setDrawer(false);
          return;
        }
      }
      if (event.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) {
        event.preventDefault();
        if (state.activeWorkspace === "backtests") $("#runSearch").focus();
        else openCommandPalette();
      }
    });
  }

  async function initialize() {
    bindEvents();
    installPanelCollapseButtons();
    updateClock();
    window.setInterval(updateClock, 1000);
    try {
      const [runs, products, strategies, defaults, jobs, savedPreferences, presetData, researchStore] = await Promise.all([
        api("/api/runs"),
        api("/api/products"),
        api("/api/strategies"),
        api("/api/defaults"),
        api("/api/jobs"),
        api("/api/preferences"),
        api("/api/presets"),
        api("/api/research-store"),
      ]);
      state.runs = runs.runs || [];
      state.products = products.products || [];
      state.strategies = strategies.strategies || [];
      state.defaults = defaults;
      editor.installSettings();
      state.jobs = jobs.jobs || [];
      state.preferenceDefaults = savedPreferences.defaults || { ...DEFAULT_PREFERENCES };
      state.presets = presetData.presets || [];
      state.researchStore = researchStore;
      try {
        const savedLayouts = JSON.parse(localStorage.getItem("quantStudioLayouts") || "[]");
        state.savedLayouts = Array.isArray(savedLayouts) ? savedLayouts : [];
      } catch {
        state.savedLayouts = [];
      }
      state.jobs.forEach((job) => state.knownJobStates.set(job.job_id, job.status));
      let appearance = savedPreferences.preferences || state.preferenceDefaults;
      if (appearance.style_version < 3) {
        if (!state.savedLayouts.some(t => t.id === "before-oled")) {
          state.savedLayouts.push({id:"before-oled", name:"Before OLED", preferences:appearance});
          persistSavedLayouts();
        }
        appearance = {...appearance, style_version:3, theme:"oled", workspace_backdrop:"solid"};
        for (const key of ["background","surface","selection_color","border_color","text_color",
          "accent_color","grid_color","chart_background","profit_color","loss_color"]) {
          appearance[key] = state.preferenceDefaults[key];
        }
      }
      applyPreferences(appearance, true);
      state.marketRange = state.preferences.default_timeframe || "6m";
      const [requestedView, requestedHashTab = "", requestedRun = ""] = location.hash.slice(1).split("/");
      if (
        requestedView === "research"
        && [
          "robustness",
          "subperiods",
          "trades",
          "risk",
          "experiments",
          "notebook",
          "reproducibility",
        ].includes(requestedHashTab)
      ) {
        state.researchTab = requestedHashTab;
      }
      renderRuns();
      renderActivity();
      renderHomeDashboard();
      renderComparePicker();
      renderStrategyLibrary();
      if (requestedView === "run" && SOURCE_LABELS[requestedHashTab] && requestedRun) {
        await openRun(requestedHashTab, decodeURIComponent(requestedRun));
      } else if (["quick", "replay", "search"].includes(requestedView)) {
        openDesk(requestedView);
      } else {
        const initialWorkspace = WORKSPACE_LABELS[requestedView]
          ? requestedView
          : state.preferences.start_workspace;
        showWorkspace(initialWorkspace);

        if (requestedView === "settings") openSettings();
        if (requestedView === "guide") openModal("helpModal");
        if (requestedView === "commands") openCommandPalette();
      }
      const requestedTab = requestedHashTab || new URLSearchParams(location.search).get("tab");
      if (
        requestedTab
        && state.detail
        && ["trades", "fills", "analytics", "optimization", "leaderboard", "configuration", "files"].includes(requestedTab)
      ) {
        window.setTimeout(() => {
          $(`#dataTabs [data-tab="${requestedTab}"]`)?.click();
        }, 50);
      }
      const active = state.jobs.find((job) => activeJob(job));
      if (active) {
        state.selectedJobId = active.job_id;
        renderActivity();
      }
      window.setInterval(refreshJobs, 2400);
    } catch (error) {
      setConnection(false);
      $("#runList").innerHTML = `<div class="no-results">${escapeHtml(error.message)}</div>`;
      showToast(error.message, "error");
    }
  }

  initialize();
})();
