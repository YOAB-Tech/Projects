"use strict";

function stockUniverseOptions(state) {
  const options = [new Option("Load universe…", "")];
  state.defaults.organization.universes.forEach(({name, keys, available}, index) => {
    const option = new Option(name + " · " + keys.length + (available ? "" : " · inactive stocks"), index);
    option.disabled = !available;
    options.push(option);
  });
  return options.map(option => option.outerHTML).join("");
}

function createStockManager({state, api, editor, showToast, openModal, closeModal, trackJob,
  renderDatasetExplorer, openDatasetsWorkspace, formatInteger, formatPct, escapeHtml: esc}) {
  const $ = selector => document.querySelector(selector);
  const page = $("#datasetsPage"), table = $("#datasetTable"), modal = $("#universeModal");
  const body = $("#universeBody"), footer = $("#universeActions"), error = $("#universeError");
  const org = () => state.defaults.organization;
  const choices = new Set();
  let visible = [], cache, busy = false;
  const provider = () => cache || editor.defaults().data_provider;
  const selected = () => visible.filter(item => choices.has(item.key)).map(item => item.key);
  const split = value => value.split(/[,，]/).map(s => s.trim()).filter(Boolean);
  const post = payload => api("/api/universe", {method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify(payload)});

  async function sync() {
    const [defaults, products] = await Promise.all([api("/api/defaults"), api("/api/products")]);
    if (JSON.stringify(org()) !== JSON.stringify(defaults.organization)
        || JSON.stringify(state.products) !== JSON.stringify(products.products)) {
      state.products = products.products;
      state.defaults = defaults;
      editor.installSettings();
    }
  }

  async function act(task) {
    if (busy) return;
    busy = true;
    error.textContent = "";
    modal.setAttribute("aria-busy", "true");
    try { await task(); }
    catch (e) {
      if (modal.hidden) showToast(e.message, "error");
      else error.textContent = e.message;
    } finally {
      busy = false;
      modal.removeAttribute("aria-busy");
    }
  }

  async function change(payload, message, reopen) {
    await post(payload);
    if (!reopen) closeModal(modal.id);
    await sync();
    state.market = state.marketSeries = state.datasets = null;
    await openDatasetsWorkspace();
    if (reopen) reopen();
    showToast(message, "success");
  }

  function filterMenu(id, title, names) {
    const select = $(id), prior = select.value;
    select.replaceChildren(new Option(title, ""), ...names.map(name => new Option(name, name)));
    if (names.includes(prior)) select.value = prior;
    return select.value;
  }

  function counts() {
    const all = $("#datasetSelectAll");
    all.checked = !!visible.length && choices.size === visible.length;
    all.indeterminate = !!choices.size && !all.checked;
    all.disabled = !visible.length;
    $("#datasetCount").textContent = choices.size + " selected · " + visible.length + " stocks";
    const remove = $('[data-manage="remove"]');
    remove.disabled = !choices.size;
    remove.textContent = state.datasetFilter === "inactive" ? "Manage Selected" : "Remove Selected";
  }

  function render(data) {
    const category = filterMenu("#datasetCategory", "All categories", org().categories);
    const tag = filterMenu("#datasetTag", "All tags", org().tags);
    const query = state.datasetQuery.trim().toLowerCase();
    const filter = state.datasetFilter;
    const rows = data.items.filter(row => {
      if ((filter === "inactive") !== (row.active === false)) return false;
      if (filter === "review" && row.quality !== "review") return false;
      if (["stock", "benchmark"].includes(filter) && row.kind !== filter) return false;
      if (category && category !== row.category || tag && !row.tags?.includes(tag)) return false;
      return !query || [row.key, row.canonical, row.symbol, row.name, row.theme, row.kind, row.category, row.tags]
        .join(" ").toLowerCase().includes(query);
    });
    visible = rows.filter(row => row.kind === "stock");
    const keys = new Set(visible.map(row => row.key));
    for (const key of choices) if (!keys.has(key)) choices.delete(key);
    table.tBodies[0].innerHTML = rows.map(row => {
      const stock = row.kind === "stock", key = esc(row.key), code = esc(row.canonical || "—");
      const tags = esc(row.tags?.join(", "));
      return `<tr>
        <td>${stock ? `<input type="checkbox" data-stock-key="${key}" aria-label="Select ${code}" ${choices.has(row.key) ? "checked" : ""}>` : ""}</td>
        <td>${row.row_count && row.kind !== "other" && row.active !== false
          ? `<button type="button" class="text-button" data-open-dataset="${key}">${code}</button>` : code}
          ${stock ? `<button class="stock-actions" type="button" data-stock-action="${key}" aria-label="Manage ${code}" title="Manage stock">•••</button>` : ""}</td>
        <td>${esc(row.name)}</td><td>${row.active === false ? "Inactive" : esc(row.kind)}</td>
        <td>${esc(row.theme)}</td><td>${esc(row.category || "—")}</td>
        <td>${row.active ? `<input class="inline-tags" aria-label="Tags for ${code}" data-stock-tags="${key}" placeholder="+ Tags" value="${tags}" title="${tags || "Comma-separated tags"}">` : tags || "—"}</td>
        <td><span class="quality-chip ${row.quality}">${row.row_count ? row.quality : "No data"}</span></td>
        <td class="num">${formatInteger(row.row_count)}</td><td class="num">${formatPct(row.coverage, 1)}</td>
        ${[row.missing_sessions, row.duplicate_dates, row.invalid_price_rows, row.missing_ohlcv_rows].map(n => `<td class="num">${formatInteger(n)}</td>`).join("")}
        <td>${esc(row.start_date || "—")} → ${esc(row.end_date || "—")}</td><td>${esc(row.timeframe)}</td>
      </tr>`;
    }).join("") || '<tr><td colspan="16">No instruments match these filters.</td></tr>';
    counts();
  }

  const button = (id, text, cls = "") => `<button type="button" id="${id}" class="button ${cls}">${text}</button>`;
  function dialog(title, html, actions = "") {
    $("#universeTitle").textContent = title;
    error.textContent = "";
    body.innerHTML = html;
    footer.innerHTML = '<button class="button" type="button" data-close-modal="universeModal">Close</button>' + actions;
    openModal(modal.id);
    setTimeout(() => body.querySelector("input,textarea,select")?.focus(), 1);
  }

  function add() {
    dialog("Add Stocks", `<label class="field">Chinese name or tickers
      <textarea rows="2" id="stockLookup" placeholder="贵州茅台 or 600519.SH, 000001.SZ"></textarea></label>
      <div class="stock-line">${button("lookupNow", "Search")}<span id="lookupStatus" role="status"></span></div>
      <div class="stock-results" id="lookupResults"></div>
      <p>Eastmoney verifies the exchange and name. Selected stocks become active after full history downloads to ${esc(state.datasets.name)}.</p>`,
      button("addNow", "Add & download", "primary"));
    const query = $("#stockLookup"), go = $("#addNow"), results = $("#lookupResults"), status = $("#lookupStatus");
    const checked = () => [...results.querySelectorAll("input:checked")].map(el => el.value);
    go.disabled = true;
    results.onchange = () => { go.disabled = !checked().length; };
    query.oninput = () => { results.replaceChildren(); go.disabled = true; status.textContent = ""; };
    query.onkeydown = e => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#lookupNow").click(); }
    };
    $("#lookupNow").onclick = () => act(async () => {
      const value = query.value.trim();
      query.oninput();
      status.textContent = "Checking exchange and name…";
      const {items, unmatched} = await post({action:"search", query:value}).finally(() => { status.textContent = ""; });
      if (value !== query.value.trim()) return;
      status.textContent = unmatched.length ? "No match for " + unmatched.join(", ") : items.length + " matches";
      const bulk = /^[\d.SHZBJ,\s，;；、]+$/i.test(value);
      results.innerHTML = items.map(item => `<label class="check-field">
        <input type="checkbox" value="${esc(item.canonical)}" ${item.active ? "disabled" : bulk || items.length === 1 ? "checked" : ""}>
        <span>${esc(item.canonical)} · ${esc(item.name)}${item.active ? " · Active" : ""}</span></label>`).join("");
      results.onchange();
    });
    go.onclick = () => act(async () => {
      go.disabled = true;
      try {
        const {job} = await post({action:"add", provider:provider(), codes:checked()});
        closeModal(modal.id);
        state.datasets = null;
        await trackJob(job);
        await openDatasetsWorkspace();
      } finally { go.disabled = false; }
    });
  }

  function manage(keys) {
    const rows = visible.filter(row => keys.includes(row.key));
    const active = rows[0].active;
    const list = rows.map(row => row.canonical + " " + row.name).join(", ");
    const file = state.datasets.name;
    dialog(active ? "Remove from active stocks" : "Manage inactive stocks",
      `<p>${esc(list)}</p><p>Membership affects new runs and account setups. Saved results and existing accounts keep their selections.</p>
      <details><summary>Permanent deletion</summary>
        <p>Delete daily prices from ${esc(file)} and deactivate these stocks. This cannot be undone. Other provider caches are kept.</p>
        <label class="check-field"><input type="checkbox" id="confirmDelete"> I confirm permanent deletion of these ${rows.length} price histories.</label>
        ${button("deleteNow","Delete prices permanently","negative")}</details>`,
      button("membershipNow", active ? "Remove · keep prices" : "Restore stocks", "primary"));
    const drop = $("#deleteNow");
    drop.disabled = true;
    $("#confirmDelete").onchange = e => { drop.disabled = !e.target.checked; };
    drop.onclick = () => act(() => change({action:"delete", keys, provider:provider(), confirmed:$("#confirmDelete").checked}, "Price histories deleted from " + file));
    $("#membershipNow").onclick = () => act(() => change({action:active ? "remove" : "restore", keys}, "Active stocks updated."));
  }

  function labels(kind, keys = selected()) {
    const tags = kind === "tags", names = org()[kind], target = tags ? "tag" : "category";
    const assign = keys.length && state.datasetFilter !== "inactive";
    dialog(tags ? "Tags" : "Categories", `<div class="stock-line"><input id="newLabel" aria-label="New ${target}" placeholder="New ${target}" maxlength="64">${button("createLabel", "Create")}</div>
      <div class="stock-results">${names.map((name, i) => `<div class="stock-line">
        ${tags && assign ? `<input type="checkbox" aria-label="Assign ${esc(name)}" value="${esc(name)}">` : ""}
        <input type="text" maxlength="64" aria-label="Rename ${esc(name)}" value="${esc(name)}">
        <button class="small-button" type="button" data-rename="${i}">Rename</button>
        <button class="small-button" type="button" data-delete="${i}">Delete</button></div>`).join("")}</div>
      ${!assign ? "<p>Select active stocks in the table for bulk assignment.</p>" : tags
        ? "<p>Checked tags will be added to the selection. Edit a row to replace its tags.</p>"
        : `<label class="field">Assign category<select id="assignCategory"><option value="">Clear category</option>${names.map(n => `<option>${esc(n)}</option>`).join("")}</select></label>`}
      ${tags ? "<p>Renaming or deleting updates stock tags. Review any matching strategy scopes separately.</p>" : ""}`,
      assign ? button("assignNow", "Apply to " + keys.length + " stocks", "primary") : "");
    const update = (op, name, value) => act(() => change({action:"label", kind, op, name, value}, "Labels updated.", () => labels(kind, keys)));
    $("#createLabel").onclick = () => update("create", $("#newLabel").value);
    for (const el of body.querySelectorAll("[data-rename]")) el.onclick = () => update("rename", names[el.dataset.rename], el.previousElementSibling.value);
    for (const el of body.querySelectorAll("[data-delete]")) el.onclick = () => {
      const name = names[el.dataset.delete];
      if (confirm("Remove “" + name + "” from all stocks?")) update("delete", name);
    };
    if (assign) $("#assignNow").onclick = () => act(() => {
      const values = tags ? {tags:[...body.querySelectorAll("input:checked")].map(el => el.value), append:true}
        : {category:$("#assignCategory").value};
      if (tags && !values.tags.length) throw Error("Check at least one tag.");
      return change({action:"assign", keys, ...values}, "Stocks updated.");
    });
  }

  function save() {
    const keys = visible.filter(row => row.active && (!choices.size || choices.has(row.key))).map(row => row.key);
    dialog("Saved universes", `<label class="field">Name for ${keys.length} ${choices.size ? "selected" : "filtered"} active stocks
      <input id="stockSetName" maxlength="64" placeholder="Universe name"></label>
      <p>Membership is saved as a fixed list for backtests and new forward accounts.</p>
      <div class="stock-results">${org().universes.map((s,i) => `<div class="stock-line"><span>${esc(s.name)} · ${s.keys.length}${s.available ? "" : " · restore inactive stocks to use"}</span>
      <button class="small-button" type="button" data-forget="${i}">Delete list</button></div>`).join("")}</div>`,
      button("saveSet","Save universe","primary"));
    $("#saveSet").disabled = !keys.length;
    $("#saveSet").onclick = () => act(() => change({action:"save", name:$("#stockSetName").value, keys}, "Universe saved."));
    for (const el of body.querySelectorAll("[data-forget]")) el.onclick = () => {
      const name = org().universes[el.dataset.forget].name;
      if (confirm("Delete saved list “" + name + "”? Stocks will be kept.")) act(() => change({action:"forget", name}, "List deleted.", save));
    };
  }

  $("#datasetProvider").onchange = event => {
    cache = event.target.value;
    choices.clear();
    openDatasetsWorkspace();
  };
  $("#datasetCategory").onchange = $("#datasetTag").onchange = renderDatasetExplorer;
  $("#datasetSelectAll").onchange = e => {
    choices.clear();
    if (e.target.checked) visible.forEach(row => choices.add(row.key));
    renderDatasetExplorer();
  };
  table.onchange = ({target}) => {
    const {stockKey, stockTags} = target.dataset;
    if (stockKey) {
      if (target.checked) choices.add(stockKey);
      else choices.delete(stockKey);
      counts();
    }
    if (stockTags) act(() => change({action:"assign", keys:[stockTags], tags:split(target.value)}, "Tags saved."));
  };
  table.onkeydown = e => {
    if (e.target.matches("[data-stock-tags]") && e.key === "Enter") e.target.blur();
  };
  page.addEventListener("click", ({target}) => {
    if (busy || !state.datasets) return;
    const {manage:action, stockAction} = target.dataset;
    if (stockAction) manage([stockAction]);
    if (action === "add") add();
    if (action === "remove") manage(selected());
    if (action === "categories" || action === "tags") labels(action);
    if (action === "save") save();
  });
  return {render, sync, selected:() => visible.filter(r => r.active && choices.has(r.key)).map(r => r.key), provider};
}
