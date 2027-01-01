/**
 * Browser interaction audit for the local Quant Terminal.
 *
 * Requires a temporary playwright-core install, not a project runtime:
 *   npm install --prefix "$env:TEMP\quant-studio-playwright" playwright-core
 *   $env:PLAYWRIGHT_CORE_PATH = "$env:TEMP\quant-studio-playwright\node_modules\playwright-core"
 *   node tests/frontend/interaction_audit.mjs
 */
import { createRequire } from "node:module";
import path from "node:path";

const require = createRequire(import.meta.url);
const playwrightPath =
  process.env.PLAYWRIGHT_CORE_PATH || "playwright-core";
const { chromium } = require(playwrightPath);
const baseUrl = process.env.QUANT_STUDIO_URL || "http://127.0.0.1:8765";
const chromePath =
  process.env.CHROME_PATH ||
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const runBacktest = process.env.RUN_BACKTEST === "1";

const results = [];
const consoleErrors = [];
const pageErrors = [];
const failedRequests = [];

async function check(name, test) {
  try {
    await test();
    results.push({ name, status: "working" });
    console.log(`PASS ${name}`);
  } catch (error) {
    results.push({
      name,
      status: "failed",
      error: error?.message || String(error),
    });
    console.log(`FAIL ${name}: ${error?.message || error}`);
  }
}

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

const browser = await chromium.launch({
  executablePath: chromePath,
  headless: true,
  args: ["--disable-gpu"],
});
const context = await browser.newContext({
  viewport: { width: 1600, height: 1000 },
  acceptDownloads: true,
});
const page = await context.newPage();
page.on("console", (message) => {
  if (message.type() === "error") consoleErrors.push(message.text());
});
page.on("pageerror", (error) => pageErrors.push(error.message));
page.on("requestfailed", (request) => {
  failedRequests.push(`${request.method()} ${request.url()}`);
});

await page.goto(baseUrl, { waitUntil: "domcontentloaded" });
await page.waitForSelector("#runList .run-item", {
  state: "attached",
  timeout: 15000,
});

await check("Overview module opens Market Lab", async () => {
  await page.click('#homePage [data-workspace="market"]');
  await page.waitForSelector("#marketPage:not([hidden])");
  await page.waitForSelector("#marketChart canvas");
});

await check("Rail navigation opens every workspace", async () => {
  for (const workspace of [
    "backtests",
    "forward",
    "research",
    "library",
    "home",
  ]) {
    await page.click(`.rail-item[data-workspace="${workspace}"]`);
    await page.waitForSelector(workspace === "backtests" ? "#runSidebar .run-item" : `#${workspace}Page:not([hidden])`);
  }
});

await check("Guide opens and closes", async () => {
  await page.click('.rail-item[data-open-help]');
  await page.waitForSelector("#helpModal:not([hidden])");
  await page.click('#helpModal [data-close-modal="helpModal"]');
  await page.waitForSelector("#helpModal", { state: "hidden" });
});

await check("Command palette opens, searches and closes", async () => {
  await page.click("#commandTrigger");
  await page.waitForSelector("#commandModal:not([hidden])");
  await page.fill("#commandInput", "Dataset");
  await page.waitForSelector(".command-result");
  const text = await page.locator("#commandResults").innerText();
  assert(text.includes("Dataset"), "command search did not find Dataset");
  await page.keyboard.press("Escape");
  await page.waitForSelector("#commandModal", { state: "hidden" });
});

await check("Market range, symbol and search controls respond", async () => {
  await page.click('.rail-item[data-workspace="library"]');
  await page.click('#libraryPage [data-workspace="market"]');
  await page.waitForSelector("#marketChart canvas");
  await page.click('[data-market-range="1y"]');
  await page.waitForFunction(
    () =>
      document
        .querySelector('[data-market-range="1y"]')
        ?.classList.contains("is-active"),
  );
  await page.fill("#marketStockSearch", "银行");
  await page.waitForFunction(
    () => document.querySelectorAll("#marketWatchlist .watch-row").length > 0
      && document.querySelectorAll("#marketWatchlist .watch-row").length < 20,
  );
  await page.selectOption("#marketSort", "change_1d");
  const firstSymbol = await page
    .locator("#marketWatchlist .watch-row")
    .first()
    .getAttribute("data-market-key");
  await page.locator("#marketWatchlist .watch-row").first().click();
  await page.waitForFunction(
    (symbol) =>
      document.querySelector("#marketSymbolAvatar")?.textContent
        ?.toLowerCase()
        .startsWith(String(symbol).slice(0, 3)),
    firstSymbol,
  );
});

await check("Dataset search, filters and chart launch work", async () => {
  await page.click('.rail-item[data-workspace="library"]');
  await page.click('#libraryPage [data-workspace="datasets"]');
  await page.waitForSelector("#datasetsPage:not([hidden])");
  await page.waitForSelector("#datasetTable tbody tr");
  const initial = await page.locator("#datasetTable tbody tr").count();
  assert(initial >= 80, `expected >=80 dataset rows, got ${initial}`);
  await page.fill("#datasetSearch", "银行");
  await page.waitForFunction(
    () => document.querySelectorAll("#datasetTable tbody tr").length < 20,
  );
  await page.click('[data-dataset-filter="stock"]');
  await page.locator("#datasetTable [data-open-dataset]").first().click();
  await page.waitForSelector("#marketPage:not([hidden])");
  await page.waitForSelector("#marketChart canvas");
});

await check("Strategy search and use-in-quick-test work", async () => {
  await page.click('.rail-item[data-workspace="library"]');
  await page.click('#libraryPage [data-workspace="strategies"]');
  await page.fill("#strategyLibrarySearch", "MACDStrategy");
  await page.waitForFunction(
    () => document.querySelectorAll("#strategyCards .strategy-card").length === 1,
  );
  await page.click('[data-use-strategy="MACDStrategy"]');
  await page.waitForSelector("#formView:not([hidden])");
  assert(
    await page.locator('[data-strategy-grid="quick"] [data-strategy="MACDStrategy"]').isChecked(),
    "selected strategy was not applied to quick form",
  );
});

await check("Quick editor, parameters and live summary work", async () => {
  assert(await page.locator("#loadPastRun").isVisible(), "history selector missing");
  assert(await page.locator("#parameterEditor [data-param]:visible").count() > 0, "no parameters");
  await page.locator("[data-desk-disclosure] summary", {hasText:"Capital and execution"}).click();
  await page.locator("[data-desk-disclosure] summary", {hasText:"Market and data"}).click();
  await page.fill('[data-engine="cash"]', "250000");
  const summary = await page.locator("#deskSummary").innerText();
  assert(summary.includes("250.0k"), "summary did not update capital");
  await page.click('[data-product-tools="quick"] [data-products="none"]');
  assert(
    (await page.locator("#deskSummary").innerText()).includes("0 /"),
    "product clear did not update summary",
  );
  await page.click('[data-product-tools="quick"] [data-products="all"]');
});

await check("Quick preset save, load, export and delete work", async () => {
  const name = `audit_${Date.now()}`;
  await page.fill("[data-preset-name]", name);
  await page.click("[data-save-preset]");
  await page.waitForFunction(
    (wanted) =>
      [...document.querySelectorAll("[data-preset-select] option")]
        .some((option) => option.textContent === wanted),
    name,
  );
  const selectValue = await page
    .locator("[data-preset-select]")
    .evaluate((select) =>
      [...select.options].find((option) => option.textContent.startsWith("audit_"))
        ?.value,
    );
  await page.selectOption("[data-preset-select]", selectValue);
  assert(
    (await page.inputValue("[data-engine='cash']")) === "250000",
    "loaded preset did not restore cash",
  );
  const downloadPromise = page.waitForEvent("download");
  await page.click("[data-export-preset]");
  const download = await downloadPromise;
  assert(
    download.suggestedFilename().endsWith(".json"),
    "preset export was not JSON",
  );
  await page.evaluate(async (id) => {
    await fetch("/api/presets/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id }),
    });
  }, selectValue);
});

await check("Backtest explorer filters and opens a real run", async () => {
  await page.click('.rail-item[data-workspace="backtests"]');
  await page.waitForSelector("#runSidebar .run-item", { state: "visible" });
  await page.fill("#runSearch", "20261220_125432");
  await page.waitForFunction(
    () => document.querySelectorAll("#runList .run-item").length === 1,
  );
  await page.selectOption("#runSort", "score");
  await page.click("#runList .run-item");
  await page.waitForFunction(
    () => document.querySelector("#runId")?.textContent === "20261220_125432_058106",
  );
});

await check("Trade inspector filters, selection and navigation work", async () => {
  await page.click('#dataTabs [data-tab="trades"]');
  await page.waitForSelector("#derivedTradesTable tbody tr");
  const count = await page.locator("#derivedTradesTable tbody tr").count();
  assert(count > 1, "no derived trades rendered");
  await page.locator("#derivedTradesTable tbody tr").first().click();
  await page.waitForSelector("#tradeDetail h3");
  await page.waitForSelector("#tradePriceChart canvas");
  const firstTitle = await page.locator("#tradeDetail h3").innerText();
  await page.click('[data-trade-nav="1"]');
  const secondTitle = await page.locator("#tradeDetail h3").innerText();
  assert(firstTitle.length > 0 && secondTitle.length > 0, "trade nav failed");
  await page.click('[data-derived-trade="win"]');
  assert(
    (await page.locator("#derivedTradesTable tbody tr").count()) > 0,
    "winner filter removed all rows unexpectedly",
  );
});

await check("Fill filters and all analysis tabs render", async () => {
  await page.click('#dataTabs [data-tab="fills"]');
  await page.waitForSelector("#tradesTable tbody tr");
  assert((await page.locator("#tradesTable tbody tr").count()) <= 100, "fills exceed the page size");
  if (await page.locator("#fillsPagination").isVisible()) {
    await page.click("#fillsNext");
    assert((await page.locator("#fillsRange").innerText()).startsWith("101"), "next fill page did not load");
    await page.click("#fillsPrevious");
    assert((await page.locator("#fillsRange").innerText()).startsWith("1–"), "previous fill page did not load");
  }
  await page.fill("#tradeSearch", "三美股份");
  await page.click('#tradeSideFilter [data-side="buy"]');
  assert(
    (await page.locator("#tradesTable tbody tr").count()) > 0,
    "fill filters removed all 三美股份 buys",
  );
  for (const tab of [
    "analytics",
    "optimization",
    "leaderboard",
    "configuration",
    "files",
  ]) {
    await page.click(`#dataTabs [data-tab="${tab}"]`);
    await page.waitForSelector(`#pane-${tab}.is-active`);
  }
  await page.click('#dataTabs [data-tab="analytics"]');
  await page.waitForFunction(
    () => document.querySelectorAll("#pane-analytics canvas").length >= 3,
  );
  assert(
    (await page.locator("#monthlyHeatmap .heatmap-row").count()) > 2,
    "monthly heatmap did not render",
  );
  assert(
    (await page.locator("#dailyDistribution .distribution-row").count()) > 2,
    "distribution did not render",
  );
  await page.click('#dataTabs [data-tab="optimization"]');
  assert(
    (await page.locator("#subsetRankingTable tbody tr").count()) > 0,
    "subset optimization table is empty",
  );
});

await check("Replay step, slider, play and pause work", async () => {
  await page.click('#dataTabs [data-tab="analytics"]');
  const initial = await page.locator("#replaySlider").inputValue();
  await page.click("#replayStepForward");
  const stepped = await page.locator("#replaySlider").inputValue();
  assert(Number(stepped) > Number(initial), "step forward did not advance");
  await page.click("#replayStepBack");
  assert(
    Number(await page.locator("#replaySlider").inputValue()) === Number(initial),
    "step backward did not return to the beginning",
  );
  await page.selectOption("#replaySpeed", "20");
  await page.click("#replayPlay");
  await page.waitForFunction(
    (before) => Number(document.querySelector("#replaySlider")?.value) > Number(before),
    initial,
    { timeout: 5000 },
  );
  await page.click("#replayPlay");
  assert(
    (await page.locator("#replayPlay").innerText()) === "Play",
    "pause did not restore Play label",
  );
  await page.click("#replayJumpEnd");
  assert(
    (await page.locator("#replaySlider").inputValue())
      === (await page.locator("#replaySlider").getAttribute("max")),
    "jump to end failed",
  );
});

await check("Run exports generate real downloads", async () => {
  await page.click("#runExportMenu summary");
  const jsonPromise = page.waitForEvent("download");
  await page.click("#exportRunJson");
  const jsonDownload = await jsonPromise;
  assert(
    jsonDownload.suggestedFilename().endsWith(".json"),
    "run report was not JSON",
  );
  await page.click("#runExportMenu summary");
  const csvPromise = page.waitForEvent("download");
  await page.click("#exportTradesCsv");
  const csvDownload = await csvPromise;
  assert(
    csvDownload.suggestedFilename().endsWith(".csv"),
    "trade export was not CSV",
  );
});

await check("Favorites, notes and reversible archive work", async () => {
  await page.click('.rail-item[data-workspace="backtests"]');
  await page.click("#runList .run-item .run-favorite");
  await page.waitForSelector("#runList .run-item .run-favorite.is-active");
  await page.click("#runList .run-item");
  await page.click("#toggleRunDetails");
  await page.fill("#runTagsInput", "audit, quality");
  await page.fill("#runNotesInput", "interaction audit");
  await page.click("#saveRunMetadata");
  await page.waitForFunction(
    () => document.querySelector("#runTagsInput")?.value.includes("audit"),
  );
  await page.click("#archiveRun");
  await page.waitForFunction(
    () => document.querySelector("#archiveRun")?.textContent === "Restore",
  );
  await page.click("#archiveRun");
  await page.waitForFunction(
    () => document.querySelector("#archiveRun")?.textContent === "Archive",
  );
});

await check("Compare, configuration diff and CSV export work", async () => {
  await page.click('.rail-item[data-workspace="backtests"]');
  await page.click('#runSidebar [data-workspace="compare"]');
  await page.waitForSelector("#comparePage:not([hidden])");
  await page.waitForFunction(
    () => document.querySelectorAll("#compareMetrics tbody tr").length >= 8,
  );
  await page.waitForSelector("#compareChart canvas");
  await page.waitForSelector("#compareDrawdownChart canvas");
  assert(
    (await page.locator("#compareConfigs .compare-config-card").count()) >= 2,
    "configuration comparison cards missing",
  );
  const downloadPromise = page.waitForEvent("download");
  await page.click("#exportComparisonCsv");
  const download = await downloadPromise;
  assert(
    download.suggestedFilename().endsWith(".csv"),
    "comparison export was not CSV",
  );
});

await check("Settings preview, preset, layout, save and runtime facts work", async () => {
  await page.click('[data-open-settings]');
  await page.waitForSelector("#settingsModal:not([hidden])");
  const original = await page.evaluate(() => fetch("/api/preferences").then((r) => r.json()));
  try {
    await page.click('[data-settings-preset="compact"]');
    assert(
      (await page.evaluate(
        () => getComputedStyle(document.documentElement).getPropertyValue("--text-scale").trim(),
      )) === "1",
      "Compact preset did not update text scale",
    );
    await page.click('[data-settings-preset="large"]');
    assert(
      Number(await page.evaluate(
        () => getComputedStyle(document.documentElement).getPropertyValue("--text-scale"),
      )) === 1.4,
      "Large Text preset did not update text scale",
    );
    await page.fill("#layoutName", "Audit layout");
    await page.click("#saveLayout");
    await page.waitForFunction(
      () => [...document.querySelectorAll("#savedLayouts option")]
        .some((option) => option.textContent === "Audit layout"),
    );
    await page.selectOption("#savedLayouts", { label: "Audit layout" });
    await page.click('#settingsForm button[type="submit"]');
    await page.waitForSelector("#settingsModal", { state: "hidden" });
    const saved = await page.evaluate(() => fetch("/api/preferences").then((r) => r.json()));
    assert(saved.preferences.text_scale === 1.4, "settings did not persist");
    const runtime = await page.locator("#runtimeEnvironment").innerText();
    assert(runtime.includes("quant_trading"), "runtime paths missing");
  } finally {
    await page.evaluate(async (preferences) => {
      await fetch("/api/preferences", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ preferences }),
      });
    }, original.preferences);
    await page.evaluate(() => localStorage.removeItem("quantStudioLayouts"));
  }
});

await check("Activity drawer opens and closes", async () => {
  await page.click("#activityButton");
  await page.waitForFunction(
    () => document.querySelector("#activityDrawer")?.classList.contains("is-open"),
  );
  await page.click("#closeActivity");
  await page.waitForFunction(
    () => !document.querySelector("#activityDrawer")?.classList.contains("is-open"),
  );
});

if (runBacktest) {
  await check("Quick backtest launches real worker and opens completed result", async () => {
    await page.click('.rail-item[data-workspace="backtests"]');
    await page.click('#runSidebar [data-nav="quick"]');
    await page.click('[data-form-mode="advanced"]');
    await page.click('[data-product-tools="quick"] [data-products="none"]');
    await page.check('[data-product-grid="quick"] [data-product="工业富联"]');
    const strategies = page.locator('[data-strategy-grid="quick"] [data-strategy]');
    for (let index = 0; index < await strategies.count(); index += 1) {
      const input = strategies.nth(index);
      if (await input.isChecked() && (await input.getAttribute("data-strategy")) !== "MACDStrategy") {
        await input.uncheck();
      }
    }
    await page.check('[data-strategy-grid="quick"] [data-strategy="MACDStrategy"]');
    await page.fill('[data-engine="timespan"]', "6mo");
    const previousRunId = await page.locator("#runId").innerText();
    let quickRequestSeen = false;
    const requestListener = (request) => {
      if (request.url().endsWith("/api/jobs/quick") && request.method() === "POST") {
        quickRequestSeen = true;
      }
    };
    page.on("request", requestListener);
    await page.click('#deskForm button[type="submit"]');
    const jobResponse = await page
      .waitForResponse(
        (response) =>
          response.url().endsWith("/api/jobs/quick")
          && response.request().method() === "POST",
        { timeout: 5000 },
      )
      .catch(async () => {
        const toasts = await page.locator(".toast").allInnerTexts();
        const checkedProducts = await page
          .locator('[data-product-grid="quick"] [data-product]:checked')
          .count();
        const checkedStrategies = await page
          .locator('[data-strategy-grid="quick"] [data-strategy]:checked')
          .count();
        const invalidFields = await page
          .locator("#deskForm :invalid")
          .evaluateAll((elements) =>
            elements.map((element) => ({
              tag: element.tagName,
              name: element.getAttribute("name"),
              engine: element.getAttribute("data-engine"),
              value: element.value,
              message: element.validationMessage,
            })),
          );
        const submitDisabled = await page
          .locator('#deskForm button[type="submit"]')
          .isDisabled();
        throw new Error(
          `no quick-job request; products=${checkedProducts}, `
          + `strategies=${checkedStrategies}, submitDisabled=${submitDisabled}, `
          + `invalid=${JSON.stringify(invalidFields)}, toasts=${JSON.stringify(toasts)}`,
        );
      });
    page.off("request", requestListener);
    assert(quickRequestSeen, "quick-job request listener did not fire");
    assert(jobResponse.ok(), `quick job request failed: ${jobResponse.status()}`);
    await page.waitForFunction(
      () => document.querySelector("#activityDrawer")?.classList.contains("is-open"),
    );
    await page.waitForFunction(
      (previous) => {
        const value = document.querySelector("#runId")?.textContent || "";
        return value && value !== previous && !value.includes("Loading");
      },
      previousRunId,
      { timeout: 120000 },
    );
    assert(await page.locator("#inspector").isVisible(), "completed quick test did not open inspector");
  });
}

const working = results.filter((item) => item.status === "working").length;
const failed = results.filter((item) => item.status === "failed");
console.log(
  JSON.stringify(
    {
      totalChecks: results.length,
      working,
      failed: failed.length,
      consoleErrors,
      pageErrors,
      failedRequests,
      failures: failed,
    },
    null,
    2,
  ),
);
await browser.close();
process.exitCode = failed.length || pageErrors.length ? 1 : 0;
