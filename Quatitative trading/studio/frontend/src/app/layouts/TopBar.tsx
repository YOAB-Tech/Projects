
export function TopBar(){return (
  <header className={"topbar"}>
    {"\n"}
    <div className={"topbar-context"}>
      {"\n"}
      <img className={"topbar-mobile-mark"} src={"/static/icon.svg?v=blue-bars"} alt={""} width={"24"} height={"24"} />
      {"\n"}
      <span className={"topbar-mobile-brand"}>{"Quant Studio"}</span>
      {"\n"}
      <span className={"topbar-section"}>{"Workspace"}</span>
      {"\n"}
      <span className={"topbar-divider"} aria-hidden={"true"}>{"/"}</span>
      {"\n"}
      <span className={"workspace-caption"} id={"workspaceCaption"}>{"Overview"}</span>
      {"\n"}
      <div id={"workspaceTabs"} />
      {"\n"}
    </div>
    {"\n"}
    <div className={"command-area"}>{"\n"}
      <button className={"command-trigger"} id={"commandTrigger"} type={"button"} aria-label={"Search symbols, runs, strategies or commands (Ctrl+K)"}>
        {"\n"}
        <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-search"} /></svg>
        {"\n"}
        <span>{"Search symbols, runs, strategies or commands"}</span>
        {"\n"}
        <kbd>{"Ctrl K"}</kbd>
        {"\n"}
      </button>
      {"\n"}</div>
    {"\n"}
    <div className={"topbar-actions"}>
      {"\n"}
      <span className={"connection"} id={"connectionState"}><i />
        <span>{"Connecting"}</span></span>
      {"\n"}
      <span className={"market-clock"} id={"marketClock"}>{"--:--:--"}</span>
      {"\n"}
      <span className={"topbar-rule"} aria-hidden={"true"} />
      {"\n"}
      <button className={"top-action"} type={"button"} data-open-help={""} title={"Open the studio guide"}>
        {"\n"}
        <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-book"} /></svg>
        {"\n"}
        <span>{"Guide"}</span>
        {"\n"}
      </button>
      {"\n"}
      <button className={"activity-button"} id={"activityButton"} type={"button"} aria-expanded={"false"}>
        {"\n"}
        <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-pulse"} /></svg>
        {"\n"}
        <span>{"Jobs"}</span>
        <b id={"activeJobCount"} hidden>{"0"}</b>
        {"\n"}
      </button>
      {"\n"}
    </div>
    {"\n"}
  </header>
);}
