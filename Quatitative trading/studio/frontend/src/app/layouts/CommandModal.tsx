
export function CommandModal(){return (
  <div className={"modal-layer"} id={"commandModal"} hidden>{"\n"}
    <section className={"modal-card command-card"} role={"dialog"} aria-modal={"true"} aria-label={"Command palette"}>
      {"\n"}
      <label className={"command-input-wrap"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-search"} /></svg>
        <input id={"commandInput"} type={"search"} autoComplete={"off"} placeholder={"Search workspaces, runs, stocks and actions"} />
        <kbd>{"ESC"}</kbd></label>
      {"\n"}
      <div id={"commandResults"} className={"command-results"} />
      <footer><span><kbd>{"↑"}</kbd>
          <kbd>{"↓"}</kbd>
          {" Navigate"}</span>
        <span><kbd>{"Enter"}</kbd>
          {" Open"}</span>
        <span>{"Local commands only"}</span></footer>
      {"\n"}
    </section>
    {"\n"}</div>
);}
