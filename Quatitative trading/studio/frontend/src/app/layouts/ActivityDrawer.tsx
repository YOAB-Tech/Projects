
export function ActivityDrawer(){return (
  <aside className={"activity-drawer"} id={"activityDrawer"} aria-label={"Background activity"} aria-hidden={"true"} inert>
    {"\n"}
    <div id={"jobsResize"} role={"separator"} aria-label={"Resize jobs panel"} tabIndex={0} />
    {"\n"}
    <header className={"activity-head"}>
      {"\n"}
      <div className={"activity-title"}><h2 id={"jobsHandle"} title={"Drag to move the floating panel"}>{"Jobs"}</h2></div>
      {"\n"}
      <div id={"jobsControlHost"} style={{"display": "contents"}} />
      <button className={"icon-button"} id={"closeActivity"} type={"button"} aria-label={"Close activity"}><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-close"} /></svg></button>
    </header>
    {"\n"}
    <div className={"activity-list"} id={"activityList"} />
    {"\n"}
    <section className={"log-console"} aria-label={"Job console"}>
      {"\n"}
      <details id={"logConsole"}>
        {"\n"}
        <summary>{"Worker log and output path"}</summary>
        {"\n"}
        <div className={"log-context"}>
          {"\n"}
          <div className={"log-console-head"}>
            {"\n"}
            <span id={"logJobLabel"}>{"Select a job"}</span>
            {"\n"}
            <span className={"log-status"} id={"logStatus"} />
            {"\n"}
            <button className={"text-button"} id={"retryJob"} type={"button"} hidden>{"Retry"}</button>
            {"\n"}
          </div>
          {"\n"}
          <div className={"log-stage"} id={"logStage"}>{"No active stage"}</div>
          {"\n"}
          <p id={"logDirectory"} />
          {"\n"}
        </div>
        {"\n"}
      </details>
      {"\n"}
      <div className={"log-viewport"}>
        {"\n"}
        <pre id={"logOutput"} tabIndex={0} aria-label={"Worker log"} aria-describedby={"logJobLabel"} />
        {"\n"}
        <button className={"small-button"} type={"button"} id={"logLatest"} hidden><svg className={"icon"} viewBox={"0 0 20 20"} aria-hidden={"true"}><use href={"#i-down"} /></svg>
          {"Latest"}</button>
        {"\n"}
      </div>
      {"\n"}
    </section>
    {"\n"}
  </aside>
);}
