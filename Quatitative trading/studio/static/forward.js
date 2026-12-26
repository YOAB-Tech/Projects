"use strict";

function createForwardWorkspace({ api, escapeHtml, formatMoney, formatNumber, formatInteger, ensureDirectory, editor, state }) {
  const root = document.querySelector("#forwardPage");
  const el = (id) => root.querySelector("#" + id);
  const account = el("forwardAccount");
  const session = el("forwardSession");
  const view = el("forwardView");
  const form = el("forwardCreate");
  const status = el("forwardStatus");
  const base = "/api/forward-tests";
  const draft = createForwardEditor({form, el, state, editor, api});
  const plain = (value) => value ?? "—";
  const columns = {
    positions: [["product_key", "Symbol"], ["quantity", "Shares", formatInteger], ["average_entry_price", "Average entry", formatMoney], ["valuation_price", "Mark", formatMoney], ["unrealized_pnl", "Unrealized P&L", formatMoney]],
    signals: [["signal_id", "Signal"], ["product_key", "Symbol"], ["strategy_id", "Strategy"], ["side", "Side"], ["order_phase", "Phase"]],
    orders: [["order_id", "Order"], ["product_key", "Symbol"], ["side", "Side"], ["status", "Status"], ["reason", "Reason"]],
    executions: [["execution_id", "Fill"], ["product_key", "Symbol"], ["strategy_id", "Strategy"], ["side", "Side"], ["quantity", "Shares", formatInteger], ["fill_price", "Fill price", formatNumber]],
  };
  let detail;
  let accountRequest = 0;
  let ledgerRequest = 0;
  let busy = false;

  function option(value, label) {
    return new Option(label, value);
  }

  function notice(message, error = false) {
    status.textContent = message;
    status.classList.toggle("negative", error);
  }

  function path(action = "") {
    return base + "/" + encodeURIComponent(account.value) + action;
  }

  function post(url, body = {}) {
    return api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  }

  function metrics(fields) {
    return fields.map(([label, value]) => "<div><dt>" + escapeHtml(label)
      + "</dt><dd>" + escapeHtml(formatMoney(value)) + "</dd></div>").join("");
  }

  async function renderLedger() {
    const request = ++ledgerRequest;
    const ledger = el("forwardLedger");
    const record = detail?.sessions.find((item) => item.trading_date === session.value);
    const kind = view.value;
    if (kind === "report") {
      const report = record?.report;
      ledger.innerHTML = report
        ? '<dl class="forward-metrics">' + metrics([
          ["Daily P&L", report.portfolio.daily_pnl], ["Ending equity", report.portfolio.current_equity],
          ["Position value", report.portfolio.position_value], ["Cumulative P&L", report.portfolio.cumulative_pnl],
        ]) + "</dl><p>" + escapeHtml(
          report.activity.new_signals + " signals · " + report.activity.new_orders
          + " orders · " + report.activity.executed_orders + " filled orders"
        ) + "</p>"
        : "";
      if (!report) ledger.textContent = record?.error || (record
        ? "Session status: " + record.status : "No completed sessions yet.");
      return;
    }
    if (!record) {
      ledger.textContent = "No sessions yet.";
      return;
    }
    ledger.textContent = "Loading " + kind + "…";
    try {
      const payload = await api(path("/" + kind + "?date=" + encodeURIComponent(session.value)));
      if (request !== ledgerRequest) return;
      const rows = payload[kind];
      if (!rows.length) {
        ledger.textContent = "No " + kind + " for this session.";
        return;
      }
      const fields = columns[kind];
      ledger.innerHTML = "<table><thead><tr>" + fields.map(([, label]) =>
        '<th scope="col">' + escapeHtml(label) + "</th>").join("") + "</tr></thead><tbody>"
        + rows.map((row) => "<tr>" + fields.map(([key, , display = plain]) =>
          "<td>" + escapeHtml(display(row[key])) + "</td>").join("") + "</tr>").join("") + "</tbody></table>";
    } catch (error) {
      if (request === ledgerRequest) ledger.textContent = error.message;
    }
  }

  async function loadAccount({ latest = false } = {}) {
    const request = ++accountRequest;
    ++ledgerRequest;
    const previous = detail?.instance_id === account.value && !latest ? session.value : "";
    detail = null;
    el("forwardDetail").hidden = true;
    if (!account.value) {
      notice("No paper accounts. Create one to get started.");
      return;
    }
    notice("Loading account…");
    try {
      const data = await api(path());
      if (request !== accountRequest) return;
      detail = data;
      el("forwardTitle").textContent = data.instance_id;
      el("forwardSnapshot").textContent = JSON.stringify({
        warnings: data.config?.data_warnings || [], start: data.start_date, symbols: data.symbols,
        parameters: data.config?.parameters, scopes: Object.fromEntries(
          (data.config?.strategy_specs || []).map(spec => [spec.strategy_id, spec.scope])),
        assumptions: data.assumptions
      }, null, 2);
      el("forwardContext").textContent = [
        data.status, data.assumptions?.data_provider || "yfinance", data.processing_status?.replaceAll("_", " "),
        "Last session " + (data.last_processed_session || "—"),
        "Next cached session " + (data.next_available_session || "—"),
      ].filter(Boolean).join(" · ");
      el("forwardDatabasePath").textContent = data.database_path ? "Account database: " + data.database_path : "";
      const latestReport = data.sessions.findLast((item) => item.report)?.report;
      el("forwardMetrics").innerHTML = metrics([
        ["Equity", data.equity], ["Daily P&L", latestReport?.portfolio.daily_pnl],
        ["Cash", data.cash], ["Initial capital", data.initial_capital],
        ["Realized P&L", data.realized_pnl], ["Unrealized P&L", data.unrealized_pnl],
      ]);
      const actions = {
        created: ["start", "stop", "archive"],
        active: ["run", "refresh", "pause", "stop"],
        paused: ["resume", "stop", "archive"],
        stopped: ["resume", "archive"],
      };
      el("forwardActions").replaceChildren(...[...(actions[data.status] || []), "export"].map((action) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = action === "run" ? "button primary" : "button";
        button.textContent = action === "run" ? "Process next cached session"
          : action === "refresh" ? "Refresh & process next"
          : action === "export" ? "Export account" : action[0].toUpperCase() + action.slice(1);
        button.disabled = busy;
        button.dataset.forwardAction = action;
        return button;
      }));
      session.replaceChildren(...[...data.sessions].reverse().map((item) =>
        option(item.trading_date, item.trading_date + " · " + item.status)));
      if (previous && data.sessions.some((item) => item.trading_date === previous)) session.value = previous;
      session.disabled = !data.sessions.length;
      el("forwardDetail").hidden = false;
      notice(data.last_error || "", Boolean(data.last_error));
      await renderLedger();
    } catch (error) {
      if (request === accountRequest) notice(error.message, true);
    }
  }

  async function refresh(preferred = account.value, options) {
    const request = ++accountRequest;
    try {
      const { instances } = await api(base);
      if (request !== accountRequest) return;
      account.replaceChildren(...instances.map((item) =>
        option(item.instance_id, item.instance_id + " · " + item.status)));
      if (instances.some((item) => item.instance_id === preferred)) account.value = preferred;
      account.disabled = busy || !instances.length;
      el("forwardRegistry").replaceChildren(...instances.map((item) => {
        const row = document.createElement("button");
        row.type = "button";
        row.className = "v5-link-row";
        row.dataset.account = item.instance_id;
        for (const value of [item.instance_id, item.status, formatMoney(item.equity), item.last_processed_session || "—"]) {
          const cell = document.createElement("span");
          cell.textContent = value;
          row.append(cell);
        }
        return row;
      }));
      await loadAccount(options);
    } catch (error) {
      if (request === accountRequest) notice(error.message, true);
    }
  }

  async function mutate(message, action) {
    if (busy) return;
    busy = true;
    account.disabled = true;
    el("forwardRefresh").disabled = true;
    form.querySelector('[type="submit"]').disabled = true;
    el("forwardActions").querySelectorAll("button").forEach((button) => { button.disabled = true; });
    notice(message);
    try {
      await action();
    } catch (error) {
      notice(error.message, true);
    } finally {
      busy = false;
      account.disabled = !account.options.length;
      el("forwardRefresh").disabled = false;
      form.querySelector('[type="submit"]').disabled = false;
      el("forwardActions").querySelectorAll("button").forEach((button) => { button.disabled = false; });
    }
  }

  el("forwardRefresh").addEventListener("click", () => refresh());
  function selectAccount() {
    view.value = "report";
    void loadAccount();
  }

  account.addEventListener("change", selectAccount);
  el("forwardRegistry").addEventListener("click", (event) => {
    const row = event.target.closest("[data-account]");
    if (busy || !row) return;
    account.value = row.dataset.account;
    selectAccount();
  });
  session.addEventListener("change", renderLedger);
  view.addEventListener("change", renderLedger);
  el("forwardActions").addEventListener("click", (event) => {
    const action = event.target.closest("[data-forward-action]")?.dataset.forwardAction;
    if (!action || busy) return;
    if (action === "archive" && !window.confirm("Archive this paper account? Its history will remain available.")) return;
    const run = action === "run" || action === "refresh";
    const provider = action === "refresh" ? detail.assumptions?.data_provider || "yfinance" : "cached";
    void mutate(run ? "Processing the next session…" : "Updating account…", async () => {
      const result = await post(path("/" + (run ? "run" : action)), run ? { next:true, provider } : {});
      if (action === "export") {
        notice("Saved account export to " + result.directory);
        return;
      }
      await refresh(account.value, { latest: run });
      if (run) {
        const message = result.message || (result.trading_date
          ? result.trading_date + " · " + result.status : result.status);
        notice(message, result.status === "failed");
      }
    });
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    draft.error("");
    let options;
    try { options = draft.read(); }
    catch (error) { draft.error(error.message); return; }
    const values = new FormData(form);
    const payload = {
      start_date: values.get("start_date"),
      initial_capital: Number(values.get("initial_capital")),
      ...options,
      output_directory: values.get("output_directory").trim(),
    };
    const id = values.get("instance_id").trim();
    if (id) payload.instance_id = id;
    void mutate("Creating paper account…", async () => {
      if (!(await ensureDirectory(payload.output_directory))) {
        notice("");
        return;
      }
      let instance;
      try { ({ instance } = await post(base, payload)); }
      catch (error) { draft.error(error.message); return; }
      form.reset();
      draft.reset();
      el("forwardCreatePanel").open = false;
      view.value = "report";
      await refresh(instance.instance_id);
    });
  });

  return {
    fromRun: draft.fromRun,
    open() {
      draft.open(!el("forwardFields").childElementCount);
      if (!busy) void refresh();
    },
  };
}
