import type {ValidationIssue} from './validateDraft';
import type {PreparedResponse} from '../dataset/PreviewController';
import type {Bootstrap} from './BootstrapController';
interface Validation {valid?:boolean;errors?:ValidationIssue[]}
interface PlanResponse extends PreparedResponse {plan?:unknown;coverage_error?:string|null;validation?:Validation;availability?:unknown;config?:unknown;split?:unknown}
interface SaveResponse {validation?:Validation;updated_at?:string}
interface DraftState {
 loaded:boolean;config:Record<string,unknown>|null;configHash:string;lastSavedHash:string;savedAt:string|null;
 clientErrors:ValidationIssue[];serverErrors:ValidationIssue[];serverErrorsHash:string;saveError:string|null;saving:boolean;
 planSeq:number;saveSeq:number;planTimer:ReturnType<typeof setTimeout>|null;saveTimer:ReturnType<typeof setTimeout>|null;
 planLoading:boolean;planError:string|null;planHash:string;planData:{plan:unknown;coverage_error:string|null;validation:Validation};
 lastPlan:unknown;lastPlanForHash:string|null;availability:unknown;split:unknown;splitHash:string;planConfig?:unknown;
}
type Callback=()=>void;
interface Dependencies {
 state:DraftState;postJson:<T>(path:string,body:unknown,signal?:AbortSignal)=>Promise<T>;api:<T>(path:string,options?:RequestInit)=>Promise<T>;
 validateClient:(config:unknown)=>ValidationIssue[];setPrepared:(data:PlanResponse)=>void;syncActionButtons:Callback;
 applyFieldVisibility:Callback;updateDerivedPanels:Callback;renderPrepared:Callback;renderDatasetSplit:Callback;renderErrors:Callback;renderSaveState:Callback;
 renderPlanDependent:Callback;ensurePreviewForCurrentDataset:Callback;applyBootstrapMeta:(boot:Bootstrap,updatePlan:boolean)=>void;emitToast:(message:string,type?:string)=>void
}
function clone<T>(value:T):T{return value===undefined?value:JSON.parse(JSON.stringify(value)) as T}
function errText(error:unknown){return error instanceof Error?error.message:String(error||"Request failed")}
export function createMlDraftController({state,postJson,api,validateClient,setPrepared,syncActionButtons,applyFieldVisibility,updateDerivedPanels,renderPrepared,renderDatasetSplit,renderErrors,renderSaveState,renderPlanDependent,ensurePreviewForCurrentDataset,applyBootstrapMeta,emitToast}:Dependencies){
 let planAbort:AbortController|null=null;
  function clearPlanTimer() {
    if (state.planTimer) { clearTimeout(state.planTimer); state.planTimer = null; }
  }
  function clearSaveTimer() {
    if (state.saveTimer) { clearTimeout(state.saveTimer); state.saveTimer = null; }
  }
  function schedulePlan(delay = 380) {
    clearPlanTimer();
    state.planTimer = setTimeout(() => { state.planTimer = null; void runPlan(); }, delay);
  }
  function scheduleSave(delay = 700) {
    clearSaveTimer();
    state.saveTimer = setTimeout(() => { state.saveTimer = null; void saveDraft(); }, delay);
  }
  function onConfigEdited() {
    if (!state.loaded) return;
    state.configHash = JSON.stringify(state.config);
    setPrepared({});
    state.clientErrors = validateClient(state.config);
    state.saveError = null;
    state.planError = null;
    state.planLoading = true;
    applyFieldVisibility();
    updateDerivedPanels();
    renderPrepared();
    renderDatasetSplit();
    renderErrors();
    renderSaveState();
    syncActionButtons();
    schedulePlan();
    scheduleSave();
  }
  async function runPlan() {
    if (!state.loaded || !state.config) return;
    clearPlanTimer();
    planAbort?.abort();const controller=planAbort=new AbortController();
    const seq = ++state.planSeq;
    const hashAtStart = state.configHash;
    const configAtStart = clone(state.config);
    state.planLoading = true;
    state.planError = null;
    syncActionButtons();
    let data:PlanResponse;
    try {
      data = await postJson<PlanResponse>("/api/ml/plan", { config: configAtStart },controller.signal);
    } catch (error) {
      if (seq === state.planSeq && hashAtStart === state.configHash) {
        state.planLoading = false;
        state.planError = errText(error);
        renderPlanDependent();
        renderErrors();
        syncActionButtons();
      }
      return;
    }
    if (seq !== state.planSeq || hashAtStart !== state.configHash) return;
    state.planLoading = false;
    state.planError = null;
    const validation = data.validation || { valid: false, errors: [] };
    state.serverErrors = Array.isArray(validation.errors) ? validation.errors : [];
    state.serverErrorsHash = hashAtStart;
    state.planData = {
      plan: data.plan || null,
      coverage_error: data.coverage_error || null,
      validation,
    };
    state.planHash = hashAtStart;
    if (data.plan) { state.lastPlan = data.plan; state.lastPlanForHash = hashAtStart; }
    if (data.availability) state.availability = data.availability;
    setPrepared(data);
    if (data.config) state.planConfig = data.config;
    // A split preview is only valid when it was produced for a valid plan.
    // Keep the last valid plan visible as explicitly stale, but never imply its split matches.
    state.split = data.plan ? (data.split ?? null) : null;
    state.splitHash = state.split ? hashAtStart : "";
    renderPlanDependent();
    renderErrors();
    renderSaveState();
    syncActionButtons();
    ensurePreviewForCurrentDataset();
  }

  async function refreshCoverage() {
    if (!state.loaded) return;
    clearPlanTimer();
    planAbort?.abort();const controller=planAbort=new AbortController();
    const seq = ++state.planSeq;
    const hashAtStart = state.configHash;
    state.planLoading = true;
    state.planError = null;
    syncActionButtons();
    try {
      const [planData, boot] = await Promise.all([
        postJson<PlanResponse>("/api/ml/plan", { config: clone(state.config) },controller.signal),
        api<Bootstrap>("/api/ml/bootstrap",{signal:controller.signal}),
      ]);
      if (seq !== state.planSeq) return;
      applyBootstrapMeta(boot, false);
      if (state.configHash !== hashAtStart) {
        // The draft changed while the refresh was in flight; re-plan against the current draft.
        emitToast("Draft changed during refresh - recomputing coverage for the current settings.");
        await runPlan();
        return;
      }
      const hashNow = hashAtStart;
      state.serverErrors = Array.isArray(planData.validation?.errors) ? planData.validation.errors : [];
      state.serverErrorsHash = hashNow;
      state.planData = { plan: planData.plan || null, coverage_error: planData.coverage_error || null, validation: planData.validation || { valid: false, errors: [] } };
      state.planHash = hashNow;
      if (planData.plan) { state.lastPlan = planData.plan; state.lastPlanForHash = hashNow; }
      state.planLoading = false;
      state.planError = null;
      if (planData.availability) state.availability = planData.availability;
      setPrepared(planData);
      state.split = planData.plan ? (planData.split ?? null) : null;
      state.splitHash = state.split ? hashNow : "";
      renderPlanDependent();
      renderErrors();
      syncActionButtons();
      ensurePreviewForCurrentDataset();
      emitToast("Coverage and workspace data refreshed.");
    } catch (error) {
      if (seq !== state.planSeq || state.configHash !== hashAtStart) return;
      state.planLoading = false;
      state.planError = errText(error);
      renderPlanDependent();
      syncActionButtons();
      emitToast(`Refresh failed: ${state.planError}`, "error");
    }
  }

  async function saveDraft(options: {manual?:boolean} = {}) {
    const manual = options.manual === true;
    if (!state.loaded || !state.config) return;
    clearSaveTimer();
    const seq = ++state.saveSeq;
    const hashAtStart = state.configHash;
    const hadError = Boolean(state.saveError);
    if (!manual && state.configHash===state.lastSavedHash && !hadError) return;
    state.saving = true;
    state.saveError = null;
    renderSaveState();
    try {
      const data = await postJson<SaveResponse>("/api/ml/config", { config: clone(state.config) });
      if (seq !== state.saveSeq) return;
      state.saving = false;
      if (hashAtStart !== state.configHash) {
        renderSaveState();
        if (!state.saveTimer) scheduleSave(250);
        return;
      }
      state.serverErrors = Array.isArray(data.validation?.errors) ? data.validation.errors : [];
      state.serverErrorsHash = hashAtStart;
      state.lastSavedHash = hashAtStart;
      state.savedAt = data.updated_at || new Date().toISOString();
      state.saveError = null;
      renderErrors();
      renderSaveState();
      syncActionButtons();
      if (manual) emitToast("Draft saved.");
    } catch (error) {
      if (seq !== state.saveSeq) return;
      state.saving = false;
      state.saveError = errText(error);
      renderSaveState();
      if (manual) emitToast(`Draft save failed: ${state.saveError}`, "error");
    }
  }

  return {clearPlanTimer,clearSaveTimer,schedulePlan,scheduleSave,onConfigEdited,runPlan,refreshCoverage,saveDraft};
}
