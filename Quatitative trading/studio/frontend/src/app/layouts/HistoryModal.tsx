
export function HistoryModal(){return (
  <div className={"modal-layer"} id={"historyModal"} hidden>{"\n"}
    <section className={"modal-card"} role={"dialog"} aria-modal={"true"} aria-labelledby={"historyTitle"}>
      {"\n"}
      <header className={"modal-head"}>
        {"\n"}
        <div><span className={"section-index"}>{"Market data"}</span>
          <h2 id={"historyTitle"}>{"Force refresh full history"}</h2></div>
        {"\n"}
        <button className={"icon-button"} type={"button"} data-close-modal={"historyModal"} aria-label={"Close history refresh"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-close"} /></svg></button>
        {"\n"}
      </header>
      {"\n"}
      <div className={"form-panel-body"}>
        {"\n"}
        <label className={"field"}>{"Price provider\n          "}
          <select id={"historyProvider"}>
            {"\n"}
            <option value={"yfinance"}>{"Yahoo Finance · adjusted · stocks.db"}</option>
            {"\n"}
            <option value={"tushare"}>{"Tushare Pro · raw · stocks.tushare.db"}</option>
            {"\n"}
          </select>
          {"\n"}</label>
        {"\n"}
        <p>{"Download all available daily prices through the last completed session, regardless of the backtest dates. Verified prices replace matching dates for selected stocks and benchmarks."}</p>
        {"\n"}
        <div id={"historyProducts"} />
        {"\n"}
        <label className={"check-field"} id={"historyBenchmarkField"}>
          {"\n"}
          <input type={"checkbox"} id={"historyBenchmarks"} defaultChecked />
          {"\n"}
          <span>{"Include benchmarks "}
            <small id={"historyBenchmarkNames"} /></span>
          {"\n"}
        </label>
        {"\n"}
        <p id={"historyNotice"} role={"status"} />
        {"\n"}
      </div>
      {"\n"}
      <footer className={"modal-actions"}>
        {"\n"}
        <button type={"button"} className={"button"} data-close-modal={"historyModal"}>{"Cancel"}</button>
        {"\n"}
        <button type={"button"} className={"button primary"} id={"startHistoryRefresh"} disabled>{"Refresh history"}</button>
        {"\n"}
      </footer>
      {"\n"}
    </section>
    {"\n"}</div>
);}
