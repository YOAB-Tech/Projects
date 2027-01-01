
export function UniverseModal(){return (
  <div className={"modal-layer"} id={"universeModal"} hidden>{"\n"}
    <section className={"modal-card"} role={"dialog"} aria-modal={"true"} aria-labelledby={"universeTitle"}>
      {"\n"}
      <header className={"modal-head"}>
        {"\n"}
        <div><span className={"section-index"}>{"Dataset explorer"}</span>
          <h2 id={"universeTitle"} /></div>
        {"\n"}
        <button className={"icon-button"} type={"button"} data-close-modal={"universeModal"} aria-label={"Close stock manager"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-close"} /></svg></button>
        {"\n"}
      </header>
      {"\n"}
      <div id={"universeBody"} className={"form-panel-body"} />
      {"\n"}
      <p id={"universeError"} className={"negative"} role={"alert"} />
      {"\n"}
      <footer id={"universeActions"} className={"modal-actions"} />
      {"\n"}
    </section>
    {"\n"}</div>
);}
