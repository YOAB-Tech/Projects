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
    tradeQuery: "",
    tradeSide: "all",
    jobs: [],
    selectedJobId: null,
    drawerOpen: false,
    knownJobStates: new Map(),
    charts: [],
    observers: [],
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

  function formatNumber(value, digits = 2) {
    const number = finiteNumber(value);
    if (number === null) return "—";
    return new Intl.NumberFormat("en-US", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }).format(number);
  }

  function formatInteger(value) {
    const number = finiteNumber(value);
    if (number === null) return "—";
    return new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(number);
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
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "CNY",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(number);
  }

  function formatDate(value, includeTime = false) {
    if (!value) return "—";
    const date = new Date(String(value).replace(" ", "T"));
    if (Number.isNaN(date.getTime())) return String(value);
    return new Intl.DateTimeFormat("en-GB", {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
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
      throw new Error(payload?.error || `Request failed (${response.status})`);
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

  function showInspectorView() {
    state.view = "inspector";
    setActiveNav("inspector");
    if (location.hash) {
      history.replaceState(null, "", location.pathname + location.search);
    }
    $("#formView").hidden = true;
    if (state.detail) {
      $("#inspector").hidden = false;
      $("#emptyState").hidden = true;
    } else {
      $("#inspector").hidden = true;
      $("#emptyState").hidden = false;
    }
  }

  function renderRuns() {
    const query = state.runQuery.trim().toLowerCase();
    const runs = state.runs.filter((run) => {
      if (state.sourceFilter !== "all" && run.source !== state.sourceFilter) return false;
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

    $("#runCount").textContent = String(state.runs.length);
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
      return `
        <button class="run-item${active ? " is-active" : ""}" type="button"
          data-run-source="${escapeAttr(run.source)}" data-run-id="${escapeAttr(run.id)}">
          <div class="run-item-top">
            <span class="run-item-source">${escapeHtml(SOURCE_LABELS[run.source] || run.source)} · ${escapeHtml(run.kind || "")}</span>
            <span class="status-dot ${escapeAttr(status)}">${escapeHtml(statusLabel(status))}</span>
          </div>
          <h3>${escapeHtml(run.id)}</h3>
          <div class="run-item-meta">
            <span>${escapeHtml(run.best_strategy || run.kind || "Backtest")}</span>
            <span>${escapeHtml(formatDate(run.created_at))}</span>
          </div>
          <div class="run-item-metrics">
            <div class="run-metric">
              <span>Score</span>
              <b>${run.best_score == null ? "—" : escapeHtml(formatNumber(run.best_score, 3))}</b>
            </div>
            <div class="run-metric">
              <span>Total return</span>
              <b class="${tone(run.best_total_return)}">${escapeHtml(formatPct(run.best_total_return, 2, true))}</b>
            </div>
          </div>
        </button>`;
    }).join("");
  }

  async function loadRuns(selectNewest = false) {
    const payload = await api("/api/runs");
    state.runs = payload.runs || [];
    renderRuns();
    if (selectNewest && !state.selectedRun && state.runs.length) {
      await openRun(state.runs[0].source, state.runs[0].id);
    }
  }

  function candidateForRow(source, row) {
    if (!row) return null;
    if (source === "search") return row.run ?? null;
    if (source === "replay") return row.custom_rank ?? row.rank ?? null;
    return null;
  }

  async function openRun(source, runId) {
    showInspectorView();
    $("#emptyState").hidden = true;
    state.selectedRun = { source, id: runId };
    state.candidate = null;
    renderRuns();
    $("#runTitle").textContent = "Loading run…";
    $("#runSubtitle").textContent = "Reading saved metrics and curve.";
    $("#inspector").hidden = false;
    try {
      const detail = await api(`/api/runs/${encodeURIComponent(source)}/${encodeURIComponent(runId)}`);
      if (!state.selectedRun || state.selectedRun.source !== source || state.selectedRun.id !== runId) return;
      state.detail = detail;
      state.candidate = null;
      const actualSource = detail.run?.source || source;
      const candidate = actualSource === "search"
        ? (detail.best_strategy?.record?.run ?? candidateForRow(source, detail.leaderboard?.rows?.[0]))
        : null;
      // Use the guaranteed best curve by default. A candidate is selected only
      // when the saved curve selector is changed.
      const candidateQuery = "";
      const [equity, operations] = await Promise.all([
        api(`/api/runs/${encodeURIComponent(actualSource)}/${encodeURIComponent(runId)}/equity${candidateQuery}`)
          .catch(() => ({ dates: [], points: [] })),
        api(`/api/runs/${encodeURIComponent(actualSource)}/${encodeURIComponent(runId)}/operations${candidateQuery}`)
          .catch(() => []),
      ]);
      state.equity = equity;
      state.operations = Array.isArray(operations) ? operations : [];
      renderInspector();
    } catch (error) {
      $("#inspector").hidden = true;
      $("#emptyState").hidden = false;
      showToast(error.message, "error");
    }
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
    $("#runTitle").textContent = strategyName;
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
    renderLeaderboard(detail);
    renderConfiguration(detail);
    renderFiles(detail);
    renderDossier(detail, metrics, strategyName);
    renderEquityCharts(state.equity);
    $("#tradeCount").textContent = String(state.operations.length);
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
      {
        label: "Win-day rate",
        value: formatPct(metrics.win_day_rate, 1),
        sub: `PF ${formatNumber(metrics.profit_factor, 2)}`,
        cls: "",
      },
      {
        label: "Executions",
        value: formatInteger(metrics.operations ?? state.operations.length),
        sub: `${formatInteger(metrics.buys)} buys / ${formatInteger(metrics.sells)} sells`,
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
    const options = ['<option value="">Saved best curve</option>'];
    rows.slice(0, 80).forEach((row, index) => {
      const candidate = candidateForRow(source, row);
      if (candidate == null) return;
      const score = row.score == null ? "—" : formatNumber(row.score, 3);
      const label = source === "search"
        ? `#${formatInteger(row.run)} · ${row.strategy || "candidate"} · ${score}`
        : `rank ${row.custom_rank || index + 1} · source #${row.source_run ?? "—"} · ${score}`;
      options.push(`<option value="${escapeAttr(candidate)}">${escapeHtml(label)}</option>`);
    });
    select.innerHTML = options.join("");
    select.value = state.candidate == null ? "" : String(state.candidate);
    control.hidden = false;
  }

  async function selectCandidate(candidate) {
    if (!state.detail) return;
    const source = state.detail.run.source;
    const runId = state.detail.run.id;
    state.candidate = candidate === "" ? null : Number(candidate);
    try {
      const query = state.candidate == null ? "" : `?candidate=${encodeURIComponent(state.candidate)}`;
      const [equity, operations] = await Promise.all([
        api(`/api/runs/${encodeURIComponent(source)}/${encodeURIComponent(runId)}/equity${query}`),
        api(`/api/runs/${encodeURIComponent(source)}/${encodeURIComponent(runId)}/operations${query}`),
      ]);
      state.equity = equity;
      state.operations = Array.isArray(operations) ? operations : [];
      renderTrades();
      renderEquityCharts(equity);
      renderLeaderboard(state.detail);
      $("#tradeCount").textContent = String(state.operations.length);
    } catch (error) {
      showToast(error.message, "error");
    }
  }

  function disposeCharts() {
    state.observers.forEach((observer) => observer.disconnect());
    state.charts.forEach((chart) => {
      try { chart.remove(); } catch { /* already removed */ }
    });
    state.observers = [];
    state.charts = [];
  }

  function chartOptions(container, showTime) {
    return {
      width: Math.max(100, container.clientWidth),
      height: Math.max(40, container.clientHeight),
      layout: {
        background: { color: "#0a1018" },
        textColor: "#5e7287",
        fontFamily: '"Cascadia Mono", Consolas, monospace',
        fontSize: 9,
      },
      grid: {
        vertLines: { color: "rgba(34, 51, 69, .34)" },
        horzLines: { color: "rgba(34, 51, 69, .42)" },
      },
      crosshair: {
        mode: 1,
        vertLine: { color: "#41576c", width: 1, style: 3, labelBackgroundColor: "#26394b" },
        horzLine: { color: "#41576c", width: 1, style: 3, labelBackgroundColor: "#26394b" },
      },
      rightPriceScale: {
        borderColor: "#1b2837",
        scaleMargins: { top: 0.12, bottom: 0.1 },
      },
      timeScale: {
        borderColor: "#1b2837",
        visible: showTime,
        timeVisible: false,
        rightOffset: 2,
        minBarSpacing: 2,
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
      const equitySeries = equityChart.addAreaSeries({
        lineColor: "#43c6dc",
        lineWidth: 2,
        topColor: "rgba(67, 198, 220, .18)",
        bottomColor: "rgba(67, 198, 220, .008)",
        priceLineVisible: false,
        lastValueVisible: true,
        crosshairMarkerVisible: true,
        crosshairMarkerRadius: 3,
        priceFormat: { type: "price", precision: 2, minMove: 0.01 },
      });
      const drawdownSeries = drawdownChart.addAreaSeries({
        lineColor: "#f16f67",
        lineWidth: 1,
        topColor: "rgba(241, 111, 103, .015)",
        bottomColor: "rgba(241, 111, 103, .24)",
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

      if (window.ResizeObserver) {
        const resize = () => {
          equityChart.applyOptions({ width: Math.max(100, equityElement.clientWidth) });
          drawdownChart.applyOptions({ width: Math.max(100, drawdownElement.clientWidth) });
        };
        const observer = new ResizeObserver(resize);
        observer.observe(equityElement);
        state.observers.push(observer);
      }
    } catch (error) {
      equityElement.innerHTML = `<div class="chart-empty">${escapeHtml(error.message)}</div>`;
    }
  }

  function renderTrades() {
    const query = state.tradeQuery.trim().toLowerCase();
    const rows = state.operations.filter((row) => {
      if (state.tradeSide === "buy" && !row.buy) return false;
      if (state.tradeSide === "sell" && row.buy) return false;
      return !query || String(row.name || "").toLowerCase().includes(query);
    });
    const body = $("#tradesTable tbody");
    body.innerHTML = rows.map((row) => `
      <tr>
        <td>${escapeHtml(row.date || "—")}</td>
        <td><span class="${row.buy ? "side-buy" : "side-sell"}">${row.buy ? "BUY" : "SELL"}</span></td>
        <td>${escapeHtml(String(row.name || "—").toUpperCase())}</td>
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
      const selected = state.candidate != null && String(candidate) === String(state.candidate);
      const clickable = detail.run.source === "search" || detail.run.source === "replay";
      return `<tr class="leaderboard-row${selected ? " is-selected" : ""}" data-candidate="${escapeAttr(candidate ?? "")}" data-clickable="${clickable && candidate != null}">
        ${columns.map((column) => {
          const extra = column.key === "error"
            ? " secondary"
            : numeric.has(column.key) ? " num" : "";
          return `<td class="${extra.trim()}">${leaderboardCell(column.key, row[column.key])}</td>`;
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
    ];
    $("#dossierFacts").innerHTML = facts.map(([label, value]) => `
      <div><dt>${escapeHtml(label)}</dt><dd title="${escapeAttr(value)}">${escapeHtml(value)}</dd></div>`).join("");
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
  }

  function scoreOptions(selected = "config") {
    return SCORE_OPTIONS.map(([value, label]) => `
      <option value="${escapeAttr(value)}"${value === selected ? " selected" : ""}>${escapeHtml(label)}</option>`).join("");
  }

  function scoreDescription() {
    return state.defaults?.score_description || "Calculated by SCORE_FUNCTION in config.py.";
  }

  function productSelector(kind, selectedAll = true) {
    const selected = new Set(selectedAll ? state.products.map((item) => item.key) : []);
    return `
      <div class="product-toolbar" data-product-tools="${escapeAttr(kind)}">
        <label class="mini-search">
          <svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5"/><path d="m13 13 4 4"/></svg>
          <input type="search" data-product-search placeholder="Filter name, symbol or industry">
        </label>
        <button class="small-button" type="button" data-products="all">Select all</button>
        <button class="small-button" type="button" data-products="none">Clear</button>
        <span class="selection-count" data-selection-count>${selected.size} / ${state.products.length} selected</span>
      </div>
      <div class="product-grid" data-product-grid="${escapeAttr(kind)}">
        ${state.products.map((item) => `
          <label class="product-option${selected.has(item.key) ? " is-selected" : ""}"
            data-product-option data-search="${escapeAttr(`${item.key} ${item.name} ${item.theme} ${item.ticker}`.toLowerCase())}">
            <input type="checkbox" data-product="${escapeAttr(item.key)}"${selected.has(item.key) ? " checked" : ""}>
            <span class="product-code">${escapeHtml(item.key)}</span>
            <span class="product-label">
              <b>${escapeHtml(item.name)}</b>
              <small>${escapeHtml(item.theme)} · ${escapeHtml(item.ticker)}</small>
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
          <input data-engine="cash" type="number" min="1" step="1000" value="${escapeAttr(cash)}">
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
          <span>Refresh market data from the configured source before running <small>— normally leave off to use stocks.db.</small></span>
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

  function scoringPanel(kind, withAdvanced = false) {
    return `
      <div class="field wide">
        <label for="${escapeAttr(kind)}-score" class="field-label">Score preset</label>
        <select id="${escapeAttr(kind)}-score" data-score-preset>${scoreOptions("config")}</select>
        <div class="score-description" data-score-description>${escapeHtml(scoreDescription())}</div>
      </div>
      ${withAdvanced ? `
        <div class="advanced-block">
          <div class="field">
            <span>Optional strategy parameter overrides (JSON)</span>
            <textarea data-advanced-json spellcheck="false" placeholder='{"macdstrategy":{"sizerparameter":{"buy_parameter":0.3}}}'></textarea>
            <small>Only active strategies and existing parameter keys are accepted. Empty uses each strategy class default.</small>
          </div>
        </div>` : ""}
      <div class="notice" style="margin-top:12px;margin-bottom:0">
        <strong>${escapeHtml(kind === "replay" ? "Scoring only affects replay ranking." : "Scoring becomes the selection metric.")}</strong>
        The saved <code>config.py</code> score remains the default. No Python expression is entered or evaluated by the browser.
      </div>`;
  }

  function completedSearchRuns() {
    return state.runs.filter((run) => run.source === "search" && (run.has_leaderboard || run.status === "completed"));
  }

  function renderDesk(kind) {
    state.view = kind;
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
        title: "Quick backtest desk",
        subtitle: "Run one explicit strategy configuration against a selected product universe and execution model.",
      },
      replay: {
        eyebrow: "SAVED CONFIGURATION REPLAY",
        title: "Top-N replay desk",
        subtitle: "Re-test saved high-scoring search configurations under new products, dates, costs or a different score.",
      },
      search: {
        eyebrow: "TWO-STAGE SEARCH",
        title: "Strategy search desk",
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
          <div class="desk-grid">
            <div class="desk-column">
              <section class="form-panel">
                <div class="form-panel-head">
                  <div><span class="eyebrow">UNIVERSE</span><h2>Products</h2></div>
                  <p>Price cache: stocks.db</p>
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
                <div class="form-panel-body"><div class="field-grid">${scoringPanel("quick", true)}</div></div>
              </section>
              <div class="form-actions">
                <p>A quick test saves to <code>backtest_results/studio_runs</code> and takes roughly one backtest after the shared data preparation.</p>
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
                    <label class="field wide" style="grid-column:span 2">
                      <span>Stage 1 configuration mode</span>
                      <span class="check-field">
                        <input data-search="stage1_defaults" type="checkbox"${state.defaults?.stage1_use_default_configurations ? " checked" : ""}>
                        <span>Use strategy class defaults for each subset once</span>
                      </span>
                    </label>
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
      let advanced = {};
      const raw = $("[data-advanced-json]", form)?.value.trim();
      if (raw) {
        try {
          advanced = JSON.parse(raw);
        } catch {
          throw new Error("The optional strategy parameters are not valid JSON.");
        }
      }
      return {
        products: selectedProducts(kind),
        strategies: selectedStrategies(kind),
        engine: collectEngine(form),
        score_preset: collectScore(form),
        strategy_parameters: advanced,
      };
    }
    if (kind === "replay") {
      const source = $("[data-replay-source]", form)?.value;
      if (!source) throw new Error("Select a completed source search.");
      return {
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
      confirmed,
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
      const payload = await api(`/api/jobs/${kind}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ options }),
      });
      state.jobs.unshift(payload.job);
      state.selectedJobId = payload.job.job_id;
      openActivity(true);
      renderActivity();
      await loadSelectedLog();
      showToast(`${payload.job.label} started.`, "success");
      await refreshJobs();
    } catch (error) {
      showToast(error.message, "error");
      submitButton.disabled = false;
      submitButton.textContent = originalText;
    }
  }

  function updateProductCount(kind) {
    const root = $(`[data-product-tools="${CSS.escape(kind)}"]`);
    if (!root) return;
    const count = selectedProducts(kind).length;
    $("[data-selection-count]", root).textContent = `${count} / ${state.products.length} selected`;
  }

  function handleProductToolbar(target) {
    const tools = target.closest("[data-product-tools]");
    if (!tools) return;
    const kind = tools.dataset.productTools;
    if (target.matches("[data-products]")) {
      const select = target.dataset.products === "all";
      $$(`[data-product-grid="${CSS.escape(kind)}"] input[data-product]`).forEach((input) => {
        input.checked = select;
        input.closest(".product-option")?.classList.toggle("is-selected", select);
      });
      updateProductCount(kind);
    }
  }

  function setDrawer(open) {
    state.drawerOpen = Boolean(open);
    const drawer = $("#activityDrawer");
    drawer.classList.toggle("is-open", state.drawerOpen);
    drawer.setAttribute("aria-hidden", String(!state.drawerOpen));
    $("#activityButton").setAttribute("aria-expanded", String(state.drawerOpen));
    if (state.drawerOpen) loadSelectedLog();
  }

  function openActivity(force = false) {
    if (force || !state.drawerOpen) setDrawer(true);
  }

  function jobElapsed(job) {
    if (isNumber(job.elapsed_seconds)) return `${job.elapsed_seconds.toFixed(1)} s`;
    const started = job.started_at || job.created_at;
    const date = started ? new Date(started) : null;
    if (!date || Number.isNaN(date.getTime())) return "";
    if (!["running", "queued"].includes(job.status)) return "";
    return `${Math.max(0, Math.round((Date.now() - date.getTime()) / 1000))} s elapsed`;
  }

  function renderActivity() {
    const list = $("#activityList");
    const active = state.jobs.filter((job) => ["queued", "running"].includes(job.status)).length;
    const badge = $("#activeJobCount");
    badge.hidden = active === 0;
    badge.textContent = String(active);
    if (!state.jobs.length) {
      list.innerHTML = '<div class="activity-empty">No studio jobs yet. Configure a backtest from one of the desks above.</div>';
      renderLogEmpty();
      return;
    }
    if (!state.selectedJobId || !state.jobs.some((job) => job.job_id === state.selectedJobId)) {
      state.selectedJobId = state.jobs[0].job_id;
    }
    list.innerHTML = state.jobs.map((job) => `
      <button class="job-item${job.job_id === state.selectedJobId ? " is-selected" : ""}" type="button" data-job-id="${escapeAttr(job.job_id)}">
        <div class="job-item-top">
          <span class="job-kind">${escapeHtml(job.label || job.kind)}</span>
          <span class="job-state ${escapeAttr(job.status)}">${escapeHtml(job.status)}</span>
        </div>
        <div class="job-item-meta">${escapeHtml(job.job_id)} · ${escapeHtml(jobElapsed(job))}${job.run_id ? ` · run ${escapeHtml(job.run_id)}` : ""}</div>
      </button>`).join("");
  }

  function renderLogEmpty() {
    $("#logJobLabel").textContent = "No job selected";
    $("#logStatus").textContent = "";
    $("#logStage").textContent = "No active stage";
    $("#logOutput").textContent = "";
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

  async function loadSelectedLog() {
    const job = state.jobs.find((item) => item.job_id === state.selectedJobId);
    if (!job) {
      renderLogEmpty();
      return;
    }
    $("#logJobLabel").textContent = `${job.label || job.kind} · ${job.job_id}`;
    $("#logStatus").textContent = job.status;
    try {
      const payload = await api(`/api/jobs/${encodeURIComponent(job.job_id)}/log`);
      const latest = payload.job || job;
      $("#logStatus").textContent = latest.status;
      $("#logStage").textContent = latest.error || extractStage(payload.log);
      const output = $("#logOutput");
      const atBottom = output.scrollHeight - output.scrollTop - output.clientHeight < 35;
      output.textContent = payload.log || (
        latest.status === "queued"
          ? "The worker is queued."
          : "The worker has not written output yet."
      );
      if (atBottom || ["queued", "running"].includes(latest.status)) {
        output.scrollTop = output.scrollHeight;
      }
    } catch (error) {
      $("#logStatus").textContent = "unavailable";
      $("#logOutput").textContent = error.message;
    }
  }

  async function refreshJobs() {
    try {
      const payload = await api("/api/jobs");
      const previous = state.knownJobStates;
      let completedNew = false;
      (payload.jobs || []).forEach((job) => {
        const old = previous.get(job.job_id);
        if (old && old !== job.status) {
          if (job.status === "completed") {
            showToast(`${job.label} completed${job.run_id ? ` · ${job.run_id}` : ""}.`, "success");
            completedNew = true;
          } else if (job.status === "failed") {
            showToast(`${job.label} failed: ${job.error || "check Activity log"}`, "error");
          }
        }
        previous.set(job.job_id, job.status);
      });
      state.jobs = payload.jobs || [];
      renderActivity();
      if (state.drawerOpen) await loadSelectedLog();
      if (completedNew) {
        await loadRuns();
        if (state.view !== "inspector") showInspectorView();
      }
    } catch {
      // The connection indicator already reports server failures.
    }
  }

  function bindEvents() {
    document.addEventListener("click", async (event) => {
      const target = event.target;
      const nav = target.closest("[data-nav]");
      if (nav) {
        if (nav.dataset.nav === "inspector") showInspectorView();
        else openDesk(nav.dataset.nav);
        return;
      }
      const runItem = target.closest(".run-item");
      if (runItem) {
        await openRun(runItem.dataset.runSource, runItem.dataset.runId);
        return;
      }
      const sourceButton = target.closest("#sourceTabs button");
      if (sourceButton) {
        state.sourceFilter = sourceButton.dataset.source;
        $$("#sourceTabs button").forEach((button) => button.classList.toggle("is-active", button === sourceButton));
        renderRuns();
        return;
      }
      const tabButton = target.closest("#dataTabs button");
      if (tabButton) {
        $$("#dataTabs button").forEach((button) => button.classList.toggle("is-active", button === tabButton));
        $$(".tab-pane").forEach((pane) => pane.classList.toggle("is-active", pane.id === `pane-${tabButton.dataset.tab}`));
        return;
      }
      const sideButton = target.closest("#tradeSideFilter button");
      if (sideButton) {
        state.tradeSide = sideButton.dataset.side;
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
        showInspectorView();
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
        await loadSelectedLog();
        return;
      }
    });

    document.addEventListener("change", (event) => {
      const target = event.target;
      if (target.matches("[data-product]")) {
        target.closest(".product-option")?.classList.toggle("is-selected", target.checked);
        const tools = target.closest(".form-panel-body")?.querySelector("[data-product-tools]");
        if (tools) updateProductCount(tools.dataset.productTools);
        return;
      }
      if (target.matches("[data-strategy]")) {
        target.closest(".strategy-option")?.classList.toggle("is-selected", target.checked);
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
        renderTrades();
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
      const form = event.target.closest("#deskForm");
      if (!form) return;
      event.preventDefault();
      const button = form.querySelector('button[type="submit"]');
      await submitDesk(form, button);
    });

    $("#activityButton").addEventListener("click", () => setDrawer(!state.drawerOpen));
    $("#closeActivity").addEventListener("click", () => setDrawer(false));
    $("#refreshRuns").addEventListener("click", async () => {
      try {
        await loadRuns();
        showToast("Saved run archive refreshed.", "success");
      } catch (error) {
        showToast(error.message, "error");
      }
    });
    $("#replayThisRun").addEventListener("click", () => openDesk("replay"));
    $("#newQuickFromRun").addEventListener("click", () => openDesk("quick"));
    window.addEventListener("hashchange", () => {
      const view = location.hash.slice(1);
      if (["quick", "replay", "search"].includes(view)) openDesk(view);
      else showInspectorView();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) {
        event.preventDefault();
        $("#runSearch").focus();
      }
      if (event.key === "Escape" && state.drawerOpen) setDrawer(false);
    });
  }

  async function initialize() {
    bindEvents();
    updateClock();
    window.setInterval(updateClock, 1000);
    try {
      const [runs, products, strategies, defaults, jobs] = await Promise.all([
        api("/api/runs"),
        api("/api/products"),
        api("/api/strategies"),
        api("/api/defaults"),
        api("/api/jobs"),
      ]);
      state.runs = runs.runs || [];
      state.products = products.products || [];
      state.strategies = strategies.strategies || [];
      state.defaults = defaults;
      state.jobs = jobs.jobs || [];
      state.jobs.forEach((job) => state.knownJobStates.set(job.job_id, job.status));
      const requestedView = location.hash.slice(1);
      renderRuns();
      renderActivity();
      if (state.runs.length) {
        await openRun(state.runs[0].source, state.runs[0].id);
      } else {
        $("#emptyState").hidden = false;
      }
      if (["quick", "replay", "search"].includes(requestedView)) {
        openDesk(requestedView);
      }
      const active = state.jobs.find((job) => ["queued", "running"].includes(job.status));
      if (active) {
        state.selectedJobId = active.job_id;
        renderActivity();
        openActivity(true);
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
