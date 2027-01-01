
export function SettingsModal(){return (
  <div className={"modal-layer"} id={"settingsModal"} hidden>{"\n"}
    <section className={"modal-card settings-card"} role={"dialog"} aria-modal={"true"} aria-labelledby={"settingsTitle"}>
      {"\n"}
      <header className={"modal-head"}><div><h2 id={"settingsTitle"}>{"Studio settings"}</h2>
          <p className={"modal-subtitle"}>{"Appearance, execution defaults, jobs, network and storage. Changes preview immediately; use Save to persist."}</p></div>
        <button className={"icon-button"} type={"button"} data-close-modal={"settingsModal"} aria-label={"Close settings"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-close"} /></svg></button></header>
      {"\n"}
      <aside className={"v5-settings-tabs"} aria-label={"Settings category"}>
        {"\n"}
        <button type={"button"} className={"is-active"} data-settings-page={"personal"}><span>{"Appearance & workspace"}</span></button>
        {"\n"}
        <button type={"button"} data-settings-page={"execution"}><span>{"Execution defaults"}</span></button>
        {"\n"}
        <button type={"button"} data-settings-page={"jobs"}><span>{"Jobs & Optimization"}</span></button>
        {"\n"}
        <button type={"button"} data-settings-page={"network"}><span>{"Network"}</span></button>
        {"\n"}
        <button type={"button"} data-settings-page={"storage"}><span>{"Storage & Directories"}</span></button>
        {"\n"}
        <p className={"settings-aside-note"}>{"Settings are stored locally on this computer. Existing runs and historical evidence are never altered by a preference change."}</p>
        {"\n"}
      </aside>
      {"\n"}
      <div className={"settings-panes"}>
        {"\n"}
        <form id={"settingsForm"} className={"settings-form"}>{"\n"}
          <div id={"appearanceSettings"}>
            {"\n"}
            <header className={"settings-pane-head"}><h2>{"Terminal footprint"}</h2>
              <p>{"Choose the palette, type scale, density and panel geometry for this workstation."}</p></header>
            {"\n"}
            <label className={"v5-setting-search"}>{"Find a setting "}
              <input id={"settingsSearch"} type={"search"} placeholder={"e.g. chart font"} /></label>
            {"\n"}
            <section className={"setting-section preset-setting"}>
              {"\n"}
              <div className={"setting-copy"}><strong>{"Reading size & saved themes"}</strong>
                <span>{"Save the current appearance under a new name to duplicate it."}</span></div>
              {"\n"}
              <div><div className={"settings-presets"}>
                  <button type={"button"} className={"small-button"} data-settings-preset={"compact"}>{"Compact"}</button>
                  <button type={"button"} className={"small-button"} data-settings-preset={"comfortable"}>{"Comfortable"}</button>
                  <button type={"button"} className={"small-button"} data-settings-preset={"large"}>{"Large Text"}</button>
                  <span className={"preset-current"}>{"Custom"}</span>
                </div>
                <div className={"saved-layout-tools"}>
                  <input id={"layoutName"} type={"text"} maxLength={60} placeholder={"Theme name"} />
                  <button className={"small-button"} id={"saveLayout"} type={"button"}>{"Save theme"}</button>
                  <button id={"renameTheme"} className={"small-button"} type={"button"}>{"Rename"}</button>
                  <button id={"exportTheme"} className={"small-button"} type={"button"}>{"Export"}</button>
                  <button id={"importTheme"} className={"small-button"} type={"button"}>{"Import"}</button>
                  <input type={"file"} hidden id={"themeFile"} accept={".json"} />
                  <select id={"savedLayouts"} aria-label={"Saved themes"}><option value={""}>{"Load saved theme…"}</option></select>
                  <button className={"small-button"} id={"deleteLayout"} type={"button"}>{"Delete"}</button>
                </div></div>
              {"\n"}
            </section>
            {"\n"}
            <section className={"setting-section"}><div className={"setting-copy"}><strong>{"Colour theme"}</strong>
                <span>{"Choose a palette, then adjust individual colors below."}</span></div>
              <div className={"theme-choices"}>
                {"\n"}
                <label><input type={"radio"} name={"theme"} defaultValue={"graphite-ember"} />
                  <span className={"theme-swatch swatch-graphite-ember"}><i />
                    <b>{"Graphite Ember"}</b>
                    <small>{"Graphite / amber"}</small></span></label>
                {"\n"}
                <label><input type={"radio"} name={"theme"} defaultValue={"deep-navy"} />
                  <span className={"theme-swatch swatch-deep-navy"}><i />
                    <b>{"Deep Navy"}</b>
                    <small>{"Midnight blue / cobalt"}</small></span></label>
                {"\n"}
                <label><input type={"radio"} name={"theme"} defaultValue={"carbon-teal"} />
                  <span className={"theme-swatch swatch-carbon-teal"}><i />
                    <b>{"Carbon Teal"}</b>
                    <small>{"Carbon / teal"}</small></span></label>
                {"\n"}
              </div></section>
            {"\n"}
            <section className={"setting-section setting-grid-2"}>
              {"\n"}
              <label className={"setting-field"}><strong>{"Jobs panel"}</strong>
                <select name={"jobs_position"}>
                  <option value={"bottom"}>{"Bottom · split view"}</option>
                  <option value={"right"}>{"Right"}</option>
                  <option value={"left"}>{"Left"}</option>
                  <option value={"floating"}>{"Floating · draggable"}</option>
                </select>
                <small>{"Drag the panel edge to resize. In Floating mode, drag the title to move."}</small></label>
              {"\n"}
              <label className={"setting-field"}><strong>{"Jobs log font size"}</strong>
                <input name={"jobs_font_size"} type={"number"} min={"9"} max={"20"} step={"1"} />
                <small>{"Worker console only. Use Interface font for the rest of Studio."}</small></label>
              {"\n"}
              <label className={"check-field"}><input type={"checkbox"} name={"jobs_wrap"} />
                {"Wrap long lines in Jobs"}</label>
              {"\n"}
              <label className={"check-field"}><input type={"checkbox"} name={"accent_glow"} />
                {"Accent emphasis"}</label>
              {"\n"}
            </section>
            {"\n"}
            <section className={"setting-section setting-grid-2"}>
              {"\n"}
              <label className={"setting-field"}>
                <strong>{"Interface font"}</strong>
                {"\n"}
                <select name={"interface_font"}>
                  {"\n"}
                  <option value={"system"}>{"Default · Ledger pairing"}</option>
                  {"\n"}
                  <optgroup label={"Sans serif"}>
                    {"\n"}
                    <option value={"segoe"}>{"Segoe UI"}</option>
                    {"\n"}
                    <option value={"bahnschrift"}>{"Bahnschrift"}</option>
                    {"\n"}
                    <option value={"arial"}>{"Arial"}</option>
                    {"\n"}
                    <option value={"verdana"}>{"Verdana"}</option>
                    {"\n"}
                    <option value={"calibri"}>{"Calibri"}</option>
                    {"\n"}
                    <option value={"corbel"}>{"Corbel"}</option>
                    {"\n"}
                    <option value={"tahoma"}>{"Tahoma"}</option>
                    {"\n"}
                    <option value={"trebuchet"}>{"Trebuchet MS"}</option>
                    {"\n"}
                    <option value={"century-gothic"}>{"Century Gothic"}</option>
                    {"\n"}
                  </optgroup>
                  {"\n"}
                  <optgroup label={"Serif"}>
                    {"\n"}
                    <option value={"georgia"}>{"Georgia"}</option>
                    {"\n"}
                    <option value={"cambria"}>{"Cambria"}</option>
                    {"\n"}
                    <option value={"palatino"}>{"Palatino Linotype"}</option>
                    {"\n"}
                  </optgroup>
                  {"\n"}
                  <optgroup label={"Chinese"}>
                    {"\n"}
                    <option value={"noto-sans-sc"}>{"Noto Sans SC"}</option>
                    {"\n"}
                    <option value={"yahei"}>{"Microsoft YaHei UI · 微软雅黑"}</option>
                    {"\n"}
                    <option value={"dengxian"}>{"DengXian · 等线"}</option>
                    {"\n"}
                    <option value={"simsun"}>{"SimSun · 宋体"}</option>
                    {"\n"}
                  </optgroup>
                  {"\n"}
                </select>
                {"\n"}
              </label>
              {"\n"}
              <label className={"setting-field"}>
                <strong>{"Chart and data font"}</strong>
                {"\n"}
                <select name={"data_font"}>
                  {"\n"}
                  <optgroup label={"Monospace"}>
                    {"\n"}
                    <option value={"cascadia"}>{"Cascadia Mono (default)"}</option>
                    {"\n"}
                    <option value={"cascadia-code"}>{"Cascadia Code"}</option>
                    {"\n"}
                    <option value={"consolas"}>{"Consolas"}</option>
                    {"\n"}
                    <option value={"courier"}>{"Courier New"}</option>
                    {"\n"}
                    <option value={"lucida-console"}>{"Lucida Console"}</option>
                    {"\n"}
                    <option value={"lucida-typewriter"}>{"Lucida Sans Typewriter"}</option>
                    {"\n"}
                    <option value={"ms-gothic"}>{"MS Gothic"}</option>
                    {"\n"}
                  </optgroup>
                  {"\n"}
                  <optgroup label={"Sans serif"}>
                    {"\n"}
                    <option value={"system"}>{"System UI"}</option>
                    {"\n"}
                    <option value={"calibri"}>{"Calibri"}</option>
                    {"\n"}
                    <option value={"noto-sans-sc"}>{"Noto Sans SC"}</option>
                    {"\n"}
                  </optgroup>
                  {"\n"}
                </select>
                {"\n"}
              </label>
              {"\n"}
              <label className={"setting-field"}><strong>{"Workspace style"}</strong>
                <select name={"workspace_backdrop"}><option value={"solid"}>{"Studio (default)"}</option>
                  <option value={"profit_loss"}>{"Graphite workstation"}</option></select>
                <small>{"Opaque panels, compact chart controls and subtle gain and loss highlights."}</small></label>
              {"\n"}
              <label className={"setting-field"}><strong>{"Global reading scale"}</strong>
                <select name={"text_scale"}>
                  <option value={"1"}>{"Standard"}</option>
                  <option value={"1.24"}>{"Large"}</option>
                  <option value={"1.36"}>{"Modern · 136%"}</option>
                  <option value={"1.4"}>{"Extra large"}</option>
                </select></label>
              {"\n"}
              <label className={"setting-field"}><strong>{"Layout density"}</strong>
                <select name={"density"}><option value={"balanced"}>{"Balanced"}</option>
                  <option value={"comfortable"}>{"Comfortable"}</option>
                  <option value={"compact"}>{"Compact"}</option></select></label>
              {"\n"}
              <label className={"setting-field"}><strong>{"Chart font size"}</strong>
                <input name={"chart_font_size"} type={"number"} min={"9"} max={"20"} step={"1"} />
                <small>{"Chart axes and tooltips."}</small></label>
              {"\n"}
              <label className={"setting-field"}><strong>{"Table font size"}</strong>
                <input name={"table_font_size"} type={"number"} min={"9"} max={"20"} step={"1"} />
                <small>{"Tables and execution rows."}</small></label>
              {"\n"}
              <label className={"setting-field"}><strong>{"Key number size"}</strong>
                <input name={"number_size"} type={"number"} min={"13"} max={"28"} step={"1"} />
                <small>{"KPI and quote values."}</small></label>
              {"\n"}
              <label className={"setting-field"}><strong>{"Chart line width"}</strong>
                <input name={"chart_line_width"} type={"number"} min={"1"} max={"5"} step={"0.5"} /></label>
              {"\n"}
              <label className={"setting-field"}><strong>{"Panel padding"}</strong>
                <input name={"panel_spacing"} type={"range"} min={"6"} max={"24"} step={"1"} /></label>
              {"\n"}
              <label className={"setting-field"}><strong>{"Detail drawer width"}</strong>
                <input name={"sidebar_width"} type={"range"} min={"220"} max={"380"} step={"2"} /></label>
              {"\n"}
            </section>
            {"\n"}
            <section className={"setting-section setting-grid-3"}>
              {"\n"}
              <label className={"setting-field"}>{"Sidebar width"}
                <input name={"nav_width"} type={"range"} min={"175"} max={"300"} /></label>
              {"\n"}
              <label className={"setting-field"}>{"Corner radius"}
                <input name={"radius"} type={"range"} min={"0"} max={"12"} /></label>
              {"\n"}
              <label className={"setting-field"}>{"Row height"}
                <input name={"row_height"} type={"range"} min={"24"} max={"56"} /></label>
              {"\n"}
            </section>
            {"\n"}
            <details className={"settings-advanced"}>
              {"\n"}
              <summary>{"Chart defaults, colors, formatting and application details"}</summary>
              {"\n"}
              <section className={"setting-section setting-grid-3"}>
                {"\n"}
                <label className={"setting-field"}>{"Background"}
                  <input type={"color"} name={"background"} /></label>
                {"\n"}
                <label className={"setting-field"}>{"Surface"}
                  <input type={"color"} name={"surface"} /></label>
                {"\n"}
                <label className={"setting-field"}>{"Selection Color"}
                  <input type={"color"} name={"selection_color"} /></label>
                {"\n"}
                <label className={"setting-field"}>{"Text Color"}
                  <input type={"color"} name={"text_color"} /></label>
                {"\n"}
                <label className={"setting-field"}>{"Border Color"}
                  <input type={"color"} name={"border_color"} /></label>
                {"\n"}
                <label className={"setting-field"}>{"Grid Color"}
                  <input type={"color"} name={"grid_color"} /></label>
                {"\n"}
                <label className={"setting-field"}>{"Crosshair Color"}
                  <input type={"color"} name={"crosshair_color"} /></label>
                {"\n"}
                <label className={"setting-field"}>{"Candle Up"}
                  <input type={"color"} name={"candle_up"} /></label>
                {"\n"}
                <label className={"setting-field"}>{"Candle Down"}
                  <input type={"color"} name={"candle_down"} /></label>
                {"\n"}
                <label className={"setting-field"}>{"Wick Up"}
                  <input type={"color"} name={"wick_up"} /></label>
                {"\n"}
                <label className={"setting-field"}>{"Wick Down"}
                  <input type={"color"} name={"wick_down"} /></label>
                {"\n"}
                <label className={"setting-field"}>{"Entry Color"}
                  <input type={"color"} name={"entry_color"} /></label>
                {"\n"}
                <label className={"setting-field"}>{"Exit Color"}
                  <input type={"color"} name={"exit_color"} /></label>
                {"\n"}
                <label className={"check-field"}><input type={"checkbox"} name={"marker_labels"} />
                  {"Marker labels"}</label>
                {"\n"}
                <label className={"check-field"}><input type={"checkbox"} name={"strategy_colors"} />
                  {"Color markers by strategy when P&L is off"}</label>
                {"\n"}
                <label className={"check-field"}><input type={"checkbox"} name={"indicators"} />
                  {"Moving averages"}</label>
                {"\n"}
                <label className={"check-field"}><input type={"checkbox"} name={"area_fill"} />
                  {"Area fill"}</label>
                {"\n"}
                <label className={"setting-field"}>{"Entry marker"}
                  <select name={"entry_shape"}><option value={"arrowUp"}>{"Arrow"}</option>
                    <option value={"circle"}>{"Circle"}</option>
                    <option value={"square"}>{"Square"}</option></select></label>
                {"\n"}
                <label className={"setting-field"}>{"Exit marker"}
                  <select name={"exit_shape"}><option value={"arrowDown"}>{"Arrow"}</option>
                    <option value={"circle"}>{"Circle"}</option>
                    <option value={"square"}>{"Square"}</option></select></label>
                {"\n"}
                <label className={"setting-field"}><strong>{"Accent colour"}</strong>
                  <input name={"accent_color"} type={"color"} /></label>
                {"\n"}
                <label className={"setting-field"}><strong>{"Profit colour"}</strong>
                  <input name={"profit_color"} type={"color"} /></label>
                {"\n"}
                <label className={"setting-field"}><strong>{"Loss colour"}</strong>
                  <input name={"loss_color"} type={"color"} /></label>
                {"\n"}
                <label className={"setting-field"}><strong>{"Chart background"}</strong>
                  <input name={"chart_background"} type={"color"} /></label>
                {"\n"}
                <label className={"setting-field"}><strong>{"Gain / loss convention"}</strong>
                  <select name={"gain_loss_colors"}><option value={"international"}>{"International · green up"}</option>
                    <option value={"china"}>{"China A-share · red up"}</option></select></label>
                {"\n"}
                <label className={"setting-field"}><strong>{"Date format"}</strong>
                  <select name={"date_format"}><option value={"iso"}>{"2026-12-20"}</option>
                    <option value={"locale"}>{"20/12/2026"}</option>
                    <option value={"us"}>{"12/20/2026"}</option></select></label>
                {"\n"}
                <label className={"setting-field"}><strong>{"Number format"}</strong>
                  <select name={"number_format"}><option value={"full"}>{"Full · 1,234,567.89"}</option>
                    <option value={"compact"}>{"Compact · 1.23m"}</option></select></label>
                {"\n"}
                <label className={"setting-field"}><strong>{"Timezone"}</strong>
                  <select name={"timezone"}><option value={"local"}>{"System local"}</option>
                    <option value={"UTC"}>{"UTC"}</option>
                    <option value={"Asia/Shanghai"}>{"Asia / Shanghai"}</option></select></label>
                {"\n"}
                <label className={"setting-field"}><strong>{"Default market timeframe"}</strong>
                  <select name={"default_timeframe"}>
                    <option value={"1m"}>{"1 month"}</option>
                    <option value={"3m"}>{"3 months"}</option>
                    <option value={"6m"}>{"6 months"}</option>
                    <option value={"1y"}>{"1 year"}</option>
                    <option value={"2y"}>{"2 years"}</option>
                    <option value={"all"}>{"All history"}</option>
                  </select></label>
                {"\n"}
                <label className={"setting-field"}><strong>{"Chart price precision"}</strong>
                  <input name={"chart_precision"} type={"number"} min={"0"} max={"6"} step={"1"} /></label>
                {"\n"}
                <label className={"setting-field"}><strong>{"Start workspace"}</strong>
                  <select name={"start_workspace"}>
                    <option value={"home"}>{"Overview"}</option>
                    <option value={"forward"}>{"Forward testing"}</option>
                    <option value={"market"}>{"Market lab"}</option>
                    <option value={"backtests"}>{"Backtests"}</option>
                    <option value={"research"}>{"Research Lab"}</option>
                    <option value={"compare"}>{"Compare"}</option>
                    <option value={"strategies"}>{"Strategies"}</option>
                    <option value={"datasets"}>{"Datasets"}</option>
                  </select></label>
                {"\n"}
              </section>
              {"\n"}
              <section className={"setting-section toggles"}>
                {"\n"}
                <label className={"check-field"}><input type={"checkbox"} name={"chart_grid"} />
                  <span><strong>{"Chart grid"}</strong>
                    <small>{"Show subtle horizontal and vertical chart guides."}</small></span></label>
                {"\n"}
                <label className={"check-field"}><input type={"checkbox"} name={"show_volume"} />
                  <span><strong>{"Volume by default"}</strong>
                    <small>{"Show volume bars on new candlestick charts."}</small></span></label>
                {"\n"}
                <label className={"check-field"}><input type={"checkbox"} name={"show_trade_markers"} />
                  <span><strong>{"Trade markers"}</strong>
                    <small>{"Show entry and exit markers in replay charts."}</small></span></label>
                {"\n"}
                <label className={"check-field"}><input type={"checkbox"} name={"show_hints"} />
                  <span><strong>{"Workspace instructions"}</strong>
                    <small>{"Show contextual reading and usage hints."}</small></span></label>
                {"\n"}
                <label className={"check-field"}><input type={"checkbox"} name={"reduce_motion"} />
                  <span><strong>{"Reduce motion"}</strong>
                    <small>{"Disable drawer and interface transitions."}</small></span></label>
                {"\n"}
              </section>
              {"\n"}
              <section className={"setting-section"}>
                {"\n"}
                <div className={"setting-copy"}><strong>{"Application environment"}</strong>
                  <span>{"Runtime locations are resolved by the local Python adapter and shown read-only."}</span></div>
                {"\n"}
                <div id={"runtimeEnvironment"} className={"runtime-environment"} />
                {"\n"}
              </section>
              {"\n"}
            </details>
            {"\n"}
            <footer className={"modal-actions"}>
              <button className={"button secondary"} id={"resetSettings"} type={"button"}>{"Reset defaults"}</button>
              <span />
              <button className={"button secondary"} type={"button"} data-close-modal={"settingsModal"}>{"Cancel"}</button>
              <button className={"button primary"} type={"submit"}>{"Save settings"}</button>
            </footer>
            {"\n"}
          </div>
          {"\n"}</form>
        {"\n"}
        <section id={"executionDefaults"} hidden>
          {"\n"}
          <header className={"settings-pane-head"}><h2>{"Execution defaults"}</h2></header>
          {"\n"}
          <p>{"New backtests use these defaults. New paper accounts inherit tags and scopes. Current accounts keep their saved rules."}</p>
          {"\n"}
          <div className={"execution-options"} />
          {"\n"}
          <footer className={"modal-actions"}><button className={"button"} id={"resetExecution"} type={"button"}>{"Use config.py"}</button>
            {"\n"}
            <button className={"button primary"} type={"button"} id={"saveExecution"}>{"Save execution defaults"}</button></footer>
          {"\n"}
        </section>
        {"\n"}
        <form id={"jobSettings"} hidden>
          {"\n"}
          <header className={"settings-pane-head"}><h2>{"Jobs & optimization"}</h2></header>
          {"\n"}
          <fieldset disabled>
            {"\n"}
            <p>{"These defaults apply to new Studio jobs. Running jobs keep their settings."}</p>
            {"\n"}
            <div className={"field-grid"}>
              {"\n"}
              <label className={"field"} htmlFor={"maxJobs"}>
                {"Maximum concurrent jobs\n              "}
                <input id={"maxJobs"} name={"max_concurrent_jobs"} type={"number"} required min={"1"} step={"1"} />
                {"\n"}
                <small>{"Set to 1 to run one job at a time. Refresh jobs always run alone."}</small>
                {"\n"}
              </label>
              {"\n"}
              <label className={"field"} htmlFor={"savedCurves"}>
                {"Saved equity curves\n              "}
                <input id={"savedCurves"} name={"saved_equity_count"} type={"number"} required min={"0"} max={"100"} step={"1"} />
                {"\n"}
                <small>{"Keep 0–100 curves. You can override this in each search."}</small>
                {"\n"}
              </label>
              {"\n"}
            </div>
            {"\n"}
            <label className={"check-field job-diagnostics"}>
              {"\n"}
              <input name={"search_memory_diagnostics"} type={"checkbox"} />
              {"\n"}
              <span>{"Search memory diagnostics"}
                <small>{"Write trial_memory.csv in the search results folder."}</small></span>
              {"\n"}
            </label>
            {"\n"}
            <footer className={"modal-actions"}>
              {"\n"}
              <button type={"button"} className={"button"} id={"resetJobSettings"}>{"Restore defaults"}</button>
              {"\n"}
              <span id={"jobSettingsStatus"} role={"status"} />
              {"\n"}
              <button type={"submit"} className={"button primary"}>{"Save job settings"}</button>
              {"\n"}
            </footer>
            {"\n"}
          </fieldset>
          {"\n"}
        </form>
        {"\n"}
        <form id={"proxySettings"} hidden>
          {"\n"}
          <header className={"settings-pane-head"}><h2>{"Yahoo Finance connection"}</h2></header>
          {"\n"}
          <fieldset id={"proxyFields"} disabled>
            {"\n"}
            <p>{"Applies to new backtests, searches, replays and forward refreshes. Tushare keeps its existing connection."}</p>
            {"\n"}
            <label className={"field"} htmlFor={"proxyMode"}>{"Connection\n            "}
              <select id={"proxyMode"}>
                {"\n"}
                <option value={"auto"}>{"Automatic"}</option>
                {"\n"}
                <option value={"manual"}>{"Manual proxy"}</option>
                {"\n"}
                <option value={"direct"}>{"Direct · no proxy"}</option>
                {"\n"}
              </select>
              {"\n"}</label>
            {"\n"}
            <div id={"proxyManual"} hidden>
              {"\n"}
              <label className={"field"} htmlFor={"proxyAddress"}>{"Proxy URL\n              "}
                <input id={"proxyAddress"} type={"url"} required maxLength={512} placeholder={"http://127.0.0.1:7897"} autoComplete={"off"} spellCheck={"false"} />
                {"\n"}</label>
              {"\n"}
              <small>{"Use HTTP, HTTPS, SOCKS5 or SOCKS5H with a port. Leave out usernames and passwords."}</small>
              {"\n"}
            </div>
            {"\n"}
            <output id={"proxyRoute"} htmlFor={"proxyMode"} />
            {"\n"}
            <small id={"proxyHint"}>{"Automatic uses the environment proxy first, then a shared local PyCharm proxy, then the system proxy. Keep your proxy app running."}</small>
            {"\n"}
          </fieldset>
          {"\n"}
          <footer className={"modal-actions"}>
            {"\n"}
            <span id={"proxyStatus"} role={"status"} />
            {"\n"}
            <button type={"submit"} className={"button primary"} disabled>{"Save connection"}</button>
            {"\n"}
          </footer>
          {"\n"}
        </form>
        {"\n"}
        <form id={"storageSettings"} hidden>
          {"\n"}
          <div className={"v5-storage-form"}>
            {"\n"}
            <header className={"settings-pane-head"}><h2>{"Output directories"}</h2></header>
            {"\n"}
            <p>{"Use absolute paths on this computer. Saved changes apply to new jobs and accounts."}</p>
            {"\n"}
            <fieldset id={"storageDirectories"} aria-label={"Output directories"} />
            {"\n"}
          </div>
          {"\n"}
          <footer className={"storage-actions"}>
            {"\n"}
            <p id={"storageStatus"} role={"status"} />
            {"\n"}
            <button className={"button"} type={"button"} id={"resetStorage"}>{"Clear overrides"}</button>
            {"\n"}
            <button className={"button primary"} type={"submit"}>{"Save storage"}</button>
            {"\n"}
          </footer>
          {"\n"}
        </form>
        {"\n"}
      </div>
      {"\n"}
    </section>
    {"\n"}</div>
);}
