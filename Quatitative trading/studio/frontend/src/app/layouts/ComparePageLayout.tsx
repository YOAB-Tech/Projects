
export function ComparePageLayout(){return (
  <section className={"workspace-page compare-page"} id={"comparePage"} hidden>
    {"\n"}
    <header className={"page-header page-masthead"}>
      {"\n"}
      <div className={"page-masthead-copy"}><h1>{"Compare saved runs"}</h1>
        <p className={"page-lede"}>{"Overlay two to six saved equity curves, normalized to 100 at each curve’s first observation, and compare their complete metric rows."}</p></div>
      {"\n"}
      <div className={"compare-actions page-actions"}><button className={"button"} id={"exportComparisonCsv"} type={"button"}>{"Export comparison CSV"}</button>
        <button className={"button primary"} id={"compareRunButton"} type={"button"}>{"Compare selected runs"}</button></div>
      {"\n"}
    </header>
    {"\n"}
    <div className={"compare-workspace-grid"}>
      {"\n"}
      <aside className={"panel compare-picker"}>
        {"\n"}
        <div className={"panel-heading"}><div><span className={"section-index"}>{"Select 2–6"}</span>
            <h2>{"Saved runs"}</h2></div>
          <span id={"compareSelectionCount"}>{"0 selected"}</span></div>
        {"\n"}
        <label className={"search-box"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-search"} /></svg>
          <input id={"compareSearch"} type={"search"} placeholder={"Run ID or strategy"} aria-label={"Search comparable runs"} /></label>
        {"\n"}
        <div id={"comparePicker"} className={"compare-picker-list"} />
        {"\n"}
      </aside>
      {"\n"}
      <div className={"compare-main"}>
        {"\n"}
        <section className={"panel compare-chart-panel"}>
          {"\n"}
          <div className={"panel-heading"}><div><span className={"section-index"}>{"Growth of 100"}</span>
              <h2>{"Normalized equity curves"}</h2></div>
            <div id={"compareLegend"} className={"compare-legend"} /></div>
          {"\n"}
          <div id={"compareChart"} className={"compare-chart"}><div className={"chart-placeholder"}><span>{"COMPARE"}</span>
              <strong>{"Select at least two saved runs"}</strong>
              <p>{"The chart normalizes every curve to 100 at its own first saved date, making different account sizes directly comparable."}</p></div></div>
          {"\n"}
        </section>
        {"\n"}
        <section className={"panel"}><div className={"panel-heading"}><div><h2>{"Drawdown comparison"}</h2></div>
            <span className={"panel-hint"}>{"Peak-to-trough decline"}</span></div>
          <div id={"compareDrawdownChart"} className={"compare-drawdown-chart"} /></section>
        {"\n"}
        <section className={"panel"}><div className={"panel-heading"}><div><h2>{"Metric comparison"}</h2></div></div>
          <div className={"table-scroll"}><table className={"data-table compare-table"} id={"compareMetrics"}><thead />
              <tbody /></table></div></section>
        {"\n"}
        <section className={"panel"}><div className={"panel-heading"}><div><h2>{"Saved strategy configurations"}</h2></div>
            <span className={"panel-hint"}>{"Side-by-side JSON evidence"}</span></div>
          <div id={"compareConfigs"} className={"compare-configs"}><div className={"panel-skeleton"}>{"Run a comparison to inspect configuration differences."}</div></div></section>
        {"\n"}
      </div>
      {"\n"}
    </div>
    {"\n"}
    <div className={"workspace-note"}><strong>{"Normalization note:"}</strong>
      {" a value of 112 means the portfolio grew 12% from the first day present in that saved equity file. Starting dates can differ, so inspect the x-axis and absolute metrics together."}</div>
    {"\n"}
  </section>
);}
