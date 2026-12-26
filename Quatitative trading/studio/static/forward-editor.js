"use strict";

// Drafts only populate the creation form. Existing accounts keep their snapshots.
function createForwardEditor({form, el, state, editor, api}) {
  const fields = form.elements;
  const source = el("forwardSource");
  const candidate = el("forwardCandidate");
  const universe = el("forwardUniverse");
  const origin = el("forwardOrigin");
  const draft = el("forwardDraft");
  function picker(root, name) {
    const search = root.querySelector("input");
    const list = root.querySelector(".picker-list");
    const count = root.querySelector("summary span");
    let boxes = [];
    search.oninput = () => {
      const query = search.value.trim().toLowerCase();
      for (const box of boxes) {
        const label = box.parentElement;
        label.hidden = !(label.textContent + " " + box.value).toLowerCase().includes(query);
      }
      root.querySelector('[data-check="all"]').textContent = query ? "All matches" : "All";
      root.querySelector('[data-check="clear"]').textContent = query ? "Clear matches" : "Clear";
    };
    search.onkeydown = event => { if (event.key === "Enter") event.preventDefault(); };
    for (const button of root.querySelectorAll("[data-check]")) {
      button.onclick = () => {
        for (const box of boxes) if (!box.parentElement.hidden) box.checked = button.dataset.check === "all";
        update();
      };
    }
    return {
      populate(items) {
        boxes = items.map(([value, text]) => {
          const label = document.createElement("label");
          const box = Object.assign(document.createElement("input"), {type:"checkbox", name, value});
          label.append(box, text);
          return box;
        });
        list.replaceChildren(...boxes.map(box => box.parentElement));
      },
      set(keys) {
        search.value = "";
        search.oninput();
        for (const box of boxes) box.checked = keys.includes(box.value);
        list.scrollTop = 0;
        root.open = !keys.length;
      },
      selected() {
        const keys = boxes.filter(box => box.checked).map(box => box.value);
        count.textContent = keys.length + " / " + boxes.length + " selected";
        return keys;
      },
    };
  }
  const strategies = picker(el("forwardStrategies"), "strategy_ids");
  const products = picker(el("forwardStocks"), "symbols");
  const savedStocks = el("forwardSavedUniverse");
  let catalog;
  savedStocks.onchange = () => {
    const saved = state.defaults.organization.universes[savedStocks.value];
    if (!saved?.available) return;
    symbolOrder = [...saved.keys];
    products.set(symbolOrder);
    update();
  };
  el("forwardStocks").addEventListener("click", event => {
    if (event.target.matches("input[type=checkbox], [data-check]")) savedStocks.value = "";
  });
  const record = value => value && typeof value === "object" && !Array.isArray(value);
  let order = [], symbolOrder = [], request = 0, pending = false;
  function error(message) {
    el("forwardFormError").textContent = message;
    el("forwardFormError").hidden = !message;
  }

  function update() {
    const ids = strategies.selected();
    const symbols = products.selected();
    const {stock_tags, strategy_scopes} = editor.collect(universe);
    for (const block of form.querySelectorAll("[data-params]")) {
      const id = block.dataset.params;
      block.hidden = !ids.includes(id);
      const scope = strategy_scopes[id];
      const count = symbols.filter(key => !scope || stock_tags[key]?.some(tag => scope.includes(tag))).length;
      const hint = block.querySelector("[data-eligible]");
      hint.textContent = count + "/" + symbols.length + " eligible stocks";
      hint.classList.toggle("negative", count === 0);
      for (const input of block.querySelectorAll("[data-param]")) {
        input.disabled = block.hidden;
        input.classList.toggle("changed", input.value !== input.defaultValue);
      }
    }
    el("forwardParameters").querySelector("summary").textContent =
      "Strategy parameters · " + ids.length + " strategies · " + symbols.length + " stocks";
  }

  function apply({config, ids, stocks, settings, title, manual = false}) {
    const catalog = new Map(state.strategies.map(item => [item.class_name, item]));
    if (!record(config) || !Array.isArray(ids) || (!ids.length && !manual)) throw Error("Select a configuration with at least one strategy.");
    const invalid = [];
    for (const id of new Set([...ids, ...Object.keys(config)])) {
      const item = catalog.get(id);
      if (!item || !ids.includes(id)) { invalid.push(id); continue; }
      const spec = Object.hasOwn(config, id) ? config[id] : {};
      if (!record(spec)) throw Error("Expected signal and sizing groups for " + id);
      for (const [group, values] of Object.entries(spec)) {
        const defaults = group === "functionparameter" ? item.function_defaults
          : group === "sizerparameter" ? item.sizer_defaults : null;
        if (!defaults || !record(values)) throw Error("Unknown parameter group " + id + "." + group);
        for (const [key, value] of Object.entries(values)) {
          if (!Object.hasOwn(defaults, key) || !Number.isFinite(value)) invalid.push(id + "." + key);
        }
      }
    }
    if (stocks === undefined) {
      stocks = state.products.map(item => item.key);
      title += " No stock list supplied. All " + stocks.length + " configured stocks selected.";
    }
    if (!Array.isArray(stocks) && !record(stocks)) throw Error("Expected a stock list or name-to-symbol mapping.");
    const entries = Array.isArray(stocks) ? stocks : Object.keys(stocks);
    if (!manual && !entries.length) throw Error("The supplied stock list is empty.");
    const keys = entries.map(entry => {
      const key = record(entry) ? entry.product_key : entry;
      const symbol = Array.isArray(stocks) ? entry?.symbol : stocks[key];
      const product = typeof key === "string" && state.products.find(item =>
        item.key === key || item.symbol === key || item.canonical === key || item.ticker === key || item.name === key);
      if (!product || (symbol !== undefined && ![product.symbol, product.canonical].includes(symbol))) invalid.push(String(key));
      return product?.key;
    });
    const options = {...editor.defaults(), ...settings};
    if (!["tushare", "yfinance"].includes(options.data_provider)) invalid.push("price provider");
    for (const [name, values] of [["stock_tags", options.stock_tags], ["strategy_scopes", options.strategy_scopes]]) {
      if (!record(values)) throw Error("Invalid " + name);
      for (const [key, value] of Object.entries(values)) {
        if (value === null && name === "strategy_scopes") continue;
        if (!Array.isArray(value) || value.some(v => typeof v !== "string")) invalid.push(name + "." + key);
      }
    }
    if (invalid.length) throw Error("Review unavailable or invalid settings: " + invalid.join(", "));
    const engine = {...state.defaults.engine, ...(settings.engine_settings || settings.engine)};
    if (!["t+1", "t+0"].includes(engine.mode)) throw Error("Unknown settlement mode");
    order = [...ids];
    symbolOrder = keys;
    strategies.set(ids);
    products.set(keys);
    savedStocks.value = "";
    universe.innerHTML = editor.universeFields(options);
    universe.querySelector("[data-provider]").name = "data_provider";
    if (!fields.start_date.value) fields.start_date.value = new Date().toLocaleDateString("sv-SE", {timeZone:"Asia/Shanghai"});
    fields.initial_capital.value = engine.cash;
    fields.commission.value = engine.commission;
    fields.stamp_duty.value = engine.stamp;
    fields.slippage.value = engine.slippage;
    fields.settlement_mode.value = engine.mode;
    fields.skip_invalid_history.checked = false;
    for (const input of form.querySelectorAll("[data-param]")) {
      const spec = config[input.closest("[data-params]").dataset.params];
      input.value = spec?.[input.dataset.group]?.[input.dataset.param] ?? input.defaultValue;
    }
    origin.classList.remove("negative");
    origin.textContent = title;
    draft.hidden = draft.disabled = false;
    error("");
    pending = false;
    update();
  }

  function fromRun(detail) {
    const saved = detail.run_config?.settings || detail.run_config;
    const config = detail.best_strategy?.configuration;
    const row = detail.best_strategy?.record || {};
    const stocks = saved?.products || saved?.stocks;
    if (!stocks || !saved.engine_settings || !record(config) || !Object.keys(config).length)
      throw Error("Incomplete snapshot. Paste the selected strategy parameters under Custom JSON.");
    const id = detail.run.source + "/" + detail.run.id;
    const rank = detail.run.source === "replay" ? row.custom_rank : row.run;
    const label = detail.run.source === "replay" ? " · rank " + rank + " · source #" + row.source_run
      : detail.run.source === "search" ? " · candidate #" + rank : "";
    const ids = row.strategy?.split("+") || Object.keys(config);
    if (ids.some(key => !Object.hasOwn(config, key))) throw Error("Incomplete strategy parameters for " + detail.run.id);
    apply({config, ids, stocks, settings: {...saved, data_provider: saved.data_provider || "yfinance",
      stock_tags: saved.stock_tags || {}, strategy_scopes: saved.strategy_scopes || {}},
      title: detail.run.id + label + (saved.stock_tags ? "" : " · Older snapshot, review tags and scopes.")});
    mode(true);
    source.value = id;
    showSource();
    if (!el("forwardCandidateField").hidden) candidate.value = rank || "";
    el("forwardCandidates").replaceChildren(...(detail.leaderboard?.rows || []).map(row =>
      new Option("Score " + Number(row.score).toFixed(3), row.custom_rank ?? row.run)));
    el("forwardCreatePanel").open = true;
    el("forwardParameters").open = false;
  }

  function mode(importing) {
    el("forwardManual").setAttribute("aria-pressed", String(!importing));
    el("forwardImport").setAttribute("aria-pressed", String(importing));
    el("forwardSources").hidden = !importing;
  }
  function showSource() {
    const replay = source.value.startsWith("replay/");
    el("forwardCandidateField").hidden = !(replay || source.value.startsWith("search/"));
    el("forwardCandidateLabel").textContent = replay ? "Replay rank" : "Search candidate number";
    candidate.value = "";
    el("forwardCandidates").replaceChildren();
    el("forwardCustom").hidden = source.value !== "json";
    el("forwardLoad").textContent = source.value === "json" ? "Apply JSON" : "Reload configuration";
  }
  function reset() {
    request++;
    mode(false);
    source.value = "json";
    showSource();
    strategies.populate(state.strategies.map(item => [item.class_name, item.name || item.class_name]));
    catalog = state.products;
    savedStocks.innerHTML = stockUniverseOptions(state);
    products.populate(state.products.map(item => [item.key, item.name + " · " + item.canonical]));
    el("forwardFields").innerHTML = state.strategies.map(s => editor.parameters(s, "forward-")).join("");
    apply({config: {}, ids: [], stocks: [], settings: {}, manual:true, title: "Select strategies and stocks, then adjust their parameters below."});
    el("forwardParameters").open = false;
  }

  function open(fresh) {
    const prior = source.value;
    source.replaceChildren(new Option("Custom JSON · file or paste", "json"));
    for (const p of state.presets.filter(p => p.kind === "quick")) source.add(new Option("Preset · " + p.name, "preset/" + p.id));
    for (const run of state.runs.filter(r => r.status === "completed" && r.source !== "legacy")) {
      source.add(new Option(run.kind.toUpperCase() + " · " + run.id, run.source + "/" + run.id));
    }
    source.value = prior || "json";
    if (fresh || !el("forwardCreatePanel").open || catalog !== state.products) reset();
  }
  function dirty(message) {
    request++;
    pending = true;
    draft.hidden = draft.disabled = true;
    origin.classList.remove("negative");
    origin.textContent = message;
    error("");
  }
  function importError(e) {
    origin.classList.add("negative");
    origin.textContent = e.message;
  }
  el("forwardManual").onclick = () => {
    if (el("forwardSources").hidden) return;
    request++;
    mode(false);
    candidate.value = "";
    el("forwardStrategies").open = el("forwardStocks").open = true;
    pending = draft.hidden = draft.disabled = false;
    origin.classList.remove("negative");
    origin.textContent = "Edit the current selections and parameters below.";
    error("");
  };
  el("forwardImport").onclick = () => {
    if (!el("forwardSources").hidden) return;
    mode(true);
    source.value = "json";
    showSource();
    load();
  };
  source.addEventListener("change", () => { showSource(); load(); });
  candidate.addEventListener("input", () => dirty("Confirm the candidate number with Enter or leave the field."));
  candidate.addEventListener("change", load);
  candidate.addEventListener("keydown", event => {
    if (event.key === "Enter") { event.preventDefault(); candidate.blur(); }
  });
  el("forwardJson").addEventListener("input", () => {
    el("forwardJsonFile").value = "";
    load();
  });
  el("forwardJsonFile").addEventListener("change", async event => {
    const file = event.target.files[0];
    if (!file) return;
    dirty("Reading configuration…");
    const token = request;
    el("forwardJson").value = "";
    try {
      if (file.size > 2000000) throw Error("Choose a JSON file under 2 MB.");
      const text = await file.text();
      if (token !== request) return;
      el("forwardJson").value = text;
      load();
    } catch (e) { if (token === request) importError(e); }
  });

  function custom(raw, title) {
    if (!record(raw)) throw Error("Expected a JSON configuration object.");
    const data = raw.options ?? raw;
    const run = data.run_configuration ?? data.run_config;
    const settings = {...data, ...data.assumptions, ...(run?.settings ?? run)};
    if (data.scopes) settings.strategy_scopes = data.scopes;
    const engine = {...(settings.engine_settings ?? settings.engine)};
    for (const [field, key] of Object.entries({initial_capital:"cash", commission:"commission",
      stamp_duty:"stamp", slippage:"slippage", settlement_mode:"mode"})) {
      if (settings[field] !== undefined) engine[key] = settings[field];
    }
    settings.engine_settings = engine;
    const ids = data.strategy_ids ?? data.record?.strategy?.split("+") ?? data.strategies;
    const config = data.configuration ?? data.strategy_parameters ?? data.parameter_overrides
      ?? data.parameters ?? (ids ? {} : data);
    const strategyIds = ids ?? Object.keys(config);
    if (!Array.isArray(strategyIds)) throw Error("Expected a list of strategy IDs.");
    const quick = data.strategies && (data.strategy_parameters || raw.kind === "quick");
    const stockField = ["stocks", "products", "symbols"].find(key => Object.hasOwn(settings, key));
    apply({config, ids: quick ? [...new Set([...strategyIds, ...state.defaults.exit_strategies])] : strategyIds,
      settings, stocks: stockField ? settings[stockField] : undefined,
      title: title + " loaded. Expand a selection to edit it."});
  }
  el("forwardLoad").addEventListener("click", load);
  async function load() {
    const key = source.value;
    dirty("Loading configuration…");
    const token = request;
    try {
      if (key === "json") {
        const text = el("forwardJson").value.trim();
        if (!text) {
          origin.textContent = "Choose a saved run or preset above, or supply JSON. Without a stock list, all configured stocks will be selected.";
          return;
        }
        custom(JSON.parse(text), "Custom JSON");
      } else if (key.startsWith("preset/")) {
        const preset = state.presets.find(p => "preset/" + p.id === key);
        custom(preset, "Quick preset · " + preset.name);
      } else {
        if (!candidate.checkValidity()) throw Error("Enter a positive whole number or leave blank for the winner.");
        const detail = await api("/api/runs/" + key + (candidate.value ? "?candidate=" + candidate.valueAsNumber : ""));
        if (token !== request) return;
        fromRun(detail);
      }
      el("forwardParameters").open = false;
    } catch (e) { if (token === request) importError(e); }
  }
  form.addEventListener("input", event => {
    if (event.target.matches("[data-tags],[data-scope],[data-param],[name=strategy_ids],[name=symbols]")) update();
  });
  form.addEventListener("click", event => {
    const reset = event.target.closest("[data-reset-params]");
    if (!reset) return;
    for (const input of reset.closest("[data-params]").querySelectorAll("input")) input.value = input.defaultValue;
    update();
  });
  function read() {
    if (pending) throw Error("Load a valid configuration or switch to manual setup.");
    update();
    const ids = strategies.selected(), symbols = products.selected();
    if (!ids.length || !symbols.length) throw Error("Select at least one strategy and one stock.");
    const ordered = (saved, current) => [...new Set([...saved, ...current])].filter(key => current.includes(key));
    return {...editor.collect(universe), parameter_overrides: editor.readParameters(form),
      strategy_ids: ordered(order, ids), symbols: ordered(symbolOrder, symbols),
      commission: fields.commission.valueAsNumber, stamp_duty: fields.stamp_duty.valueAsNumber,
      slippage: fields.slippage.valueAsNumber, settlement_mode: fields.settlement_mode.value,
      skip_invalid_history: fields.skip_invalid_history.checked};
  }
  return {open, read, reset, error, fromRun(detail) {
    mode(true);
    dirty("Loading configuration…");
    try { fromRun(detail); }
    catch (e) { importError(e); throw e; }
  }};
}
