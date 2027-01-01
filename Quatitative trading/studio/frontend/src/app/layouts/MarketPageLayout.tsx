
export function MarketPageLayout(){return (
  <section className={"workspace-page market-page"} id={"marketPage"} hidden>
    {"\n"}
    <header className={"market-compact-header"}>
      {"\n"}
      <div className={"market-compact-title"}><h1>{"Market Lab"}</h1>
        <span className={"page-lede"}>{"Cached A-share data · not live"}</span></div>
      {"\n"}
      <div className={"market-compact-meta"}><strong id={"marketSnapshot"}>{"Loading…"}</strong>
        <button className={"button"} type={"button"} data-full-history={""}>{"Refresh history "}
          <svg className={"icon icon-sm"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-refresh"} /></svg></button></div>
      {"\n"}
    </header>
    {"\n"}
    <div className={"market-workspace-grid"}>
      {"\n"}
      <section className={"panel market-chart-panel"}>
        {"\n"}
        <div className={"market-chart-toolbar"}>
          {"\n"}
          <div className={"market-symbol-summary"}>
            {"\n"}
            <div className={"symbol-avatar"} id={"marketSymbolAvatar"}>{"--"}</div>
            {"\n"}
            <div><span id={"marketSymbolTheme"}>{"—"}</span>
              <h2 id={"marketSymbolName"}>{"Select a symbol"}</h2></div>
            {"\n"}
            <strong id={"marketSymbolPrice"}>{"—"}</strong>
            <span id={"marketSymbolChange"} className={"quote-chip neutral"}>{"—"}</span>
            {"\n"}
          </div>
          {"\n"}
          <div className={"market-chart-actions"}><button type={"button"} id={"marketSymbolSearchTrigger"} className={"small-button"} title={"Search the watchlist"}><svg className={"icon icon-sm"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-search"} /></svg>
              {" Symbol"}</button>
            {"\n"}
            <div className={"range-buttons"} id={"marketRangeButtons"}>
              {"\n"}
              <button data-market-range={"1m"} type={"button"}>{"1M"}</button>
              <button data-market-range={"3m"} type={"button"}>{"3M"}</button>
              {"\n"}
              <button className={"is-active"} data-market-range={"6m"} type={"button"}>{"6M"}</button>
              <button data-market-range={"1y"} type={"button"}>{"1Y"}</button>
              {"\n"}
              <button data-market-range={"2y"} type={"button"}>{"2Y"}</button>
              <button data-market-range={"all"} type={"button"}>{"ALL"}</button>
              {"\n"}
            </div></div>
          {"\n"}
        </div>
        {"\n"}
        <div className={"market-chart-legend"}>
          <span><i className={"legend-candle"} />
            {"OHLC candles"}</span>
          <button type={"button"} className={"small-button market-overlay-button"} data-market-overlay={"sma20"} aria-pressed={"true"}><i className={"legend-sma20"} />
            {"SMA 20"}</button>
          <button type={"button"} className={"small-button market-overlay-button"} data-market-overlay={"sma50"} aria-pressed={"true"}><i className={"legend-sma50"} />
            {"SMA 50"}</button>
          <button type={"button"} className={"small-button market-overlay-button"} data-market-overlay={"volume"} aria-pressed={"true"}>{"Volume"}</button>
          <span className={"chart-range"} id={"marketChartRange"} />
          {"\n"}
          <span id={"marketFills"} hidden>
            <span id={"marketFillSource"} />
            {"\n"}
            <button id={"marketMarkerPnl"} type={"button"} className={"small-button"} aria-label={"Color markers by P&L"} title={"Toggle P&L colors on both price charts"}>{"P&L"}</button>
            {"\n"}
          </span>
          {"\n"}
        </div>
        {"\n"}
        <div className={"market-chart-stage"}>
          {"\n"}
          <div className={"market-chart-readout"} id={"marketChartReadout"}>{"Move across the chart to inspect OHLCV"}</div>
          {"\n"}
          <div id={"marketChart"} className={"market-chart"} />
          {"\n"}
        </div>
        {"\n"}
        <div className={"market-chart-footer"}><span><b>{"DATA"}</b>
            {" data/stocks.db"}</span>
          <span><b>{"ADJUSTMENT"}</b>
            {" cached close series"}</span>
          <span><b>{"OVERLAYS"}</b>
            {" "}
            <span id={"marketOverlaySummary"}>{"SMA 20 / SMA 50 / Volume"}</span></span></div>
        {"\n"}
      </section>
      {"\n"}
      <aside className={"panel watchlist-panel"}>
        {"\n"}
        <div className={"panel-heading watchlist-head"}><div><h2>{"Universe strength"}</h2></div>
          <span id={"marketStockCount"}>{"0 stocks"}</span></div>
        {"\n"}
        <div className={"watchlist-tools"}>
          {"\n"}
          <label className={"mini-search"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-search"} /></svg>
            <input id={"marketStockSearch"} type={"search"} placeholder={"Name, code or industry"} aria-label={"Search market universe"} /></label>
          {"\n"}
          <select id={"marketSort"} aria-label={"Sort watchlist"}>
            <option value={"return_20d"}>{"20D return"}</option>
            <option value={"change_1d"}>{"1D change"}</option>
            <option value={"return_60d"}>{"60D return"}</option>
            <option value={"volume_ratio_20d"}>{"Volume ratio"}</option>
            <option value={"name"}>{"Name"}</option>
          </select>
          {"\n"}
        </div>
        {"\n"}
        <div className={"watchlist-columns"}>
          <span>{"Instrument"}</span>
          <span>{"Price"}</span>
          <span>{"1D"}</span>
          <span>{"Trend"}</span>
        </div>
        {"\n"}
        <div id={"marketWatchlist"} className={"market-watchlist"}><div className={"panel-skeleton"}>{"Loading market universe…"}</div></div>
        {"\n"}
      </aside>
      {"\n"}
    </div>
    {"\n"}
    <details className={"market-breadth-dock"} id={"marketBreadthDock"}><summary><strong>{"Benchmarks & market breadth"}</strong>
        <span className={"panel-hint"}>{"Indices · sector heatmap · industry leaders"}</span></summary>
      <div className={"market-dock-content"}>
        {"\n"}
        <div className={"benchmark-strip"} id={"benchmarkStrip"} />
        {"\n"}
        <div className={"market-bottom-grid"}>
          {"\n"}
          <section className={"panel sector-panel"}>
            {"\n"}
            <div className={"panel-heading"}><div><h2>{"20-day sector heatmap"}</h2></div>
              <span className={"panel-hint"}>{"Intensity follows average 20-day return"}</span></div>
            {"\n"}
            <div id={"sectorHeatmap"} className={"sector-heatmap"} />
            {"\n"}
          </section>
          {"\n"}
          <section className={"panel strength-panel"}>
            {"\n"}
            <div className={"panel-heading"}><div><h2>{"Industry leaders"}</h2></div>
              <span className={"panel-hint"}>{"Equal-weight industry averages"}</span></div>
            {"\n"}
            <div className={"table-scroll"}><table className={"data-table strength-table"} id={"sectorStrengthTable"}><thead><tr>
                    <th>{"Industry"}</th>
                    <th className={"num"}>{"1D"}</th>
                    <th className={"num"}>{"20D"}</th>
                    <th className={"num"}>{"60D"}</th>
                    <th className={"num"}>{"Breadth"}</th>
                    <th>{"Leader"}</th>
                  </tr></thead>
                <tbody /></table></div>
            {"\n"}
          </section>
          {"\n"}
        </div>
        {"\n"}
        <div className={"workspace-note"}><strong>{"How to read it:"}</strong>
          {" sector averages are equal-weight summaries of the configured stocks. “Breadth” is the share of members with a positive 20-day return. A leader is the strongest member in that industry, not a recommendation."}</div>
        {"\n"}
      </div></details>
    {"\n"}
  </section>
);}
