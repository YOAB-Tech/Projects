
export function MlPageLayout(){return (
  <section className={"workspace-page ml-page"} id={"mlPage"} hidden>
    {"\n"}
    <header className={"page-masthead ml-masthead"}>
      {"\n"}
      <div className={"page-masthead-copy"}>
        {"\n"}
        <h1>{"Machine Learning"}</h1>
        {"\n"}
        <p className={"page-lede"}>{"Prepare datasets, train GRU and LightGBM forecasts, and review out-of-sample results. Every saved model carries its dataset fingerprint, split, seed and preprocessing."}</p>
        {"\n"}
      </div>
      {"\n"}
      <div className={"page-actions ml-masthead-actions"}>
        {"\n"}
        <span className={"ml-save-state"} id={"mlSaveState"} role={"status"}>{"Loading draft..."}</span>
        {"\n"}
        <button className={"button"} type={"button"} id={"mlSaveDraft"} data-ml-action={"save-draft"}>{"Save draft"}</button>
        {"\n"}
      </div>
      {"\n"}
    </header>
    {"\n"}
    <div className={"ml-loading"} id={"mlLoading"}><span className={"panel-skeleton"}>{"Loading the Machine Learning workspace..."}</span></div>
    {"\n"}
    <div id={"mlWorkspaceBody"} hidden>
      {"\n"}
      <section className={"panel ml-settings"} aria-label={"Presets and configuration defaults"}>
        {"\n"}
        <div className={"ml-settings-row"}>
          {"\n"}
          <label className={"ml-inline-field"}><span>{"Preset"}</span>
            <select id={"mlPresetSelect"} aria-label={"Preset"} /></label>
          {"\n"}
          <button className={"button"} type={"button"} id={"mlPresetLoad"} data-ml-action={"preset-load"}>{"Load preset"}</button>
          {"\n"}
          <button className={"button ghost danger"} type={"button"} id={"mlPresetDelete"} data-ml-action={"preset-delete"} disabled>{"Delete user preset"}</button>
          {"\n"}
          <span className={"ml-preset-desc"} id={"mlPresetDescription"} />
          {"\n"}
        </div>
        {"\n"}
        <div className={"ml-settings-row"}>
          {"\n"}
          <label className={"ml-inline-field"}><span>{"Save current as"}</span>
            <input id={"mlPresetName"} type={"text"} maxLength={60} autoComplete={"off"} placeholder={"Preset name"} /></label>
          {"\n"}
          <label className={"ml-inline-field"}><span>{"Description"}</span>
            <input id={"mlPresetDesc"} type={"text"} maxLength={200} autoComplete={"off"} placeholder={"Optional note"} /></label>
          {"\n"}
          <button className={"button"} type={"button"} id={"mlPresetSave"} data-ml-action={"preset-save"}>{"Save preset"}</button>
          {"\n"}
          <button className={"button ghost"} type={"button"} id={"mlResetDefaults"} data-ml-action={"reset-defaults"}>{"Reset defaults"}</button>
          {"\n"}
        </div>
        {"\n"}
        <p className={"ml-preset-hint"} id={"mlPresetHint"} role={"status"} hidden />
        {"\n"}
      </section>
      {"\n"}
      <div className={"ml-alert error"} id={"mlConfigAlerts"} role={"alert"} hidden />
      {"\n"}
      <nav className={"ml-tabs"} id={"mlTabs"} role={"tablist"} aria-label={"Machine Learning modules"}>
        {"\n"}
        <button className={"ml-tab is-active"} type={"button"} role={"tab"} id={"mlTab-dataset"} aria-controls={"ml-pane-dataset"} aria-selected={"true"} data-ml-tab={"dataset"}><span>{"Dataset"}</span></button>
        {"\n"}
        <button className={"ml-tab"} type={"button"} role={"tab"} id={"mlTab-features"} aria-controls={"ml-pane-features"} aria-selected={"false"} data-ml-tab={"features"}><span>{"Features"}</span></button>
        {"\n"}
        <button className={"ml-tab"} type={"button"} role={"tab"} id={"mlTab-model"} aria-controls={"ml-pane-model"} aria-selected={"false"} data-ml-tab={"model"}><span>{"Model"}</span></button>
        {"\n"}
        <button className={"ml-tab"} type={"button"} role={"tab"} id={"mlTab-validation"} aria-controls={"ml-pane-validation"} aria-selected={"false"} data-ml-tab={"validation"}><span>{"Validation"}</span></button>
        {"\n"}
        <button className={"ml-tab"} type={"button"} role={"tab"} id={"mlTab-training"} aria-controls={"ml-pane-training"} aria-selected={"false"} data-ml-tab={"training"}><span>{"Training"}</span></button>
        {"\n"}
        <button className={"ml-tab"} type={"button"} role={"tab"} id={"mlTab-evaluation"} aria-controls={"ml-pane-evaluation"} aria-selected={"false"} data-ml-tab={"evaluation"}><span>{"Evaluation"}</span></button>
        {"\n"}
        <button className={"ml-tab"} type={"button"} role={"tab"} id={"mlTab-models"} aria-controls={"ml-pane-models"} aria-selected={"false"} data-ml-tab={"models"}><span>{"Models"}</span></button>
        {"\n"}
        <button className={"ml-tab"} type={"button"} role={"tab"} id={"mlTab-predict"} aria-controls={"ml-pane-predict"} aria-selected={"false"} data-ml-tab={"predict"}><span>{"Predict"}</span></button>
        {"\n"}
      </nav>
      {"\n"}
      <div className={"ml-panes"}>
        {"\n"}
        <section className={"ml-pane is-active"} id={"ml-pane-dataset"} data-ml-pane={"dataset"} role={"tabpanel"} aria-labelledby={"mlTab-dataset"}>
          {"\n"}
          <div className={"ml-pane-head"}>
            {"\n"}
            <div><h2>{"Data span, coverage & preparation"}</h2>
              <p className={"ml-pane-lede"}>{"Choose the effective span and cleaning rules, inspect every eligible and excluded stock, then prepare the labelled tensor used by training and evaluation."}</p></div>
            {"\n"}
            <div className={"ml-actions"}>
              {"\n"}
              <button className={"button"} type={"button"} id={"mlSyncData"} data-ml-action={"sync-data"}>{"Refresh data"}</button>
              {"\n"}
              <button className={"button"} type={"button"} id={"mlRefreshCoverage"} data-ml-action={"refresh-coverage"}>{"Refresh coverage"}</button>
              {"\n"}
              <button className={"button primary"} type={"button"} id={"mlPrepareDataset"} data-ml-action={"prepare-dataset"}>{"Prepare dataset"}</button>
              {"\n"}
            </div>
            {"\n"}
          </div>
          {"\n"}
          <div className={"ml-alert error"} id={"mlDatasetAlerts"} role={"alert"} hidden />
          {"\n"}
          <div className={"kpi-strip ml-kpi-strip"} id={"mlCoverageKpis"} />
          {"\n"}
          <div className={"ml-grid ml-grid-2"}>
            {"\n"}
            <section className={"panel ml-panel"}>
              {"\n"}
              <div className={"panel-heading"}>
                {"\n"}
                <div><h2>{"Dataset definition"}</h2></div>
                {"\n"}
                <div className={"ml-head-actions"}><button className={"button ghost ml-adv-toggle"} type={"button"} data-ml-advanced={"dataset"} aria-pressed={"false"}>{"Advanced"}</button></div>
                {"\n"}
              </div>
              {"\n"}
              <div className={"ml-panel-body"} id={"mlDatasetForm"} />
              {"\n"}
              <p className={"ml-footnote"}>{"Saving the draft is automatic. Coverage and split previews refresh after each valid change. Choose the adjusted price basis that matches your local cache."}</p>
              {"\n"}
            </section>
            {"\n"}
            <div className={"ml-stack"}>
              {"\n"}
              <section className={"panel ml-panel"}>
                {"\n"}
                <div className={"panel-heading"}><div><span className={"section-index"}>{"Auxiliary caches"}</span>
                    <h2>{"Feature source availability"}</h2></div></div>
                {"\n"}
                <div className={"ml-panel-body"} id={"mlAuxStatus"} />
                {"\n"}
              </section>
              {"\n"}
              <section className={"panel ml-panel"}>
                {"\n"}
                <div className={"panel-heading"}><div><h2>{"Prepared dataset"}</h2></div></div>
                {"\n"}
                <div className={"ml-panel-body"} id={"mlPreparedSummary"} />
                {"\n"}
              </section>
              {"\n"}
            </div>
            {"\n"}
          </div>
          {"\n"}
          <section className={"panel ml-panel"}>
            {"\n"}
            <div className={"panel-heading"}>
              {"\n"}
              <div><h2>{"Coverage & eligibility"}</h2></div>
              {"\n"}
              <label className={"ml-search"}><span className={"sr-only"}>{"Filter coverage rows"}</span>
                <input id={"mlCoverageSearch"} type={"search"} autoComplete={"off"} placeholder={"Filter code or name"} /></label>
              {"\n"}
            </div>
            {"\n"}
            <div className={"ml-panel-body"} id={"mlCoverageDetail"} />
            {"\n"}
          </section>
          {"\n"}
          <section className={"panel ml-panel"}>
            {"\n"}
            <div className={"panel-heading"}><div><h2>{"Split preview & purge"}</h2></div></div>
            {"\n"}
            <div className={"ml-panel-body"} id={"mlDatasetSplit"} />
            {"\n"}
          </section>
          {"\n"}
          <section className={"panel ml-panel"}>
            {"\n"}
            <div className={"panel-heading"}><div><h2>{"Calendar notes, quarantine & warnings"}</h2></div></div>
            {"\n"}
            <div className={"ml-panel-body"} id={"mlDataQuality"} />
            {"\n"}
          </section>
          {"\n"}
          <section className={"panel ml-panel"}>
            {"\n"}
            <div className={"panel-heading"}>
              {"\n"}
              <div><span className={"section-index"}>{"Actual prepared samples"}</span>
                <h2>{"Sample preview"}</h2></div>
              {"\n"}
              <div className={"ml-head-actions"}><button className={"button ghost"} type={"button"} id={"mlPreviewReload"} data-ml-action={"refresh-preview"}>{"Reload preview"}</button></div>
              {"\n"}
            </div>
            {"\n"}
            <div className={"ml-panel-body"} id={"mlPreviewWrap"}><div className={"ml-empty"}>{"The sample preview loads when a prepared dataset is available and this tab is active."}</div></div>
            {"\n"}
          </section>
          {"\n"}
        </section>
        {"\n"}
        <section className={"ml-pane"} id={"ml-pane-features"} data-ml-pane={"features"} role={"tabpanel"} aria-labelledby={"mlTab-features"} hidden>
          {"\n"}
          <div className={"ml-pane-head"}>
            {"\n"}
            <div><h2>{"Feature registry & transforms"}</h2>
              <p className={"ml-pane-lede"}>{"Select causal features from the registry. Availability is reported per source; preparing or training automatically synchronises missing auxiliary caches that selected features require."}</p></div>
            {"\n"}
            <div className={"ml-actions"}>
              {"\n"}
              <button className={"button ghost"} type={"button"} id={"mlFeatureAll"} data-ml-action={"feature-all"}>{"Select all"}</button>
              {"\n"}
              <button className={"button ghost"} type={"button"} id={"mlFeatureNone"} data-ml-action={"feature-none"}>{"Deselect all"}</button>
              {"\n"}
              <button className={"button"} type={"button"} id={"mlFeatureDefaults"} data-ml-action={"feature-defaults"}>{"Default selection"}</button>
              {"\n"}
            </div>
            {"\n"}
          </div>
          {"\n"}
          <div className={"ml-alert error"} id={"mlFeaturesAlerts"} role={"alert"} hidden />
          {"\n"}
          <section className={"panel ml-panel ml-feature-summary-panel"}>
            {"\n"}
            <div className={"panel-heading"}><div><h2>{"Feature count & input dimensions"}</h2></div></div>
            {"\n"}
            <div className={"ml-panel-body"} id={"mlFeatureSummary"} />
            {"\n"}
          </section>
          {"\n"}
          <section className={"panel ml-panel"}>
            {"\n"}
            <div className={"panel-heading"}><div><h2>{"Feature categories"}</h2></div>
              <span className={"panel-hint"} id={"mlFeatureRegistryHint"} /></div>
            {"\n"}
            <div className={"ml-panel-body"} id={"mlCandleWindowForm"} />
            <div className={"ml-panel-body"} id={"mlFeatureRegistry"} />
            {"\n"}
          </section>
          {"\n"}
          <section className={"panel ml-panel"}>
            {"\n"}
            <div className={"panel-heading"}><div><h2>{"Period parameters for selected features"}</h2></div></div>
            {"\n"}
            <div className={"ml-panel-body"} id={"mlFeaturePeriods"} />
            {"\n"}
          </section>
          {"\n"}
          <section className={"panel ml-panel"}>
            {"\n"}
            <div className={"panel-heading"}>
              {"\n"}
              <div><h2>{"Normalisation & transforms"}</h2></div>
              {"\n"}
              <div className={"ml-head-actions"}><button className={"button ghost ml-adv-toggle"} type={"button"} data-ml-advanced={"features"} aria-pressed={"false"}>{"Advanced"}</button></div>
              {"\n"}
            </div>
            {"\n"}
            <div className={"ml-panel-body"} id={"mlFeatureForm"} />
            {"\n"}
          </section>
          {"\n"}
        </section>
        {"\n"}
        <section className={"ml-pane"} id={"ml-pane-model"} data-ml-pane={"model"} role={"tabpanel"} aria-labelledby={"mlTab-model"} hidden>
          {"\n"}
          <div className={"ml-pane-head"}>
            {"\n"}
            <div><h2>{"Architecture & optimisation"}</h2>
              <p className={"ml-pane-lede"}>{"GRU uses the full ordered window. LightGBM runs on CPU and by default keeps candles in order while summarising other channels."}</p></div>
            {"\n"}
            <div className={"ml-actions"}>
              {"\n"}
              <button className={"button ghost"} type={"button"} id={"mlOpenTrainingFromModel"} data-ml-goto={"training"}>{"Open Training Center"}</button>
              {"\n"}
              <button className={"button primary"} type={"button"} id={"mlStartFromModel"} data-ml-action={"start-training"}>{"Start training"}</button>
              {"\n"}
            </div>
            {"\n"}
          </div>
          {"\n"}
          <div className={"ml-alert error"} id={"mlModelAlerts"} role={"alert"} hidden />
          {"\n"}
          <div className={"ml-grid ml-grid-2"}>
            {"\n"}
            <section className={"panel ml-panel"}>
              {"\n"}
              <div className={"panel-heading"}>
                {"\n"}
                <div><h2>{"Model configuration"}</h2></div>
                {"\n"}
                <div className={"ml-head-actions"}><button className={"button ghost ml-adv-toggle"} type={"button"} data-ml-advanced={"model"} aria-pressed={"false"}>{"Advanced"}</button></div>
                {"\n"}
              </div>
              {"\n"}
              <div className={"ml-panel-body"} id={"mlModelForm"} />
              {"\n"}
            </section>
            {"\n"}
            <div className={"ml-stack"}>
              {"\n"}
              <section className={"panel ml-panel"}>
                {"\n"}
                <div className={"panel-heading"}><div><h2>{"Compute & environment"}</h2></div></div>
                {"\n"}
                <div className={"ml-panel-body"} id={"mlRuntimeNote"} />
                {"\n"}
              </section>
              {"\n"}
              <section className={"panel ml-panel"}>
                {"\n"}
                <div className={"panel-heading"}><div><h2>{"Model summary"}</h2></div></div>
                {"\n"}
                <div className={"ml-panel-body"} id={"mlModelSummary"} />
                {"\n"}
              </section>
              {"\n"}
            </div>
            {"\n"}
          </div>
          {"\n"}
        </section>
        {"\n"}
        <section className={"ml-pane"} id={"ml-pane-validation"} data-ml-pane={"validation"} role={"tabpanel"} aria-labelledby={"mlTab-validation"} hidden>
          {"\n"}
          <div className={"ml-pane-head"}>{"\n"}
            <div><h2>{"Leakage-safe splits & early stopping"}</h2>
              <p className={"ml-pane-lede"}>{"Purge = prediction horizon + embargo. Labels that cross a split boundary are removed, and the final chronological test block is locked until a single evaluation after training."}</p></div>
            {"\n"}</div>
          {"\n"}
          <div className={"ml-alert error"} id={"mlValidationAlerts"} role={"alert"} hidden />
          {"\n"}
          <div className={"ml-grid ml-grid-2"}>
            {"\n"}
            <section className={"panel ml-panel"}>
              {"\n"}
              <div className={"panel-heading"}>
                {"\n"}
                <div><h2>{"Validation configuration"}</h2></div>
                {"\n"}
                <div className={"ml-head-actions"}><button className={"button ghost ml-adv-toggle"} type={"button"} data-ml-advanced={"validation"} aria-pressed={"false"}>{"Advanced"}</button></div>
                {"\n"}
              </div>
              {"\n"}
              <div className={"ml-panel-body"}>
                {"\n"}
                <div className={"ml-split-quick"} aria-label={"Quick split proportions"}>
                  {"\n"}
                  <span>{"Quick proportions"}</span>
                  {"\n"}
                  <button className={"button ghost"} type={"button"} data-ml-action={"split-70-15-15"}>{"70 / 15 / 15"}</button>
                  {"\n"}
                  <button className={"button ghost"} type={"button"} data-ml-action={"split-60-20-20"}>{"60 / 20 / 20"}</button>
                  {"\n"}
                  <button className={"button ghost"} type={"button"} data-ml-action={"split-80-10-10"}>{"80 / 10 / 10"}</button>
                  {"\n"}
                  <span className={"ml-split-total"} id={"mlSplitTotal"} />
                  {"\n"}
                </div>
                {"\n"}
                <div id={"mlValidationForm"} />
                {"\n"}
              </div>
              {"\n"}
            </section>
            {"\n"}
            <div className={"ml-stack"}>
              {"\n"}
              <section className={"panel ml-panel"}>
                {"\n"}
                <div className={"panel-heading"}><div><h2>{"Split preview"}</h2></div></div>
                {"\n"}
                <div className={"ml-panel-body"} id={"mlValidationSplit"} />
                {"\n"}
              </section>
              {"\n"}
              <section className={"panel ml-panel ml-guardrails"}>
                {"\n"}
                <div className={"panel-heading"}><div><h2>{"How leakage is prevented"}</h2></div></div>
                {"\n"}
                <div className={"ml-panel-body"}>{"\n"}
                  <ul className={"ml-list"}>
                    <li><strong>{"Purge = horizon + embargo."}</strong>
                      {" The last label whose target falls on or after the next split's first date is dropped from the earlier block."}</li>
                    <li><strong>{"Training-only statistics."}</strong>
                      {" Imputation medians, winsor bounds and normalisation statistics are fitted on the training block only."}</li>
                    <li><strong>{"Early stopping & calibration."}</strong>
                      {" Validation selects the checkpoint. A separate later block calibrates intervals when enough observations exist."}</li>
                    <li><strong>{"Published walk-forward fold."}</strong>
                      {" Walk-forward validates several sequential folds inside train + validation and publishes the last fold's best checkpoint; the final test block stays isolated."}</li>
                    <li><strong>{"Test isolation."}</strong>
                      {" The test block is scored once after training (and baselines/calibration are fitted on training/validation data only). Never tune on test results."}</li>
                  </ul>
                  {"\n"}</div>
                {"\n"}
              </section>
              {"\n"}
            </div>
            {"\n"}
          </div>
          {"\n"}
        </section>
        {"\n"}
        <section className={"ml-pane"} id={"ml-pane-training"} data-ml-pane={"training"} role={"tabpanel"} aria-labelledby={"mlTab-training"} hidden>
          {"\n"}
          <div className={"ml-pane-head"}>{"\n"}
            <div><h2>{"Training center"}</h2>
              <p className={"ml-pane-lede"}>{"Start, cancel, restart or retry ML jobs and follow live progress. Training always uses the current draft configuration; a running job keeps the configuration snapshot it was started with."}</p></div>
            {"\n"}</div>
          {"\n"}
          <section className={"panel ml-panel"}>
            {"\n"}
            <div className={"panel-heading"}>
              {"\n"}
              <div><h2>{"Training run"}</h2></div>
              {"\n"}
              <div className={"ml-actions"} id={"mlTrainingActions"}>
                {"\n"}
                <button className={"button primary"} type={"button"} id={"mlStartTraining"} data-ml-action={"start-training"}>{"Start training"}</button>
                {"\n"}
                <button className={"button"} type={"button"} id={"mlCancelTraining"} data-ml-action={"cancel-training"} disabled>{"Cancel job"}</button>
                {"\n"}
                <button className={"button"} type={"button"} id={"mlRestartTraining"} data-ml-action={"restart-training"} disabled>{"Restart training"}</button>
                {"\n"}
                <button className={"button ghost"} type={"button"} id={"mlRetryJob"} data-ml-action={"retry-job"} hidden>{"Retry job"}</button>
                {"\n"}
              </div>
              {"\n"}
            </div>
            {"\n"}
            <div className={"ml-panel-body"} id={"mlTrainingSummary"}><div className={"ml-empty"}>{"No ML job has run yet. Start training when the configuration is valid."}</div></div>
            {"\n"}
          </section>
          {"\n"}
          <div className={"ml-grid ml-grid-2"}>
            {"\n"}
            <section className={"panel ml-panel"}>
              {"\n"}
              <div className={"panel-heading"}>
                {"\n"}
                <div><h2>{"Loss curve"}</h2></div>
                {"\n"}
                <label className={"ml-inline-field ml-fold-pick"}><span>{"Fold"}</span>
                  <select id={"mlLossFold"} aria-label={"Loss curve fold"} disabled /></label>
                {"\n"}
              </div>
              {"\n"}
              <div className={"ml-panel-body"} id={"mlLossChart"}><div className={"ml-empty"}>{"Start training to stream train and validation loss."}</div></div>
              {"\n"}
            </section>
            {"\n"}
            <section className={"panel ml-panel"}>
              {"\n"}
              <div className={"panel-heading"}>
                {"\n"}
                <div><h2>{"Recent ML jobs"}</h2></div>
                {"\n"}
                <div className={"ml-head-actions"}><button className={"button ghost"} type={"button"} id={"mlRefreshJobs"} data-ml-action={"refresh-jobs"}>{"Refresh jobs"}</button></div>
                {"\n"}
              </div>
              {"\n"}
              <div className={"ml-panel-body"} id={"mlRecentJobs"}><div className={"ml-empty"}>{"No ML jobs recorded."}</div></div>
              {"\n"}
            </section>
            {"\n"}
          </div>
          {"\n"}
          <section className={"panel ml-panel"}>
            {"\n"}
            <div className={"panel-heading"}>
              {"\n"}
              <div><h2>{"Log tail"}</h2></div>
              {"\n"}
              <span className={"panel-hint"} id={"mlTrainingLogMeta"}>{"No job selected"}</span>
              {"\n"}
            </div>
            {"\n"}
            <div className={"ml-panel-body"}><pre className={"ml-log"} id={"mlTrainingLog"} tabIndex={0} aria-label={"Training log tail"}>{"No log output yet."}</pre></div>
            {"\n"}
          </section>
          {"\n"}
        </section>
        {"\n"}
        <section className={"ml-pane"} id={"ml-pane-evaluation"} data-ml-pane={"evaluation"} role={"tabpanel"} aria-labelledby={"mlTab-evaluation"} hidden>
          {"\n"}
          <div className={"ml-pane-head"}>{"\n"}
            <div><h2>{"Out-of-sample evidence"}</h2>
              <p className={"ml-pane-lede"}>{"Inspect the locked test block, compare against training-only baselines, and review calibration and feature importance. Validation selected the checkpoint; test is reported once and should not be used for tuning."}</p></div>
            {"\n"}</div>
          {"\n"}
          <section className={"panel ml-panel ml-toolbar-panel"}>{"\n"}
            <div className={"ml-toolbar"}>
              {"\n"}
              <label className={"ml-inline-field"}><span>{"Saved model"}</span>
                <select id={"mlEvalModel"} aria-label={"Model to evaluate"} /></label>
              {"\n"}
              <button className={"button"} type={"button"} id={"mlEvalReload"} data-ml-action={"refresh-eval"}>{"Reload evaluation"}</button>
              {"\n"}
              <span className={"ml-toolbar-note"} id={"mlEvalMeta"} />
              {"\n"}
            </div>
            {"\n"}</section>
          {"\n"}
          <div id={"mlEvalContent"}><div className={"ml-empty"}>{"Select a trained model to inspect its evaluation."}</div></div>
          {"\n"}
        </section>
        {"\n"}
        <section className={"ml-pane"} id={"ml-pane-models"} data-ml-pane={"models"} role={"tabpanel"} aria-labelledby={"mlTab-models"} hidden>
          {"\n"}
          <div className={"ml-pane-head"}>
            {"\n"}
            <div><h2>{"Model library"}</h2>
              <p className={"ml-pane-lede"}>{"Every completed run is a saved artefact with weights or booster text, preprocessing, split metadata, test predictions and evaluation reports. Compare two or three models, restore their settings or retrain."}</p></div>
            {"\n"}
            <div className={"ml-actions"}><button className={"button"} type={"button"} id={"mlModelsRefresh"} data-ml-action={"refresh-models"}>{"Refresh models"}</button></div>
            {"\n"}
          </div>
          {"\n"}
          <section className={"panel ml-panel ml-toolbar-panel"}>{"\n"}
            <div className={"ml-toolbar"}>
              {"\n"}
              <label className={"ml-search"}><span className={"sr-only"}>{"Search models"}</span>
                <input id={"mlModelSearch"} type={"search"} autoComplete={"off"} placeholder={"Search name, id or architecture"} /></label>
              {"\n"}
              <label className={"ml-inline-field"}><span>{"Sort"}</span>
                <select id={"mlModelSort"} aria-label={"Sort models"}>
                  {"\n"}
                  <option value={"newest"}>{"Newest first"}</option>
                  {"\n"}
                  <option value={"name"}>{"Name A-Z"}</option>
                  {"\n"}
                  <option value={"r2"}>{"Best test R2"}</option>
                  {"\n"}
                  <option value={"mae"}>{"Lowest test MAE"}</option>
                  {"\n"}
                  <option value={"rank_ic"}>{"Highest test Rank IC"}</option>
                  {"\n"}
                </select></label>
              {"\n"}
              <span className={"ml-compare-bar"} id={"mlModelCompareBar"}>
                {"\n"}
                <span id={"mlModelCompareCount"}>{"0 selected for comparison"}</span>
                {"\n"}
                <button className={"button"} type={"button"} id={"mlModelCompareRun"} data-ml-action={"compare-run"} disabled>{"Compare selected"}</button>
                {"\n"}
                <button className={"button ghost"} type={"button"} id={"mlModelCompareClear"} data-ml-action={"compare-clear"} disabled>{"Clear"}</button>
                {"\n"}
              </span>
              {"\n"}
            </div>
            {"\n"}</section>
          {"\n"}
          <div className={"ml-alert error"} id={"mlModelsAlert"} role={"alert"} hidden />
          {"\n"}
          <div id={"mlModelCompare"} />
          {"\n"}
          <div className={"ml-model-grid"} id={"mlModelGrid"}><div className={"ml-empty"}>{"Loading models..."}</div></div>
          {"\n"}
        </section>
        {"\n"}
        <section className={"ml-pane"} id={"ml-pane-predict"} data-ml-pane={"predict"} role={"tabpanel"} aria-labelledby={"mlTab-predict"} hidden>
          {"\n"}
          <div className={"ml-pane-head"}>{"\n"}
            <div><h2>{"Score a trading session"}</h2>
              <p className={"ml-pane-lede"}>{"Run inference from a saved model on a chosen session. The saved model fixes the forecast target, decision time, horizon and adjusted price basis. Opening forecasts are diagnostic only."}</p></div>
            {"\n"}</div>
          {"\n"}
          <section className={"panel ml-panel"}>
            {"\n"}
            <div className={"panel-heading"}><div><h2>{"Model, date & universe"}</h2></div></div>
            {"\n"}
            <div className={"ml-panel-body"}>
              {"\n"}
              <div className={"ml-predict-controls"}>
                {"\n"}
                <label className={"ml-inline-field"}><span>{"Saved model"}</span>
                  <select id={"mlPredictModel"} aria-label={"Model for prediction"} /></label>
                {"\n"}
                <label className={"ml-inline-field"}><span>{"Prediction date"}</span>
                  <input id={"mlPredictDate"} type={"date"} aria-describedby={"mlPredictDateError"} /></label>
                {"\n"}
                <button className={"button ghost"} type={"button"} id={"mlPredictLatest"} data-ml-action={"predict-latest"}>{"Latest local session"}</button>
                {"\n"}
                <button className={"button ghost"} type={"button"} id={"mlPredictModelEnd"} data-ml-action={"predict-model-end"}>{"Model latest date"}</button>
                {"\n"}
                <label className={"ml-inline-field"}><span>{"Universe"}</span>
                  <select id={"mlPredictUniverse"} aria-label={"Prediction universe"} /></label>
                {"\n"}
                <button className={"button primary"} type={"button"} id={"mlPredictGenerate"} data-ml-action={"predict-generate"} disabled>{"Generate predictions"}</button>
                {"\n"}
              </div>
              {"\n"}
              <label className={"check-field"}><input type={"checkbox"} id={"mlPredictDiagnostic"} />
                {" Allow diagnostic predictions for opening snapshots, archive replay and in-sample dates"}</label>
              {"\n"}
              <p className={"ml-field-error"} id={"mlPredictDateError"} role={"alert"} hidden />
              {"\n"}
              <div className={"ml-model-info"} id={"mlPredictModelInfo"}><span className={"muted"}>{"Loading selected model..."}</span></div>
              {"\n"}
              <p className={"ml-footnote"} id={"mlPredictUniverseNote"}>{"Choosing a saved universe restricts inference to stocks this model was trained on; excluded counts are reported after generation. \"Model universe\" scores every stock the model supports."}</p>
              {"\n"}
              <div className={"ml-alert error"} id={"mlPredictError"} role={"alert"} hidden />
              {"\n"}
            </div>
            {"\n"}
          </section>
          {"\n"}
          <div id={"mlPredictResult"}><div className={"ml-empty"}>{"No prediction generated or opened yet."}</div></div>
          {"\n"}
          <section className={"panel ml-panel"}>
            {"\n"}
            <div className={"panel-heading"}>
              {"\n"}
              <div><h2>{"Prediction history"}</h2></div>
              {"\n"}
              <div className={"ml-head-actions"}><button className={"button ghost"} type={"button"} id={"mlPredictionsRefresh"} data-ml-action={"refresh-predictions"}>{"Refresh history"}</button></div>
              {"\n"}
            </div>
            {"\n"}
            <div className={"ml-panel-body"} id={"mlPredictHistory"}><div className={"ml-empty"}>{"No prediction runs saved yet."}</div></div>
            {"\n"}
          </section>
          {"\n"}
        </section>
        {"\n"}
      </div>
      {"\n"}
    </div>
    {"\n"}
  </section>
);}
