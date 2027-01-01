import * as ui from '../ui';
import {SOURCE_LABELS} from '../api/contracts';
import {WORKSPACE_LABELS,parseHash,navigate} from './router';
import {finiteNumber,formatPct,tone,dateFormatter} from '../shared/format';
import {request} from '../api/client';
import {getRuns,getInspection,inspectionPath} from '../api/queries';
import {createStudioLifecycle} from './StudioLifecycle';

// Native control adapters for the React shell and typed workspace controllers.
// All state is scoped to one application lifetime; no window globals.
export function startStudioRuntime() {
  const life=createStudioLifecycle();
  ui.mountStudioShell();

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const createIcon = name=>{const svg=document.createElementNS("http://www.w3.org/2000/svg","svg"),use=document.createElementNS("http://www.w3.org/2000/svg","use");svg.setAttribute("class","icon");svg.setAttribute("viewBox","0 0 20 20");svg.setAttribute("aria-hidden","true");use.setAttribute("href","#i-"+name);svg.append(use);return svg;};

  const SCORE_OPTIONS = [
    ["config", "Current config.py score"],
    ["total_return", "Total return"],
    ["sharpe", "Sharpe ratio"],
    ["sortino", "Sortino ratio"],
    ["calmar", "Calmar ratio"],
    ["return_drawdown", "Return - 0.5 × abs(max drawdown)"],
    ["profit_drawdown", "Profit rate - 3 × abs(max drawdown)"],
  ];

  const DEFAULT_PREFERENCES=ui.defaultPreferences();

  const state = {
    runs: [],
    products: [],
    strategies: [],
    defaults: null,
    selectedRun: null,
    detail: null,
    equity: null,
    operations: [],
    runStocks: new Map(),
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
    preferences: { ...DEFAULT_PREFERENCES },
    preferenceDefaults: { ...DEFAULT_PREFERENCES },
    settingsSnapshot: null,
    activeWorkspace: "home",
    strategyQuery: "",
    strategyType: "all",
    commandItems: [],
    commandIndex: 0,
    analytics: null,
    selectedTradeId: null,
    derivedTradeQuery: "",
    derivedTradeFilter: "all",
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

  const {numberValue,cssColor,seriesColor,strategyColor}=ui;
  const {formatNumber,formatInteger,formatMoney,formatDate}=ui.createStudioFormats(()=>state.preferences);
  const chartOptions=ui.createStudioChartOptions(()=>state.preferences);

  function showToast(message, type = "") { ui.pushToast($("#toastRegion"), String(message), type); }

  async function connected(promise) {
    try {
      const data = await promise;
      setConnection(true);
      return data;
    } catch (error) {
      if (error.status === 0) setConnection(false);
      throw error;
    }
  }

  function api(path, options) {
    return connected(request(path, options));
  }

  function setConnection(online) {
    const node = $("#connectionState");
    node.classList.toggle("is-online", online);
    node.classList.toggle("is-offline", !online);
    $("span", node).textContent = online ? "Local · online" : "Server offline";
  }

  function setActiveNav(view) {
    $$(".nav-item").forEach((button) => {
      button.classList.toggle("is-active", button.dataset.nav === view);
    });
  }

  const {validJobs,activeJob}=ui;
  const executionSettings = ui.createExecutionSettings(api, settings => {
    if (state.defaults) Object.assign(state.defaults, settings);
    const curves = $("#deskForm [data-search=saved_equities]");
    if (curves && !curves.dataset.override) {
      curves.value = curves.defaultValue = settings.saved_equity_count;
    }
  });

  function showInspectorView() {
    document.body.dataset.backtestView = "analysis";
    state.view = "inspector";
    showWorkspace("backtests", { preserveLab: true });
    setActiveNav("inspector");
    const run = state.selectedRun;
    navigate(run ? {view:"run", source:run.source, id:run.id} : {view:"backtests"}, {replace:true});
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

  const lookupOrigin = ui.createOriginLookup(api);
  const savedOrigins = new Map();

  function originFor(run) {
    return run.configuration_origin || savedOrigins.get(run.id);
  }

  function originLabel(origin) {
    if (!origin) return "Legacy test · No verified source";
    if (origin.type === "match") {
      const count = origin.retained + origin.omitted.length;
      return `Possible source · SEARCH ${origin.id} · #${origin.candidate} · ${origin.retained}/${count} strategies match`;
    }
    if (origin.type === "manual") return "Manual setup";
    if (origin.type === "preset") return "Preset · " + origin.name;
    if (origin.type === "import") return "Imported · " + origin.name;
    const candidate = origin.candidate == null ? "" : origin.source === "replay"
      ? " · rank " + origin.candidate + (origin.source_run == null ? "" : " · source #" + origin.source_run)
      : " · #" + origin.candidate;
    return `From ${SOURCE_LABELS[origin.source]} ${origin.id}${candidate}${origin.tuned ? " · Tuned" : ""}`;
  }

  function showQuickOrigin(detail) {
    const parent = $("#quickParent");
    parent.hidden = detail.run.source !== "studio";
    if (parent.hidden) return;
    const origin = detail.run_config?.configuration_origin || originFor(detail.run);
    parent.disabled = !["run","match"].includes(origin?.type);
    parent.textContent = originLabel(origin);
    if (!parent.disabled) parent.append(createIcon("external"));
    parent.title = origin?.type === "match" ? "Compared with the preceding search winner. The original source was not saved."
      + (origin.omitted.length ? " Omitted strategies: " + origin.omitted.join(", ") : "") : "";
    parent.onclick = parent.disabled ? null : () => openRun(origin.source, origin.id, origin.candidate ?? null);
  }

  async function resolveMissingOrigins(runs) {
    for (const quick of runs) {
      if (quick.source !== "studio" || quick.status !== "completed" || quick.configuration_origin) continue;
      const origin = await lookupOrigin(quick, runs);
      if (state.runs !== runs) return;
      savedOrigins.set(quick.id, origin);
      renderRuns();
      if (state.detail?.run.id === quick.id) showQuickOrigin(state.detail);
    }
  }

  function renderRuns() {
    const filters = {source:state.sourceFilter,query:state.runQuery,sort:state.runSort};
    const runs = ui.filterRuns(state.runs,filters,run=>originLabel(originFor(run)));
    ui.renderRunToolbar($(".archive-toolbar"),filters,patch=>{
      if (patch.source!==undefined) state.sourceFilter=patch.source;
      if (patch.query!==undefined) state.runQuery=patch.query;
      if (patch.sort!==undefined) state.runSort=patch.sort;
      renderRuns();
    });
    $("#runCount").textContent = String(state.runs.length);
    refreshCompareSelection();
    ui.renderRuns($("#runList"), runs, {
      active: state.selectedRun, selected: librarySelected, date: dateFormatter(state.preferences),
      origin: run => originLabel(originFor(run)),
    }, runActions);
  }

  const runActions = {
    open: openRun,
    select(key, checked) {
      if (!checked) librarySelected.delete(key);
      else if (librarySelected.size < 6) librarySelected.add(key);
      else showToast("Select up to six runs.", "error");
      refreshCompareSelection();
      return librarySelected.has(key);
    },
    pendingFavorites: new Set(),
    async favorite(source, id) {
      const key = compareKey({source, id});
      if (this.pendingFavorites.has(key)) return;
      const run = state.runs.find(item => item.source === source && item.id === id);
      if (!run) return;
      this.pendingFavorites.add(key);
      try {
        await updateRunMetadata({ favorite: !run.metadata?.favorite }, run);
      } catch (error) {
        showToast(error.message, "error");
      } finally {
        this.pendingFavorites.delete(key);
      }
    },
  };

  async function loadRuns(selectNewest = false) {
    const payload = await connected(getRuns());
    state.runs = payload.runs;
    void resolveMissingOrigins(state.runs);
    const comparable = new Set(state.runs.filter(run=>["completed","unknown"].includes(String(run.status||"unknown").toLowerCase())).map(compareKey));
    for (const key of librarySelected) if (!comparable.has(key)) librarySelected.delete(key);
    renderRuns();
    renderHomeDashboard();
    renderComparePicker();
    if (selectNewest && !state.selectedRun && state.runs.length) {
      await openRun(state.runs[0].source, state.runs[0].id);
    }
  }

  async function updateRunMetadata(changes, run = state.detail?.run || state.selectedRun) {
    if (!run) return;
    const payload = await api("/api/run-meta", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source: run.source, id: run.id, changes }),
    });
    const listRun = state.runs.find((item) => item.source === run.source && item.id === run.id);
    if (listRun) listRun.metadata = payload.metadata;
    if (state.detail?.run && compareKey(state.detail.run) === compareKey(run)) state.detail.run.metadata = payload.metadata;
    renderRuns();
    return payload.metadata;
  }

  function candidateForRow(source, row) {
    if (!row) return null;
    if (source === "search") return row.run ?? null;
    if (source === "replay") return row.custom_rank ?? row.rank ?? null;
    return null;
  }

  const inspectionSelection=ui.createInspectionSelection({
    load:(source,id,candidate)=>connected(getInspection(source,id,candidate)),
    busy:value=>{const inspector=$("#inspector");if(value)inspector.setAttribute("aria-busy","true");else inspector.removeAttribute("aria-busy");inspector.inert=value;},
    reject:error=>{if(state.detail)renderCandidateSelector(state.detail);showToast(error.message,"error");},
    accept:({detail,equity,operations,analytics},source,runId,candidate)=>{
      state.runStocks = ui.inspectionStocks(detail, state.products, analytics.trades || []);
      ui.completeInspection({detail, equity, operations, analytics}, state.runStocks);
      state.selectedRun = {source, id: runId};
      state.detail = detail;
      state.candidate = detail.candidate ?? candidate;
      state.equity = equity;
      state.operations = operations;
      state.fillLinks = ui.linkFills(operations, analytics.trades || []);
      state.analytics = analytics;
      state.selectedTradeId = null;
      state.riskMonth = "";
      state.derivedTradeQuery = $("#derivedTradeSearch").value = "";
      state.derivedTradeSymbol = "";
      $("#tradeMonth").replaceChildren(new Option("All exit months", ""),
        ...(analytics.monthly_returns || []).map(row => new Option(monthKey(row), monthKey(row))).reverse());
      state.fillsPage = 0;
      $("#tradeDetail").hidden = true;
      $("#runDetails").hidden = true;
      $("#toggleRunDetails").setAttribute("aria-expanded", "false");
      resetReplay();
      renderRuns();
      renderInspector();
      if ($("#pane-analytics").classList.contains("is-active")) renderAnalyticsCharts(analytics);
    },
  });

  function leaveInspection(){return inspectionSelection.leaveInspection();}
  function openRun(source,id,candidate=null){return inspectionSelection.openRun(source,id,candidate);}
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
    const strategyNames = String(strategyName).split("+").map(name => name.replaceAll("Strategy", "").trim()).filter(Boolean);
    $("#runTitle").textContent = strategyNames.length > 2
      ? `${strategyNames.slice(0, 2).join(" · ")} +${strategyNames.length - 2}`
      : strategyNames.join(" · ") || strategyName;
    $("#runTitle").title = strategyName;
    $("#runExportMenu").open = false;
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
    showQuickOrigin(detail);
    const candidateCount = detail.leaderboard?.total ?? run.total_candidates;
    $("#runSubtitle").textContent = [
      candidateCount != null ? `${formatInteger(candidateCount)} candidates` : null,
      run.created_at ? `created ${formatDate(run.created_at, true)}` : null,
      detail.files?.length != null ? `${detail.files.length} artifacts` : null,
    ].filter(Boolean).join(" · ");
    $("#runSubtitle").title = $("#runSubtitle").textContent;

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
        subClass: tone(metrics.final_profit),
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
        cls: tone(metrics.max_drawdown ?? run.best_max_drawdown),
      },
      {
        label: "Sharpe",
        value: formatNumber(metrics.sharpe, 2),
        sub: "risk-adjusted",
        cls: "",
      },
    ];
    ui.renderRunKpis($("#kpiStrip"),kpis);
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
    const options = source === "replay" ? [] : [{value:"",label:"Saved best curve"}];
    rows.forEach((row, index) => {
      const candidate = candidateForRow(source, row);
      if (candidate == null) return;
      const score = row.score == null ? "—" : formatNumber(row.score, 3);
      const label = source === "search"
        ? `#${formatInteger(row.run)} · ${row.strategy || "candidate"} · ${score}`
        : `rank ${row.custom_rank || index + 1} · source #${row.source_run ?? "—"} · ${score}`;
      const missing = source === "search" && !detail.files.includes("equity_curves/run_" + String(candidate).padStart(5, "0") + ".csv");
      const unavailable = missing || Boolean(row.error);
      options.push({value:String(candidate),label:label+(unavailable?" · no curve":""),disabled:unavailable});
    });
    ui.renderMlOptions(select,options,state.candidate==null?"":String(state.candidate));
    control.hidden = false;
  }

  function createValueChart(host) {
    return LightweightCharts.createChart(host, {...chartOptions(host, true), autoSize:true});
  }

  function bindChartValues(chart,entries,format=formatNumber){return ui.bindStudioChartValues(chart,entries,format);}

  const equityController=ui.createEquityController({
    createChart:(host,options)=>LightweightCharts.createChart(host,options),chartOptions,
    preferences:()=>({...state.preferences,chart_line_width:numberValue(state.preferences.chart_line_width,2)}),
    cssColor,formatMoney,formatPct,setEquityLink:views=>panels.setEquityLink(views),
  });
  function renderEquityCharts(payload){equityController.render(payload);}
  function updateEquityChartAppearance(){equityController.appearance();}

  function stockLabel(key) {
    return state.runStocks.get(key) || {name:key || "—", code:key || ""};
  }

  function matchesStock(key, query) {
    const {name, code} = stockLabel(key);
    return [name, code, key].some(value => String(value ?? "").toLowerCase().includes(query));
  }

  const tradeCollator = new Intl.Collator("zh-CN", {numeric:true, sensitivity:"base"});
  const sortByTable = new Map();
  function sortableTable(id, fields, render) {
    const table = document.getElementById(id);
    const headers = Array.from(table.tHead.rows[0].cells);
    headers.forEach((th, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "trade-sort";
      button.textContent = th.textContent;
      button.append(createIcon("sort"));
      button.title = "Sort by " + fields[index].replaceAll("_", " ");
      button.setAttribute("aria-label", button.title);
      button.onclick = () => {
        const field = fields[index], old = sortByTable.get(id);
        const direction = old?.field === field ? -old.direction : 1;
        sortByTable.set(id, {field, direction});
        const previous = table.tHead.querySelector("[aria-sort]");
        if (previous) {
          previous.removeAttribute("aria-sort");
          $("use", previous).setAttribute("href", "#i-sort");
        }
        th.setAttribute("aria-sort", direction > 0 ? "ascending" : "descending");
        $("use", button).setAttribute("href", direction > 0 ? "#i-up" : "#i-down");
        if (id === "tradesTable") state.fillsPage = 0;
        render();
        table.closest(".table-scroll").scrollTop = 0;
      };
      th.replaceChildren(button);
    });
  }

  function sortTradeRows(id, rows) {
    const order = sortByTable.get(id);
    if (!order) return;
    const {field, direction} = order;
    const value = field === "stock_name" ? row => stockLabel(row.symbol ?? row.name).name
      : field === "trade_result" ? row => state.fillLinks.get(row)?.result : row => row[field];
    rows.sort((a, b) => {
      const x = value(a), y = value(b);
      if (x == null || y == null) return Number(x == null) - Number(y == null);
      if (field === "buy") return direction * (Number(y) - Number(x));
      return direction * (typeof x === "number" ? x - y : tradeCollator.compare(x, y));
    });
  }

  function renderDerivedTradeInspector() {
    const trades = state.analytics?.trades || [];
    const query = state.derivedTradeQuery.trim().toLowerCase();
    const exitMonth = $("#tradeMonth").value;
    const rows = trades.filter((trade) => {
      if (exitMonth && !trade.exit_date?.startsWith(exitMonth)) return false;
      if (state.derivedTradeSymbol && state.derivedTradeSymbol !== trade.symbol) return false;
      const pnl = finiteNumber(trade.net_pnl) || 0;
      if (state.derivedTradeFilter === "win" && pnl <= 0) return false;
      if (state.derivedTradeFilter === "loss" && pnl >= 0) return false;
      if (!query || state.derivedTradeSymbol) return true;
      return matchesStock(trade.symbol, query) || [trade.entry_date, trade.exit_date, trade.trade_id]
        .join(" ")
        .toLowerCase()
        .includes(query);
    });
    sortTradeRows("derivedTradesTable", rows);
    state.tradeRows = rows;
    const body = $("#derivedTradesTable tbody");
    if (!body) return;
    ui.renderDerivedTradeRows(body,rows.map(trade=>({id:trade.trade_id,stock:stockLabel(trade.symbol),cells:[
      {text:trade.entry_date||"—"},{text:trade.exit_date||"—"},
      {text:trade.entry_strategy_name||"Unavailable",title:trade.entry_strategy_name||"Attribution unavailable"},
      {text:trade.exit_strategy_name||"Unavailable",title:trade.exit_strategy_name||"Attribution unavailable"},
      {text:formatInteger(trade.quantity),cls:"num"},{text:formatNumber(trade.entry_price,3),cls:"num"},
      {text:formatNumber(trade.exit_price,3),cls:"num"},{text:formatMoney(trade.net_pnl),cls:"num "+tone(trade.net_pnl)},
      {text:formatPct(trade.return,2,true),cls:"num "+tone(trade.return)},{text:formatInteger(trade.holding_days),cls:"num"}
    ]})),state.selectedTradeId,showTradeDetail);
    $("#derivedTradesEmpty").hidden = rows.length !== 0;
    $("#derivedTradeCount").textContent = rows.length === trades.length ? String(trades.length) : rows.length + "/" + trades.length;
    if (state.selectedTradeId != null) {
      const index = rows.findIndex(t => t.trade_id === state.selectedTradeId);
      if (index < 0) {
        state.selectedTradeId = null;
        panels.clearTrade();
      } else {
        $$("[data-trade-nav]").forEach(button => { button.disabled = !rows[index + Number(button.dataset.tradeNav)]; });
      }
    }
    if (state.selectedTradeId == null) $("#tradeDetail").hidden = true;
  }

  function showTradeDetail(tradeId) {
    if (!state.tradeRows.some(t => t.trade_id === Number(tradeId))) {
      $("#tradeMonth").value = state.derivedTradeSymbol = state.derivedTradeQuery = $("#derivedTradeSearch").value = "";
      $('[data-derived-trade="all"]').click();
    }
    const trades = state.tradeRows;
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
    const stock = stockLabel(trade.symbol);
    $("#tradeChartTitle").textContent = `${stock.name} · trade price`;
    ui.renderTradeDetail(detail,{
      id:trade.trade_id,candidate:$("#candidateIdentity").textContent,stock,
      pnl:formatMoney(trade.net_pnl,true),pct:formatPct(trade.return,2,true),pnlTone:tone(trade.net_pnl),pctTone:tone(trade.return),
      previous:index>0,next:index<trades.length-1,
      facts:[
        {label:"Entry",value:`${trade.entry_date} · ${formatNumber(trade.entry_price,3)}`},
        {label:"Exit",value:`${trade.exit_date} · ${formatNumber(trade.exit_price,3)}`},
        {label:"Quantity",value:formatInteger(trade.quantity)},
        {label:"Entry strategy",value:entryAttribution,title:entryAttribution},
        {label:"Exit strategy",value:exitAttribution,title:exitAttribution},
        {label:"Exit execution",value:trade.exit_execution_id||"Unavailable"},
        {label:"Gross P&L",value:formatMoney(trade.gross_pnl,true),cls:tone(trade.gross_pnl)},
        {label:"Entry costs",value:formatMoney(trade.entry_fees)},
        {label:"Exit costs",value:formatMoney(trade.fees,true)},
        {label:"Holding",value:formatInteger(trade.holding_days)+" calendar days"}
      ],
      fills:(trade.entry_fills||[]).map(fill=>({date:fill.date,volume:formatInteger(fill.volume),price:formatNumber(fill.price,4),strategy:fill.strategy_name||"Unavailable",execution:fill.execution_id||"ID unavailable"}))
    },closeTrade,stepTrade);
    const selected = $(".derived-trade-row.is-selected");
    if (selected) selected.closest(".table-scroll").scrollTop = Math.max(0, selected.offsetTop - 45);
    $("#tradeChartPanel").scrollIntoView({block:"nearest"});
  }

  function closeTrade(){state.selectedTradeId=null;panels.clearTrade();$("#tradeDetail").hidden=true;renderDerivedTradeInspector();}
  function stepTrade(direction){const trades=state.tradeRows,index=trades.findIndex(trade=>trade.trade_id===Number(state.selectedTradeId)),next=trades[index+direction];if(next)showTradeDetail(next.trade_id);}
  function monthKey(row) {
    return row.year + "-" + String(row.month).padStart(2, "0");
  }

  function renderRisk() {
    renderRiskStocks("");
  }

  function renderRiskStocks(month) {
    state.riskMonth = month;
    ui.renderInspectorRisk($("#pane-risk"), state.analytics, month,
      {integer:formatInteger, pct:formatPct, money:formatMoney, tone},
      {select:renderRiskStocks, trades:openRiskTrades});
  }

  function openRiskTrades(month, symbol, name) {
    $("#tradeMonth").value = month;
    state.derivedTradeSymbol = symbol;
    state.derivedTradeQuery = $("#derivedTradeSearch").value = name;
    $('[data-derived-trade="all"]').click();
    $('[data-tab="trades"]').click();
  }

  function renderDerivedMetrics() {
    const host = $("#derivedMetricStrip");
    if (!host) return;
    const metrics = state.analytics?.derived_metrics || {};
    const items = [
      ["Closed trades", formatInteger(metrics.trade_count)],
      ["Trade win rate", formatPct(metrics.trade_win_rate, 1)],
      ["Expectancy", formatMoney(metrics.expectancy, true), tone(metrics.expectancy)],
      ["Avg win", formatMoney(metrics.average_winning_trade, true), tone(metrics.average_winning_trade)],
      ["Avg loss", formatMoney(metrics.average_losing_trade, true), tone(metrics.average_losing_trade)],
      ["Avg holding", metrics.average_holding_days == null ? "—" : `${formatNumber(metrics.average_holding_days, 1)}d`],
      ["Volatility", formatPct(metrics.volatility, 2)],
      ["Transaction costs", formatMoney(metrics.transaction_costs, true)],
    ];
    ui.renderInspectorDerived(host, items);
  }

  const analyticsController=ui.createAnalyticsController({createValueChart,chartOptions,cssColor,seriesColor,
    lineWidth:()=>numberValue(state.preferences.chart_line_width,2),bindChartValues,formatPct});
  function renderAnalyticsCharts(data = state.analytics) {
    if (!data) return;
    analyticsController.render(data);
    renderMonthlyHeatmap(data.monthly_returns || []);
    renderYearBars(data.yearly_returns || []);
    renderDistribution("dailyDistribution", data.daily_return_histogram || []);
    renderDistribution("tradeDistribution", data.trade_pnl_histogram || []);
  }

  function renderMonthlyHeatmap(rows) {
    const host = $("#monthlyHeatmap");
    if (host) ui.renderInspectorHeatmap(host, rows, state.analytics.yearly_returns || [], formatPct, tone);
  }

  function renderYearBars(rows) {
    const host = $("#yearlyReturns");
    if (host) ui.renderInspectorYearBars(host, rows, formatPct, tone);
  }

  function renderDistribution(id, rows) {
    const host = $(`#${id}`);
    if (host) ui.renderInspectorDistribution(host, rows);
  }

  const replayController = ui.createReplayController({
    timeline:()=>state.analytics?.replay?.timeline||[],operations:()=>state.operations||[],
    stockLabel,formatMoney,formatInteger,formatNumber,formatPct,tone,
  });
  function resetReplay(){replayController.reset();}
  function renderReplaySummary(){replayController.render();}

  function renderOptimizationResults(detail) {
    const config = detail.run_config || {};
    const method = $("#optimizationMethod");
    method.hidden = detail.run.source !== "search";
    const stage = config.stage1_activated === false
      ? "Stage 1 was skipped. All selected strategies formed one subset."
      : "Stage 1 ranks entry subsets by mean score with mandatory exits included.";
    const record = detail.best_strategy?.record || {};
    const grid = /^exhaustive_subset_\d+_(.+)$/.exec(record.phase || "")?.[1];
    const selection = grid === "combined" ? `#${record.run} combines the individual grid winners.`
      : grid ? `#${record.run} tuned only ${record.parameter_variant || grid}. All other strategies ran with their defaults.` : "";
    const tuning = {
      coordinate: `Coordinate descent retained improvements across strategies for up to ${config.coordinate_passes} passes per subset.`,
      tpe: `Bayesian TPE searched ${config.tpe_space === "choices" ? "listed values" : "numeric ranges"} jointly with up to ${config.tpe_trials} trials per subset and seed ${config.random_seed}.`,
      exhaustive: "Stage 2 tested each strategy’s grid separately, then tested the combined winners.",
    }[config.stage2_optimizer || "exhaustive"];
    const winner = record.phase === "subset_random" ? `#${record.run} won during Stage 1.`
      : record.phase?.startsWith("coordinate_") ? `#${record.run} won at ${record.trial ? "pass " + record.trial : "baseline"} · ${record.parameter_variant}.`
      : record.phase?.startsWith("tpe_") ? `#${record.run} won on joint trial ${record.trial}.` : selection;
    method.textContent = [winner, stage, tuning, "Highest score across both stages wins, with final profit breaking ties."].filter(Boolean).join(" ");
    const render = (payload, tableId, countId) => {
      const table = $(`#${tableId}`);
      if (!table) return;
      const rows = payload?.rows || [];
      $(`#${countId}`).textContent = `${rows.length} rows`;
      const columns=rows.length?Object.keys(rows[0]).filter(key=>key!=="configuration_json").slice(0,10):[];
      ui.renderOptimizationTable(table,columns.map(c=>c.replaceAll("_"," ")),rows.map(row=>columns.map(column=>{
        const value=row[column],percent=["total_return","max_drawdown","best_total_return","best_max_drawdown"].includes(column);
        const shown=percent?formatPct(value,2,true):["score","best_score"].includes(column)?formatNumber(value,3):typeof value==="number"?formatNumber(value,2):value;
        return {text:shown==null?"—":String(shown),title:String(shown??""),cls:percent||column==="final_profit"||column==="best_final_profit"?tone(value):""};
      })));

    };
    render(detail.subset_ranking, "subsetRankingTable", "subsetCount");
    render(detail.exhaustive_summary, "exhaustiveTable", "exhaustiveCount");
  }

  function renderTrades() {
    const query = state.tradeQuery.trim().toLowerCase();
    const rows = state.operations.filter((row) => {
      if (state.tradeSide === "buy" && !row.buy) return false;
      if (state.tradeSide === "sell" && row.buy) return false;
      return !query || matchesStock(row.name, query);
    });
    sortTradeRows("tradesTable", rows);
    const pageSize = 100;
    const lastPage = Math.max(0, Math.ceil(rows.length / pageSize) - 1);
    state.fillsPage = Math.min(lastPage, Math.max(0, state.fillsPage));
    const first = state.fillsPage * pageSize;
    const page = rows.slice(first, first + pageSize);
    $("#fillsPagination").hidden = rows.length <= pageSize;
    $("#fillsPrevious").disabled = state.fillsPage === 0;
    $("#fillsNext").disabled = state.fillsPage === lastPage;
    $("#fillsRange").textContent = page.length ? `${first + 1}–${first + page.length} of ${rows.length}` : "";
    ui.renderFills($("#tradesTable tbody"), page.map((row, index) => {
      const result = state.fillLinks.get(row)?.result;
      const stock = stockLabel(row.name);
      return {
        key: `${first + index}`, date: row.date || "—", side: row.buy ? "BUY" : "SELL",
        name: stock.name, code: stock.code, strategy: row.strategy_name || "Attribution unavailable",
        strategyId: row.strategy_id || "Attribution unavailable", price: formatNumber(row.price, 3),
        volume: formatInteger(row.volume), total: formatMoney(row.totalprice), result: result || "—",
        resultTone: result === "Profit" ? "positive" : result === "Loss" ? "negative" : "neutral",
      };
    }));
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
    let text, color = null;
    if (value == null && column !== "error") text = "—";
    else if (["total_return", "max_drawdown"].includes(column)) {
      text = formatPct(value, 2, column === "total_return"); color = tone(value);
    } else if (column === "final_profit") {
      text = formatMoney(value, true); color = tone(value);
    } else if (column === "score") text = formatNumber(value, 3);
    else if (column === "sharpe") text = formatNumber(value, 2);
    else if (["run", "custom_rank", "source_run", "operations"].includes(column)) text = formatInteger(value);
    else text = String(value ?? "");
    return { text, tone: color };
  }

  function renderLeaderboard(detail) {
    const rows = detail.leaderboard?.rows || [];
    const table = $("#leaderboardTable");
    $("#leaderboardEmpty").hidden = Boolean(rows.length);
    const numeric = new Set(["score", "total_return", "max_drawdown", "final_profit", "operations", "sharpe"]);
    const columns = leaderboardColumns(detail, rows).map(column => ({...column, numeric: numeric.has(column.key)}));
    ui.renderLeaderboard($("thead", table), $("tbody", table), columns, rows.map((row, index) => {
      const candidate = candidateForRow(detail.run.source, row);
      return {
        key: `${candidate ?? "row"}:${index}`, candidate: String(candidate ?? ""),
        selected: String(candidate) === String(state.candidate ?? detail.run.best_run),
        clickable: (detail.run.source === "search" || detail.run.source === "replay") && candidate != null,
        cells: columns.map(column => ({...leaderboardCell(column.key, row[column.key]),
          className: column.key === "error" ? "secondary" : column.numeric ? "num" : "",
          title: String(row[column.key] ?? ""),
        })),
      };
    }));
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
    ui.renderInspectorFiles($("#fileManifest"), files);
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
    ui.renderInspectorFacts($("#dossierFacts"), facts, true);
    const status = String(run.status || "unknown").toLowerCase();
    const chip = $("#dossierStatus");
    chip.textContent = status;
    chip.className = `status-chip ${status}`;

    const exits = new Set(state.strategies.filter((item) => item.mandatory_exit).map((item) => item.class_name));
    const names = strategyName.includes("+") && strategyName !== "Top-N saved configurations"
      ? strategyName.split("+")
      : [strategyName];
    ui.renderInspectorStack($("#strategyStack"), names, [...exits]);

    const engine = engineSettingsFor(detail);
    const fields = [
      ["Capital", formatMoney(engine.cash, true)],
      ["Mode", engine.mode ?? "—"],
      ["Dividend tax", engine.dividend_tax ?? "gross"],
      ["Signal prices", engine.signal_basis ?? "provider"],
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
    ui.renderInspectorFacts($("#engineFacts"), fields);
    const metadata = run.metadata || {};
    $("#runTagsInput").value = (metadata.tags || []).join(", ");
    $("#runNotesInput").value = metadata.notes || "";
    $("#archiveRun").textContent = metadata.archived ? "Restore" : "Archive";
  }

  function scoreDescription() {
    return state.defaults?.score_description || "Calculated by SCORE_FUNCTION in config.py.";
  }

  const editor = ui.createRunEditor({state, api, applyPresetToForm, showToast, escapeHtml, renderQuickSummary});

  const stockManager = ui.createStockManager({state, api, editor, showToast, openModal, closeModal, trackJob,
    renderDatasetExplorer, openDatasetsWorkspace, openDataset:key=>{marketWorkspace.select(key,"all");showWorkspace("market");}, formatInteger, formatPct, escapeHtml});

  function mountDeskFields(form, kind, selectedNames) {
    const products = $("[data-react-desk-products]", form);
    const strategies = $("[data-react-desk-strategies]", form);
    const engine = $("[data-react-desk-engine]", form);
    const score = $("[data-react-desk-score]", form);
    if (products) ui.renderDeskProducts(products, kind, state.products, state.products.map(item => item.key), state.defaults.organization.universes);
    if (strategies) ui.renderDeskStrategies(strategies, kind, state.strategies, selectedNames);
    if (engine) ui.renderDeskEngine(engine, state.defaults?.engine || {});
    if (score) ui.renderDeskScore(score, kind, SCORE_OPTIONS, scoreDescription());
  }

  function completedSearchRuns() {
    return state.runs.filter((run) => run.source === "search" && (run.has_leaderboard || run.status === "completed"));
  }

  async function mountTpeHistory(form) {
    const select = $("[data-tpe-history]", form);
    const status = $("[data-tpe-status]", form);
    try {
      const {searches} = await api("/api/tpe-history");
      if (!form.isConnected) return;
      select.options[0].text = searches.length ? "Load previous TPE search…" : "No previous TPE searches";
      for (const item of searches) {
        const date = item.created_at?.slice(0, 19).replace("T", " ") || item.job_id;
        const label = [date, formatInteger(item.trials) + " trials", item.strategies + " strategies",
          item.stocks + " stocks", item.status].join(" · ");
        select.add(new Option(label, item.job_id));
      }
      select.disabled = !searches.length;
    } catch (error) {
      select.options[0].text = "Search history unavailable";
      status.textContent = error.message;
      return;
    }
    select.onchange = async () => {
      const id = select.value;
      status.classList.remove("warning");
      if (!id) {
        status.textContent = "";
        return;
      }
      status.textContent = "Loading settings…";
      select.disabled = true;
      const confirmation = $("[data-search-confirm]", form);
      confirmation.checked = false;
      confirmation.disabled = true;
      $('button[type="submit"]', form).disabled = true;
      try {
        const {options, warnings} = await api("/api/tpe-history?job_id=" + encodeURIComponent(id));
        if (!form.isConnected) return;
        const unavailable = [
          ...options.products.filter(key => !state.products.some(item => item.key === key)),
          ...options.strategies.filter(name => !state.defaults.factor_strategies.includes(name)),
          ...$$("[data-engine]", form).map(field => field.dataset.engine)
            .filter(key => !["dividend_tax", "signal_basis"].includes(key) && !Object.hasOwn(options.engine, key)),
        ];
        for (const [selector, value] of [["[data-provider]", options.data_provider],
          ["[data-score-preset]", options.score_preset], ["[data-engine=mode]", options.engine.mode]]) {
          if (!Array.from($(selector, form).options).some(option => option.value === value)) unavailable.push(value);
        }
        if (unavailable.length) throw new Error("Unavailable selections: " + unavailable.join(", "));
        applyPresetToForm(form, options);
        $("[data-search=saved_equities]", form).dataset.override = "true";
        const filter = $("[data-product-search]", form);
        filter.value = "";
        filter.dispatchEvent(new Event("input", {bubbles:true}));
        if (options.tpe_space === "ranges") $("[data-tpe-bounds]", form).open = true;
        status.classList.toggle("warning", warnings.length > 0);
        const hint = options.engine.refresh ? "Market data refresh is on." : "Review and edit before starting.";
        status.textContent = ["Settings loaded.", hint, ...warnings].join(" ");
      } catch (error) {
        select.value = "";
        status.classList.add("warning");
        status.textContent = "Could not load search. " + error.message;
      } finally {
        select.disabled = confirmation.disabled = false;
      }
    };
  }

  function renderTpeBounds(form, saved = {}) {
    const host = $("[data-tpe-rows]", form);
    const groups=Object.entries(state.defaults.strategy_ranges).map(([strategy,groups])=>({strategy,rows:Object.entries(groups).flatMap(([group,params])=>Object.entries(params).flatMap(([name,values])=>{
      if(!values?.length||!values.every(Number.isFinite))return [];
      const key=`${strategy}.${group}.${name}`,windowSize=["effective_span","pivot_width"].includes(name),step=windowSize||values.every(Number.isInteger)?1:"any";
      const defaultValues=[Math.min(...values),Math.max(...values)],limits=defaultValues.map((value,i)=>saved[key]?.[i]??value);
      return [{key,name:name.replaceAll("_"," "),group,step,min:windowSize?1:undefined,defaultValues,values:limits}];
    }))})).filter(group=>group.rows.length);
    ui.renderTpeBounds(host,groups);
  }

  function readTpeBounds(form) {
    const bounds = {};
    for (const row of $$("[data-bound]", form)) {
      const inputs = $$("input", row);
      if (!inputs[0].matches(":enabled")) continue;
      const [low, high] = inputs.map(input => input.valueAsNumber);
      inputs[1].setCustomValidity(low > high ? "Maximum must be at least the minimum." : "");
      const changed = inputs.some(input => input.valueAsNumber !== Number(input.dataset.default));
      row.classList.toggle("changed", changed);
      if (changed) bounds[row.dataset.bound] = [low, high];
    }
    const count = Object.keys(bounds).length;
    $("[data-tpe-count]", form).textContent = count ? `${count} edited` : "Defaults";
    return bounds;
  }

  function updateOptimizer(form) {
    const method = $("[data-search=stage2_optimizer]", form).value;
    for (const field of $$("[data-optimizer]", form)) {
      field.hidden = field.dataset.optimizer !== method;
      $("input,select", field).disabled = field.hidden;
    }
    const strategies = [...selectedStrategies("search"), ...state.defaults.exit_strategies];
    const grids = strategies.map(name => {
      const ranges = state.defaults.strategy_ranges[name] || {};
      return Object.values(ranges).flatMap(group => Object.values(group))
        .reduce((size, values) => size * (values?.length || 1), 1);
    });
    const passes = Number($("[data-search=coordinate_passes]", form).value);
    const trials = Number($("[data-search=tpe_trials]", form).value);
    const ranges = $("[data-search=tpe_space]", form).value === "ranges";
    const panel = $("[data-tpe-bounds]", form);
    panel.hidden = method !== "tpe" || !ranges;
    for (const field of $$("[data-tpe-strategy]", panel)) {
      field.hidden = !strategies.includes(field.dataset.tpeStrategy);
      field.disabled = panel.hidden || field.hidden;
    }
    readTpeBounds(form);
    const limit = method === "tpe" ? (ranges ? trials : Math.min(trials, grids.reduce((a, b) => a * b, 1)))
      : 1 + grids.reduce((a, b) => a + b, 0) * (method === "coordinate" ? passes : 1);
    const hints = {
      exhaustive: "Test each strategy with the others at their defaults, then test the combined winners.",
      coordinate: "Start at defaults and keep each strategy’s strongest improvement. Stop after a full pass without a gain or at the pass limit.",
      tpe: "Learn from joint backtests, including a seeded random warm-up. " + (ranges
        ? "Search between each minimum and maximum. Integer windows stay whole."
        : "Use only the listed values in each strategy’s search grid."),
    };
    $("[data-optimizer-help]", form).textContent = hints[method] || "Choose an optimizer.";
    $("[data-optimizer-limit]", form).textContent = limit > 0 && Number.isInteger(limit)
      ? `Up to ${formatInteger(limit)} tests per subset` : "Check the trial limit";
  }

  function renderDesk(kind) {
    document.body.dataset.backtestView = "form";
    state.view = kind;
    showWorkspace("backtests", { preserveLab: true });
    if (location.hash !== `#${kind}`) navigate({view:kind}, {replace:true});
    setActiveNav(kind);
    $("#inspector").hidden = true;
    $("#emptyState").hidden = true;
    $("#formView").hidden = false;

    const meta = {
      quick: {
        title: "Quick backtest",
        subtitle: "Run one explicit strategy configuration against a selected product universe and execution model.",
      },
      replay: {
        title: "Top-N replay",
        subtitle: "Re-test saved high-scoring search configurations under new products, dates, costs or a different score.",
      },
      search: {
        title: "Strategy search",
        subtitle: "Choose a Stage 2 optimizer for all selected strategies or screen subsets first.",
      },
    }[kind];
    $("#deskTitle").textContent = meta.title;
    $("#deskSubtitle").textContent = meta.subtitle;

    const basic = state.defaults?.basic_strategies || state.defaults?.factor_strategies || [];
    const allFactors = state.defaults?.factor_strategies || [];
    const sources=kind==="replay"?completedSearchRuns():[];
    const preferred=state.selectedRun?.source==="search"?state.selectedRun.id:sources[0]?.id||"";
    ui.renderDeskShell($("#deskBody"),{kind,defaults:state.defaults||{},presets:presetOptions(kind),sources:sources.map(run=>({value:run.id,label:`${run.id} · score ${formatNumber(run.best_score,3)}`})),preferred});
    mountDeskFields($("#deskForm"), kind, kind === "quick" ? basic : allFactors);
    if (kind === "search") {
      const form = $("#deskForm");
      $("[data-search=stage2_optimizer]", form).value = state.defaults.stage2_optimizer ?? "exhaustive";
      $("[data-search=tpe_space]", form).value = state.defaults.tpe_space ?? "ranges";
      renderTpeBounds(form);
      updateOptimizer(form);
      void mountTpeHistory(form);
      $("[data-search=saved_equities]", form).oninput = event => { event.target.dataset.override = "true"; };
      const panel = $("[data-tpe-bounds]", form);
      panel.addEventListener("invalid", () => { panel.open = true; }, true);
      panel.addEventListener("input", () => readTpeBounds(form));
      $("[data-reset-bounds]", panel).onclick = () => {
        renderTpeBounds(form);
        updateOptimizer(form);
      };
      form.addEventListener("input", event => {
        if (event.target.matches("[data-strategy], [data-search]:is(input,select)")) updateOptimizer(form);
      });
    }
    executionSettings.mountRunOutput($("#deskForm"), kind);
    editor.mount($("#deskForm"), kind);
    renderQuickSummary();
  }

  function openDesk(kind) {
    renderDesk(kind);
  }

  const {selectedProducts,selectedStrategies,collectEngine,collectScore,formPayload,submitDesk}=ui.createSubmissionController({editor,readTpeBounds,ensureDirectory:executionSettings.ensureDirectory,submitJob,showToast});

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
      : state.activeWorkspace === "market" ? [marketWorkspace.key()] : stockManager.selected();
    $("#historyProvider").value = desk?.querySelector("[data-provider]")?.value
      || (state.activeWorkspace === "datasets" && state.datasets?.provider) || editor.defaults().data_provider;
    const benchmarks = Object.entries(state.defaults.history_benchmarks || {});
    const names = {szzs: "上证指数", szcz: "深证成指"};
    $("#historyBenchmarkField").hidden = !benchmarks.length;
    $("#historyBenchmarks").checked = true;
    $("#historyBenchmarkNames").textContent = benchmarks
      .map(([key, symbol]) => `${names[key] || key} (${symbol})`).join(" · ");
    const historyProducts = $("#historyProducts");
    ui.unmount(historyProducts.querySelector("[data-react-universe-options]"));
    ui.unmount(historyProducts);
    ui.renderDeskProducts(historyProducts, "history", state.products, initial, state.defaults.organization.universes);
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

  const jobsDock = ui.createJobsDock({state, api, showToast});
  const {setDrawer,openActivity,selectJob,cancelJob,renderActivity,loadSelectedLog,refreshJobs,bindControls:bindActivityControls}=ui.createActivityController({
    state,api,showToast,formatDate,openRun,layout:()=>jobsDock.layout(),renderHome:renderHomeDashboard,loadRuns,
    onHistoryRefresh:async()=>{await stockManager.sync();marketWorkspace.invalidate();state.datasets=null;if(state.activeWorkspace==="market")await openMarketWorkspace();if(state.activeWorkspace==="datasets")await openDatasetsWorkspace();},
  });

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

  function preferencesFromForm(form){return ui.readPreferenceForm(form,state.preferenceDefaults);}

  function installPanelCollapseButtons() {
    $$(".panel-heading").forEach((heading) => {
      if ($("[data-collapse-panel]", heading)) return;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "panel-collapse-button";
      button.dataset.collapsePanel = "";
      button.title = "Collapse or expand panel";
      button.setAttribute("aria-label", "Collapse or expand panel");
      button.setAttribute("aria-expanded", "true");
      button.replaceChildren(createIcon("minus"));
      heading.append(button);
    });
  }

  function fillSettingsForm(preferences){const form=$("#settingsForm");if(form)ui.fillPreferenceForm(form,preferences,state.preferenceDefaults);}
  function applyPreferences(preferences,persistLocal=true){
    state.preferences={...state.preferenceDefaults,...preferences};
    ui.applyPreferenceStyles(state.preferences);
    jobsDock.apply(state.preferences);
    if (persistLocal) {
      try {
        localStorage.setItem("quantStudioPreferences", JSON.stringify(state.preferences));
      } catch { /* Local persistence is optional. */ }
    }
    if (state.equity && equityController.hasCharts()) {
      updateEquityChartAppearance();
    }
    if (marketWorkspace.hasSeries() && state.activeWorkspace === "market") {
      marketWorkspace.appearance();
    }
    const chartSurfaces = [
      ...((state.tradeCharts || []).map((chart) => [chart, "#tradePriceChart"])),
      ...compareWorkspace.charts(),
    ];
    for (const [chart, selector] of chartSurfaces) {
      const host = $(selector);
      if (host?.clientWidth) {
        const { layout, grid, crosshair } = chartOptions(host, true);
        chart.applyOptions({ layout, grid, crosshair });
      }
    }
    panels.appearance();
    analyticsController.appearance();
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
    ui.renderMlOptions(select,[{value:"",label:"Load saved theme…"},...state.savedLayouts.map(layout=>({value:layout.id,label:layout.name}))],"");
  }

  function persistSavedLayouts() {
    try {
      localStorage.setItem("quantStudioLayouts", JSON.stringify(state.savedLayouts));
    } catch { /* Browser storage is optional. */ }
    renderSavedLayouts();
  }

  function applyPalette(name){const values=ui.preferencePalette(preferencesFromForm($("#settingsForm")),name);if(values)fillSettingsForm(values);}
  function withLedgerDefaults(defaults){return ui.withLedgerDefaults(defaults);}
  function migrateLedgerAppearance(appearance){return ui.migrateLedgerAppearance(appearance);}

  function installThemes() {
    const select = $("#savedLayouts");
    const form = $("#settingsForm");
    select.onchange = () => {
      const theme = state.savedLayouts.find(item => item.id === select.value);
      if (theme) {
        fillSettingsForm(migrateLedgerAppearance(theme.preferences));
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
        fillSettingsForm(migrateLedgerAppearance(values));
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
      ui.renderRuntimeFacts(runtime,[
        ["Project root", app.project_root || "—"],
        ["Trading package", app.package || "quant_trading"],
        ["Data directory", app.database_path || "data/stocks.db"],
        ["Results directory", app.results_root || "backtest_results"],
        ["Backend adapter", app.connection?.adapter || "local loopback HTTP"],
        ["Engine status", app.connection?.engine_import || "available"],
        ["Basic entry", app.entry_points?.basic || "python -m quant_trading basic"],
        ["Search entry", app.entry_points?.search || "python -m quant_trading search"],
      ]);
    }
    renderSavedLayouts();
    executionSettings.selectPage("personal");
    openModal("settingsModal");
  }

  const forwardWorkspace = ui.createForwardWorkspace({
    createEditor: ui.createForwardEditor,
    api, tone, escapeHtml, formatMoney, formatNumber, formatInteger,
    ensureDirectory: executionSettings.ensureDirectory,
    editor, state,
  });
  let mlWorkspacePromise = null;
  async function openMlWorkspace() {
    if (!mlWorkspacePromise) {
      mlWorkspacePromise = import("../features/ml/MlWorkspace")
        .then(({createMlWorkspace}) => createMlWorkspace({api, tone, formatNumber, formatInteger, formatPct, formatDate, showToast}))
        .catch(error => { mlWorkspacePromise = null; throw error; });
    }
    try {
      const workspace = await mlWorkspacePromise;
      if (state.activeWorkspace === "ml") workspace.open();
    } catch (error) { showToast(error.message, "error"); }
  }

  const workspaceController=ui.createWorkspaceController({
    state,leaveInspection,setActiveNav,renderRail:ui.renderRail,renderTabs:ui.renderWorkspaceTabs,openRun,openDesk,openSettings,openModal,openCommandPalette,showToast,
    openers:{home:()=>{renderHomeDashboard();void loadHomeForward();},market:()=>openMarketWorkspace(),compare:()=>openCompareWorkspace(),
      strategies:()=>renderStrategyLibrary(),datasets:()=>openDatasetsWorkspace(),research:()=>openResearchWorkspace(),
      forward:()=>forwardWorkspace.open(state.strategies,state.products),ml:()=>openMlWorkspace()},
  });

  function showWorkspace(name,options={}){return workspaceController.showWorkspace(name,options);}
  function applyRoute(route,initial=false){return workspaceController.applyRoute(route,initial);}
  function openHomeJob(id) {
    if (id) state.selectedJobId = id;
    renderActivity();
    openActivity(true);
  }

  function renderHomeDashboard() {
    if (state.activeWorkspace !== "home") return;
    const completed = state.runs.filter(run => run.status === "completed" && !run.metadata?.archived);
    ui.renderHomeWork($("#homeWork"), state.jobs.filter(activeJob).map(job => ({id:job.job_id,label:job.label,status:job.status})), openHomeJob);
    ui.renderHomeRuns($("#homeRecentRuns"), completed.slice(0,7).map(run => ({
      source:run.source,id:run.id,strategy:run.source === "replay" ? `Top-N replay · winner #${run.best_run}` : String(run.best_strategy || run.kind || run.id).replaceAll("Strategy", "").replaceAll("+", " · "),date:formatDate(run.created_at),totalReturn:run.best_total_return,
    })), openRun);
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

  const marketWorkspace = ui.createMarketWorkspace({
    provider:()=>stockManager.provider(),
    preferences:()=>({...state.preferences,chart_precision:numberValue(state.preferences.chart_precision,2)}),
    api, showToast, chartOptions, createChart:(host,options)=>LightweightCharts.createChart(host,options),
    formatNumber,formatInteger,formatPct,tone,seriesColor,cssColor,markers:()=>panels,
  });
  function openMarketWorkspace() { return marketWorkspace.open(); }

  function compareKey(run) { return `${run.source}:${run.id}`; }
  const compareWorkspace = ui.createCompareWorkspace({
    runs:()=>state.runs, api, showToast, createValueChart, seriesColor,
    lineWidth:()=>numberValue(state.preferences.chart_line_width,2), bindChartValues,
    formatNumber, formatPct, formatMoney, formatInteger, tone,
    exportRows:(rows,columns)=>exportFile("quant-comparison.csv",rowsToCsv(rows,columns),"text/csv;charset=utf-8"),
  });
  function renderComparePicker() { compareWorkspace.renderPicker(); }
  function openCompareWorkspace() { void compareWorkspace.open(); }

  function useLibraryStrategy(strategy) {
    openDesk("quick");
    const input = $(`[data-strategy-grid="quick"] [data-strategy="${CSS.escape(strategy)}"]`);
    if (input) {input.checked=true; input.closest(".strategy-option")?.classList.add("is-selected");}
  }
  function renderStrategyLibrary() {
    const host=$("#strategyCards");if(!host)return;
    ui.renderStrategySummary($("#strategySummary"),state.strategies);
    ui.renderStrategyCards(host,ui.filterStrategies(state.strategies,state.strategyType,state.strategyQuery),formatDate,formatInteger,useLibraryStrategy);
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
    ui.renderDatasetKpis($("#datasetKpis"),[
      ["Active stocks", data.stock_count],
      ["Benchmarks", data.benchmark_count],
      ["Total rows", formatInteger(rows)],
      ["File size", sizeLabel],
      ["Timeframe", data.timeframe],
      ["Quality review", reviewCount],
    ]);
    stockManager.render(data);
  }

  function presetOptions(kind) {return (state.presets||[]).filter(preset=>preset.kind===kind).map(preset=>({value:preset.id,label:preset.name}));}

  function applyPresetToForm(form, options, fallbackOrigin) {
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
    // Legacy presets must reset opt-ins without adding overrides to an unchanged request.
    const engine = options.engine || {};
    for (const [key, value] of Object.entries({signal_basis:"provider", dividend_tax:"gross"})) {
      const input = $(`[data-engine="${key}"]`, form);
      if (!input) continue;
      if (Object.hasOwn(engine, key)) delete input.dataset.implicitDefault;
      else input.value = input.dataset.implicitDefault = value;
    }
    Object.entries(engine).forEach(([key, value]) => {
      const input = $(`[data-engine="${CSS.escape(key)}"]`, form);
      if (!input) return;
      if (input.type === "checkbox") input.checked = Boolean(value);
      else input.value = value ?? "";
    });
    const score = $("[data-score-preset]", form);
    if (score && options.score_preset) score.value = options.score_preset;
    editor.apply(form, options);
    if (kind === "search") {
      $("[data-stage-one]", form).checked = options.stage1_activated ?? true;
      $("[data-search=stage2_optimizer]", form).value = options.stage2_optimizer ?? "exhaustive";
      $("[data-search=tpe_space]", form).value = options.tpe_space ?? "ranges";
      renderTpeBounds(form, options.tpe_bounds);
      for (const input of $$("input[data-search]", form)) {
        const value = options[input.dataset.search];
        if (value == null) continue;
        if (input.type === "checkbox") input.checked = Boolean(value);
        else input.value = value;
      }
      updateOptimizer(form);
    }
    if (kind === "quick") {
      form.configOrigin = options.configuration_origin?.type === "run" ? options.configuration_origin : fallbackOrigin || {type:"manual"};
      form.loadedSettings = null;
      const baseline = formPayload(form);
      delete baseline.configuration_origin;
      form.loadedSettings = JSON.stringify(baseline);
      const origin = form.configOrigin;
      $("#loadPastRun", form).value = origin.type === "run" ? origin.source + "/" + origin.id : "";
    }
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
    $("#configOrigin", form).textContent = originLabel(payload.configuration_origin);
    const engine = payload.engine || {};
    ui.renderQuickSummary(host,[
      ["Products",`${payload.products.length} / ${state.products.length}`],
      ["Entry factors",`${payload.strategies.length} + 2 mandatory exits`],
      ["Score",payload.score_preset],["Capital",formatMoney(engine.cash,true)],
      ["Settlement",engine.mode||"—"],["Window",engine.start_date||engine.end_date?`${engine.start_date||"—"} → ${engine.end_date||"—"}`:engine.timespan||"—"],
      ["Costs",`${formatPct(engine.commission||0,3)} / ${formatPct(engine.stamp||0,3)}`]
    ]);
  }

  const {openResearchWorkspace,loadResearchRun,renderResearchWorkspace,renderResearchNotebook,reloadResearchStore}=ui.createResearchController({
    state,api,formatInteger,formatNumber,formatMoney,formatPct,formatDate,tone,showWorkspace,showToast,createValueChart,bindChartValues,cssColor,renderActivity,openActivity,loadSelectedLog,exportFile,
  });

  function commandCatalog() {
    const commands = [
      { group: "Workspace", icon: "home", title: "Open Overview", subtitle: "Research dashboard", action: "workspace", value: "home" },
      { group: "Workspace", icon: "chart", title: "Open Market lab", subtitle: "Charts, watchlist and industry strength", action: "workspace", value: "market" },
      { group: "Workspace", icon: "backtests", title: "Open Backtest library", subtitle: "Inspect saved runs", action: "workspace", value: "backtests" },
      { group: "Workspace", icon: "compare", title: "Compare saved runs", subtitle: "Normalize curves to 100", action: "workspace", value: "compare" },
      { group: "Workspace", icon: "sliders", title: "Open Strategy library", subtitle: "Read strategy logic and ranges", action: "workspace", value: "strategies" },
      { group: "Workspace", icon: "dataset", title: "Open Dataset explorer", subtitle: "Inspect database coverage and quality", action: "workspace", value: "datasets" },
      { group: "Workspace", icon: "research", title: "Open Research Lab", subtitle: "Robustness, regimes, notebook and reproducibility", action: "workspace", value: "research" },
      { group: "Workspace", icon: "library", title: "Open Library", subtitle: "Strategies, datasets and Market Lab", action: "workspace", value: "library" },
      { group: "Workspace", icon: "forward", title: "Open Forward testing", subtitle: "Paper accounts, sessions and fills", action: "workspace", value: "forward" },
      { group: "Workspace", icon: "ml", title: "Open Machine Learning", subtitle: "Datasets, training, evaluation and prediction", action: "workspace", value: "ml" },
      { group: "Action", icon: "plus", title: "New quick backtest", subtitle: "Run one explicit setup", action: "desk", value: "quick" },
      { group: "Action", icon: "refresh", title: "New top-N replay", subtitle: "Retest saved configurations", action: "desk", value: "replay" },
      { group: "Action", icon: "search", title: "New full strategy search", subtitle: "Two-stage search with confirmation", action: "desk", value: "search" },
      { group: "Studio", icon: "sliders", title: "Open settings", subtitle: "Theme, reading size and layout", action: "settings", value: "" },
      { group: "Studio", icon: "book", title: "Open operating guide", subtitle: "Workspace instructions and shortcuts", action: "help", value: "" },
    ];
    commands.push(...state.runs.map((run) => ({
      group: "Saved runs",
      icon: "backtests",
      title: `${SOURCE_LABELS[run.source] || run.source} · ${run.id}`,
      subtitle: `${run.best_strategy || run.kind} · score ${formatNumber(run.best_score, 3)}`,
      returnValue: run.best_total_return,
      action: "run",
      value: `${run.source}|${run.id}`,
    })));
    commands.push(...state.products.map((item) => ({
      group: "Market symbols",
      icon: "chart",
      title: `${item.name} · ${item.key.toUpperCase()}`,
      subtitle: `${item.theme} · ${item.ticker}`,
      action: "market",
      value: item.key,
    })));
    commands.push(
      ...(state.researchStore?.notebook || []).map((note) => ({
        group: "Research notes",
        icon: "note",
        title: note.title,
        subtitle: String(note.question || note.observations || "").slice(0, 90),
        action: "workspace",
        value: "research",
        tab: "notebook",
      })),
      ...(state.researchStore?.collections || []).map((collection) => ({
        group: "Experiment collections",
        icon: "folder",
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
      || [item.group, item.title, item.subtitle, item.value, item.action === "run" ? formatPct(item.returnValue, 2, true) : ""].join(" ").toLowerCase().includes(needle));
    state.commandItems = items.slice(0, 40);
    state.commandIndex = Math.min(state.commandIndex, Math.max(0, state.commandItems.length - 1));
    ui.renderCommands($("#commandResults"), state.commandItems, state.commandIndex, index => executeCommand(state.commandItems[index]));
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
      marketWorkspace.select(item.value);
      showWorkspace("market");
    }
  }

  const panels = ui.createPanels({state, api, openRun, showToast, chartOptions, bindChartValues, strategyColor, cssColor,
    formatMoney, formatNumber, escapeHtml, loadRuns, librarySelected, compareKey, showWorkspace,
    showTradeDetail, showInspectorView, openActivity, setPressed});

  function setPressed(button, pressed) {
    button.classList.toggle("is-active", pressed);
    button.setAttribute("aria-pressed", String(pressed));
  }

  function selectFilter(selected) {
    $$("button", selected.parentElement).forEach(button => setPressed(button, button === selected));
  }

  function bindEvents() {
    $("#runExportMenu").addEventListener("click", event => {
      if (event.target.closest("button")) $("#runExportMenu").open = false;
    });
    $$(".segmented button, .range-buttons button").forEach(button => setPressed(button, button.classList.contains("is-active")));
    sortableTable("derivedTradesTable", ["trade_id","stock_name","entry_date","exit_date","entry_strategy_name",
      "exit_strategy_name","quantity","entry_price","exit_price","net_pnl","return","holding_days"], renderDerivedTradeInspector);
    sortableTable("tradesTable", ["date","buy","stock_name","strategy_name","price","volume","totalprice","trade_result"], renderTrades);
    $("#tradeMonth").onchange = renderDerivedTradeInspector;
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
    life.listen(document.getElementById("studioApp"),"click", async (event) => {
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
          collapseButton.setAttribute("aria-expanded", String(!collapsed));
          collapseButton.replaceChildren(createIcon(collapsed?"plus":"minus"));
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
        compareWorkspace.select(librarySelected);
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
          if (select) ui.renderMlOptions(select,[{value:"",label:"Load saved preset…"},...presetOptions(form.dataset.kind)],"");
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
      if (target.closest("#homeJobs")) {
        openHomeJob();
        return;
      }
      if (target.closest("#toggleRunDetails, [data-close-run-details]")) {
        const details = $("#runDetails");
        details.hidden = !details.hidden;
        $("#toggleRunDetails").setAttribute("aria-expanded", String(!details.hidden));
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
      const datasetFilter = target.closest("#datasetQualityFilter button");
      if (datasetFilter) {
        state.datasetFilter = datasetFilter.dataset.datasetFilter;
        selectFilter(datasetFilter);
        renderDatasetExplorer();
        return;
      }
      const strategyTypeButton = target.closest("#strategyTypeFilter button");
      if (strategyTypeButton) {
        state.strategyType = strategyTypeButton.dataset.strategyType;
        selectFilter(strategyTypeButton);
        renderStrategyLibrary();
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
      const derivedFilter = target.closest("[data-derived-trade]");
      if (derivedFilter) {
        state.derivedTradeFilter = derivedFilter.dataset.derivedTrade;
        selectFilter(derivedFilter);
        renderDerivedTradeInspector();
        return;
      }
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
        selectFilter(sideButton);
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
    });

    life.listen(document.getElementById("studioApp"),"change", (event) => {
      const target = event.target;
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
          applyPresetToForm(form, preset.options || {}, {type:"preset", name:preset.name});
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
          applyPresetToForm(form, options, {type:"import", name:file.name});
          showToast("Preset JSON imported.", "success");
        }).catch((error) => showToast(`Import failed: ${error.message}`, "error"));
        target.value = "";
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

    life.listen(document.getElementById("studioApp"),"input", (event) => {
      const target = event.target;
      if (target.id === "tradeSearch") {
        state.tradeQuery = target.value;
        state.fillsPage = 0;
        renderTrades();
        return;
      }
      if (target.id === "derivedTradeSearch") {
        state.derivedTradeSymbol = "";
        state.derivedTradeQuery = target.value;
        renderDerivedTradeInspector();
        return;
      }
      if (target.id === "datasetSearch") {
        state.datasetQuery = target.value;
        renderDatasetExplorer();
        return;
      }
      if (target.closest("#deskForm") && !target.matches("[data-preset-file]")) {
        renderQuickSummary();
      }
      if (target.id === "strategyLibrarySearch") {
        state.strategyQuery = target.value;
        renderStrategyLibrary();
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

    life.listen(document.getElementById("studioApp"),"submit", async (event) => {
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
          state.preferenceDefaults = withLedgerDefaults(payload.defaults || state.preferenceDefaults);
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

    life.listen(document.getElementById("studioApp"),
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

    bindActivityControls();
    installThemes();
    $("#settingsSearch").addEventListener("input", (event) => {
      const query = event.target.value.trim().toLowerCase();
      $$("#appearanceSettings .setting-section").forEach((section) => {
        section.hidden = !section.textContent.toLowerCase().includes(query);
      });
      if (query) $(".settings-advanced").open = true;
    });
    const sidebarResizer = $("#sidebarResizer");
    let resizingSidebar = false;
    sidebarResizer?.addEventListener("pointerdown", (event) => {
      resizingSidebar = true;
      sidebarResizer.classList.add("is-dragging");
      sidebarResizer.setPointerCapture?.(event.pointerId);
      event.preventDefault();
    });
    life.listen(document,"pointermove", (event) => {
      if (!resizingSidebar) return;
      const width = Math.max(220, Math.min(380, event.clientX));
      document.documentElement.style.setProperty("--sidebar-width", `${width}px`);
      state.preferences.sidebar_width = width;
    });
    life.listen(document,"pointerup", async () => {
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
    life.listen(window,"hashchange", () => void applyRoute(parseHash(location.hash)));
    life.listen(document,"keydown", (event) => {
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
    ui.renderClock($("#marketClock"));
    try {
      const [runs, products, strategies, defaults, jobs, savedPreferences, presetData, researchStore] = await Promise.all([
        connected(getRuns()),
        api("/api/products"),
        api("/api/strategies"),
        api("/api/defaults"),
        api("/api/jobs"),
        api("/api/preferences"),
        api("/api/presets"),
        api("/api/research-store"),
      ]);
      state.runs = runs.runs;
      void resolveMissingOrigins(state.runs);
      state.products = products.products || [];
      state.strategies = strategies.strategies || [];
      state.defaults = defaults;
      editor.installSettings();
      state.jobs = validJobs(jobs.jobs);
      state.preferenceDefaults = withLedgerDefaults(savedPreferences.defaults || { ...DEFAULT_PREFERENCES });
      state.presets = presetData.presets || [];
      state.researchStore = researchStore;
      try {
        const savedLayouts = JSON.parse(localStorage.getItem("quantStudioLayouts") || "[]");
        state.savedLayouts = Array.isArray(savedLayouts) ? savedLayouts : [];
      } catch {
        state.savedLayouts = [];
      }
      state.jobs.forEach((job) => state.knownJobStates.set(job.job_id, job.status));
      let appearance = migrateLedgerAppearance(savedPreferences.preferences || state.preferenceDefaults);
      applyPreferences(appearance, true);
      marketWorkspace.setRange(state.preferences.default_timeframe || "6m");
      const route = parseHash(location.hash);
      const requestedTab = route.view === "run" ? route.source : route.tab || new URLSearchParams(location.search).get("tab");
      renderRuns();
      renderActivity();
      renderHomeDashboard();
      renderComparePicker();
      renderStrategyLibrary();
      await applyRoute(route, true);
      if (
        requestedTab
        && state.detail
        && ["trades", "fills", "analytics", "risk", "optimization", "leaderboard", "configuration", "files"].includes(requestedTab)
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
      life.interval(refreshJobs, 2400);
    } catch (error) {
      setConnection(false);
      ui.renderRunError($("#runList"), error.message);
      showToast(error.message, "error");
    }
  }

  void initialize();
  return () => {leaveInspection();life.dispose();};
}
