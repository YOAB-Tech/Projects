
export function HelpModal(){return (
  <div className={"modal-layer"} id={"helpModal"} hidden>{"\n"}
    <section className={"modal-card help-card"} role={"dialog"} aria-modal={"true"} aria-labelledby={"helpTitle"}>
      {"\n"}
      <header className={"modal-head"}><div><h2 id={"helpTitle"}>{"How the studio works"}</h2>
          <p className={"modal-subtitle"}>{"A research workspace over your existing engine—not a live broker."}</p></div>
        <button className={"icon-button"} type={"button"} data-close-modal={"helpModal"} aria-label={"Close guide"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-close"} /></svg></button></header>
      {"\n"}
      <div className={"help-content"}>
        {"\n"}
        <section className={"help-intro"}><span className={"section-index"}>{"Evidence policy"}</span>
          <strong>{"Saved runs are immutable records."}</strong>
          <p>{"All saved runs are read-only. New executions are written to new timestamped folders and leave historical evidence intact. Where a view is derived rather than saved, it says so."}</p></section>
        {"\n"}
        <div className={"help-grid"}>
          {"\n"}
          <article><span>{"01"}</span>
            <h3>{"Market lab"}</h3>
            <p>{"Review cached candlesticks, technical overlays, industry breadth and leaders. Data comes from "}
              <code>{"data/stocks.db"}</code>
              {"; the snapshot date is shown on every page."}</p></article>
          {"\n"}
          <article><span>{"02"}</span>
            <h3>{"Backtest archive"}</h3>
            <p>{"Pick a saved search, replay or quick run. The inspector shows its equity curve, trades, candidate leaderboard, configuration and files."}</p></article>
          {"\n"}
          <article><span>{"03"}</span>
            <h3>{"Quick backtest"}</h3>
            <p>{"Select products and entry factors, choose costs and dates, then run one deterministic setup. Mandatory exits are attached automatically."}</p></article>
          {"\n"}
          <article><span>{"04"}</span>
            <h3>{"Top-N replay"}</h3>
            <p>{"Load saved high-scoring configurations and retest them on different products, dates, capital or cost assumptions."}</p></article>
          {"\n"}
          <article><span>{"05"}</span>
            <h3>{"Full search"}</h3>
            <p>{"Stage 1 ranks subsets by mean score using defaults or random trials. Skip it to keep all selected strategies together. Stage 2 tests each strategy’s grid separately, then combines the winners in one final trial."}</p></article>
          {"\n"}
          <article><span>{"06"}</span>
            <h3>{"Compare & library"}</h3>
            <p>{"Normalize up to six saved curves to 100, compare their metrics, and inspect strategy defaults and search ranges before configuring a test."}</p></article>
          {"\n"}
          <article><span>{"07"}</span>
            <h3>{"Forward testing"}</h3>
            <p>{"Pick a candidate in the inspector and choose Create forward account. You can also load a saved run, Quick preset or JSON in New paper account. Check signal and sizing values, costs, scopes and stock list before creating. Click Start to activate."}</p></article>
          {"\n"}
          <article><span>{"08"}</span>
            <h3>{"Jobs terminal"}</h3>
            <p>{"Use the position menu to dock below, left or right, or float the panel. Drag the floating title to move. Resize with the edge or focus it and use arrow keys. Scroll up to pause following output. Latest resumes. Esc closes the panel while jobs keep running."}</p></article>
          {"\n"}
        </div>
        {"\n"}
        <div className={"help-shortcuts"}>
          <span><kbd>{"Ctrl"}</kbd>
            <kbd>{"K"}</kbd>
            {" Global search"}</span>
          <span><kbd>{"Ctrl"}</kbd>
            <kbd>{"N"}</kbd>
            {" New backtest"}</span>
          <span><kbd>{"Ctrl"}</kbd>
            <kbd>{"1"}</kbd>
            {" Overview"}</span>
          <span><kbd>{"Ctrl"}</kbd>
            <kbd>{"2"}</kbd>
            {" Backtests"}</span>
          <span><kbd>{"Ctrl"}</kbd>
            <kbd>{"3"}</kbd>
            {" Research Lab"}</span>
          <span><kbd>{"Ctrl"}</kbd>
            <kbd>{"S"}</kbd>
            {" Save note/settings"}</span>
          <span><kbd>{"/"}</kbd>
            {" Search runs"}</span>
          <span><kbd>{"Esc"}</kbd>
            {" Close panels"}</span>
          <span><kbd>{"Ctrl"}</kbd>
            <kbd>{","}</kbd>
            {" Settings"}</span>
        </div>
        {"\n"}
        <div className={"help-caution"}><strong>{"Research limitations"}</strong>
          <p>{"The market view is a saved cache, backtests use the engine’s documented execution assumptions, and parameter scores are historical evidence rather than a guarantee of future performance."}</p></div>
        {"\n"}
      </div>
      {"\n"}
    </section>
    {"\n"}</div>
);}
