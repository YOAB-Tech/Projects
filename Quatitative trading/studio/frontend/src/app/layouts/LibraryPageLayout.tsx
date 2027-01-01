
export function LibraryPageLayout(){return (
  <section className={"workspace-page library-page"} id={"libraryPage"} hidden>
    {"\n"}
    <header className={"page-masthead"}>{"\n"}
      <div className={"page-masthead-copy"}>
        {"\n"}
        <h1>{"Library"}</h1>
        {"\n"}
        <p className={"page-lede"}>{"The reference material behind every run: signal definitions, local data coverage and the market cache."}</p>
        {"\n"}
      </div>
      {"\n"}</header>
    {"\n"}
    <div className={"library-catalog"}>
      {"\n"}
      <button className={"v5-link-row library-entry"} data-workspace={"strategies"} type={"button"}>
        {"\n"}
        <span className={"library-entry-copy"}><b>{"Strategies"}</b>
          <small>{"Signal logic, phases, defaults and exposed parameter ranges."}</small></span>
        {"\n"}
        <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-arrow"} /></svg>
        {"\n"}
      </button>
      {"\n"}
      <button className={"v5-link-row library-entry"} data-workspace={"datasets"} type={"button"}>
        {"\n"}
        <span className={"library-entry-copy"}><b>{"Datasets"}</b>
          <small>{"Universe membership, cached coverage and data-quality checks."}</small></span>
        {"\n"}
        <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-arrow"} /></svg>
        {"\n"}
      </button>
      {"\n"}
      <button className={"v5-link-row library-entry"} data-workspace={"market"} type={"button"}>
        {"\n"}
        <span className={"library-entry-copy"}><b>{"Market Lab"}</b>
          <small>{"Saved prices, volume, breadth and industry leadership."}</small></span>
        {"\n"}
        <svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-arrow"} /></svg>
        {"\n"}
      </button>
      {"\n"}
    </div>
    {"\n"}
    <div className={"workspace-note"}><strong>{"Archive policy:"}</strong>
      {" the library is read-only reference material. Changing a dataset creates a new working universe; existing saved runs retain the inputs they were created with."}</div>
    {"\n"}
  </section>
);}
