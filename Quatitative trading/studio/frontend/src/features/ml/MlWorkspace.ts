// ML workspace assembly: typed controller contracts share a single workspace state.
import {createMlBootstrapController,createMlCoverageController,createMlDraftController,createMlEvaluationView,createMlFeatureController,createMlFormController,createMlJobController,createMlModelController,createMlPredictionController,createMlPredictionView,createMlPreviewController,createMlTrainingView,renderMlAuxStatus,renderMlConfigAlerts,renderMlCoverageDetail,renderMlCoverageKpis,renderMlDataQuality,renderMlEvaluation,renderMlFields,renderMlHistory,renderMlJobs,renderMlModelCompare,renderMlModelInfo,renderMlModelSummary,renderMlModels,renderMlOptions,renderMlPlot,renderMlPredictResult,renderMlPrepared,renderMlRuntime,renderMlSplit,renderMlStatusAlert,renderMlTraining,validateMlDraft} from './MlRuntimeExports';
const mlUi={createMlBootstrapController,createMlCoverageController,createMlDraftController,createMlEvaluationView,createMlFeatureController,createMlFormController,createMlJobController,createMlModelController,createMlPredictionController,createMlPredictionView,createMlPreviewController,createMlTrainingView,renderMlAuxStatus,renderMlConfigAlerts,renderMlCoverageDetail,renderMlCoverageKpis,renderMlDataQuality,renderMlEvaluation,renderMlFields,renderMlHistory,renderMlJobs,renderMlModelCompare,renderMlModelInfo,renderMlModelSummary,renderMlModels,renderMlOptions,renderMlPlot,renderMlPredictResult,renderMlPrepared,renderMlRuntime,renderMlSplit,renderMlStatusAlert,renderMlTraining,validateMlDraft};
type UI=typeof mlUi;
type StateOf<K extends keyof UI>=UI[K] extends (deps:infer D)=>unknown?D extends {state:infer S}?S:never:never;
type MlState=StateOf<"createMlFormController"> & StateOf<"createMlFeatureController"> & StateOf<"createMlDraftController"> & StateOf<"createMlCoverageController"> & StateOf<"createMlPreviewController"> & StateOf<"createMlTrainingView"> & StateOf<"createMlJobController"> & StateOf<"createMlEvaluationView"> & StateOf<"createMlModelController"> & StateOf<"createMlPredictionView"> & StateOf<"createMlPredictionController"> & StateOf<"createMlBootstrapController"> & {availabilityKey:string};
export interface MlWorkspaceDependencies {
 api:<T>(path:string,options?:RequestInit)=>Promise<T>;
 tone:(v:unknown)=>string;
 formatNumber:(v:unknown,digits?:number)=>string;
 formatInteger:(v:unknown)=>string;
 formatPct:(v:unknown,digits?:number,signed?:boolean)=>string;
 formatDate:(v:unknown,includeTime?:boolean)=>string;
 showToast:(message:string,type?:string)=>void;
 ui?:UI;
}
export function createMlWorkspace({ api, tone, formatNumber, formatInteger, formatPct, formatDate, showToast, ui:StudioReact=mlUi }:MlWorkspaceDependencies) {
  const host = document.querySelector<HTMLElement>("#mlPage");
  if (!host) {
    return { open() {} };
  }

  const root:HTMLElement=host;
  const byId = (id:string) => root.querySelector<HTMLElement>("#" + id) || document.getElementById(id);
  const TAB_IDS = ["dataset", "features", "model", "validation", "training", "evaluation", "models", "predict"];
  const SECTION_TABS:Record<string,string> = { dataset: "dataset", features: "features", model: "model", validation: "validation" };
  const ACTIVE_STATUSES = ["queued", "running", "cancellation_requested"];
  const JOB_STATUS_LABELS:Record<string,string> = {
    queued: "Queued", running: "Running", completed: "Completed", failed: "Failed",
    cancelled: "Cancelled", cancellation_requested: "Cancelling", interrupted: "Interrupted",
  };

  const state:MlState = {
    loaded: false, booting: false, bootError: null,
    schema: null, fields: [], fieldByPath: new Map(), features: null, featureList: [], featureById: new Map(), categories: [],
    config: null, configHash: "", lastSavedHash: "", savedAt: null, clientErrors: [], serverErrors: [], serverErrorsHash: "",
    saving: false, saveError: null, saveSeq: 0, planSeq: 0, planTimer: null, saveTimer: null,
    starting: false, trainingActionError: "", splitHash: "",
    planData: { plan: null, coverage_error: null, validation: { valid: false, errors: [] } },
    lastPlan: null, lastPlanForHash: null, planHash: "", planError: null, planLoading: false,
    split: null, preparedHash: "", availability: null, prepared: null, cacheError: null,
    runtime: {}, universeOptions: [], latestSession: null, universeWarning: null,
    presets: [], presetSelected: "", models: [], predictions: [],
    tab: "dataset", advanced: { dataset: false, features: false, model: false, validation: false },
    coverageSearch: "", preview: { id: null, data: null, loading: false, error: null }, previewSeq: 0,
    jobs: [], jobsLoaded: false, activeJob: null, selectedJobId: null, job: null, jobHistory: [], jobLog: "",
    jobLogJobId: null, jobLoadError: null, jobSeq: 0, jobPollTimer: null, jobPollBusy: false, handledTerminals: new Set(),
    trainingFold: null, jobsSeq: 0,
    eval: { modelId: null, data: null, loading: false, error: null, symbol: null, seq: 0 },
    modelsUi: { search: "", sort: "newest", compare: new Set(), compareData: null, compareLoading: false, compareError: null, highlight: null },
    predict: {
      modelId: null, detail: null, detailLoading: false, detailError: null, date: "", universe: "model",
      error: null, loading: false, prediction: null, list: [], sort: { key: "rank", dir: 1 }, search: "", direction: "all",
      detailSeq: 0, historyError: "", openLoading: null,
    },
    modelActionError: "", presetHint: "", bootstrapTraining:null, availabilityKey:"",
  };

  /* -- Small utilities ----------------------------------------------------- */
  function finite(value:unknown) {
    if (value === null || value === undefined || value === "") return null;
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  function isJobActive(status:unknown) {
    return ACTIVE_STATUSES.includes(String(status || ""));
  }
  function jobStatusLabel(status:string) {
    return JOB_STATUS_LABELS[status] || String(status || "unknown");
  }
  function jobStatusClass(status:unknown) {
    return String(status || "queued").replaceAll("_", "-").replace("cancellation-requested", "running");
  }
  function fmtTime(value:unknown) {
    if (!value) return "";
    const parsed = new Date(typeof value==="number"?value:String(value));
    if (Number.isNaN(parsed.getTime())) return String(value).slice(11, 19);
    return new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }).format(parsed);
  }
  function fmtDateTime(value:unknown) {
    if (!value) return "-";
    return formatDate(value, true);
  }
  function fmtInt(value:unknown) {
    const parsed = finite(value);
    return parsed === null ? "-" : formatInteger(parsed);
  }
  function fmtNum(value:unknown, digits = 2) {
    const parsed = finite(value);
    return parsed === null ? "-" : formatNumber(parsed, digits);
  }
  function fmtRaw(value:unknown, digits = 4) {
    const parsed = finite(value);
    if (parsed === null) return "-";
    return parsed.toFixed(digits);
  }
  function fmtSigned(value:unknown, digits = 4) {
    const parsed = finite(value);
    if (parsed === null) return "-";
    return `${parsed > 0 ? "+" : ""}${parsed.toFixed(digits)}`;
  }
  function fmtPct(value:unknown, digits = 2, signed = true) {
    return formatPct(value, digits, signed);
  }
  function fmtSig(value:unknown, digits = 4) {
    const parsed = finite(value);
    if (parsed === null) return "-";
    if (parsed === 0) return "0";
    const abs = Math.abs(parsed);
    if (abs >= 10000) return `${(parsed / 1000).toFixed(1)}k`;
    if (abs >= 100) return parsed.toFixed(1);
    if (abs >= 10) return parsed.toFixed(2);
    if (abs >= 1) return parsed.toFixed(3);
    if (abs >= 0.01) return parsed.toFixed(4);
    return parsed.toPrecision(digits);
  }
  function fmtDuration(seconds:unknown) {
    const parsed = finite(seconds);
    if (parsed === null) return "-";
    if (parsed < 60) return `${parsed.toFixed(1)} s`;
    const total = Math.round(parsed);
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const secs = total % 60;
    if (hours > 0) return `${hours}h ${String(minutes).padStart(2, "0")}m`;
    return `${minutes}m ${String(secs).padStart(2, "0")}s`;
  }
  function fmtEta(seconds:unknown) {
    const parsed = finite(seconds);
    if (parsed === null) return "-";
    const total = Math.max(0, Math.ceil(parsed));
    if (total < 60) return `${total} s`;
    const minutes = Math.floor(total / 60);
    const secs = total % 60;
    if (minutes < 60) return `${minutes}m ${String(secs).padStart(2, "0")}s`;
    return `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, "0")}m`;
  }
  function fmtIsoDate(value:unknown) {
    return value ? String(value).slice(0, 10) : "-";
  }
  function shortId(value:unknown, head = 10, tail = 4) {
    const text = String(value || "");
    if (text.length <= head + tail + 1) return text;
    return `${text.slice(0, head)}...${text.slice(-tail)}`;
  }
  function metricText(name:string, value:unknown, kind:string) {
    const parsed = finite(value);
    if (parsed === null) return "-";
    if (kind === "pct") return `${(parsed * 100).toFixed(2)}%`;
    if (kind === "acc") return `${(parsed * 100).toFixed(1)}%`;
    if (kind === "r2") return parsed.toFixed(3);
    if (kind === "corr") return parsed.toFixed(4);
    if (kind === "n") return fmtInt(parsed);
    return fmtSig(parsed);
  }
  function emitToast(message:string, type = "") {
    try { showToast(message, type); } catch { /* toast is optional for embedded use */ }
  }
  const FIELD_TITLES = {
    mae: "Mean absolute return error", rmse: "Root mean squared return error",
    r2: "R2 against the test mean", directional_accuracy: "Share of test rows with matching return sign",
    ic: "Mean daily cross-sectional Pearson IC", rank_ic: "Mean daily cross-sectional Spearman Rank IC",
    rank_icir: "Rank IC information ratio", ic_positive_share: "Share of test days with positive IC",
    n: "Test observations",
  };
  /* -- Request helpers ----------------------------------------------------- */
  function postJson<T>(path:string, body:unknown = {}, signal?:AbortSignal):Promise<T> {
    return api<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
  }
  function postEmpty<T>(path:string):Promise<T> {
    return api<T>(path, { method: "POST" });
  }
  /* -- Client-side validation - mirrors studio/ml/schema.validate_config ---- */
  function validateClient(config:unknown) { return StudioReact.validateMlDraft(config,state.featureById); }

  const {activeErrors,hasFreshServerValidation,editDraftField,showIfOk,renderSectionFields,renderAllForms,syncFormFromConfig,applyFieldVisibility,renderAdvancedLabels,renderErrors,isDirty,renderSaveState,renderPresetHint,setPresetHint,planIsCurrent,actionBlockReason,canStart,syncActionButtons,renderValidationRatioHint,renderRuntimeNote,renderModelSummary}=StudioReact.createMlFormController({
    state,ui:StudioReact,root,byId,onConfigEdited:()=>onConfigEdited(),renderFeaturePeriods:()=>renderFeaturePeriods(),refreshFeatureSummary:()=>refreshFeatureSummary(),jumpToError,fmtTime,fmtInt,fmtSig,isJobActive,updatePredictGenerateButton:()=>updatePredictGenerateButton(),dimsText:()=>dimsText(),
  });

  /* -- Feature / dimension helpers ----------------------------------------- */
  const {selectedFeatureIds,channelInfo,dimsText,worstSourceState,sourceForFeature,featureSourceState,availabilityForSelected,featureCategoryState,syncFeatureCheckboxes,renderFeatureRegistry,refreshFeatureSummary,selectedFeatureNamesSummary,renderFeaturePeriods,applyFeatureSelection,setAllFeatures,setCategoryFeatures,setDefaultFeatures,toggleFeature,handlePeriodEdit,clearPeriodOverride}=StudioReact.createMlFeatureController({
    state,byId,formatInteger,fmtInt,activeErrors,onConfigEdited:()=>onConfigEdited(),emitToast,
  });

  /* -- Field rendering ----------------------------------------------------- */
  const {clearPlanTimer,clearSaveTimer,schedulePlan,scheduleSave,onConfigEdited,runPlan,refreshCoverage,saveDraft} = StudioReact.createMlDraftController({
    state,postJson,api,validateClient,setPrepared:response=>setPrepared(response),syncActionButtons,applyFieldVisibility,updateDerivedPanels,
    renderPrepared:()=>renderPrepared(),renderDatasetSplit:()=>renderDatasetSplit(),renderErrors,renderSaveState,renderPlanDependent,ensurePreviewForCurrentDataset:()=>ensurePreviewForCurrentDataset(),applyBootstrapMeta:(boot,update)=>applyBootstrapMeta(boot,update),emitToast,
  });
  function updateDerivedPanels() {
    refreshFeatureSummary();
    renderModelSummary();
    renderRuntimeNote();
    renderValidationRatioHint();
    // Split preview and runtime warnings depend on current parameters.
    if (state.tab === "validation") renderValidationSplit();
  }

  /* -- Features pane ------------------------------------------------------- */
  /* -- Coverage pane ------------------------------------------------------- */
  const {coveragePlan,renderCoverage,renderCoverageTables,renderAuxStatus,currentSplit,splitView,renderSplit,renderValidationSplit,renderDatasetSplit,renderPrepared,renderDataQuality}=StudioReact.createMlCoverageController({
    state,ui:StudioReact,byId,fmtInt,fmtPct,fmtDateTime,fmtIsoDate,shortId,activeErrors,previewDatasetId:()=>previewDatasetId(),
  });

  /* -- Prepared-sample preview (lazy) -------------------------------------- */
  const {setPrepared,previewDatasetId,ensurePreviewForCurrentDataset,ensureDatasetPreview,renderPreview}=StudioReact.createMlPreviewController({
    state,byId,api,shortId,fmtInt,fmtNum,fmtPct,fmtSig,
  });

  /* -- Validation helpers & runtime/model summary -------------------------- */
  /* -- SVG chart primitives ------------------------------------------------ */

  /* -- Training center: rendering ------------------------------------------ */
  const {isVisible,jobKindLabel,jobArchitecture,progressInfo,renderRecentJobs,renderTrainingSummary,renderLossPanel,renderLog,renderTraining}=StudioReact.createMlTrainingView({
    state,ui:StudioReact,byId,root,isJobActive,jobStatusClass,jobStatusLabel,fmtInt,fmtDateTime,fmtSig,fmtDuration,fmtEta,fmtPct,shortId,handleAction,goToTab,attachJob:id=>void attachJob(id),syncActionButtons,
  });

  const {fetchJobLog,setTrainingActionError,stopJobPolling,scheduleJobPoll,resumePolling,syncJobToList,attachJob,pollSelectedJob,handleJobTerminal,refreshJobs,startTraining,startDataJob,cancelSelectedJob,retrySelectedJob}=StudioReact.createMlJobController({
    state,api,postJson,postEmpty,isVisible,isJobActive,canStart,actionBlockReason,renderLog,renderTrainingSummary,renderTraining,syncActionButtons,renderRecentJobs,
    refreshMeta:()=>refreshMeta(),ensureDatasetPreview,ensureEvaluation:force=>ensureEvaluation(force),preparePredictTab:()=>preparePredictTab(),setTab,emitToast,jobKindLabel,
  });

  /* -- Evaluation ---------------------------------------------------------- */
  const {renderEvalToolbar,evalUniqueSymbols,renderEvalStockChart,renderEval,archLabel,setModelsAlert,updateCompareBar,sortedModels,modelCardView,renderModelsList,clearModelCompare,toggleModelCompare,renderCompare}=StudioReact.createMlEvaluationView({
    state,ui:StudioReact,byId,fmtInt,fmtNum,fmtPct,fmtRaw,fmtSigned,fmtSig,fmtDateTime,fmtDuration,fmtIsoDate,shortId,metricText,handleAction,goToTab,handleModelAction:(action,id)=>void handleModelAction(action,id),emitToast,fieldTitles:FIELD_TITLES,
  });
  const {ensureEvaluation,loadEvaluation,runModelCompare,refreshModelsList,applyModelList,handleModelAction}=StudioReact.createMlModelController({
    state,api,postJson,postEmpty,renderEvalToolbar,renderEval,renderCompare,updateCompareBar,renderModelsList,setModelsAlert,syncPredictModelOptions:()=>syncPredictModelOptions(),
    updatePredictModelInfo:()=>updatePredictModelInfo(),updatePredictDateUI:()=>updatePredictDateUI(),updatePredictGenerateButton:()=>updatePredictGenerateButton(),setTab,emitToast,adoptServerConfig:(config,options)=>adoptServerConfig(config,options),refreshJobs,renderTraining,syncActionButtons,attachJob,preparePredictTab:()=>preparePredictTab(),
  });

  /* -- Prediction desk ----------------------------------------------------- */
  const {syncPredictModelOptions,renderPredictUniverseOptions,updatePredictUniverseNote,promptForModel,updatePredictGenerateButton,updatePredictDateUI,updatePredictModelInfo,predictionUniverseLabel,renderPredictHistory,renderPredictError,predictionSortValue,filteredPredictionRows,predictionTableView,renderPredictResult,useQuickPredictDate}=StudioReact.createMlPredictionView({
    state,ui:StudioReact,byId,predictDateContext:()=>predictDateContext(),validatePredictDate:(date,ctx)=>validatePredictDate(date,ctx),openPrediction:id=>void openPrediction(id),handleAction,archLabel,fmtDateTime,fmtInt,fmtNum,fmtPct,formatInteger,tone,emitToast,
  });
  const {predictDateContext,validatePredictDate,loadPredictDetail,preparePredictTab,refreshPredictions,generatePrediction,openPrediction}=StudioReact.createMlPredictionController({
    state,byId,api,postJson,updatePredictModelInfo,updatePredictDateUI,promptForModel,renderPredictError,updatePredictGenerateButton,renderPredictResult,
    renderPredictHistory,syncPredictModelOptions,renderPredictUniverseOptions,emitToast,fmtInt,
  });

  /* -- Presets, reset and saved-config adoption ----------------------------- */
  /* -- Plan-dependent rendering, tabs and navigation ----------------------- */
  function renderPlanDependent() {
    renderCoverage();
    renderPrepared();
    renderDatasetSplit();
    renderValidationSplit();
    renderDataQuality();
    renderAuxStatus();
    renderRuntimeNote();
    renderModelSummary();
    renderValidationRatioHint();
    const availabilityKey = JSON.stringify(state.availability?.sources || {}) + JSON.stringify([state.availability?.daily?.state, state.availability?.fundamentals?.state]);
    if (state.availabilityKey !== availabilityKey) {
      state.availabilityKey = availabilityKey;
      renderFeatureRegistry();
    } else {
      refreshFeatureSummary();
    }
    renderErrors();
    renderSaveState();
    syncActionButtons();
    ensurePreviewForCurrentDataset();
  }
  async function openEvaluationForLastModel() {
    const id = state.job?.model_id || state.job?.result?.model_id || state.models[0]?.model_id || null;
    if (!id || !state.models.some((model) => model.model_id === id)) {
      emitToast("That model is not in the model library. It may have been deleted.", "error");
      return;
    }
    state.eval.modelId = id;
    state.eval.data = null;
    state.eval.error = null;
    state.eval.symbol = null;
    state.modelsUi.highlight = id;
    setTab("evaluation");
  }
  function openModelsForLastModel() {
    const id = state.job?.model_id || state.job?.result?.model_id || state.models[0]?.model_id || null;
    if (id && state.models.some((model) => model.model_id === id)) state.modelsUi.highlight = id;
    setTab("models");
    renderModelsList();
    if (id) {
      window.setTimeout(() => {
        const card = [...root.querySelectorAll("[data-ml-model-card]")].find((node) => node.getAttribute("data-ml-model-card") === id);
        if (card && typeof card.scrollIntoView === "function") card.scrollIntoView({ block: "center", behavior: "auto" });
      }, 30);
    }
  }
  function applySplitPreset(train:number, val:number, test:number) {
    if(!state.config||!state.config.validation)return;
    state.config.validation.train_ratio = train;
    state.config.validation.val_ratio = val;
    state.config.validation.test_ratio = test;
    syncFormFromConfig();
    onConfigEdited();
  }
  async function onTabShown(tab:string, { reopen = false } = {}) {
    if (!state.loaded) return;
    switch (tab) {
      case "dataset":
        ensurePreviewForCurrentDataset();
        break;
      case "features":
        refreshFeatureSummary();
        break;
      case "model":
        renderRuntimeNote();
        renderModelSummary();
        break;
      case "validation":
        renderValidationSplit();
        break;
      case "training":
        renderTraining();
        resumePolling();
        if (reopen || !state.jobsLoaded) void refreshJobs({ silent: true, attachActive: true });
        break;
      case "evaluation":
        ensureEvaluation();
        break;
      case "models":
        renderModelsList();
        renderCompare();
        if (reopen) void refreshModelsList();
        break;
      case "predict":
        await preparePredictTab();
        void refreshPredictions({ silent: true });
        if (reopen) void refreshModelsList();
        break;
      default:
        break;
    }
  }
  function setTab(tab:string|null) {
    if (!tab || !TAB_IDS.includes(tab)) tab = "dataset";
    state.tab = tab;
    root.querySelectorAll("[data-ml-tab]").forEach((button) => {
      const on = button.getAttribute("data-ml-tab") === tab;
      button.classList.toggle("is-active", on);
      button.setAttribute("aria-selected", String(on));
    });
    root.querySelectorAll<HTMLElement>("[data-ml-pane]").forEach((pane) => {
      const on = pane.getAttribute("data-ml-pane") === tab;
      pane.classList.toggle("is-active", on);
      pane.hidden = !on;
    });
    void onTabShown(tab);
  }
  function jumpToError(path:string) {
    const text = String(path || "");
    const section = text.split(".")[0];
    if (!SECTION_TABS[section]) return;
    if (state.tab !== section) setTab(section);
    const field = state.fieldByPath.get(text);
    if (field && !field.basic && !state.advanced[section]) {
      state.advanced[section] = true;
      applyFieldVisibility();
    }
    if (text.startsWith("features.periods.")) {
      const parts = text.split(".");
      const fid = parts[2];
      const param = parts[3];
      const row = [...root.querySelectorAll("[data-ml-period-row]")].find((node) => node.getAttribute("data-ml-period-row") === fid);
      const input = row ? [...row.querySelectorAll<HTMLElement>("[data-ml-period]")].find((node) => node.getAttribute("data-ml-period") === fid && (!param || node.getAttribute("data-ml-period-name") === param)) : null;
      if (row) row.scrollIntoView({ block: "center", behavior: "auto" });
      if (input) input.focus({ preventScroll: true });
      return;
    }
    if (text === "features.selected") {
      const panel = root.querySelector(".ml-feature-summary-panel");
      if (panel) panel.scrollIntoView({ block: "center", behavior: "auto" });
      return;
    }
    const node = [...root.querySelectorAll<HTMLElement>("[data-ml-field-wrap]")].find((item) => item.getAttribute("data-ml-field-wrap") === text);
    if (!node) return;
    node.hidden = false;
    node.scrollIntoView({ block: "center", behavior: "auto" });
    const focusable = node.querySelector<HTMLElement>("input:not([readonly]):not([type=checkbox]), select, textarea, input[type=checkbox]");
    if (focusable) focusable.focus({ preventScroll: true });
  }
  function goToTab(tab:string|null) {
    if (!tab || !TAB_IDS.includes(tab)) return;
    setTab(tab);
  }

  /* -- Bootstrap and metadata refresh -------------------------------------- */
  const {renderPresets,adoptServerConfig,loadPreset,savePreset,deletePreset,resetDefaults,applyBootstrap,applyBootstrapMeta,refreshMeta,bootWorkspace,open}=StudioReact.createMlBootstrapController({
    state,ui:StudioReact,byId,api,postJson,validateClient,runPlan,setPrepared,isJobActive,emitToast,clearPlanTimer,clearSaveTimer,syncFormFromConfig,applyFieldVisibility,renderFeatureRegistry,renderFeaturePeriods,renderRuntimeNote,renderModelSummary,
    renderValidationRatioHint,renderPlanDependent,renderSaveState,setPresetHint,renderAllForms,renderPresetHint,renderPredictUniverseOptions,syncPredictModelOptions,renderModelsList,renderCompare,renderEvalToolbar,renderPredictHistory,updatePredictModelInfo,
    updatePredictDateUI,renderTraining,setTab,renderErrors,syncActionButtons,attachJob,refreshJobs,applyModelList,renderPrepared,renderDatasetSplit,renderDataQuality,renderAuxStatus,refreshFeatureSummary,preparePredictTab,resumePolling,onTabShown,handleAction,
  });

  /* -- Action dispatch ----------------------------------------------------- */
  async function handleAction(action:string|null, element:HTMLElement|null) {
    switch (action) {
      case "reload-bootstrap":
        await bootWorkspace();
        break;
      case "save-draft":
        await saveDraft({ manual: true });
        break;
      case "refresh-coverage":
        await refreshCoverage();
        break;
      case "sync-data":
        await startDataJob("sync");
        break;
      case "prepare-dataset":
        await startDataJob("prepare");
        break;
      case "refresh-preview":
        await ensureDatasetPreview(true);
        break;
      case "start-training":
        await startTraining();
        break;
      case "restart-training":
        await startTraining({ restart: true });
        break;
      case "cancel-training":
        await cancelSelectedJob();
        break;
      case "retry-job":
        await retrySelectedJob();
        break;
      case "refresh-jobs":
        await refreshJobs({});
        break;
      case "open-eval":
        await openEvaluationForLastModel();
        break;
      case "open-model":
        openModelsForLastModel();
        break;
      case "refresh-eval":
        if (!state.models.length) await refreshModelsList();
        ensureEvaluation(true);
        break;
      case "refresh-models":
        await refreshModelsList({ toast: true });
        break;
      case "compare-run":
        await runModelCompare();
        break;
      case "compare-clear":
        clearModelCompare();
        break;
      case "feature-all":
        setAllFeatures(true);
        break;
      case "feature-none":
        setAllFeatures(false);
        break;
      case "feature-defaults":
        setDefaultFeatures();
        break;
      case "split-70-15-15":
        applySplitPreset(0.7, 0.15, 0.15);
        break;
      case "split-60-20-20":
        applySplitPreset(0.6, 0.2, 0.2);
        break;
      case "split-80-10-10":
        applySplitPreset(0.8, 0.1, 0.1);
        break;
      case "preset-load":
        await loadPreset();
        break;
      case "preset-save":
        await savePreset();
        break;
      case "preset-delete":
        await deletePreset();
        break;
      case "reset-defaults":
        await resetDefaults();
        break;
      case "predict-generate":
        await generatePrediction();
        break;
      case "predict-latest":
        useQuickPredictDate("latest");
        break;
      case "predict-model-end":
        useQuickPredictDate("model");
        break;
      case "predict-reload-model":
        await loadPredictDetail(state.predict.modelId, { force: true });
        break;
      case "refresh-predictions":
        await refreshPredictions({ toast: true });
        break;
      default:
        break;
    }
    if (element && element.blur && action !== "predict-generate") {
      // Keep focus predictable for mouse users after actions that change tabs.
      if (["refresh-coverage", "preset-load", "reset-defaults"].includes(action||"")) element.blur();
    }
  }

  /* -- Event wiring -------------------------------------------------------- */
  function bindEvents() {
    root.addEventListener("click", (event) => {
      const target = event.target instanceof Element ? event.target : null;
      if (!target) return;
      const tab = target.closest<HTMLElement>("[data-ml-tab]");
      if (tab) { setTab(tab.getAttribute("data-ml-tab")); return; }
      const advanced = target.closest("[data-ml-advanced]");
      if (advanced) {
        const section = advanced.getAttribute("data-ml-advanced")||"";
        state.advanced[section] = !state.advanced[section];
        applyFieldVisibility();
        return;
      }
      const goto = target.closest("[data-ml-goto]");
      if (goto) { goToTab(goto.getAttribute("data-ml-goto")); return; }
      const actionElement = target.closest<HTMLButtonElement>("[data-ml-action]");
      if (actionElement) {
        if (actionElement.disabled) return;
        void handleAction(actionElement.getAttribute("data-ml-action"), actionElement);
      }
    });
    root.addEventListener("input", (event) => {
      const target = event.target instanceof HTMLInputElement ? event.target : null;
      if (!target) return;
      if (target.id === "mlCoverageSearch") { state.coverageSearch = target.value || ""; renderCoverageTables(); return; }
      if (target.id === "mlModelSearch") { state.modelsUi.search = target.value || ""; renderModelsList(); return; }
      if (target.id === "mlPredictDate") { state.predict.date = target.value || ""; updatePredictDateUI(); return; }
    });
    root.addEventListener("change", (event) => {
      const target = event.target instanceof HTMLInputElement || event.target instanceof HTMLSelectElement ? event.target : null;
      if (!target) return;
      if (target.id === "mlPredictDiagnostic") { updatePredictGenerateButton(); return; }
      if (target.id === "mlPresetSelect") { state.presetSelected = target.value; renderPresets(); setPresetHint(""); return; }
      if (target.id === "mlEvalModel") {
        state.eval.modelId = target.value;
        state.eval.data = null;
        state.eval.error = null;
        state.eval.symbol = null;
        void loadEvaluation(target.value);
        return;
      }
      if (target.id === "mlModelSort") { state.modelsUi.sort = target.value; renderModelsList(); return; }
      if (target.id === "mlLossFold") {
        const fold = Number(target.value);
        state.trainingFold = Number.isFinite(fold) ? fold : null;
        renderLossPanel();
        return;
      }
      if (target.id === "mlPredictModel") {
        state.predict.modelId = target.value;
        state.predict.openingText = "";
        state.predict.detail = null;
        state.predict.detailError = null;
        state.predict.date = "";
        state.predict.error = null;
        renderPredictError();
        void loadPredictDetail(target.value);
        return;
      }
      if (target.id === "mlPredictUniverse") {
        state.predict.universe = target.value;
        updatePredictUniverseNote();
        updatePredictModelInfo();
        return;
      }
      if (target.id === "mlPredictDate") { state.predict.date = target.value || ""; updatePredictDateUI(); return; }
    });
    root.addEventListener("keydown", (event) => {
      const target = event.target instanceof Element ? event.target : null;
      if (!target) return;
      const tab = target.closest<HTMLElement>("[data-ml-tab]");
      if (tab && ["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
        const buttons = [...root.querySelectorAll<HTMLElement>("[data-ml-tab]")];
        const index = buttons.indexOf(tab);
        let next = index;
        if (event.key === "ArrowLeft") next = (index - 1 + buttons.length) % buttons.length;
        else if (event.key === "ArrowRight") next = (index + 1) % buttons.length;
        else if (event.key === "Home") next = 0;
        else if (event.key === "End") next = buttons.length - 1;
        event.preventDefault();
        buttons[next].focus();
        setTab(buttons[next].getAttribute("data-ml-tab"));
        return;
      }
      if (event.key === "Enter" && target.matches("#mlPresetName, #mlPresetDesc")) {
        event.preventDefault();
        void savePreset();
      }
    });
  }

  bindEvents();
  renderSaveState();

  return {
    open,
    refresh: () => (state.loaded ? refreshMeta() : bootWorkspace()),
  };
}
