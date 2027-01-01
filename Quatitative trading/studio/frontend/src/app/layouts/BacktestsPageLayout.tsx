
export function BacktestsPageLayout(){return (
  <section className={"workspace-page backtests-page"} id={"backtestsPage"} hidden>
    {"\n"}
    <div className={"lab-switcher"}>
      {"\n"}
      <button className={"text-button lab-back"} data-workspace={"backtests"} type={"button"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-back"} /></svg>
        {" Backtests"}</button>
      {"\n"}
      <div className={"lab-tabs"} role={"tablist"}>
        {"\n"}
        <button className={"nav-item lab-tab is-active"} data-nav={"inspector"} type={"button"}>{"Run inspector"}</button>
        {"\n"}
        <button className={"nav-item lab-tab"} data-nav={"quick"} type={"button"}>{"Quick backtest"}</button>
        {"\n"}
        <button className={"nav-item lab-tab"} data-nav={"replay"} type={"button"}>{"Top-N replay"}</button>
        {"\n"}
        <button className={"nav-item lab-tab"} data-nav={"search"} type={"button"}>{"Strategy search"}</button>
        {"\n"}
      </div>
      {"\n"}
    </div>
    {"\n"}
    <section className={"empty-state"} id={"emptyState"}>
      {"\n"}
      <div className={"empty-symbol"} aria-hidden={"true"}>{"\n"}
        <svg viewBox={"0 0 220 128"}><path className={"empty-grid"} d={"M0 24h220M0 56h220M0 88h220M44 0v128M88 0v128M132 0v128M176 0v128"} />
          <path className={"empty-trace"} d={"M18 96 48 82l18 6 27-36 23 15 29-41 22 22 22-13"} />
          <circle className={"empty-point"} cx={"195"} cy={"40"} r={"3.5"} /></svg>
        {"\n"}</div>
      {"\n"}
      <div className={"empty-copy"}>
        {"\n"}
        <span className={"page-kicker"}><i>{"No run selected"}</i></span>
        {"\n"}
        <h1>{"Open a saved run to begin the review."}</h1>
        {"\n"}
        <p>{"Choose a backtest from the archive to inspect its equity curve, drawdown, executions, ranking and saved configuration—or start a new research action from the tabs above."}</p>
        {"\n"}
        <button className={"button primary"} data-workspace={"backtests"} type={"button"}>{"Open backtest archive"}</button>
        {"\n"}
      </div>
      {"\n"}
    </section>
    {"\n"}
    <div id={"experimentTabs"} hidden />
    {"\n"}
    <section className={"inspector"} id={"inspector"} hidden>
      {"\n"}
      <header className={"run-header"}>
        {"\n"}
        <div className={"run-identity"}>
          {"\n"}
          <div className={"run-title-line"}><h1 id={"runTitle"}>{"Strategy run"}</h1>
            <div className={"run-breadcrumb"}><span id={"runSourceLabel"}>{"SEARCH RUN"}</span>
              <span>{"/"}</span>
              <span id={"runStatusLabel"}>{"COMPLETED"}</span></div></div>
          {"\n"}
          <div className={"run-meta-line"}><span className={"run-id"} id={"runId"} />
            <p id={"runSubtitle"} />
            <button type={"button"} className={"text-button"} id={"quickParent"} hidden /></div>
          {"\n"}
        </div>
        {"\n"}
        <div className={"run-header-actions"}>
          <button className={"button ghost"} id={"toggleRunDetails"} aria-expanded={"false"} type={"button"}>{"Run details"}</button>
          <details className={"run-export-menu"} id={"runExportMenu"}><summary className={"button ghost"}>{"Export"}</summary>
            <div className={"run-export-menu-body"}><button className={"button ghost"} id={"exportRunJson"} type={"button"}>{"Export report"}</button>
              <button className={"button ghost"} id={"exportTradesCsv"} type={"button"}>{"Trades CSV"}</button></div></details>
          <button className={"button ghost"} id={"replayThisRun"} type={"button"}>{"Replay top N"}</button>
          <button className={"button ghost"} id={"newForwardFromRun"} type={"button"}>{"Create forward account"}</button>
          <button className={"button primary"} id={"newQuickFromRun"} type={"button"}>{"Edit in Quick Backtest"}</button>
        </div>
        {"\n"}
      </header>
      {"\n"}
      <div className={"inspection-tools"}>
        {"\n"}
        <div id={"candidateSlot"} />
        {"\n"}
        <span id={"candidateIdentity"} />
        {"\n"}
        <span className={"tool-cluster"}>
          {"\n"}
          <button type={"button"} className={"small-button"} id={"viewEquity"}>{"Equity"}</button>
          {"\n"}
          <button type={"button"} className={"small-button"} id={"viewPrice"}>{"Candles"}</button>
          {"\n"}
          <button type={"button"} className={"small-button"} id={"splitCompare"}>{"Split view"}</button>
          {"\n"}
          <button type={"button"} className={"small-button"} id={"linkCharts"} aria-pressed={"false"} title={"Link equity and candle dates in Terminal layout"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-link"} /></svg>
            {"Link charts"}</button>
          {"\n"}
        </span>
        {"\n"}
        <span className={"tool-cluster tool-cluster-end"}>
          {"\n"}
          <select id={"layoutPreset"} aria-label={"Workspace layout"} />
          {"\n"}
          <button type={"button"} className={"small-button"} id={"editLayout"}>{"Edit layout"}</button>
          {"\n"}
          <button type={"button"} className={"small-button"} id={"zenMode"}>{"Zen"}</button>
          {"\n"}
        </span>
        {"\n"}
      </div>
      {"\n"}
      <div id={"layoutTools"} hidden />
      {"\n"}
      <div className={"kpi-strip"} id={"kpiStrip"} />
      {"\n"}
      <div className={"inspector-grid"}>
        {"\n"}
        <div className={"analysis-column"}>
          {"\n"}
          <div className={"panel chart-panel"} data-panel={"Equity"}>
            {"\n"}
            <div className={"chart-panel-head"}>
              {"\n"}
              <div className={"panel-title-row"}><h2>{"Portfolio equity"}</h2>
                <div className={"candidate-control"} id={"candidateControl"} hidden><label htmlFor={"candidateSelect"}>{"Candidate"}</label>
                  <select id={"candidateSelect"} /></div></div>
              {"\n"}
              <span className={"chart-range"} id={"chartRange"} />
              {"\n"}
            </div>
            {"\n"}
            <div className={"chart-stage"}>
              <div className={"chart-readout"} id={"equityReadout"} hidden><span>{"Portfolio"}</span>
                <b /></div>
              <div id={"equityChart"} className={"main-chart"} />
              <div className={"drawdown-label"}>{"DRAWDOWN"}</div>
              <div id={"drawdownChart"} className={"drawdown-chart"} />
            </div>
            {"\n"}
          </div>
          {"\n"}
          <section className={"panel v5-trade-chart"} id={"tradeChartPanel"} data-panel={"Candles"}>
            {"\n"}
            <div className={"v5-section-title"}>
              {"\n"}
              <div><h2 id={"tradeChartTitle"}>{"Trade price"}</h2></div>
              {"\n"}
              <select id={"tradeSymbol"} aria-label={"Price chart stock"} />
              {"\n"}
              <select id={"markerMode"} aria-label={"Filter trade markers"}>
                <option value={"all"}>{"All fills"}</option>
                <option value={"selected"}>{"Selected trade"}</option>
                <option value={"entries"}>{"Entries"}</option>
                <option value={"exits"}>{"Exits"}</option>
              </select>
              {"\n"}
              <button id={"markerPnl"} className={"small-button"} type={"button"} aria-label={"Color markers by P&L"} title={"Color markers by net trade result. Turn off to use the marker colors in Settings."}>{"P&L"}</button>
              {"\n"}
              <button id={"fitPrice"} className={"small-button"} type={"button"}>{"Fit"}</button>
              {"\n"}
              <button id={"toggleSma"} className={"small-button"} type={"button"}>{"SMA 20"}</button>
              {"\n"}
            </div>
            <output id={"priceReadout"} />
            {"\n"}
            <div id={"tradePriceChart"} className={"trade-price-chart"} />
            {"\n"}
          </section>
          {"\n"}
          <section className={"panel peer-panel"} data-panel={"Comparison"} hidden>
            {"\n"}
            <div className={"v5-section-title"}><div><h2>{"Compare equity"}</h2></div>
              <select id={"peerRun"} aria-label={"Compare experiment"} /></div>
            {"\n"}
            <div id={"peerChart"} />
            {"\n"}
          </section>
          {"\n"}
          <div className={"panel data-panel"} data-panel={"Blotter"}>
            {"\n"}
            <div className={"data-tabs"} role={"tablist"} id={"dataTabs"}>
              {"\n"}
              <button className={"is-active"} data-tab={"trades"} type={"button"}>{"Trades "}
                <span id={"derivedTradeCount"}>{"0"}</span></button>
              {"\n"}
              <button data-tab={"fills"} type={"button"}>{"Fills "}
                <span id={"tradeCount"}>{"0"}</span></button>
              {"\n"}
              <button data-tab={"analytics"} type={"button"}>{"Performance"}</button>
              {"\n"}
              <button data-tab={"risk"} type={"button"}>{"Risk & P&L"}</button>
              {"\n"}
              <button data-tab={"optimization"} type={"button"}>{"Optimization"}</button>
              {"\n"}
              <button data-tab={"leaderboard"} type={"button"}>{"Leaderboard "}
                <span id={"leaderboardCount"}>{"0"}</span></button>
              {"\n"}
              <button data-tab={"configuration"} type={"button"}>{"Configuration"}</button>
              {"\n"}
              <button data-tab={"files"} type={"button"}>{"Files"}</button>
              {"\n"}
              <button id={"toggleBlotter"} type={"button"}>{"Expand"}</button>
              {"\n"}
            </div>
            {"\n"}
            <div className={"tab-pane is-active"} id={"pane-trades"}>
              {"\n"}
              <div className={"table-toolbar"}>
                {"\n"}
                <label className={"mini-search"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-search"} /></svg>
                  <input id={"derivedTradeSearch"} type={"search"} aria-label={"Find trade"} placeholder={"Name, symbol or date"} /></label>
                {"\n"}
                <select id={"tradeMonth"} aria-label={"Trade exit month"} />
                {"\n"}
                <div className={"segmented"} id={"derivedTradeFilter"}><button className={"is-active"} data-derived-trade={"all"} type={"button"}>{"All"}</button>
                  <button data-derived-trade={"win"} type={"button"}>{"Winners"}</button>
                  <button data-derived-trade={"loss"} type={"button"}>{"Losers"}</button></div>
                {"\n"}
              </div>
              {"\n"}
              <div className={"trade-inspector-grid"}>
                {"\n"}
                <div className={"table-scroll"}>
                  {"\n"}
                  <table className={"data-table"} id={"derivedTradesTable"}><thead><tr>
                        <th>{"#"}</th>
                        <th>{"Stock name"}</th>
                        <th>{"Entry"}</th>
                        <th>{"Exit"}</th>
                        <th>{"Entry strategy"}</th>
                        <th>{"Exit strategy"}</th>
                        <th className={"num"}>{"Qty"}</th>
                        <th className={"num"}>{"Entry"}</th>
                        <th className={"num"}>{"Exit"}</th>
                        <th className={"num"}>{"Net P&L"}</th>
                        <th className={"num"}>{"Return"}</th>
                        <th className={"num"}>{"Days"}</th>
                      </tr></thead>
                    <tbody /></table>
                  {"\n"}
                  <div className={"table-empty"} id={"derivedTradesEmpty"} hidden>{"No closed trades can be derived from this result."}</div>
                  {"\n"}
                </div>
                {"\n"}
                <aside className={"trade-detail"} id={"tradeDetail"}><span className={"section-index"}>{"Trade inspector"}</span>
                  <h3>{"Select a trade"}</h3>
                  <p>{"Derived from saved average-cost executions. Exit reason and intraday position state are not stored by the current engine."}</p></aside>
                {"\n"}
              </div>
              {"\n"}
            </div>
            {"\n"}
            <div className={"tab-pane"} id={"pane-fills"}>
              {"\n"}
              <div className={"table-toolbar"}><label className={"mini-search"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-search"} /></svg>
                  <input id={"tradeSearch"} type={"search"} aria-label={"Find fill"} placeholder={"Name or symbol"} /></label>
                <div className={"segmented"} id={"tradeSideFilter"}><button className={"is-active"} data-side={"all"} type={"button"}>{"All"}</button>
                  <button data-side={"buy"} type={"button"}>{"Buys"}</button>
                  <button data-side={"sell"} type={"button"}>{"Sells"}</button></div></div>
              {"\n"}
              <div className={"table-scroll"}><table className={"data-table"} id={"tradesTable"}><thead><tr>
                      <th>{"Date"}</th>
                      <th>{"Side"}</th>
                      <th>{"Stock name"}</th>
                      <th>{"Strategy"}</th>
                      <th className={"num"}>{"Price"}</th>
                      <th className={"num"}>{"Quantity"}</th>
                      <th className={"num"}>{"Notional"}</th>
                      <th title={"Net outcome of linked closed trades. Mixed indicates different outcomes across partial exits."}>{"Trade result"}</th>
                    </tr></thead>
                  <tbody /></table>
                <div className={"table-empty"} id={"tradesEmpty"} hidden>{"No saved executions for this selection."}</div></div>
              {"\n"}
              <div className={"table-toolbar"} id={"fillsPagination"} hidden>
                {"\n"}
                <button className={"button"} id={"fillsPrevious"} data-fills-page={"-1"} type={"button"}>{"Previous fills"}</button>
                {"\n"}
                <span id={"fillsRange"} role={"status"} />
                {"\n"}
                <button className={"button"} id={"fillsNext"} data-fills-page={"1"} type={"button"}>{"Next fills"}</button>
                {"\n"}
              </div>
              {"\n"}
            </div>
            {"\n"}
            <div className={"tab-pane"} id={"pane-analytics"}>{"\n"}
              <div className={"analytics-grid"}>
                {"\n"}
                <section className={"subpanel analytics-wide derived-metric-strip"} id={"derivedMetricStrip"} />
                {"\n"}
                <section className={"subpanel analytics-wide"}><div className={"pane-caption"}><span>{"Portfolio vs saved benchmarks · growth of 100"}</span>
                    <span className={"derived-badge"}>{"DERIVED"}</span></div>
                  <div id={"benchmarkChart"} className={"mini-chart"} /></section>
                {"\n"}
                <section className={"subpanel"}><div className={"pane-caption"}><span>{"Rolling returns"}</span>
                    <span>{"20D / 60D"}</span></div>
                  <div id={"rollingChart"} className={"mini-chart"} /></section>
                {"\n"}
                <section className={"subpanel"}><div className={"pane-caption"}><span>{"Exposure"}</span>
                    <span>{"Position value / equity"}</span></div>
                  <div id={"exposureChart"} className={"mini-chart"} /></section>
                {"\n"}
                <section className={"subpanel"}><div className={"pane-caption"}><span>{"Monthly return heatmap"}</span>
                    <span>{"Derived"}</span></div>
                  <div id={"monthlyHeatmap"} className={"monthly-heatmap"} /></section>
                {"\n"}
                <section className={"subpanel"}><div className={"pane-caption"}><span>{"Yearly returns"}</span>
                    <span>{"Calendar year"}</span></div>
                  <div id={"yearlyReturns"} className={"year-bars"} /></section>
                {"\n"}
                <section className={"subpanel"}><div className={"pane-caption"}><span>{"Daily return distribution"}</span>
                    <span>{"Count"}</span></div>
                  <div id={"dailyDistribution"} className={"distribution-bars"} /></section>
                {"\n"}
                <section className={"subpanel"}><div className={"pane-caption"}><span>{"Closed trade P&L distribution"}</span>
                    <span>{"Net, average cost"}</span></div>
                  <div id={"tradeDistribution"} className={"distribution-bars"} /></section>
                {"\n"}
                <section className={"subpanel analytics-wide"}>
                  {"\n"}
                  <div className={"pane-caption"}><span>{"Historical performance replay"}</span>
                    <span>{"Daily saved snapshots only"}</span></div>
                  {"\n"}
                  <div className={"replay-controls"}>
                    {"\n"}
                    <button className={"small-button"} id={"replayJumpStart"} type={"button"} aria-label={"First session"} title={"First session"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-first"} /></svg></button>
                    <button className={"small-button"} id={"replayStepBack"} type={"button"} aria-label={"Previous session"} title={"Previous session"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-previous"} /></svg></button>
                    {"\n"}
                    <button className={"button primary"} id={"replayPlay"} type={"button"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-play"} /></svg>
                      {"Play"}</button>
                    <button className={"small-button"} id={"replayStepForward"} type={"button"} aria-label={"Next session"} title={"Next session"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-next"} /></svg></button>
                    <button className={"small-button"} id={"replayJumpEnd"} type={"button"} aria-label={"Last session"} title={"Last session"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-last"} /></svg></button>
                    {"\n"}
                    <select defaultValue={"1"} id={"replaySpeed"}>
                      <option value={"0.25"}>{"0.25×"}</option>
                      <option value={"0.5"}>{"0.5×"}</option>
                      <option value={"1"}>{"1×"}</option>
                      <option value={"2"}>{"2×"}</option>
                      <option value={"5"}>{"5×"}</option>
                      <option value={"10"}>{"10×"}</option>
                      <option value={"20"}>{"20×"}</option>
                    </select>
                    {"\n"}
                    <input id={"replaySlider"} type={"range"} min={"0"} max={"0"} defaultValue={"0"} />
                    {"\n"}
                  </div>
                  {"\n"}
                  <div className={"replay-state"} id={"replayState"}>{"Load a saved run to inspect its daily portfolio state."}</div>
                  {"\n"}
                  <div className={"replay-fills"} id={"replayFills"} />
                  {"\n"}
                  <p className={"derived-note"}>{"The cache stores daily equity and executions, but not historical signal snapshots or intraday bars. Playback reveals only the saved state up to the selected date; it does not claim bar-by-bar re-execution."}</p>
                  {"\n"}
                </section>
                {"\n"}
              </div>
              {"\n"}</div>
            {"\n"}
            <div className={"tab-pane"} id={"pane-risk"} />
            {"\n"}
            <div className={"tab-pane"} id={"pane-optimization"}>
              {"\n"}
              <p id={"optimizationMethod"} className={"derived-note"} />
              {"\n"}
              <div className={"optimization-grid"}>
                {"\n"}
                <section className={"subpanel"}><div className={"pane-caption"}><span>{"Stage 1 subset ranking"}</span>
                    <span id={"subsetCount"}>{"0 rows"}</span></div>
                  <div className={"table-scroll"}><table className={"data-table"} id={"subsetRankingTable"}><thead />
                      <tbody /></table></div></section>
                {"\n"}
                <section className={"subpanel"}><div className={"pane-caption"}><span>{"Stage 2 optimization"}</span>
                    <span id={"exhaustiveCount"}>{"0 rows"}</span></div>
                  <div className={"table-scroll"}><table className={"data-table"} id={"exhaustiveTable"}><thead />
                      <tbody /></table></div></section>
                {"\n"}
              </div>
              {"\n"}
              <div className={"workspace-note compact-note"}><strong>{"Existing optimizer only:"}</strong>
                {" these tables expose the saved Stage-1/Stage-2 search records. No replacement optimizer or synthetic sensitivity heatmap is generated."}</div>
              {"\n"}
            </div>
            {"\n"}
            <div className={"tab-pane"} id={"pane-leaderboard"}><div className={"table-scroll table-tall"}><table className={"data-table"} id={"leaderboardTable"}><thead />
                  <tbody /></table>
                <div className={"table-empty"} id={"leaderboardEmpty"} hidden>{"No saved leaderboard rows."}</div></div></div>
            {"\n"}
            <div className={"tab-pane"} id={"pane-configuration"}><div className={"config-grid"}><div><div className={"pane-caption"}><span>{"Selected configuration"}</span>
                    <button className={"text-button"} data-copy={"bestConfig"} type={"button"}>{"Copy JSON"}</button></div>
                  <pre className={"code-view"} id={"bestConfigView"} /></div>
                <div><div className={"pane-caption"}><span>{"Run snapshot"}</span>
                    <button className={"text-button"} data-copy={"runConfig"} type={"button"}>{"Copy JSON"}</button></div>
                  <pre className={"code-view"} id={"runConfigView"} /></div></div></div>
            {"\n"}
            <div className={"tab-pane"} id={"pane-files"}><div className={"file-manifest"} id={"fileManifest"} /></div>
            {"\n"}
          </div>
          {"\n"}
        </div>
        {"\n"}
        <aside className={"dossier"} id={"runDetails"} hidden>
          {"\n"}
          <div className={"dossier-head"}><div><h2>{"Run details"}</h2></div>
            <span className={"status-chip"} id={"dossierStatus"} />
            <button className={"text-button"} type={"button"} data-close-run-details={""}>{"Close"}</button></div>
          {"\n"}
          <dl className={"dossier-list"} id={"dossierFacts"} />
          {"\n"}
          <div className={"dossier-section"}><span className={"section-label"}>{"Selected strategy"}</span>
            <div className={"strategy-stack"} id={"strategyStack"} /></div>
          {"\n"}
          <div className={"dossier-section"}><span className={"section-label"}>{"Execution setup"}</span>
            <dl className={"compact-facts"} id={"engineFacts"} /></div>
          {"\n"}
          <div className={"dossier-section run-metadata-editor"}>
            {"\n"}
            <span className={"section-label"}>{"Research notes"}</span>
            {"\n"}
            <input id={"runTagsInput"} type={"text"} placeholder={"tags, comma separated"} />
            {"\n"}
            <textarea id={"runNotesInput"} rows={3} placeholder={"Notes are stored separately; the original result remains untouched."} />
            {"\n"}
            <div className={"metadata-actions"}><button className={"small-button"} id={"saveRunMetadata"} type={"button"}>{"Save notes"}</button>
              <button className={"small-button"} id={"archiveRun"} type={"button"}>{"Archive"}</button></div>
            {"\n"}
          </div>
          {"\n"}
          <div className={"dossier-section dossier-note"}><span className={"note-rule"} />
            <p>{"Saved results are read-only. Replays and quick tests write new timestamped directories."}</p></div>
          {"\n"}
        </aside>
        {"\n"}
      </div>
      {"\n"}
    </section>
    {"\n"}
    <section className={"desk"} id={"formView"} hidden>
      {"\n"}
      <header className={"desk-header page-masthead"}><div className={"page-masthead-copy"}><h1 id={"deskTitle"} />
          <p id={"deskSubtitle"} className={"page-lede"} /></div>
        <div className={"page-actions"}><button className={"button ghost"} id={"deskCancel"} type={"button"}>{"Back to inspector"}</button></div></header>
      {"\n"}
      <div id={"deskBody"} />
      {"\n"}
    </section>
    {"\n"}
  </section>
);}
