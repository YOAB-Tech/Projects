
export function RunSidebar(){return (
  <aside className={"run-sidebar"} id={"runSidebar"} aria-label={"Saved backtests"}>
    {"\n"}
    <div className={"sidebar-heading"}>
      {"\n"}
      <div className={"page-masthead-copy"}>
        {"\n"}
        <h1>{"Backtests"}</h1>
        {"\n"}
        <p className={"page-lede"}>{"A permanent record of every search, replay and quick test. Open a run to inspect its evidence."}</p>
        {"\n"}
      </div>
      {"\n"}
      <div className={"v5-library-actions"}>
        {"\n"}
        <button className={"button primary"} data-nav={"quick"} type={"button"}>{"New backtest"}</button>
        {"\n"}
        <button className={"button ghost"} data-nav={"replay"} type={"button"}>{"Replay"}</button>
        {"\n"}
        <button className={"button ghost"} data-nav={"search"} type={"button"}>{"Optimize"}</button>
        {"\n"}
        <button className={"button ghost"} data-workspace={"compare"} type={"button"}>{"Compare"}</button>
        {"\n"}
      </div>
      {"\n"}
      <button className={"icon-button"} id={"refreshRuns"} type={"button"} title={"Refresh saved runs"} aria-label={"Refresh saved runs"}>{"\n"}
        <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-refresh"} /></svg>
        {"\n"}</button>
      {"\n"}
    </div>
    {"\n"}
    <div className={"archive-toolbar"}>
      {"\n"}
      <div className={"source-tabs"} id={"sourceTabs"} role={"tablist"} aria-label={"Filter saved runs"}>
        {"\n"}
        <button className={"is-active"} data-source={"all"} type={"button"}>{"All runs"}</button>
        {"\n"}
        <button data-source={"search"} type={"button"}>{"Search"}</button>
        {"\n"}
        <button data-source={"replay"} type={"button"}>{"Replay"}</button>
        {"\n"}
        <button data-source={"studio"} type={"button"}>{"Quick"}</button>
        {"\n"}
        <button data-source={"favorites"} type={"button"}>{"Favorites"}</button>
        {"\n"}
        <button data-source={"archived"} type={"button"}>{"Archived"}</button>
        {"\n"}
      </div>
      {"\n"}
      <div className={"archive-tools"}>
        {"\n"}
        <label className={"search-box"}>
          {"\n"}
          <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-search"} /></svg>
          {"\n"}
          <input id={"runSearch"} type={"search"} autoComplete={"off"} placeholder={"Run ID or strategy"} aria-label={"Search saved runs"} />
          <kbd>{"/"}</kbd>
          {"\n"}
        </label>
        {"\n"}
        <label className={"sort-box"}><span>{"Sort"}</span>
          <select id={"runSort"} className={"run-sort"} aria-label={"Sort saved runs"}>
            <option value={"newest"}>{"Newest first"}</option>
            <option value={"score"}>{"Highest score"}</option>
            <option value={"return"}>{"Highest return"}</option>
            <option value={"drawdown"}>{"Smallest drawdown"}</option>
            <option value={"strategy"}>{"Strategy A–Z"}</option>
          </select></label>
        {"\n"}
      </div>
      {"\n"}
    </div>
    {"\n"}
    <div className={"v5-run-selection"}>
      {"\n"}
      <span className={"selection-hint"}>{"Select runs to compare or remove them from the active archive."}</span>
      {"\n"}
      <button id={"trashSelected"} className={"button ghost danger"} type={"button"} disabled>{"Move to trash"}</button>
      {"\n"}
      <button id={"openTrash"} className={"text-button"} type={"button"}>{"Trash"}</button>
      {"\n"}
      <button id={"compareSelectedRuns"} className={"button ghost"} type={"button"} disabled>{"Compare selected (0)"}</button>
      {"\n"}
    </div>
    {"\n"}
    <section id={"trashList"} hidden />
    {"\n"}
    <div className={"archive-table-head v5-run-columns"} aria-hidden={"true"}>
      <span />
      <span>{"Record"}</span>
      <span className={"v5-run-strategy"}>{"Strategy"}</span>
      <span className={"v5-run-date"}>{"Created"}</span>
      <span>{"Return"}</span>
      <span className={"v5-run-drawdown"}>{"Drawdown"}</span>
      <span className={"v5-run-state"}>{"State"}</span>
      <span />
    </div>
    {"\n"}
    <div className={"run-list"} id={"runList"}><div className={"panel-skeleton"}>{"Loading result archive…"}</div></div>
    {"\n"}
    <div className={"sidebar-footer"}><span><b id={"runCount"}>{"0"}</b>
        {" recorded runs"}</span>
      <span className={"local-badge"}><i />
        {"Local archive"}</span></div>
    {"\n"}
    <div className={"sidebar-resizer"} id={"sidebarResizer"} title={"Drag to resize sidebar"} role={"separator"} aria-orientation={"vertical"} />
    {"\n"}
  </aside>
);}
