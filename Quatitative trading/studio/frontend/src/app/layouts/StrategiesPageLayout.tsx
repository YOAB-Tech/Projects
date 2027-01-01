
export function StrategiesPageLayout(){return (
  <section className={"workspace-page strategies-page"} id={"strategiesPage"} hidden>
    {"\n"}
    <header className={"page-header page-masthead"}>
      {"\n"}
      <div className={"page-masthead-copy"}><h1>{"Strategy library"}</h1>
        <p className={"page-lede"}>{"How each signal participates in a search, which phase and priority it uses, and which parameters are exposed to config.py."}</p></div>
      {"\n"}
      <div className={"strategy-summary"} id={"strategySummary"} />
      {"\n"}
    </header>
    {"\n"}
    <div className={"strategy-library-tools"}>
      {"\n"}
      <label className={"search-box library-search"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-search"} /></svg>
        <input id={"strategyLibrarySearch"} type={"search"} placeholder={"Strategy name or description"} aria-label={"Search strategies"} /></label>
      {"\n"}
      <div className={"segmented"} id={"strategyTypeFilter"}><button className={"is-active"} data-strategy-type={"all"} type={"button"}>{"All"}</button>
        <button data-strategy-type={"entry"} type={"button"}>{"Entry factors"}</button>
        <button data-strategy-type={"exit"} type={"button"}>{"Mandatory exits"}</button></div>
      {"\n"}
    </div>
    {"\n"}
    <div id={"strategyCards"} className={"strategy-card-grid"} />
    {"\n"}
    <div className={"workspace-note"}><strong>{"Search behaviour:"}</strong>
      {" entry factors form selectable subsets; stop-loss and profit-taking exits are automatically attached to every combination. Exhaustive tuning uses the complete Cartesian product of each strategy’s parameter values."}</div>
    {"\n"}
  </section>
);}
