
export function CommandRail(){return (
  <nav className={"command-rail"} aria-label={"Workspaces"}>
    {"\n"}
    <div className={"brand"}>
      {"\n"}
      <button type={"button"} id={"toggleRail"} className={"icon-button rail-toggle"} title={"Collapse navigation"} aria-label={"Toggle navigation"}>{"\n"}
        <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-panel"} /></svg>
        {"\n"}</button>
      {"\n"}
      <span className={"brand-mark"} aria-hidden={"true"}><img src={"/static/icon.svg?v=blue-bars"} alt={""} width={"28"} height={"28"} /></span>
      {"\n"}
      <span className={"brand-copy"}><span className={"brand-name"}>{"Quant Studio"}</span></span>
      {"\n"}
    </div>
    {"\n"}
    <div className={"rail-scroll"}>
      {"\n"}
      <div className={"rail-group"}>
        {"\n"}
        <span className={"rail-label"}>{"Terminal"}</span>
        {"\n"}
        <div className={"rail-main"}>
          {"\n"}
          <button className={"rail-item is-active"} data-workspace={"home"} aria-label={"Home"} title={"Home"} type={"button"}>
            {"\n"}
            <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-home"} /></svg>
            <span>{"Home"}</span>
            {"\n"}
          </button>
          {"\n"}
          <button className={"rail-item"} data-workspace={"market"} aria-label={"Market Lab"} title={"Market Lab"} type={"button"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-chart"} /></svg>
            <span>{"Market Lab"}</span></button>
          {"\n"}
          <button className={"rail-item"} data-workspace={"backtests"} aria-label={"Backtests"} title={"Backtests"} type={"button"}>
            {"\n"}
            <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-backtests"} /></svg>
            <span>{"Backtests"}</span>
            {"\n"}
          </button>
          {"\n"}
          <button className={"rail-item"} data-workspace={"forward"} aria-label={"Forward testing"} title={"Forward testing"} type={"button"}>
            {"\n"}
            <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-forward"} /></svg>
            <span>{"Forward testing"}</span>
            {"\n"}
          </button>
          {"\n"}
        </div>
        {"\n"}
      </div>
      {"\n"}
      <div className={"rail-group"}>
        {"\n"}
        <span className={"rail-label"}>{"Study"}</span>
        {"\n"}
        <div className={"rail-main"}>
          {"\n"}
          <button className={"rail-item"} data-workspace={"research"} aria-label={"Research"} title={"Research"} type={"button"}>
            {"\n"}
            <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-research"} /></svg>
            <span>{"Research"}</span>
            {"\n"}
          </button>
          {"\n"}
          <button className={"rail-item"} data-workspace={"library"} aria-label={"Library"} title={"Library"} type={"button"}>
            {"\n"}
            <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-library"} /></svg>
            <span>{"Library"}</span>
            {"\n"}
          </button>
          {"\n"}
        </div>
        {"\n"}
      </div>
      {"\n"}
      <div className={"rail-group"}>
        {"\n"}
        <span className={"rail-label"}>{"Learning"}</span>
        {"\n"}
        <div className={"rail-main"}>{"\n"}
          <button className={"rail-item"} data-workspace={"ml"} aria-label={"Machine Learning"} title={"Machine Learning"} type={"button"}>
            {"\n"}
            <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-ml"} /></svg>
            <span>{"Machine Learning"}</span>
            {"\n"}
          </button>
          {"\n"}</div>
        {"\n"}
      </div>
      {"\n"}
    </div>
    {"\n"}
    <div className={"rail-bottom"}>
      {"\n"}
      <button className={"rail-item rail-small"} id={"railJobs"} title={"Job center"} type={"button"}>
        {"\n"}
        <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-pulse"} /></svg>
        <span>{"Job center"}</span>
        {"\n"}
      </button>
      {"\n"}
      <button className={"rail-item rail-small"} data-open-help={""} aria-label={"Guide"} title={"Guide"} type={"button"}>
        {"\n"}
        <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-book"} /></svg>
        <span>{"Guide"}</span>
        {"\n"}
      </button>
      {"\n"}
      <button className={"rail-item rail-small"} data-open-settings={""} aria-label={"Settings"} title={"Settings"} type={"button"}>
        {"\n"}
        <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-sliders"} /></svg>
        <span>{"Settings"}</span>
        {"\n"}
      </button>
      {"\n"}
    </div>
    {"\n"}
  </nav>
);}
