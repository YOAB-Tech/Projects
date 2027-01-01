
export function ForwardPageLayout(){return (
  <section className={"workspace-page forward-page"} id={"forwardPage"} hidden>
    {"\n"}
    <header className={"page-heading page-masthead forward-heading"} id={"forwardHeader"} />
    {"\n"}
    <p id={"forwardStatus"} role={"status"} className={"forward-status"} />
    {"\n"}
    <div className={"forward-grid"}>
      {"\n"}
      <aside className={"panel forward-registry"} aria-label={"Paper accounts"}>
        {"\n"}
        <div className={"panel-heading registry-head"} id={"forwardRegistryHeading"} />
        {"\n"}
        <div className={"registry-body"}>
          {"\n"}
          <div id={"forwardRegistryControls"} style={{"display": "contents"}} />
          {"\n"}
          <details id={"forwardCreatePanel"}>
            {"\n"}
            <summary>{"New paper account"}</summary>
            {"\n"}
            <form id={"forwardCreate"}>
              {"\n"}
              <div className={"account-mode"} role={"group"} aria-label={"Account setup"}>
                {"\n"}
                <button className={"button"} type={"button"} id={"forwardManual"} aria-pressed={"true"}>{"Manual setup"}</button>
                {"\n"}
                <button className={"button"} type={"button"} id={"forwardImport"} aria-pressed={"false"}>{"Load configuration"}</button>
                {"\n"}
              </div>
              {"\n"}
              <div className={"account-import"} id={"forwardSources"} hidden>
                {"\n"}
                <label>{"Configuration source"}
                  <select id={"forwardSource"} /></label>
                {"\n"}
                <label id={"forwardCandidateField"} hidden>
                  <span id={"forwardCandidateLabel"}>{"Candidate"}</span>
                  {"\n"}
                  <input id={"forwardCandidate"} type={"number"} min={"1"} step={"1"} list={"forwardCandidates"} placeholder={"Blank uses the winner"} />
                  {"\n"}
                  <datalist id={"forwardCandidates"} />
                  {"\n"}
                </label>
                {"\n"}
                <div id={"forwardCustom"} hidden>
                  {"\n"}
                  <label>{"JSON file"}
                    <input type={"file"} id={"forwardJsonFile"} accept={".json,application/json"} /></label>
                  {"\n"}
                  <label>{"Or paste configuration"}
                    <textarea id={"forwardJson"} spellCheck={"false"} rows={6} placeholder={"Paste Selected configuration JSON"} /></label>
                  {"\n"}
                </div>
                {"\n"}
                <button className={"button"} type={"button"} id={"forwardLoad"}>{"Reload configuration"}</button>
                {"\n"}
              </div>
              {"\n"}
              <small id={"forwardOrigin"} role={"status"} />
              {"\n"}
              <fieldset id={"forwardDraft"} aria-label={"New account settings"}>
                {"\n"}
                <details id={"forwardStrategies"} className={"account-picker"}>
                  {"\n"}
                  <summary>{"Strategies "}
                    <span /></summary>
                  {"\n"}
                  <div className={"picker-tools"}>
                    {"\n"}
                    <input type={"search"} aria-label={"Find a strategy"} placeholder={"Find a strategy"} />
                    {"\n"}
                    <button type={"button"} className={"small-button"} data-check={"all"}>{"All"}</button>
                    {"\n"}
                    <button type={"button"} className={"small-button"} data-check={"clear"}>{"Clear"}</button>
                    {"\n"}
                  </div>
                  {"\n"}
                  <div className={"picker-list"} />
                  {"\n"}
                </details>
                {"\n"}
                <label className={"field"}>{"Saved stock universe"}
                  <select id={"forwardSavedUniverse"} /></label>
                {"\n"}
                <details id={"forwardStocks"} className={"account-picker"}>
                  {"\n"}
                  <summary>{"Stocks "}
                    <span /></summary>
                  {"\n"}
                  <div className={"picker-tools"}>
                    {"\n"}
                    <input type={"search"} aria-label={"Find a stock by name or code"} placeholder={"Name or code"} />
                    {"\n"}
                    <button type={"button"} className={"small-button"} data-check={"all"}>{"All"}</button>
                    {"\n"}
                    <button type={"button"} className={"small-button"} data-check={"clear"}>{"Clear"}</button>
                    {"\n"}
                  </div>
                  {"\n"}
                  <div className={"picker-list"} />
                  {"\n"}
                </details>
                {"\n"}
                <details id={"forwardParameters"}><summary>{"Strategy parameters"}</summary>
                  <div id={"forwardFields"} /></details>
                {"\n"}
                <label>{"Account ID "}
                  <input name={"instance_id"} placeholder={"Optional"} /></label>
                {"\n"}
                <label>{"Start date "}
                  <input name={"start_date"} type={"date"} required /></label>
                {"\n"}
                <label>{"Initial capital (CNY) "}
                  <input name={"initial_capital"} type={"number"} min={"0.01"} step={"0.01"} defaultValue={"100000"} required /></label>
                {"\n"}
                <div id={"forwardUniverse"} />
                {"\n"}
                <label>{"Account folder override "}
                  <input name={"output_directory"} spellCheck={"false"} placeholder={"Use Storage & Directories"} /></label>
                {"\n"}
                <details>
                  <summary>{"Costs & settlement"}</summary>
                  {"\n"}
                  <div className={"forward-costs"}>
                    {"\n"}
                    <label>{"Commission (fraction)"}
                      <input name={"commission"} type={"number"} required min={"0"} max={"1"} step={"any"} /></label>
                    {"\n"}
                    <label>{"Stamp duty (fraction)"}
                      <input name={"stamp_duty"} type={"number"} required min={"0"} max={"1"} step={"any"} /></label>
                    {"\n"}
                    <label>{"Slippage (fraction)"}
                      <input name={"slippage"} type={"number"} required min={"0"} max={"1"} step={"any"} /></label>
                    {"\n"}
                    <label>{"Signal prices"}
                      <select name={"signal_basis"}><option value={"provider"}>{"Provider prices"}</option>
                        <option value={"causal"}>{"Causal adjusted (TuShare)"}</option></select></label>
                    {"\n"}
                    <label>{"Dividend tax"}
                      <select name={"dividend_tax"}><option value={"gross"}>{"Gross"}</option>
                        <option value={"cn_individual"}>{"Mainland individual (TuShare)"}</option></select></label>
                    {"\n"}
                    <label>{"Settlement"}
                      <select name={"settlement_mode"}><option>{"t+1"}</option>
                        <option>{"t+0"}</option></select></label>
                    {"\n"}
                  </div>
                  {"\n"}
                  <small>{"0.0002 means 0.02%. Forward accounts use the market profile’s benchmark."}</small>
                  {"\n"}
                </details>
                {"\n"}
                <label className={"skip-history"}><input type={"checkbox"} name={"skip_invalid_history"} />
                  {"Skip invalid price rows before the start date"}</label>
                {"\n"}
                <small>{"Optional. Gaps may affect indicator history. Skipped dates appear in the account settings. No source prices are changed."}</small>
                {"\n"}
                <p id={"forwardFormError"} className={"negative"} role={"alert"} hidden />
                {"\n"}
                <button className={"button primary"} type={"submit"}>{"Create account"}</button>
                {"\n"}
              </fieldset>
              {"\n"}
            </form>
            {"\n"}
          </details>
          {"\n"}
        </div>
        {"\n"}
      </aside>
      {"\n"}
      <section className={"panel forward-detail"} aria-label={"Account details"} id={"forwardDetail"} hidden />
      {"\n"}
    </div>
    {"\n"}
  </section>
);}
