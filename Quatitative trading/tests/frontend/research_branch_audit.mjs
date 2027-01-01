/** Playwright Core audit for the isolated Research Lab feature branch. */
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require(
  process.env.PLAYWRIGHT_CORE_PATH || "playwright-core",
);
const baseUrl = process.env.QUANT_STUDIO_URL || "http://127.0.0.1:8767";
const chromePath =
  process.env.CHROME_PATH ||
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const browser = await chromium.launch({
  executablePath: chromePath,
  headless: true,
  args: ["--disable-gpu"],
});
const page = await browser.newPage({ viewport: { width: 1600, height: 1100 } });
const errors = [];
const failures = [];
let passed = 0;
page.on("pageerror", (error) => errors.push(error.message));
page.on("console", (message) => {
  if (message.type() === "error") errors.push(message.text());
});

async function check(name, callback) {
  try {
    await callback();
    passed += 1;
    console.log(`PASS ${name}`);
  } catch (error) {
    failures.push({ name, error: error?.message || String(error) });
    console.log(`FAIL ${name}: ${error?.message || error}`);
  }
}

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

await page.goto(`${baseUrl}/#research`, { waitUntil: "domcontentloaded" });
await page.waitForFunction(
  () => document.querySelector("#researchContext")?.textContent?.includes("cached benchmark"),
  { timeout: 30000 },
);

await check("Research navigation and robustness render", async () => {
  assert(await page.locator("#researchPage").isVisible(), "research page hidden");
  assert(
    (await page.locator("#research-pane-robustness .research-warning").count()) >= 2,
    "research diagnostics missing",
  );
  assert(
    (await page.locator("[data-research-cost]").count()) >= 6,
    "cost scenarios missing",
  );
});

await check("Subperiod views render monthly, quarterly, yearly and custom", async () => {
  await page.click('[data-research-tab="subperiods"]');
  for (const period of ["monthly", "quarterly", "yearly"]) {
    await page.click(`[data-research-period="${period}"]`);
    await page.waitForFunction(
      () => document.querySelectorAll("#research-pane-subperiods tbody tr").length > 0,
    );
  }
  await page.click(".v5-research-period summary");
  await page.fill("#researchStartDate", "2025-01-01");
  await page.fill("#researchEndDate", "2025-12-31");
  await page.click("#researchAnalyze");
  await page.waitForFunction(
    () => document.querySelector("#research-pane-subperiods")?.textContent?.includes("2025-01-01"),
    { timeout: 30000 },
  );
});

await check("Trade analytics and MAE/MFE render", async () => {
  await page.click('[data-research-tab="trades"]');
  const text = (await page.locator("#research-pane-trades").innerText()).toLowerCase();
  assert(text.includes("median trade"), "trade KPI missing");
  assert(text.includes("mae / mfe analysis"), "MAE/MFE card missing");
  assert(
    (await page.locator("#research-pane-trades tbody tr").count()) > 5,
    "trade tables are empty",
  );
});

await check("Risk charts, benchmark risk and regimes render", async () => {
  await page.click('[data-research-tab="risk"]');
  await page.waitForFunction(
    () => document.querySelectorAll("#research-pane-risk canvas").length >= 2,
  );
  const text = (await page.locator("#research-pane-risk").innerText()).toLowerCase();
  assert(text.includes("rolling volatility"), "rolling chart title missing");
  assert(text.includes("market regime performance"), "regime card missing");
  assert(text.includes("tracking error"), "benchmark metrics missing");
});

await check("Experiment collection save/delete works", async () => {
  await page.click('[data-research-tab="experiments"]');
  await page.fill('#collectionForm input[name="name"]', "Audit momentum");
  await page.fill('#collectionForm input[name="description"]', "Temporary branch audit");
  await page.fill('#collectionForm input[name="tags"]', "audit, momentum");
  await page.selectOption('#collectionForm select[name="runKey"]', {
    index: 1,
  });
  await page.click('#collectionForm button[type="submit"]');
  await page.waitForFunction(
    () => document.querySelector("#research-pane-experiments")?.textContent?.includes("Audit momentum"),
  );
  const card = page.locator(".collection-card", { hasText: "Audit momentum" });
  await card.locator('[data-delete-research="collections"]').click();
  await page.waitForFunction(
    () => !document.querySelector("#research-pane-experiments")?.textContent?.includes("Audit momentum"),
  );
});

await check("Notebook Markdown preview and persistence work", async () => {
  await page.click('[data-research-tab="notebook"]');
  await page.fill('#notebookForm input[name="title"]', "Branch audit note");
  await page.fill('#notebookForm textarea[name="question"]', "Does cost matter?");
  await page.fill(
    '#notebookForm textarea[name="observations"]',
    "**Observed** cost sensitivity in `commission`.",
  );
  assert(
    (await page.locator("#notebookPreview").innerHTML()).includes("<strong>Observed</strong>"),
    "Markdown preview did not render strong text",
  );
  await page.click('#notebookForm button[type="submit"]');
  await page.waitForFunction(
    () => document.querySelector("#research-pane-notebook")?.textContent?.includes("Branch audit note"),
  );
  const row = page.locator(".research-note-row", { hasText: "Branch audit note" });
  await row.locator('[data-edit-note]').click();
  assert(
    (await page.inputValue('#notebookForm input[name="title"]')) === "Branch audit note",
    "saved note did not load into editor",
  );
  await page.locator(".research-note-row", { hasText: "Branch audit note" })
    .locator('[data-delete-research="notebook"]')
    .click();
  await page.waitForFunction(
    () => !document.querySelector("#research-pane-notebook")?.textContent?.includes("Branch audit note"),
  );
});

await check("Directed lineage links and removes cleanly", async () => {
  await page.click('[data-research-tab="experiments"]');
  const selects = page.locator("#lineageForm select");
  const parent = await selects.nth(0).inputValue();
  const options = await selects.nth(1).locator("option").all();
  let child = "";
  for (const option of options) {
    const value = await option.getAttribute("value");
    if (value && value !== parent) {
      child = value;
      break;
    }
  }
  assert(child, "no distinct child run available");
  await selects.nth(1).selectOption(child);
  await page.fill('#lineageForm input[name="rationale"]', "Temporary audit edge");
  await page.click('#lineageForm button[type="submit"]');
  await page.waitForFunction(
    () => document.querySelector(".lineage-tree")?.textContent?.includes("Temporary audit edge"),
  );
  const edgeText = await page.locator(".lineage-tree").innerText();
  const remove = page.locator(".lineage-tree .text-button").last();
  await remove.click();
  await page.waitForFunction(
    () => !document.querySelector(".lineage-tree")?.textContent?.includes("Temporary audit edge"),
  );
  assert(edgeText.includes(child), "lineage target missing");
});

await check("Reproducibility manifest and export work", async () => {
  await page.click('[data-research-tab="reproducibility"]');
  const text = await page.locator("#research-pane-reproducibility").innerText();
  assert(text.includes("SHA-256"), "dataset fingerprint missing");
  assert(text.includes("Not a full reproducibility claim"), "claim warning missing");
  const downloadPromise = page.waitForEvent("download");
  await page.click("#exportReproManifest");
  const download = await downloadPromise;
  assert(
    download.suggestedFilename().endsWith(".json"),
    "manifest was not JSON",
  );
});

await check("Keyboard Ctrl+3 and global search open Research content", async () => {
  await page.keyboard.press("Control+1");
  await page.keyboard.press("Control+3");
  await page.waitForSelector("#researchPage:not([hidden])");
  await page.keyboard.press("Control+k");
  await page.waitForSelector("#commandModal:not([hidden])");
  await page.fill("#commandInput", "Research Lab");
  await page.keyboard.press("Enter");
  await page.waitForSelector("#researchPage:not([hidden])");
});

await check("Late research response cannot overwrite the requested run", async () => {
  const select=page.locator("#researchRunSelect");
  const current=await select.inputValue();
  const options=await select.locator("option").evaluateAll(nodes=>nodes.map(node=>node.value).filter(Boolean));
  const first=options.find(key=>key!==current), second=current||options.find(key=>key!==first);
  assert(first&&second,"Fixture needs two completed runs");
  await page.evaluate(first=>{
    const [source,...parts]=first.split(":"), id=parts.join(":");
    const prefix="/api/runs/"+encodeURIComponent(source)+"/"+encodeURIComponent(id)+"/research";
    const original=window.fetch;
    window.researchDelayDone=false;
    window.fetch=async (input,init)=>{
      const path=typeof input==="string"?input:input.url;
      if(!path.startsWith(prefix))return original(input,init);
      const {signal,...options}=init||{};
      const response=await original(input,options);
      await new Promise(resolve=>setTimeout(resolve,550));
      window.researchDelayDone=true;
      return response;
    };
    window.restoreResearchFetch=()=>{window.fetch=original};
  },first);
  try {
    await select.selectOption(first);
    await select.selectOption(second);
    const expected=second.slice(second.indexOf(":")+1);
    await page.waitForFunction(id=>document.querySelector("#researchContext")?.textContent.includes(id)&&window.researchDelayDone,expected);
    await page.waitForTimeout(75);
    assert((await select.inputValue())===second,"Selection was overwritten");
    assert((await page.locator("#researchContext").innerText()).includes(expected),"Late result overwrote context");
  }finally{await page.evaluate(()=>window.restoreResearchFetch());}
});

console.log(
  JSON.stringify(
    {
      passed,
      failed: failures.length,
      failures,
      browserErrors: errors,
    },
    null,
    2,
  ),
);
await browser.close();
process.exitCode = failures.length || errors.length ? 1 : 0;
