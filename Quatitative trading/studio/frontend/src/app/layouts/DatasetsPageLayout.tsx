
export function DatasetsPageLayout(){return (
  <section className={"workspace-page datasets-page"} id={"datasetsPage"} hidden>
    {"\n"}
    <header className={"page-header page-masthead"}>
      {"\n"}
      <div className={"page-masthead-copy"}><h1>{"Dataset explorer"}</h1>
        <p className={"page-lede"}>{"Manage stocks for new runs and inspect daily price quality across the local caches."}</p></div>
      {"\n"}
      <div className={"page-header-meta page-actions"}><strong id={"datasetSummary"}>{"Loading…"}</strong>
        <label className={"inline-select"}><span>{"Cache"}</span>
          <select id={"datasetProvider"} aria-label={"Price cache"}><option value={"yfinance"}>{"Yahoo Finance"}</option>
            <option value={"tushare"}>{"Tushare Pro"}</option></select></label></div>
      {"\n"}
    </header>
    {"\n"}
    <div className={"dataset-kpis"} id={"datasetKpis"} />
    {"\n"}
    <div className={"dataset-toolbar"}>
      {"\n"}
      <label className={"search-box library-search"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-search"} /></svg>
        <input id={"datasetSearch"} type={"search"} placeholder={"Symbol, name, ticker or industry"} aria-label={"Search datasets"} /></label>
      {"\n"}
      <button className={"button primary"} type={"button"} data-manage={"add"}>{"Add Stocks"}</button>
      {"\n"}
      <button className={"button"} type={"button"} data-manage={"remove"} disabled>{"Remove Selected"}</button>
      {"\n"}
      <button className={"button"} type={"button"} data-manage={"categories"}>{"Categories"}</button>
      {"\n"}
      <button className={"button"} type={"button"} data-manage={"tags"}>{"Tags"}</button>
      {"\n"}
      <button className={"button"} type={"button"} data-full-history={""}>{"Refresh Data"}</button>
      {"\n"}
    </div>
    {"\n"}
    <div className={"dataset-toolbar"}>
      {"\n"}
      <div className={"segmented"} id={"datasetQualityFilter"}>
        <button className={"is-active"} data-dataset-filter={"all"} type={"button"}>{"All"}</button>
        <button data-dataset-filter={"stock"} type={"button"}>{"Active stocks"}</button>
        <button data-dataset-filter={"benchmark"} type={"button"}>{"Benchmarks"}</button>
        <button data-dataset-filter={"review"} type={"button"}>{"Review"}</button>
        <button data-dataset-filter={"inactive"} type={"button"}>{"Inactive"}</button>
      </div>
      {"\n"}
      <select id={"datasetCategory"} aria-label={"Filter by category"} />
      {"\n"}
      <select id={"datasetTag"} aria-label={"Filter by tag"} />
      {"\n"}
      <span id={"datasetCount"} role={"status"} />
      {"\n"}
      <button className={"small-button"} type={"button"} data-manage={"save"}>{"Save universe"}</button>
      {"\n"}
    </div>
    {"\n"}
    <section className={"panel dataset-table-panel"}>{"\n"}
      <div className={"table-scroll table-tall"}>{"\n"}
        <table className={"data-table dataset-table"} id={"datasetTable"}><thead><tr>
              <th><input type={"checkbox"} id={"datasetSelectAll"} aria-label={"Select filtered stocks"} /></th>
              <th>{"Symbol"}</th>
              <th>{"Name"}</th>
              <th>{"Type"}</th>
              <th>{"Industry"}</th>
              <th>{"Category"}</th>
              <th>{"Tags"}</th>
              <th>{"Quality"}</th>
              <th className={"num"}>{"Rows"}</th>
              <th className={"num"}>{"Coverage"}</th>
              <th className={"num"}>{"Missing"}</th>
              <th className={"num"}>{"Duplicates"}</th>
              <th className={"num"}>{"Invalid"}</th>
              <th className={"num"}>{"Missing OHLCV"}</th>
              <th>{"Range"}</th>
              <th>{"Timeframe"}</th>
            </tr></thead>
          <tbody /></table>
        {"\n"}</div>
      {"\n"}</section>
    {"\n"}
    <div className={"workspace-note"}>{"Coverage uses unique stock trading dates across the cache, excluding benchmarks. Missing counts absent sessions. Edit tags with commas and press Enter to save."}</div>
    {"\n"}
  </section>
);}
