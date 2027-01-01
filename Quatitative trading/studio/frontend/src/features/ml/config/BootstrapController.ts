import type {ValidationIssue} from './validateDraft';
import type {PreparedResponse} from '../dataset/PreviewController';
interface Preset{id:string;name:string;description?:string;builtin?:boolean}
interface Validation{valid?:boolean;errors?:ValidationIssue[]}
interface PresetResponse{presets?:Preset[];preset?:Preset;config?:unknown;updated_at?:string;validation?:Validation}
interface Field{path:string;[key:string]:unknown}
interface Feature{ id:string;[key:string]:unknown}
interface FeatureRegistry{features?:Feature[];categories?:unknown[];default_selected?:string[]}
interface Schema{fields?:Field[];features?:FeatureRegistry}
interface Job{job_id:string;status:string;[key:string]:unknown}
interface Model{model_id:string;[key:string]:unknown}
interface Prepared{matches_current?:boolean;split?:unknown;[key:string]:unknown}
export interface Bootstrap extends PreparedResponse{config?:unknown;config_updated_at?:string;schema?:Schema;runtime?:unknown;universe_options?:unknown[];latest_session?:string;universe_warning?:string|null;presets?:Preset[];models?:Model[];predictions?:unknown[];availability?:unknown;validation?:Validation;coverage?:{plan?:unknown;error?:string};jobs?:{active?:Job;training?:Job};prepared?:Prepared & NonNullable<PreparedResponse["prepared"]>}
interface State{boot?:Bootstrap;schema:Schema|null;fields:Field[];fieldByPath:Map<string,Field>;features:FeatureRegistry|null;featureList:Feature[];featureById:Map<string,Feature>;categories:unknown[];runtime:unknown;universeOptions:unknown[];latestSession:string|null;universeWarning:string|null;presets:Preset[];presetSelected:string;models:Model[];predictions:unknown[];availability:unknown;config:unknown;configHash:string;lastSavedHash:string;savedAt:string|null;clientErrors:ValidationIssue[];serverErrors:ValidationIssue[];serverErrorsHash:string;planData:{plan:unknown;coverage_error:string|null;validation:Validation};planHash:string;planError:string|null;planLoading:boolean;lastPlan:unknown;lastPlanForHash:string|null;prepared:Prepared|null;split:unknown;splitHash:string;saveError:string|null;planTimer:unknown;planSeq:number;activeJob:Job|null;bootstrapTraining:Job|null;job:Job|null;selectedJobId:string|null;jobHistory:unknown[];jobLog:string;jobLogJobId:string|null;jobs:Job[];jobsLoaded:boolean;eval:{modelId:string|null;data:unknown;error:unknown;symbol:string|null};modelsUi:{compare:Set<string>;compareData:unknown;highlight:string|null};predict:{list:unknown[];modelId:string|null;detail:unknown;detailError:unknown;date:string;prediction:unknown;universe:string;error:unknown};loaded:boolean;bootError:string|null;booting:boolean;tab:string}
type Callback=()=>unknown;
type UI=Pick<typeof import('../../../index'),'renderMlOptions'|'renderMlStatusAlert'>;
interface Dependencies{state:State;ui:UI;byId:(id:string)=>HTMLElement|null;api:<T>(path:string,options?:RequestInit)=>Promise<T>;postJson:<T>(path:string,body:unknown)=>Promise<T>;validateClient:(config:unknown)=>ValidationIssue[];runPlan:()=>Promise<unknown>;setPrepared:(response:Bootstrap)=>void;isJobActive:(status:string)=>boolean;emitToast:(message:string,type?:string)=>void;clearPlanTimer:Callback;clearSaveTimer:Callback;syncFormFromConfig:Callback;applyFieldVisibility:Callback;renderFeatureRegistry:Callback;renderFeaturePeriods:Callback;renderRuntimeNote:Callback;renderModelSummary:Callback;renderValidationRatioHint:Callback;renderPlanDependent:Callback;renderSaveState:Callback;setPresetHint:(message:string)=>void;renderAllForms:Callback;renderPresetHint:Callback;renderPredictUniverseOptions:Callback;syncPredictModelOptions:Callback;renderModelsList:Callback;renderCompare:Callback;renderEvalToolbar:Callback;renderPredictHistory:Callback;updatePredictModelInfo:Callback;updatePredictDateUI:Callback;renderTraining:Callback;setTab:(tab:string)=>unknown;renderErrors:Callback;syncActionButtons:Callback;attachJob:(id:string,options:{knownJob:Job})=>unknown;refreshJobs:(options:{silent:boolean;attachActive:boolean})=>unknown;applyModelList:(models:Model[])=>unknown;renderPrepared:Callback;renderDatasetSplit:Callback;renderDataQuality:Callback;renderAuxStatus:Callback;refreshFeatureSummary:Callback;preparePredictTab:Callback;resumePolling:Callback;onTabShown:(tab:string,options:{reopen:boolean})=>unknown;handleAction:(action:string,element:HTMLElement|null)=>unknown}
function clone<T>(value:T):T{return value===undefined?value:JSON.parse(JSON.stringify(value)) as T}
function errText(error:unknown){return error instanceof Error?error.message:String(error||"Request failed")}
export function createMlBootstrapController({state,ui,byId,api,postJson,validateClient,runPlan,setPrepared,isJobActive,emitToast,clearPlanTimer,clearSaveTimer,syncFormFromConfig,applyFieldVisibility,renderFeatureRegistry,renderFeaturePeriods,renderRuntimeNote,renderModelSummary,renderValidationRatioHint,renderPlanDependent,renderSaveState,setPresetHint,renderAllForms,renderPresetHint,renderPredictUniverseOptions,syncPredictModelOptions,renderModelsList,renderCompare,renderEvalToolbar,renderPredictHistory,updatePredictModelInfo,updatePredictDateUI,renderTraining,setTab,renderErrors,syncActionButtons,attachJob,refreshJobs,applyModelList,renderPrepared,renderDatasetSplit,renderDataQuality,renderAuxStatus,refreshFeatureSummary,preparePredictTab,resumePolling,onTabShown,handleAction}:Dependencies){
  function renderPresets() {
    const select = byId("mlPresetSelect") as HTMLSelectElement|null;
    if (!select) return;
    const presets = state.presets || [];
    if (!presets.length) {
      select.disabled = true;
      ui.renderMlOptions(select,[{value:"",label:"No presets available"}],"");
    } else {
      select.disabled = false;
      if (!presets.some((preset) => preset.id === state.presetSelected)) state.presetSelected = presets[0].id;
      ui.renderMlOptions(select,presets.map((preset) => ({value:preset.id,label:`${preset.name}${preset.builtin ? " | built-in" : " | saved"}`})),state.presetSelected);
      select.value = state.presetSelected;
    }
    const selected = presets.find((preset) => preset.id === state.presetSelected) || null;
    const description = byId("mlPresetDescription");
    if (description) description.textContent = selected ? (selected.description || "") : "";
    const del = byId("mlPresetDelete") as HTMLButtonElement|null;
    if (del) {
      del.disabled = !selected || Boolean(selected.builtin);
      del.title = selected?.builtin ? "Built-in presets cannot be deleted." : selected ? "Delete this user preset." : "";
    }
  }
  async function adoptServerConfig(config:unknown, { saved = true, savedAt = null, validation = null }:{saved?:boolean;savedAt?:string|null;validation?:Validation|null} = {}) {
    clearPlanTimer();
    clearSaveTimer();
    state.config = clone(config);
    state.configHash = JSON.stringify(state.config);
    state.clientErrors = validateClient(state.config);
    if (saved) state.lastSavedHash = state.configHash;
    state.savedAt = savedAt || state.savedAt || new Date().toISOString();
    state.saveError = null;
    state.serverErrors = Array.isArray(validation?.errors) ? validation.errors : [];
    state.serverErrorsHash = state.configHash;
    state.planData = { plan: null, coverage_error: null, validation: validation || { valid: true, errors: [] } };
    state.planHash = "";
    state.planError = null;
    state.planLoading = true;
    state.split = null;
    state.splitHash = "";
    setPrepared({});
    syncFormFromConfig();
    applyFieldVisibility();
    renderFeatureRegistry();
    renderFeaturePeriods();
    renderRuntimeNote();
    renderModelSummary();
    renderValidationRatioHint();
    renderPlanDependent();
    renderSaveState();
    await runPlan();
  }
  async function loadPreset() {
    const preset = (state.presets || []).find((item) => item.id === state.presetSelected);
    if (!preset) { setPresetHint("Select a preset to load."); return; }
    try {
      const data = await postJson<PresetResponse>("/api/ml/presets/apply", { id: preset.id });
      if (!data.config) throw new Error("The server did not return the preset configuration.");
      await adoptServerConfig(data.config, { saved: true, savedAt: data.updated_at, validation: data.validation });
      state.presetSelected = data.preset?.id || preset.id;
      renderPresets();
      setPresetHint(`Loaded preset ${data.preset?.name || preset.name}. Its settings are now the saved draft.`);
      emitToast(`Preset ${data.preset?.name || preset.name} loaded.`);
    } catch (error) {
      setPresetHint(`Could not load preset: ${errText(error)}`);
      emitToast(`Could not load preset: ${errText(error)}`, "error");
    }
  }
  async function savePreset() {
    const nameInput = byId("mlPresetName") as HTMLInputElement|null;
    const descInput = byId("mlPresetDesc") as HTMLInputElement|null;
    const name = (nameInput?.value || "").trim();
    const description = (descInput?.value || "").trim();
    if (name.length < 1 || name.length > 60) {
      setPresetHint("Enter a preset name between 1 and 60 characters.");
      if (nameInput) nameInput.focus();
      return;
    }
    const errors = validateClient(state.config);
    if (errors.length) {
      setPresetHint(`Cannot save an invalid configuration as a preset: ${errors[0].message}`);
      emitToast("Fix the configuration issues before saving a preset.", "error");
      return;
    }
    try {
      const data = await postJson<PresetResponse>("/api/ml/presets", { name, config: clone(state.config), description: description.slice(0, 200) });
      state.presets = Array.isArray(data.presets) ? data.presets : state.presets;
      state.presetSelected = data.preset?.id || state.presetSelected;
      renderPresets();
      if (nameInput) nameInput.value = "";
      if (descInput) descInput.value = "";
      setPresetHint(`Saved preset ${data.preset?.name || name} (${state.presets.length} presets available).`);
      emitToast("Configuration saved as a preset.", "success");
    } catch (error) {
      setPresetHint(`Could not save preset: ${errText(error)}`);
      emitToast(`Could not save preset: ${errText(error)}`, "error");
    }
  }
  async function deletePreset() {
    const preset = (state.presets || []).find((item) => item.id === state.presetSelected);
    if (!preset) return;
    if (preset.builtin) {
      setPresetHint("Built-in presets cannot be deleted.");
      return;
    }
    try {
      const data = await postJson<PresetResponse>("/api/ml/presets/delete", { id: preset.id });
      state.presets = Array.isArray(data.presets) ? data.presets : state.presets.filter((item) => item.id !== preset.id);
      state.presetSelected = state.presets[0]?.id || "";
      renderPresets();
      setPresetHint(`Deleted user preset ${preset.name}.`);
      emitToast(`Preset ${preset.name} deleted.`);
    } catch (error) {
      setPresetHint(`Could not delete preset: ${errText(error)}`);
      emitToast(`Could not delete preset: ${errText(error)}`, "error");
    }
  }
  async function resetDefaults() {
    try {
      const data = await postJson<PresetResponse>("/api/ml/config/reset", {});
      if (!data.config) throw new Error("The server did not return default settings.");
      await adoptServerConfig(data.config, { saved: true, savedAt: data.updated_at, validation: data.validation });
      setPresetHint("Draft reset to built-in defaults and saved.");
      emitToast("Configuration reset to defaults.");
    } catch (error) {
      setPresetHint(`Could not reset defaults: ${errText(error)}`);
      emitToast(`Could not reset defaults: ${errText(error)}`, "error");
    }
  }

  function applyBootstrap(boot:Bootstrap) {
    state.boot = boot;
    state.schema = boot.schema || {};
    state.fields = Array.isArray(state.schema.fields) ? state.schema.fields : [];
    state.fieldByPath = new Map(state.fields.map((field) => [field.path, field]));
    state.features = state.schema.features || { categories: [], features: [], default_selected: [] };
    state.featureList = Array.isArray(state.features.features) ? state.features.features : [];
    state.featureById = new Map(state.featureList.map((spec) => [spec.id, spec]));
    state.categories = Array.isArray(state.features.categories) ? state.features.categories : [];
    state.runtime = boot.runtime || {};
    state.universeOptions = Array.isArray(boot.universe_options) ? boot.universe_options : [];
    state.latestSession = boot.latest_session || null;
    state.universeWarning = boot.universe_warning || null;
    state.presets = Array.isArray(boot.presets) ? boot.presets : [];
    state.presetSelected = state.presets[0]?.id || "";
    state.models = Array.isArray(boot.models) ? boot.models : [];
    state.predictions = Array.isArray(boot.predictions) ? boot.predictions : [];
    state.predict.list = state.predictions;
    state.availability = boot.availability || null;
    state.config = clone(boot.config);
    state.configHash = JSON.stringify(state.config);
    state.lastSavedHash = state.configHash;
    state.savedAt = boot.config_updated_at || null;
    state.clientErrors = validateClient(state.config);
    state.serverErrors = Array.isArray(boot.validation?.errors) ? boot.validation.errors : [];
    state.serverErrorsHash = state.configHash;
    state.planData = { plan: boot.coverage?.plan || null, coverage_error: boot.coverage?.error || null, validation: boot.validation || { valid: false, errors: [] } };
    state.planHash = state.configHash;
    state.planError = null;
    state.planLoading = false;
    state.lastPlan = state.planData.plan;
    state.lastPlanForHash = state.planData.plan ? state.configHash : null;
    setPrepared(boot);
    state.split = state.prepared?.matches_current ? (state.prepared.split || null) : null;
    state.splitHash = state.split ? state.configHash : "";
    state.activeJob = boot.jobs?.active || null;
    state.bootstrapTraining = boot.jobs?.training || null;
    state.job = state.activeJob || state.bootstrapTraining || null;
    state.selectedJobId = state.job?.job_id || null;
    state.jobHistory = [];
    state.jobLog = "";
    state.jobLogJobId = null;
    state.jobs = [];
    state.jobsLoaded = false;
    state.eval.modelId = state.models[0]?.model_id || null;
    state.eval.data = null;
    state.eval.error = null;
    state.eval.symbol = null;
    state.modelsUi.compare.clear();
    state.modelsUi.compareData = null;
    state.modelsUi.highlight = null;
    state.predict.modelId = null;
    state.predict.detail = null;
    state.predict.detailError = null;
    state.predict.date = "";
    state.predict.prediction = null;
    state.predict.universe = "model";
    state.predict.error = null;
    state.loaded = true;
    state.bootError = null;
    state.booting = false;
    state.tab = "dataset";
    const loading = byId("mlLoading");
    if (loading) {
      loading.hidden = true;
      ui.renderMlStatusAlert(loading,"","");
    }
    const body=byId("mlWorkspaceBody");if(body)body.hidden = false;
    renderAllForms();
    renderFeatureRegistry();
    renderFeaturePeriods();
    renderRuntimeNote();
    renderModelSummary();
    renderValidationRatioHint();
    renderPresets();
    renderPresetHint();
    renderPredictUniverseOptions();
    syncPredictModelOptions();
    renderModelsList();
    renderCompare();
    renderEvalToolbar();
    renderPredictHistory();
    updatePredictModelInfo();
    updatePredictDateUI();
    renderTraining();
    renderPlanDependent();
    setTab("dataset");
    renderSaveState();
    renderErrors();
    syncActionButtons();
    if (state.job) void attachJob(state.job.job_id, { knownJob: state.job });
    void refreshJobs({ silent: true, attachActive: true });
  }
  function applyBootstrapMeta(boot:Bootstrap, updatePlan = true) {
    state.boot = boot;
    state.runtime = boot.runtime || state.runtime;
    state.universeOptions = Array.isArray(boot.universe_options) ? boot.universe_options : state.universeOptions;
    state.latestSession = boot.latest_session || state.latestSession;
    state.universeWarning = boot.universe_warning ?? null;
    state.presets = Array.isArray(boot.presets) ? boot.presets : state.presets;
    if (Array.isArray(boot.models)) state.models = boot.models;
    if (Array.isArray(boot.predictions)) {
      state.predictions = boot.predictions;
      state.predict.list = boot.predictions;
    }
    if (boot.availability) state.availability = boot.availability;
    state.bootstrapTraining = boot.jobs?.training || null;
    if (boot.jobs?.active) state.activeJob = boot.jobs.active;
    else if (state.activeJob && !isJobActive(state.activeJob.status) && !state.job) state.activeJob = null;
    const bootHash = boot.config ? JSON.stringify(boot.config) : "";
    const sameConfig = bootHash && bootHash === state.configHash;
    if (sameConfig && updatePlan) {
      state.serverErrors = Array.isArray(boot.validation?.errors) ? boot.validation.errors : [];
      state.serverErrorsHash = state.configHash;
      state.planData = { plan: boot.coverage?.plan || null, coverage_error: boot.coverage?.error || null, validation: boot.validation || { valid: false, errors: [] } };
      state.planHash = state.configHash;
      state.planLoading = false;
      state.planError = null;
      if (state.planData.plan) { state.lastPlan = state.planData.plan; state.lastPlanForHash = state.configHash; }
      setPrepared(boot);
      state.split = state.planData.plan && state.prepared?.matches_current ? (state.prepared.split || null) : null;
      state.splitHash = state.split ? state.configHash : "";
      state.lastSavedHash = state.configHash;
      state.savedAt = boot.config_updated_at || state.savedAt;
      state.saveError = null;
    } else if (updatePlan && !state.planLoading && !state.planTimer) {
      // The draft differs from the server's saved config (for example, edits were made while a job ran).
      // Never overwrite the draft; refresh prepared metadata and re-plan against the draft.
      setPrepared({});
      state.split = null;
      state.splitHash = "";
    }
    renderPresets();
    renderEvalToolbar();
    applyModelList(state.models);
    renderPredictHistory();
    if (state.predict.universe) renderPredictUniverseOptions();
    renderTraining();
    if (sameConfig) {
      renderPlanDependent();
      renderSaveState();
      renderErrors();
    } else {
      renderPrepared();
      renderDatasetSplit();
      renderDataQuality();
      renderAuxStatus();
      renderRuntimeNote();
      refreshFeatureSummary();
      renderErrors();
      renderSaveState();
      syncActionButtons();
      if (!state.planLoading && !state.planTimer) void runPlan();
    }
    renderPredictHistory();
    if (state.tab === "predict" && state.predict.modelId) void preparePredictTab();
  }
  async function refreshMeta() {
    const seq = state.planSeq;
    try {
      const boot = await api<Bootstrap>("/api/ml/bootstrap");
      if (!state.loaded) applyBootstrap(boot);
      else applyBootstrapMeta(boot, seq === state.planSeq && !state.planLoading);
    } catch (error) {
      emitToast(`Could not refresh workspace metadata: ${errText(error)}`, "error");
    }
  }
  async function bootWorkspace() {
    if (state.booting) return;
    state.booting = true;
    state.bootError = null;
    try {
      const boot = await api<Bootstrap>("/api/ml/bootstrap");
      applyBootstrap(boot);
    } catch (error) {
      state.booting = false;
      state.loaded = false;
      state.bootError = errText(error);
      const loading = byId("mlLoading");
      if (loading) {
        loading.hidden = false;
        ui.renderMlStatusAlert(loading,"Could not load the Machine Learning workspace",state.bootError,()=>void handleAction("reload-bootstrap",null));
      }
      const body = byId("mlWorkspaceBody");
      if (body) body.hidden = true;
    }
  }
  function open() {
    if (!state.loaded) {
      if (!state.booting) void bootWorkspace();
      return;
    }
    resumePolling();
    void refreshJobs({ silent: true, attachActive: true });
    void refreshMeta();
    void onTabShown(state.tab, { reopen: true });
  }

return {renderPresets,adoptServerConfig,loadPreset,savePreset,deletePreset,resetDefaults,applyBootstrap,applyBootstrapMeta,refreshMeta,bootWorkspace,open};
}
