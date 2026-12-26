/* Position is a Studio preference. Pixel dimensions belong to this browser. */
function createJobsDock({state, api, showToast}) {
  const root = document.documentElement;
  const drawer = document.getElementById("activityDrawer");
  const selector = document.getElementById("jobsPosition");
  const handle = document.getElementById("jobsHandle");
  const grip = document.getElementById("jobsResize");
  const key = "studio.jobs.geometry";
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(key)) || {}; } catch { /* browser storage optional */ }
  let mode, size, drag;
  const clamp = (n, low, high) => Math.min(high, Math.max(low, n));
  function layout() {
    const top = document.querySelector(".topbar").offsetHeight;
    const available = Math.max(1, innerHeight - top);
    const side = mode === "left" || mode === "right";
    const floating = mode === "floating";
    const maxHeight = mode === "bottom" ? Math.max(200, available - 160) : available;
    const minHeight = Math.min(210, maxHeight);
    const maxWidth = side && innerWidth >= 1000 ? innerWidth - 660 : innerWidth;
    const minWidth = Math.min(330, maxWidth);
    const previous = saved[mode] || {};
    const w = mode === "bottom" ? innerWidth :
      clamp(Number(previous.w) || (floating ? 740 : 410), minWidth, maxWidth);
    const h = side ? available :
      clamp(Number(previous.h) || (floating ? 420 : Math.max(260, available * .36)), minHeight, maxHeight);
    const x = floating ? clamp(Number(previous.x ?? (innerWidth - w) / 2), 0, innerWidth - w)
      : mode === "right" ? innerWidth - w : 0;
    const y = floating ? clamp(Number(previous.y ?? (innerHeight - h) / 2), top, innerHeight - h)
      : mode === "bottom" ? innerHeight - h : top;
    size = {x, y, w, h};
    for (const [prop, value] of Object.entries(size)) root.style.setProperty("--jobs-" + prop, Math.round(value) + "px");
    root.dataset.jobs = mode;
    root.dataset.jobsOpen = String(state.drawerOpen);
    drawer.dataset.wide = String(w >= 680 && !side);
    grip.setAttribute("aria-orientation", side ? "vertical" : "horizontal");
    for (const [name, value] of [["min",side ? minWidth : minHeight],["max",side ? maxWidth : maxHeight],["now",side ? w : h]]) {
      grip.setAttribute("aria-value" + name, String(Math.round(value)));
    }
    handle.tabIndex = floating ? 0 : -1;
    handle.title = floating ? "Drag or use arrow keys to move Jobs" : "Jobs";
  }
  function persist() {
    try { localStorage.setItem(key, JSON.stringify(saved)); } catch { /* in-memory only */ }
  }
  function adjust(initial, dx, dy, move) {
    const {x,y,w,h} = initial;
    saved[mode] = move ? {...initial, x:x+dx, y:y+dy}
      : mode === "floating" ? {...initial, w:Math.min(w+dx,innerWidth-x), h:Math.min(h+dy,innerHeight-y)}
      : mode === "bottom" ? {h:h-dy} : {w:w+(mode === "left" ? dx : -dx)};
    layout();
    saved[mode] = size;
  }
  for (const node of [handle, grip]) {
    const move = node === handle;
    node.addEventListener("pointerdown", e => {
      if (e.button !== 0 || (move && mode !== "floating")) return;
      drag = {x:e.clientX, y:e.clientY, initial:size};
      node.setPointerCapture(e.pointerId);
      e.preventDefault();
    });
    node.addEventListener("pointermove", e => {
      if (drag && node.hasPointerCapture(e.pointerId)) adjust(drag.initial, e.clientX-drag.x, e.clientY-drag.y, move);
    });
    node.addEventListener("lostpointercapture", () => { drag = null; persist(); });
    node.addEventListener("keydown", e => {
      if (!e.key.startsWith("Arrow") || (move && mode !== "floating")) return;
      e.preventDefault();
      e.stopPropagation();
      const step = e.shiftKey ? 48 : 12;
      adjust(size, ({ArrowLeft:-step, ArrowRight:step})[e.key] || 0, ({ArrowUp:-step, ArrowDown:step})[e.key] || 0, move);
      persist();
    });
  }
  function apply(p) {
    mode = selector.value = p.jobs_position || "bottom";
    root.style.setProperty("--jobs-font", (p.jobs_font_size || 13) + "px");
    drawer.dataset.wrap = String(p.jobs_wrap !== false);
    layout();
  }
  selector.addEventListener("change", async () => {
    state.preferences.jobs_position = selector.value;
    apply(state.preferences);
    selector.disabled = true;
    try {
      await api("/api/preferences", {method:"POST", headers:{"Content-Type":"application/json"},
        body: JSON.stringify({preferences:{jobs_position:mode}})});
    } catch (error) { showToast("Position changed for this session only. " + error.message, "error"); }
    finally { selector.disabled = false; }
  });
  document.getElementById("jobsReset").onclick = () => { delete saved[mode]; layout(); persist(); };
  window.addEventListener("resize", layout);
  return {apply, layout};
}
