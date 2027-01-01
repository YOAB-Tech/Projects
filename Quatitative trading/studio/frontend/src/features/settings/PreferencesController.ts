/* The Ledger appearance. Only keys already accepted by studio/preferences.py
     are used; style_version 5 is a palette-only migration marker. */
  const LEDGER_APPEARANCE = Object.freeze({
    theme: "graphite-ember",
    background: "#101114",
    surface: "#191B20",
    selection_color: "#22252C",
    text_color: "#E4E6EB",
    border_color: "#292D35",
    grid_color: "#242830",
    crosshair_color: "#8B909B",
    accent_glow: false,
    candle_up: "#35B98A",
    candle_down: "#E06370",
    wick_up: "#35B98A",
    wick_down: "#E06370",
    entry_color: "#8AA7D0",
    exit_color: "#E8A35D",
    entry_shape: "arrowUp",
    exit_shape: "arrowDown",
    marker_labels: true,
    strategy_colors: true,
    indicators: true,
    area_fill: true,
    radius: 3,
    row_height: 34,
    nav_width: 212,
    interface_font: "system",
    data_font: "cascadia",
    workspace_backdrop: "solid",
    text_scale: 1,
    style_version: 5,
    density: "balanced",
    chart_grid: true,
    chart_font_size: 11,
    table_font_size: 12,
    number_size: 22,
    accent_color: "#E8A35D",
    profit_color: "#35B98A",
    loss_color: "#E06370",
    chart_background: "#101114",
    chart_line_width: 2,
    panel_spacing: 12,
    sidebar_width: 356,
  });

  const DEFAULT_PREFERENCES = {
    ...LEDGER_APPEARANCE,
    jobs_position: "bottom",
    jobs_wrap: true,
    jobs_font_size: 12,
    gain_loss_colors: "international",
    start_workspace: "home",
    reduce_motion: false,
    show_hints: true,
    date_format: "iso",
    number_format: "full",
    timezone: "local",
    show_volume: true,
    show_trade_markers: true,
    default_timeframe: "6m",
    chart_precision: 2,
  };

  const THEME_PALETTES = Object.freeze({
    "graphite-ember": {
      text_color: "#E4E6EB", candle_up: "#35B98A", candle_down: "#E06370",
      wick_up: "#35B98A", wick_down: "#E06370", profit_color: "#35B98A",
      loss_color: "#E06370", background: "#101114", surface: "#191B20",
      selection_color: "#22252C", border_color: "#292D35", grid_color: "#242830",
      crosshair_color: "#8B909B", accent_color: "#E8A35D", entry_color: "#8AA7D0",
      exit_color: "#E8A35D", chart_background: "#101114",
    },
    "deep-navy": {
      text_color: "#E4E6EB", candle_up: "#35B98A", candle_down: "#E06370",
      wick_up: "#35B98A", wick_down: "#E06370", profit_color: "#35B98A",
      loss_color: "#E06370", background: "#0D111B", surface: "#161E2C",
      selection_color: "#202C40", border_color: "#29364A", grid_color: "#202B3D",
      crosshair_color: "#8495B1", accent_color: "#739DF5", entry_color: "#65B8B4",
      exit_color: "#E8A35D", chart_background: "#0D111B",
    },
    "carbon-teal": {
      text_color: "#E4E6EB", candle_up: "#35B98A", candle_down: "#E06370",
      wick_up: "#35B98A", wick_down: "#E06370", profit_color: "#35B98A",
      loss_color: "#E06370", background: "#101516", surface: "#192123",
      selection_color: "#223032", border_color: "#2B393D", grid_color: "#233033",
      crosshair_color: "#84999C", accent_color: "#49B8AD", entry_color: "#89A8D9",
      exit_color: "#E8A35D", chart_background: "#101516",
    },
  });
  const SYSTEM_FONT = '"Inter", "Segoe UI Variable", "Segoe UI", system-ui, sans-serif';
  const INTERFACE_FONTS = {
    system: SYSTEM_FONT,
    segoe: '"Segoe UI", system-ui, sans-serif',
    bahnschrift: 'Bahnschrift, "Segoe UI", system-ui, sans-serif',
    arial: "Arial, Helvetica, sans-serif",
    verdana: "Verdana, Geneva, sans-serif",
    calibri: 'Calibri, "Segoe UI", system-ui, sans-serif',
    corbel: 'Corbel, Calibri, system-ui, sans-serif',
    tahoma: 'Tahoma, "Segoe UI", system-ui, sans-serif',
    trebuchet: '"Trebuchet MS", "Segoe UI", system-ui, sans-serif',
    "century-gothic": '"Century Gothic", "Segoe UI", system-ui, sans-serif',
    georgia: 'Georgia, "Times New Roman", serif',
    cambria: 'Cambria, Georgia, serif',
    palatino: '"Palatino Linotype", Palatino, Georgia, serif',
    "noto-sans-sc": '"Noto Sans SC", "Microsoft YaHei UI", system-ui, sans-serif',
    yahei: '"Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans SC", system-ui, sans-serif',
    dengxian: 'DengXian, "Microsoft YaHei UI", "Noto Sans SC", system-ui, sans-serif',
    simsun: 'SimSun, "Noto Serif SC", serif',
  };
  const DATA_FONTS = {
    cascadia: '"Cascadia Mono", "JetBrains Mono", Consolas, monospace',
    "cascadia-code": '"Cascadia Code", "Cascadia Mono", Consolas, monospace',
    consolas: "Consolas, monospace",
    courier: '"Courier New", Courier, monospace',
    "lucida-console": '"Lucida Console", Consolas, monospace',
    "lucida-typewriter": '"Lucida Sans Typewriter", "Courier New", monospace',
    "ms-gothic": '"MS Gothic", Consolas, monospace',
    system: SYSTEM_FONT,
    calibri: INTERFACE_FONTS.calibri,
    "noto-sans-sc": INTERFACE_FONTS["noto-sans-sc"],
  };


type PreferenceValue=string|number|boolean;
type Widen<T>={[K in keyof T]:T[K] extends string?string:T[K] extends number?number:T[K] extends boolean?boolean:T[K]};
export type Preferences=Widen<typeof DEFAULT_PREFERENCES>&Record<string,PreferenceValue>;
function numberValue(value:unknown,fallback=0){const parsed=Number(value);return Number.isFinite(parsed)?parsed:fallback}
function checked(form:HTMLFormElement,name:string){const input=form.elements.namedItem(name);return input instanceof HTMLInputElement&&input.checked}
export function defaultPreferences():Preferences{return {...DEFAULT_PREFERENCES}}
export function withLedgerDefaults(defaults:Preferences):Preferences{return {...defaults,...LEDGER_APPEARANCE}}
export function migrateLedgerAppearance(appearance:Preferences):Preferences{const source={...appearance};return Object.hasOwn(THEME_PALETTES,source.theme)&&Number(source.style_version||0)>=5?source:{...source,...THEME_PALETTES['graphite-ember'],theme:'graphite-ember',accent_glow:false,style_version:5}}
export function preferencePalette(preferences:Partial<Preferences>,name:string):Partial<Preferences>|null{const palette=THEME_PALETTES[name as keyof typeof THEME_PALETTES];return palette?{...preferences,...palette,theme:name,accent_glow:false}:null}
export function fillPreferenceForm(form:HTMLFormElement,preferences:Partial<Preferences>,defaults:Preferences){for(const name of Object.keys(defaults)){const value=preferences[name]??defaults[name]??DEFAULT_PREFERENCES[name as keyof typeof DEFAULT_PREFERENCES];form.querySelectorAll<HTMLInputElement|HTMLSelectElement>(`[name="${CSS.escape(name)}"]`).forEach(input=>{if(input instanceof HTMLInputElement&&input.type==='radio')input.checked=input.value===String(value);else if(input instanceof HTMLInputElement&&input.type==='checkbox')input.checked=Boolean(value);else input.value=String(value)})}const current=form.querySelector<HTMLElement>('.preset-current');if(current)current.textContent='Custom'}

  export function readPreferenceForm(form:HTMLFormElement,defaults:Preferences):Partial<Preferences> {
    const data = new FormData(form);
    const additional:Record<string,PreferenceValue> = {};
    for (const [key, value] of Object.entries(defaults)) {
      const input = form.elements.namedItem(key);
      if (!input || !(input instanceof HTMLInputElement || input instanceof HTMLSelectElement || input instanceof RadioNodeList)) continue;
      additional[key] = typeof value === "boolean" ? input instanceof HTMLInputElement && input.checked
        : typeof value === "number" ? Number(input.value) : input.value;
    }
    return {
      ...additional,
      style_version: 5,
      theme: String(data.get("theme") || "graphite-ember"),
      interface_font: String(data.get("interface_font") || DEFAULT_PREFERENCES.interface_font),
      data_font: String(data.get("data_font") || DEFAULT_PREFERENCES.data_font),
      workspace_backdrop: String(data.get("workspace_backdrop") || DEFAULT_PREFERENCES.workspace_backdrop),
      text_scale: Number(data.get("text_scale") || 1),
      density: String(data.get("density") || "balanced"),
      gain_loss_colors: String(data.get("gain_loss_colors") || "international"),
      start_workspace: String(data.get("start_workspace") || "home"),
      chart_grid: checked(form,"chart_grid"),
      reduce_motion: checked(form,"reduce_motion"),
      show_hints: checked(form,"show_hints"),
      chart_font_size: numberValue(data.get("chart_font_size"), 11),
      table_font_size: numberValue(data.get("table_font_size"), 12),
      number_size: numberValue(data.get("number_size"), 22),
      accent_color: String(data.get("accent_color") || "#E8A35D").toUpperCase(),
      profit_color: String(data.get("profit_color") || "#35B98A").toUpperCase(),
      loss_color: String(data.get("loss_color") || "#E06370").toUpperCase(),
      chart_background: String(data.get("chart_background") || "#101114").toUpperCase(),
      chart_line_width: numberValue(data.get("chart_line_width"), 2),
      panel_spacing: numberValue(data.get("panel_spacing"), 12),
      sidebar_width: numberValue(data.get("sidebar_width"), 356),
      date_format: String(data.get("date_format") || "iso"),
      number_format: String(data.get("number_format") || "full"),
      timezone: String(data.get("timezone") || "local"),
      show_volume: checked(form,"show_volume"),
      show_trade_markers: checked(form,"show_trade_markers"),
      default_timeframe: String(data.get("default_timeframe") || "6m"),
      chart_precision: numberValue(data.get("chart_precision"), 2),
    };
  }


  export function applyPreferenceStyles(p:Preferences) {
    const colors = {
      bg: p.background, "bg-raised": p.surface, panel: p.surface, "panel-3": p.selection_color,
      line: p.border_color, text: p.text_color, "chart-grid-color": p.grid_color,
      "studio-radius": p.radius + "px", "studio-nav-width": p.nav_width + "px",
      "row-height": p.row_height + "px",
    };
    for (const [key, value] of Object.entries(colors)) document.documentElement.style.setProperty("--" + key, String(value));
    const root = document.documentElement;
    root.dataset.theme = p.theme;
    root.dataset.glow = String(p.accent_glow);
    root.dataset.hints = String(p.show_hints);
    root.dataset.gainColors = p.gain_loss_colors;
    root.dataset.density = p.density;
    root.dataset.reduceMotion = String(Boolean(p.reduce_motion));
    root.dataset.backdrop = p.workspace_backdrop;
    const uiFont = INTERFACE_FONTS[p.interface_font as keyof typeof INTERFACE_FONTS] || SYSTEM_FONT;
    const dataFont = DATA_FONTS[p.data_font as keyof typeof DATA_FONTS] || DATA_FONTS.cascadia;
    root.style.setProperty("--studio-font", uiFont);
    root.style.setProperty("--sans", uiFont);
    root.style.setProperty("--mono", dataFont);
    root.style.setProperty("--text-scale", String(p.text_scale));
    root.style.setProperty("--reading-scale", String(p.text_scale));
    root.style.setProperty("--chart-font-size", `${p.chart_font_size}px`);
    root.style.setProperty("--table-font-size", `${p.table_font_size}px`);
    root.style.setProperty("--number-size", `${p.number_size}px`);
    // Keep the saved preference key compatible with existing presets.
    root.style.setProperty("--panel-padding", `${p.panel_spacing}px`);
    root.style.setProperty("--sidebar-width", `${p.sidebar_width}px`);
    root.style.setProperty("--chart-background", p.chart_background);
    root.style.setProperty("--chart-line-width", String(p.chart_line_width));
    root.style.setProperty("--cyan", p.accent_color);
    root.style.setProperty("--accent", p.accent_color);
    root.style.setProperty("--chart-equity", p.accent_color);
    const positiveColor = p.gain_loss_colors === "china"
      ? p.loss_color
      : p.profit_color;
    const negativeColor = p.gain_loss_colors === "china"
      ? p.profit_color
      : p.loss_color;
    root.style.setProperty("--up", positiveColor);
    root.style.setProperty("--down", negativeColor);
    root.style.setProperty("--profit-color", positiveColor);
    root.style.setProperty("--loss-color", negativeColor);
    document.querySelectorAll<HTMLElement>(".workspace-note").forEach((hint) => { hint.hidden = !p.show_hints; });
  }
