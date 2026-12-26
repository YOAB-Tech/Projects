"use strict";

function createExecutionSettings(api) {
  const form = document.querySelector("#storageSettings");
  const directoryFields = document.querySelector("#storageDirectories");
  const status = document.querySelector("#storageStatus");
  const appearance = document.querySelector("#appearanceSettings");
  const network = document.querySelector("#proxySettings");
  const proxyMode = network.querySelector("#proxyMode");
  const proxyAddress = network.querySelector("#proxyAddress");
  const proxyStatus = network.querySelector("#proxyStatus");
  const proxyFields = network.querySelector("fieldset");
  const saveProxy = network.querySelector("button[type=submit]");
  const tabs = [...document.querySelectorAll("[data-settings-page]")];
  const saveButton = form.querySelector("button[type=submit]");
  const labels = {
    default: "Default for backtests, replay, and optimization",
    quick: "Backtesting results",
    forward: "Forward testing and account data",
    search: "Optimization and batch experiments",
    replay: "Replay results",
    exports: "Reports and exports",
    logs: "Execution logs",
  };
  let storage;

  for (const [key, label] of Object.entries(labels)) {
    const row = document.createElement("section");
    row.className = "storage-directory";
    // Keys and labels come from the fixed list above.
    row.innerHTML = `
      <label for="storage-${key}">${label}</label>
      <div class="storage-directory-controls">
        <input id="storage-${key}" name="${key}" spellcheck="false">
        <button class="button" type="button" data-folder-action="browse" hidden>Browse</button>
        <button class="button" type="button" data-folder-action="open" hidden>Open folder</button>
        <button class="button" type="button" data-folder-action="restore">Restore default</button>
      </div>
      <output class="storage-path" for="storage-${key}"></output>`;
    directoryFields.append(row);
  }

  function post(path, body) {
    return api(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  }

  function showProxyMode() {
    const manual = proxyMode.value === "manual";
    network.querySelector("#proxyManual").hidden = proxyAddress.disabled = !manual;
    network.querySelector("#proxyRoute").hidden = network.querySelector("#proxyHint").hidden =
      proxyMode.value !== "auto";
  }

  async function syncProxy(save) {
    if (network.getAttribute("aria-busy") === "true") return;
    network.setAttribute("aria-busy", "true");
    proxyFields.disabled = saveProxy.disabled = true;
    proxyStatus.textContent = save ? "Saving…" : "Checking connection settings…";
    try {
      const data = save
        ? await post("/api/market-proxy", {mode: proxyMode.value, url: proxyMode.value === "manual" ? proxyAddress.value.trim() : ""})
        : await api("/api/market-proxy");
      proxyMode.value = data.mode;
      proxyAddress.value = data.url;
      network.querySelector("#proxyRoute").textContent = data.automatic;
      showProxyMode();
      proxyStatus.textContent = save ? "Saved for the next refresh." : "";
      proxyFields.disabled = saveProxy.disabled = false;
    } catch (error) {
      proxyStatus.textContent = error.message;
      proxyFields.disabled = saveProxy.disabled = !save;
    } finally {
      network.removeAttribute("aria-busy");
    }
  }
  network.addEventListener("input", () => {
    showProxyMode();
    proxyStatus.textContent = "Unsaved changes";
  });
  network.addEventListener("submit", event => {
    event.preventDefault();
    void syncProxy(true);
  });

  async function creatingIfConfirmed(path, body) {
    try {
      return await post(path, body);
    } catch (error) {
      if (!error.missingDirectories?.length) throw error;
      const folders = error.missingDirectories.join("\n");
      if (!window.confirm("Create these missing folders?\n\n" + folders)) return null;
      return post(path, { ...body, create_missing: true });
    }
  }

  async function ensureDirectory(path) {
    if (!path) return true;
    return Boolean(await creatingIfConfirmed("/api/storage/ensure", { path }));
  }

  function updateRunPath(field) {
    const defaultPath = storage?.resolved[field.dataset.outputKind];
    field.placeholder = defaultPath || "Use Storage & Directories";
    const output = field.closest("details").querySelector("output");
    output.textContent = field.value.trim() || defaultPath || "Studio default";
    output.title = output.textContent;
  }

  function showResolvedPaths() {
    for (const row of directoryFields.children) {
      const input = row.querySelector("input");
      input.placeholder = storage.resolved[input.name];
      row.querySelector("output").textContent = "Current folder: " + storage.resolved[input.name];
      for (const action of ["browse", "open"]) {
        row.querySelector(`[data-folder-action="${action}"]`).hidden = !storage.capabilities[action];
      }
    }
  }

  async function selectPage(page) {
    const isStorage = page === "storage";
    appearance.hidden = page !== "personal";
    document.getElementById("executionDefaults").hidden = page !== "execution";
    network.hidden = page !== "network";
    if (!network.hidden) void syncProxy(false);
    form.hidden = !isStorage;
    for (const tab of tabs) {
      const current = tab.dataset.settingsPage === page;
      tab.classList.toggle("is-active", current);
      tab.setAttribute("aria-pressed", String(current));
    }
    if (!isStorage) return;
    status.textContent = "Loading storage settings…";
    directoryFields.disabled = saveButton.disabled = true;
    try {
      storage = await api("/api/storage");
      for (const [key, value] of Object.entries(storage.paths)) form.elements[key].value = value;
      showResolvedPaths();
      status.textContent = "Studio default: " + storage.builtin;
    } catch (error) {
      status.textContent = error.message;
    } finally {
      directoryFields.disabled = saveButton.disabled = false;
    }
  }

  tabs.forEach((tab) => tab.addEventListener("click", () => selectPage(tab.dataset.settingsPage)));
  directoryFields.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-folder-action]");
    if (!button) return;
    const input = button.closest(".storage-directory").querySelector("input");
    const action = button.dataset.folderAction;
    if (action === "restore") {
      input.value = "";
      status.textContent = "Save storage to restore the default for " + labels[input.name].toLowerCase() + ".";
      input.focus();
      return;
    }
    button.disabled = true;
    try {
      const result = await post("/api/storage/" + action, { path: input.value.trim(), key: input.name });
      if (action === "browse" && result.path) input.value = result.path;
    } catch (error) {
      status.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });

  document.querySelector("#resetStorage").addEventListener("click", () => {
    for (const field of form.querySelectorAll("input")) field.value = "";
    status.textContent = "Save storage to restore the default folders.";
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    saveButton.disabled = true;
    try {
      const paths = Object.fromEntries([...directoryFields.querySelectorAll("input")]
        .map((field) => [field.name, field.value.trim()]));
      const result = await creatingIfConfirmed("/api/storage", { paths });
      if (!result) return;
      storage = result;
      for (const [key, value] of Object.entries(storage.paths)) form.elements[key].value = value;
      showResolvedPaths();
      document.querySelectorAll("[data-output-kind]").forEach(updateRunPath);
      status.textContent = "Saved. New jobs use these paths.";
    } catch (error) {
      status.textContent = error.message;
    } finally {
      saveButton.disabled = false;
    }
  });

  return {
    selectPage,
    ensureDirectory,
    async mountRunOutput(desk, kind) {
      const section = document.createElement("details");
      section.className = "v5-output-section";
      section.innerHTML = '<summary>Output directory <output></output></summary><label>Folder override <input type="text" spellcheck="false"></label>';
      const field = section.querySelector("input");
      field.dataset.outputKind = kind;
      desk.querySelector(".form-actions").before(section);
      field.addEventListener("input", () => updateRunPath(field));
      updateRunPath(field);
      try {
        storage = await api("/api/storage");
        if (field.isConnected) updateRunPath(field);
      } catch (error) {
        if (field.isConnected) section.querySelector("output").textContent = error.message;
      }
    },
  };
}
