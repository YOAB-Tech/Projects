function createPanels({state, api, openRun, showToast, chartOptions, strategyColor, formatMoney,
    formatNumber, escapeHtml, loadRuns, librarySelected, compareKey, showWorkspace, showTradeDetail, openActivity}) {
  const $ = selector => document.querySelector(selector);
  const grid = $("#inspector .analysis-column");
  const controls = $("#layoutTools");
  const preset = $("#layoutPreset");
  const elements = new Map(Array.from(grid.querySelectorAll("[data-panel]"), el => [el.dataset.panel, el]));
  const storageKey = "studio.panels.v6";
  const experiments = new Map();
  const profiles = {
    Focus: {Equity: 12, Blotter: 12},
    Terminal: {Equity: 6, Candles: 6, Blotter: 12},
    Research: {Equity: 6, Comparison: 6, Blotter: 12},
    Portfolio: {Equity: 12, Blotter: 12},
  };
  let editing = false;
  let dragged = null;
  let price = null;
  let peer = null;
  let comparisonId = 0;
  let priceId = 0;
  let currentSymbol = "";
  let indicator = true;

  function builtIn(name) {
    return [...elements.keys()].map(id => ({
      id, width: profiles[name][id] || 12, hidden: !profiles[name][id],
      collapsed: name === "Focus" && id === "Blotter", height: 0, floating: false,
    }));
  }
  function valid(items) {
    return Array.isArray(items) && items.length === elements.size
      && new Set(items.map(item => item?.id)).size === elements.size
      && items.every(item => elements.has(item?.id) && Number.isInteger(item.width)
        && item.width >= 3 && item.width <= 12 && Number.isFinite(item.height)
        && item.height >= 0 && item.height <= 1600
        && ["hidden", "collapsed", "floating"].every(k => typeof item[k] === "boolean"));
  }
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(storageKey)) || {}; } catch { /* reset invalid state */ }
  const custom = new Map(Object.entries(saved.custom || {}).filter(([,items]) => valid(items)));
  let active = Object.hasOwn(profiles, saved.active) || custom.has(saved.active) ? saved.active : "Focus";
  let panels = valid(saved.panels) ? saved.panels : builtIn("Focus");
  const get = id => panels.find(item => item.id === id);
  const hiddenFields = new Set(Array.isArray(saved.hiddenFields) ? saved.hiddenFields : []);
  const persist = () => localStorage.setItem(storageKey, JSON.stringify({active, panels,
    hiddenFields:[...hiddenFields], custom:Object.fromEntries(custom)}));
  const fieldStyles = document.createElement("style");
  document.head.append(fieldStyles);
  function fieldControls() {
    const rules = [];
    const menus = [];
    for (const [label, id] of [["Metrics","kpiStrip"], ["Trades","derivedTradesTable"],
        ["Fills","tradesTable"], ["Leaderboard","leaderboardTable"]]) {
      const kpi = id === "kpiStrip";
      const fields = [...$("#" + id).querySelectorAll(kpi ? ".kpi span" : "thead th")];
      if (!fields.length) continue;
      const options = fields.map((header, index) => {
        const name = header.textContent.trim();
        const key = id + "/" + index + "/" + name;
        const hidden = hiddenFields.has(key);
        if (hidden) rules.push(`#inspector #${id} ${kpi ? ".kpi" : "tr > *"}:nth-child(${index + 1}) { display:none !important }`);
        const title = id === "derivedTradesTable" && [7,8].includes(index) ? name + " price" : name;
        return `<label><input type="checkbox" data-visibility="${escapeHtml(key)}" ${hidden ? "" : "checked"}>${escapeHtml(title)}</label>`;
      });
      menus.push(`<details class="visibility-menu"><summary>${label}</summary><div>${options.join("")}</div></details>`);
    }
    fieldStyles.textContent = rules.join("\n");
    return menus.join("");
  }
  $("#toggleBlotter").onclick = () => {
    const item = get("Blotter");
    item.collapsed = !item.collapsed;
    render();
  };

  function render() {
    preset.replaceChildren(...[...Object.keys(profiles), ...custom.keys()].map(name => new Option(name, name)));
    preset.value = active;
    controls.hidden = !editing;
    grid.classList.toggle("editing", editing);
    controls.innerHTML = panels.map(item => `<label><input type="checkbox" data-panel-toggle="${item.id}" ${item.hidden ? "" : "checked"}>${item.id}</label>`).join("") +
      '<button type="button" class="small-button" id="savePanels">Save as…</button><button type="button" class="small-button" id="duplicatePanels">Duplicate</button><button type="button" class="small-button" id="resetPanels">Restore defaults</button>' + fieldControls();
    $("#toggleBlotter").textContent = get("Blotter").collapsed ? "Expand" : "Collapse";
    panels.forEach((item, index) => {
      const el = elements.get(item.id);
      el.style.order = index;
      el.hidden = item.hidden;
      el.style.gridColumn = "span " + item.width;
      el.style.setProperty("--panel-size", item.height ? item.height + "px" : "clamp(315px, 48vh, 690px)");
      el.classList.toggle("folded", item.collapsed);
      el.classList.toggle("floating", item.floating);
      el.style.left = item.floating && Number.isFinite(item.left) ? item.left + "px" : "";
      el.style.top = item.floating && Number.isFinite(item.top) ? item.top + "px" : "";
      const header = el.querySelector(".dock-head");
      header.draggable = editing;
      header.querySelector("[data-float]").textContent = item.floating ? "Dock" : "Float";
      header.querySelector("[data-fold]").textContent = item.collapsed ? "Expand" : "Collapse";
    });
    $("#editLayout").textContent = editing ? "Done" : "Edit layout";
    for (const [id, button] of [["Equity","#viewEquity"],["Candles","#viewPrice"],["Comparison","#splitCompare"]]) {
      $(button).classList.toggle("is-active", !get(id).hidden && !get(id).collapsed);
    }
    if (state.detail && !get("Candles").hidden && !price && !state.selectedTradeId) void showPrice();
    if (state.detail && !get("Comparison").hidden && !peer) void showPeer();
    persist();
  }
  function expand(id) {
    Object.assign(get(id), {hidden:false, collapsed:false});
    render();
  }
  function focus(id) {
    const other = id === "Equity" ? "Candles" : "Equity";
    if (active === "Focus") get(other).hidden = true;
    expand(id);
  }
  $("#viewPrice").onclick = () => focus("Candles");
  $("#viewEquity").onclick = () => focus("Equity");
  $("#splitCompare").onclick = () => {
    const comparison = get("Comparison");
    comparison.hidden = !comparison.hidden;
    comparison.collapsed = false;
    comparison.width = 6;
    const main = get("Equity").hidden ? get("Candles") : get("Equity");
    main.width = comparison.hidden ? 12 : 6;
    if (!comparison.hidden) {
      panels = panels.filter(p => p !== comparison);
      panels.splice(panels.indexOf(main) + 1, 0, comparison);
    }
    render();
  };
  $("#editLayout").onclick = () => { editing = !editing; render(); };
  preset.onchange = () => {
    active = preset.value;
    panels = custom.has(active) ? structuredClone(custom.get(active)) : builtIn(active);
    render();
    if (active === "Research") $('[data-tab="analytics"]').click();
    if (active === "Terminal") $('[data-tab="trades"]').click();
    if (active === "Portfolio") showWorkspace("forward");
  };
  controls.onchange = event => {
    const key = event.target.dataset.visibility;
    if (key) {
      if (!event.target.closest("details").querySelector(":checked")) {
        event.target.checked = true;
        return;
      }
      if (event.target.checked) hiddenFields.delete(key);
      else hiddenFields.add(key);
      fieldControls();
      persist();
      return;
    }
    const item = get(event.target.dataset.panelToggle);
    if (item) { item.hidden = !event.target.checked; render(); }
  };
  controls.onclick = event => {
    if (event.target.id === "resetPanels") {
      hiddenFields.clear();
      active = "Focus";
      panels = builtIn(active);
    } else if (["savePanels", "duplicatePanels"].includes(event.target.id)) {
      const name = prompt("Layout name", active + " copy")?.trim();
      if (!name || Object.hasOwn(profiles, name)) return;
      if (custom.has(name) && !confirm("Replace saved layout " + name + "?")) return;
      active = name;
      custom.set(name, structuredClone(panels));
    } else return;
    render();
  };

  for (const [id, el] of elements) {
    const header = document.createElement("div");
    header.className = "dock-head";
    header.innerHTML = `<strong>${id}</strong><button type="button" data-fold></button><button type="button" data-float></button><button type="button" data-hide>Hide</button>`;
    el.prepend(header);
    header.onclick = event => {
      const item = get(id);
      if (event.target.hasAttribute("data-fold")) item.collapsed = !item.collapsed;
      else if (event.target.hasAttribute("data-hide")) item.hidden = true;
      else if (event.target.hasAttribute("data-float")) item.floating = !item.floating;
      else return;
      render();
    };
    header.ondragstart = event => {
      if (!editing) return event.preventDefault();
      dragged = id;
      event.dataTransfer.setData("text/plain", id);
    };
    el.ondragover = event => { if (editing && dragged) event.preventDefault(); };
    el.ondrop = event => {
      if (!editing || !dragged) return;
      event.preventDefault();
      const target = panels.indexOf(get(id));
      const item = get(dragged);
      panels.splice(panels.indexOf(item), 1);
      panels.splice(target, 0, item);
      render();
    };
    header.ondragend = event => {
      const item = get(id);
      if (editing && item.floating && event.clientX) {
        item.left = Math.max(0, Math.min(innerWidth - 260, event.clientX - 90));
        item.top = Math.max(50, Math.min(innerHeight - 90, event.clientY - 14));
        render();
      }
      dragged = null;
    };
    const grip = document.createElement("div");
    grip.className = "panel-grip";
    grip.title = "Drag to resize width and height";
    el.append(grip);
    grip.onpointerdown = event => {
      if (!editing) return;
      const item = get(id);
      const rect = el.getBoundingClientRect();
      grip.setPointerCapture(event.pointerId);
      grip.onpointermove = e => {
        item.width = Math.max(3, Math.min(12, Math.round((e.clientX - rect.left) * 12 / grid.clientWidth)));
        item.height = Math.max(220, Math.min(1600, e.clientY - rect.top));
        el.style.gridColumn = "span " + item.width;
        el.style.setProperty("--panel-size", item.height + "px");
      };
      grip.onlostpointercapture = () => { grip.onpointermove = null; render(); };
    };
  }

  function zen(enabled) {
    document.body.classList.toggle("zen", enabled);
    $("#zenMode").textContent = enabled ? "Exit Zen" : "Zen";
  }
  $("#zenMode").onclick = () => zen(!document.body.classList.contains("zen"));
  document.addEventListener("keydown", e => { if (e.key === "Escape") zen(false); });
  document.addEventListener("click", event => {
    if (event.target.closest("[data-workspace],[data-nav]")) zen(false);
  });
  $("#toggleRail").onclick = () => {
    const collapsed = document.body.classList.toggle("rail-collapsed");
    localStorage.setItem("studio.rail", String(collapsed));
  };
  document.body.classList.toggle("rail-collapsed", localStorage.getItem("studio.rail") === "true");
  $("#railJobs").onclick = () => openActivity(true);

  function dispose(view) {
    view?.observer.disconnect();
    view?.chart.remove();
  }
  function createChart(host) {
    host.replaceChildren();
    const chart = LightweightCharts.createChart(host, chartOptions(host, true));
    const observer = new ResizeObserver(() => {
      if (host.clientWidth && host.clientHeight) chart.resize(host.clientWidth, host.clientHeight);
    });
    observer.observe(host);
    return {chart, observer};
  }
  async function showPeer() {
    const id = ++comparisonId;
    dispose(peer);
    peer = null;
    const host = $("#peerChart");
    const path = $("#peerRun").value;
    host.textContent = path ? "Loading…" : "Select another saved experiment.";
    if (!path) return;
    try {
      const result = await api("/api/runs/" + path);
      if (id !== comparisonId) return;
      peer = createChart(host);
      peer.line = peer.chart.addLineSeries({color:state.preferences.accent_color, lineWidth:2});
      peer.line.setData(result.points.map(p => ({time:p.date, value:p.portfolio_value})));
      peer.chart.timeScale().fitContent();
    } catch (error) { if (id === comparisonId) host.textContent = error.message; }
  }
  $("#peerRun").onchange = showPeer;

  function markers() {
    if (!price) return;
    const prefs = state.preferences;
    const filter = $("#markerMode").value;
    const dots = [];
    const days = new Set(price.data.candles.map(c => c.time));
    price.markers = new Map();
    const linked = new Map();
    const keyFor = (entry, date, value, strategy, execution) =>
      String(execution || [date, value, strategy, entry].join("|"));
    for (const trade of state.analytics.trades) {
      if (trade.symbol !== currentSymbol || (filter === "selected" && trade.trade_id !== state.selectedTradeId)) continue;
      for (const fill of trade.entry_fills || []) {
        linked.set(keyFor(true, fill.date, fill.price, fill.strategy_id, fill.execution_id), trade.trade_id);
      }
      linked.set(keyFor(false, trade.exit_date, trade.exit_price, trade.exit_strategy_id, trade.exit_execution_id), trade.trade_id);
    }
    for (const fill of state.operations) {
      const {buy:entry, date, price:value, strategy_id:strategy, execution_id:execution} = fill;
      if (fill.name !== currentSymbol || !prefs.show_trade_markers || !days.has(date)
          || filter === (entry ? "exits" : "entries")) continue;
      const key = keyFor(entry, date, value, strategy, execution);
      const tradeId = linked.get(key);
      if (filter === "selected" && !tradeId) continue;
      const id = key + "/" + dots.length;
      if (tradeId) price.markers.set(id, tradeId);
      dots.push({time:date, id, position:entry ? "belowBar" : "aboveBar",
        shape:entry ? prefs.entry_shape : prefs.exit_shape,
        color:prefs.strategy_colors ? strategyColor(strategy) : entry ? prefs.entry_color : prefs.exit_color,
        text:prefs.marker_labels && (state.operations.length < 120 || (tradeId && tradeId === state.selectedTradeId))
          ? `${entry ? "Buy" : "Sell"} ${formatNumber(value, 2)}` : ""});
    }
    price.series.setMarkers(dots.sort((a,b) => a.time.localeCompare(b.time)));
  }

  let previousIndicator;
  function appearance() {
    const p = state.preferences;
    if (previousIndicator !== p.indicators) {
      previousIndicator = indicator = p.indicators;
    }
    if (peer) {
      const {layout, grid, crosshair} = chartOptions($("#peerChart"), true);
      peer.chart.applyOptions({layout, grid, crosshair});
      peer.line.applyOptions({color:p.accent_color, lineWidth:p.chart_line_width});
    }
    if (!price) return;
    const {layout, grid, crosshair} = chartOptions($("#tradePriceChart"), true);
    price.chart.applyOptions({layout, grid, crosshair});
    price.series.applyOptions({upColor:p.candle_up, downColor:p.candle_down,
      wickUpColor:p.wick_up, wickDownColor:p.wick_down, borderVisible:false});
    price.volume.applyOptions({visible:p.show_volume});
    price.sma.applyOptions({visible:indicator, color:p.accent_color});
    $("#toggleSma").classList.toggle("is-active", indicator);
    markers();
  }
  function selectPeriod(trade) {
    if (!price) return;
    const first = trade?.entry_date || state.equity.dates[0];
    const last = trade?.exit_date || state.equity.dates.at(-1);
    const dates = price.data.candles.map(c => c.time);
    const start = dates.findIndex(d => d >= first);
    const end = dates.findLastIndex(d => d <= last);
    if (start >= 0 && end >= start) price.chart.timeScale().setVisibleLogicalRange({from:start - 10, to:end + 10});
    else price.chart.timeScale().fitContent();
  }
  async function showPrice(trade) {
    const id = ++priceId;
    const symbol = $("#tradeSymbol").value;
    const host = $("#tradePriceChart");
    if (price && symbol === currentSymbol) {
      markers();
      selectPeriod(trade);
      return;
    }
    currentSymbol = symbol;
    dispose(price);
    price = null;
    $("#priceReadout").textContent = "";
    host.textContent = symbol ? "Loading…" : "No recorded stock universe.";
    if (!symbol) return;
    const saved = state.detail.run_config;
    const provider = (saved?.settings || saved || {}).data_provider || "yfinance";
    try {
      const data = await api(`/api/market/series?key=${encodeURIComponent(symbol)}&range=all&provider=${provider}`);
      if (id !== priceId) return;
      price = {...createChart(host), data};
      const chart = price.chart;
      price.series = chart.addCandlestickSeries({priceLineVisible:false});
      price.series.setData(data.candles);
      price.volume = chart.addHistogramSeries({priceScaleId:"volume", priceFormat:{type:"volume"}, lastValueVisible:false, priceLineVisible:false});
      price.volume.priceScale().applyOptions({scaleMargins:{top:0.83, bottom:0}});
      price.volume.setData(data.volume.map(v => ({time:v.time, value:v.value, color:(v.up ? state.preferences.candle_up : state.preferences.candle_down) + "60"})));
      price.sma = chart.addLineSeries({lineWidth:1, priceLineVisible:false, lastValueVisible:false});
      price.sma.setData(data.sma20);
      const readout = bar => { $("#priceReadout").textContent = bar
        ? `${bar.time}   O ${bar.open}   H ${bar.high}   L ${bar.low}   C ${bar.close}` : `${provider} · daily cache`; };
      readout();
      chart.subscribeCrosshairMove(event => readout(event.seriesData.get(price.series)));
      chart.subscribeClick(event => {
        const tradeId = price.markers.get(event.hoveredObjectId);
        if (tradeId) showTradeDetail(tradeId);
      });
      appearance();
      selectPeriod(trade);
    } catch (error) { if (id === priceId) host.textContent = error.message; }
  }
  $("#tradeSymbol").onchange = () => {
    state.selectedTradeId = null;
    $("#tradeDetail").hidden = true;
    $(".derived-trade-row.is-selected")?.classList.remove("is-selected");
    $("#tradeChartTitle").textContent = "Daily prices";
    void showPrice();
  };
  $("#markerMode").onchange = markers;
  $("#fitPrice").onclick = () => selectPeriod();
  $("#toggleSma").onclick = () => { indicator = !indicator; appearance(); };
  function clearTrade() {
    $("#tradeChartTitle").textContent = "Daily prices";
    markers();
  }
  function focusTrade(trade) {
    $("#tradeSymbol").value = trade.symbol;
    focus("Candles");
    void showPrice(trade);
  }

  function renderTabs() {
    const tabs = $("#experimentTabs");
    tabs.hidden = experiments.size < 2;
    tabs.replaceChildren();
    for (const [key, run] of experiments) {
      const tab = document.createElement("button");
      tab.className = "text-button";
      tab.type = "button";
      tab.textContent = run.kind + " · " + run.id;
      tab.classList.toggle("is-active", key === compareKey(state.detail.run));
      tab.onclick = () => openRun(run.source, run.id, run.candidate);
      const close = document.createElement("button");
      close.textContent = "×";
      close.title = "Close experiment";
      close.onclick = () => {
        experiments.delete(key);
        if (key === compareKey(state.detail.run) && experiments.size) {
          const next = [...experiments.values()].at(-1);
          void openRun(next.source, next.id, next.candidate);
        }
        renderTabs();
      };
      tabs.append(tab, close);
    }
  }
  function open() {
    priceId++;
    comparisonId++;
    dispose(price);
    dispose(peer);
    price = peer = null;
    const {run, run_config: config, leaderboard} = state.detail;
    experiments.set(compareKey(run), {...run, candidate:state.candidate});
    renderTabs();
    const symbols = new Set([...state.operations.map(o => o.name),
      ...Object.keys(config?.stocks || config?.settings?.products || {})]);
    $("#tradeSymbol").replaceChildren(...Array.from(symbols, name => new Option(name, name)));
    $("#tradeChartTitle").textContent = "Daily prices";
    const other = $("#peerRun");
    other.replaceChildren();
    if (run.source === "replay") {
      for (const row of leaderboard.rows) {
        if (row.custom_rank === state.candidate || row.error) continue;
        other.add(new Option(`Rank ${row.custom_rank} · source #${row.source_run}`, `replay/${run.id}/equity?candidate=${row.custom_rank}`));
      }
    }
    for (const saved of state.runs.filter(s => s.status === "completed" && compareKey(s) !== compareKey(run))) {
      other.add(new Option(saved.kind + " · " + saved.id, `${saved.source}/${saved.id}/equity`));
    }
    render();
  }

  async function move(run, action) {
    await api("/api/runs/" + action, {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({source:run.source, id:run.id, confirm:true})});
    const key = compareKey(run);
    librarySelected.delete(key);
    experiments.delete(key);
    if (state.detail && compareKey(state.detail.run) === key) {
      state.detail = state.selectedRun = null;
      $("#inspector").hidden = true;
    }
  }
  async function renderTrash() {
    const host = $("#trashList");
    const {runs} = await api("/api/runs?trash=1");
    host.textContent = runs.length ? "" : "Trash is empty.";
    for (const run of runs) {
      const row = document.createElement("button");
      row.className = "v5-link-row";
      row.textContent = "Restore " + run.kind + " · " + run.id;
      row.title = run.directory;
      row.onclick = async () => {
        try { await move(run, "restore"); await loadRuns(); await renderTrash(); }
        catch (error) { showToast(error.message, "error"); }
      };
      host.append(row);
    }
  }
  $("#openTrash").onclick = async () => {
    const host = $("#trashList");
    host.hidden = !host.hidden;
    if (!host.hidden) await renderTrash();
  };
  $("#trashSelected").onclick = async () => {
    const runs = state.runs.filter(run => librarySelected.has(compareKey(run)));
    if (!runs.length) return;
    const list = runs.map(r => r.directory).join("\n");
    if (!confirm("Move these local result folders to recoverable trash? A trashed search cannot start new replays until restored.\n\n" + list)) return;
    try {
      for (const run of runs) await move(run, "trash");
      showToast("Moved to local trash.", "success");
    } catch (error) { showToast(error.message, "error"); }
    finally {
      await loadRuns();
      if (!$("#trashList").hidden) await renderTrash();
    }
  };
  return {open, expand, focusTrade, clearTrade, appearance};
}
