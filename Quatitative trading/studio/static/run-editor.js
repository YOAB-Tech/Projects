/* Execution selections are kept apart from appearance and panel state. */
function createRunEditor({state, api, applyPresetToForm, showToast, escapeHtml, renderQuickSummary}) {
  const $ = (selector, root = document) => root.querySelector(selector);
  const all = (selector, root) => Array.from(root.querySelectorAll(selector));
  const key = "studio.execution.v6";
  const tags = value => [...new Set(value.split(/[,，]/).map(s => s.trim()).filter(Boolean))];
  const tagText = items => (items || []).join(", ");
  const field = (label, content) => `<label class="field"><span>${escapeHtml(label)}</span>${content}</label>`;

  function defaults() {
    let overrides = {};
    try { overrides = JSON.parse(localStorage.getItem(key)) || {}; } catch { /* use project settings */ }
    const selected = ids => Object.fromEntries(ids.map(id => {
      const tags = state.defaults.stock_tags[id];
      const changed = state.defaults.organization.managed_tags.includes(id)
        && JSON.stringify(overrides.base_tags?.[id]) !== JSON.stringify(tags);
      return [id, changed ? tags : overrides.stock_tags?.[id] ?? tags];
    }));
    return {
      data_provider: overrides.data_provider || state.defaults.data_provider,
      stock_tags: selected(Object.keys(state.defaults.stock_tags)),
      strategy_scopes: Object.fromEntries(Object.entries(state.defaults.strategy_scopes).map(([id, scope]) =>
        [id, Object.hasOwn(overrides.strategy_scopes || {}, id) ? overrides.strategy_scopes[id] : scope])),
    };
  }

  function universeFields(options) {
    return `<div class="provider-row">${field("Historical data", `<select data-provider><option value="yfinance">Yahoo Finance · adjusted</option><option value="tushare" ${options.data_provider === "tushare" ? "selected" : ""}>Tushare Pro · raw</option></select>`)}
      <small data-provider-note>Each provider has a separate daily cache. Tushare uses data/tushare.key or TUSHARE_TOKEN.</small></div>
      <details class="tag-editor"><summary>Stock tags &amp; strategy scopes</summary>
        <p>Use comma-separated tags. A matching tag enables both buys and sells. An empty scope allows every stock. Use ∅ to disable all.</p>
        <input type="search" data-tag-filter placeholder="Find a stock, tag or strategy" aria-label="Find a stock, tag or strategy">
        <div class="tag-list">${state.strategies.map(({class_name: id}) => {
          const scope = options.strategy_scopes?.[id];
          return field(id, `<input data-scope="${escapeHtml(id)}" placeholder="All stocks" value="${escapeHtml(scope?.length === 0 ? "∅" : tagText(scope))}">`);
        }).join("")}
        ${state.products.map(item => field(item.name + " · " + item.canonical, `<input data-tags="${escapeHtml(item.key)}" placeholder="Untagged" value="${escapeHtml(tagText(options.stock_tags?.[item.key]))}">`)).join("")}</div>
      </details>`;
  }

  function collect(root) {
    const stock_tags = {};
    const strategy_scopes = {};
    for (const input of all("[data-tags]", root)) stock_tags[input.dataset.tags] = tags(input.value);
    for (const input of all("[data-scope]", root)) {
      const value = input.value.trim();
      strategy_scopes[input.dataset.scope] = value === "∅" ? [] : value ? tags(value) : null;
    }
    return {data_provider: $("[data-provider]", root).value, stock_tags, strategy_scopes};
  }

  function installSettings() {
    const panel = $("#executionDefaults");
    const render = options => { $(".execution-options", panel).innerHTML = universeFields(options); };
    render(defaults());
    $("#saveExecution").onclick = () => {
      const values = collect(panel);
      values.base_tags = state.defaults.stock_tags;
      localStorage.setItem(key, JSON.stringify(values));
      showToast("Defaults saved for new desks and new paper accounts.", "success");
    };
    $("#resetExecution").onclick = () => {
      localStorage.removeItem(key);
      render(state.defaults);
      showToast("Restored config.py defaults.", "success");
    };
    if (panel.dataset.bound) return;
    panel.dataset.bound = "1";
    document.addEventListener("input", event => {
      if (!event.target.matches("[data-tag-filter]")) return;
      const query = event.target.value.trim().toLowerCase();
      for (const label of all(".tag-list label", event.target.parentElement)) {
        label.hidden = !(label.textContent + $("input", label).value).toLowerCase().includes(query);
      }
    });
  }

  function parameters(item, prefix = "") {
    const name = item.class_name;
    const groups = [["functionparameter", "Signal", item.function_defaults], ["sizerparameter", "Sizing", item.sizer_defaults]];
    const fields = groups.map(([group, label, values]) => Object.entries(values || {}).map(([param, value]) => {
      const integer = ["effective_span", "pivot_width"].includes(param);
      const id = prefix + name + "-" + group + "-" + param;
      const choices = item.ranges?.[group]?.[param] || [];
      return field(label + " · " + param.replaceAll("_", " "), `<input type="number" required step="${integer ? 1 : "any"}" ${integer ? 'min="1"' : ""}
        data-param="${param}" data-group="${group}" value="${value}" list="${id}">
        <datalist id="${id}">${choices.map(choice => `<option value="${choice}"></option>`).join("")}</datalist>`);
    }).join("")).join("");
    return `<section data-params="${name}" class="parameter-block">
      <div><strong>${escapeHtml(item.name || name)}</strong><small data-eligible></small><button type="button" class="text-button" data-reset-params>Reset</button></div>
      <div class="param-fields">${fields}</div></section>`;
  }

  function update(form) {
    if (form.dataset.kind !== "quick") return;
    const {stock_tags, strategy_scopes} = collect(form);
    const products = all("[data-product]:checked", form).map(node => node.dataset.product);
    const selected = new Set([...all("[data-strategy]:checked", form).map(node => node.dataset.strategy), ...state.defaults.exit_strategies]);
    for (const block of all("[data-params]", form)) {
      const name = block.dataset.params;
      block.hidden = !selected.has(name);
      const scope = strategy_scopes[name];
      const eligible = products.filter(id => !scope || stock_tags[id].some(tag => scope.includes(tag)));
      const hint = $("[data-eligible]", block);
      hint.textContent = `${scope === null ? "All" : scope.join(", ") || "Disabled"} · ${eligible.length}/${products.length} stocks`;
      hint.title = eligible.join(", ");
      hint.classList.toggle("negative", !eligible.length);
      for (const input of all("input", block)) {
        input.disabled = block.hidden;
        input.classList.toggle("changed", input.value !== input.defaultValue);
      }
    }
  }

  function readParameters(form) {
    const output = {};
    for (const block of all("[data-params]:not([hidden])", form)) {
      const spec = {functionparameter: {}, sizerparameter: {}};
      for (const input of all("[data-param]", block)) {
        if (!input.validity.valid || !Number.isFinite(input.valueAsNumber)) throw new Error("Check " + input.dataset.param);
        spec[input.dataset.group][input.dataset.param] = input.valueAsNumber;
      }
      output[block.dataset.params] = spec;
    }
    return output;
  }

  function apply(form, options) {
    const settings = {...defaults(), ...options};
    $(".execution-options", form).innerHTML = universeFields(settings);
    for (const block of all("[data-params]", form)) {
      const config = options.strategy_parameters?.[block.dataset.params];
      for (const input of all("[data-param]", block)) {
        input.value = config?.[input.dataset.group]?.[input.dataset.param] ?? input.defaultValue;
      }
    }
    form.benchmark = options.benchmark_index_weights;
    update(form);
  }

  function fromRun(form, detail) {
    const saved = detail.run_config?.settings || detail.run_config || {};
    const config = detail.best_strategy?.configuration;
    const stocks = saved.products || saved.stocks;
    if (!stocks || !saved.engine_settings || !config || !Object.keys(config).length) throw new Error("This result lacks a complete configuration snapshot.");
    const unknown = Object.keys(stocks).filter(key => !state.products.some(item => item.key === key && item.symbol === stocks[key]));
    const strategies = Object.keys(config);
    for (const name of strategies) {
      const item = state.strategies.find(s => s.class_name === name);
      if (!item) unknown.push(name);
      else for (const [group, values] of Object.entries(config[name])) {
        const current = group === "sizerparameter" ? item.sizer_defaults : item.function_defaults;
        for (const param of Object.keys(values)) if (!Object.hasOwn(current, param)) unknown.push(name + "." + param);
      }
    }
    if (unknown.length) throw new Error("Unavailable symbols or parameters: " + unknown.join(", "));
    const score = saved.score_preset || saved.score_function?.replace(/^_metric_/, "");
    const knownScore = Array.from($("[data-score-preset]", form).options).some(option => option.value === score);
    const options = {
      products: Object.keys(stocks), strategies, strategy_parameters: config,
      engine: saved.engine_settings, score_preset: knownScore ? score : "config",
      stock_tags: saved.stock_tags || {}, strategy_scopes: saved.strategy_scopes || {},
      data_provider: saved.data_provider || "yfinance", benchmark_index_weights: saved.benchmark_index_weights,
    };
    applyPresetToForm(form, options);
    const selected = detail.metrics?.source_run ?? detail.metrics?.run;
    const message = `Loaded ${detail.run.id}${selected ? " · #" + selected : ""} · ${options.products.length} stocks`;
    $("#configOrigin", form).textContent = message + (!knownScore && score !== "calculate_score" ? " · Review current score" : "");
    showToast(message, "success");
  }

  function mount(form, kind) {
    const panel = document.createElement("section");
    panel.className = "form-panel execution-options";
    panel.innerHTML = universeFields(defaults());
    $(".desk-column", form).prepend(panel);
    if (kind !== "quick") return;
    $("#parameterEditor").innerHTML = state.strategies.map(item => parameters(item)).join("");
    const history = $("#loadPastRun");
    const runs = state.runs.filter(run => run.source !== "legacy" && run.status === "completed");
    for (const run of runs) history.add(new Option(`${run.kind.toUpperCase()} · ${run.id} · ${(run.best_strategy || "").slice(0, 40)}`, run.source + "/" + run.id));
    history.onchange = async () => {
      const selection = history.value;
      if (!selection) return;
      try {
        const detail = await api("/api/runs/" + selection);
        if (history.value === selection && form.isConnected) fromRun(form, detail);
      } catch (error) { showToast(error.message, "error"); }
    };
    form.addEventListener("click", event => {
      if (!event.target.matches("[data-reset-params]")) return;
      for (const input of all("input", event.target.closest("[data-params]"))) input.value = input.defaultValue;
      renderQuickSummary();
    });
    update(form);
  }

  return {mount, collect, defaults, parameters, universeFields, installSettings, readParameters, apply, fromRun, update};
}
