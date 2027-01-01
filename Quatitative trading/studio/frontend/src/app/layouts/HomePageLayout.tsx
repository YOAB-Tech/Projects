
export function HomePageLayout(){return (
  <section className={"workspace-page home-page"} id={"homePage"}>
    {"\n"}
    <header className={"page-masthead v5-page-title"}>
      {"\n"}
      <div className={"page-masthead-copy"}>
        {"\n"}
        <h1>{"Home"}</h1>
        {"\n"}
        <p className={"page-lede"}>{"The latest evidence, live operations and desk tools. Nothing here is a live quote."}</p>
        {"\n"}
      </div>
      {"\n"}
      <div className={"page-actions"}>{"\n"}
        <button className={"button primary"} data-nav={"quick"} type={"button"}>{"New backtest"}</button>
        {"\n"}</div>
      {"\n"}
    </header>
    {"\n"}
    <div className={"v5-home-layout"}>
      {"\n"}
      <section className={"v5-section desk-ledger"} aria-labelledby={"recentHeading"}>
        {"\n"}
        <div className={"v5-section-title"}>
          {"\n"}
          <div><h2 id={"recentHeading"}>{"Recent experiments"}</h2></div>
          {"\n"}
          <button className={"text-button"} data-workspace={"backtests"} type={"button"}>{"Open archive "}
            <svg className={"icon icon-sm"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-arrow"} /></svg></button>
          {"\n"}
        </div>
        {"\n"}
        <div id={"homeRecentRuns"} className={"recent-list"}><p>{"Loading saved runs…"}</p></div>
        {"\n"}
      </section>
      {"\n"}
      <section className={"v5-section desk-operations"} aria-labelledby={"activeHeading"}>
        {"\n"}
        <div className={"v5-section-title"}>
          {"\n"}
          <div><h2 id={"activeHeading"}>{"Active work"}</h2></div>
          {"\n"}
          <button className={"text-button"} id={"homeJobs"} type={"button"}>{"Jobs "}
            <svg className={"icon icon-sm"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-arrow"} /></svg></button>
          {"\n"}
        </div>
        {"\n"}
        <div id={"homeWork"} className={"v5-active-work"} />
        {"\n"}
        <button className={"v5-link-row paper-account-row"} data-workspace={"forward"} type={"button"}><span><b>{"Paper accounts"}</b>
            <small>{"Forward testing ledger"}</small></span>
          <small id={"homeForwardStatus"} />
          <svg className={"icon icon-sm"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-arrow"} /></svg></button>
        {"\n"}
        <div className={"desk-quote"}>{"\n"}
          <p>{"Saved results are evidence, not recommendations. Parameter scores are historical and every new run gets a new timestamped record."}</p>
          {"\n"}</div>
        {"\n"}
      </section>
      {"\n"}
    </div>
    {"\n"}
    <section className={"v5-section v5-continue"}>
      {"\n"}
      <div className={"v5-section-title"}><div><h2>{"Research tools"}</h2></div>
        <span className={"section-caption"}>{"Open a work surface"}</span></div>
      {"\n"}
      <div className={"tool-index"}>
        {"\n"}
        <button className={"v5-link-row"} data-workspace={"research"} type={"button"}><span><b>{"Research Lab"}</b>
            <small>{"Robustness, risk and evidence review"}</small></span>
          <svg className={"icon icon-sm"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-arrow"} /></svg></button>
        {"\n"}
        <button className={"v5-link-row"} data-workspace={"compare"} type={"button"}><span><b>{"Compare experiments"}</b>
            <small>{"Curves, metrics and configuration diffs"}</small></span>
          <svg className={"icon icon-sm"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-arrow"} /></svg></button>
        {"\n"}
        <button className={"v5-link-row"} data-workspace={"market"} type={"button"}><span><b>{"Market Lab"}</b>
            <small>{"Cached prices, breadth and industry strength"}</small></span>
          <svg className={"icon icon-sm"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-arrow"} /></svg></button>
        {"\n"}
      </div>
      {"\n"}
    </section>
    {"\n"}
  </section>
);}
