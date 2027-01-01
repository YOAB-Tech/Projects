import {finiteNumber as finite} from '../../../shared/format';
import type {MlField} from './MlFields';
import type {RuntimeView} from './StatusViews';
import type {ValidationIssue} from './validateDraft';
type Dict=Record<string,unknown>;
interface ShowIf{path?:string;in?:unknown[]}
interface Field extends Omit<MlField,'value'|'visible'|'error'>{show_if?:ShowIf}
interface Config extends Dict{model?:Dict&{architecture?:string;device?:string;name?:string};dataset?:Dict;validation?:Dict}
interface State{loaded:boolean;config:Config|null;configHash:string;lastSavedHash:string;serverErrorsHash:string;serverErrors:ValidationIssue[];clientErrors:ValidationIssue[];fields:Field[];fieldByPath:Map<string,Field>;advanced:Record<string,boolean>;saveError:string|null;saving:boolean;savedAt:string|null;presetHint:string;planHash:string;planLoading:boolean;planError:string|null;planData?:{plan?:{counts?:{eligible?:number}}|null;coverage_error?:string|null};activeJob:{job_id?:string;status:string}|null;job:{status:string;kind:string}|null;starting:boolean;runtime:RuntimeView|null;universeOptions:{value:string;label:string}[]}
type UI=Pick<typeof import('../../../index'),'renderMlFields'|'renderMlConfigAlerts'|'renderMlRuntime'|'renderMlModelSummary'>;
interface Dims{gru:string;lgbm:string;lgbmNote:string;candleNote:string;lookback:number;channels:number;selectedCount:number;flags:number}
interface Dependencies{state:State;ui:UI;root:HTMLElement;byId:(id:string)=>HTMLElement|null;onConfigEdited:()=>void;renderFeaturePeriods:()=>void;refreshFeatureSummary:()=>void;jumpToError:(path:string)=>void;fmtTime:(value:unknown)=>string;fmtInt:(value:unknown)=>string;fmtSig:(value:unknown)=>string;isJobActive:(status:string)=>boolean;updatePredictGenerateButton:()=>void;dimsText:()=>Dims}
function isNum(value:unknown):value is number{return typeof value==="number"&&Number.isFinite(value)}
function record(value:unknown):value is Dict{return value!==null&&typeof value==="object"}
export function getPath(obj:unknown,path:string):unknown{return String(path).split(".").reduce<unknown>((value,key)=>record(value)?value[key]:undefined,obj)}
export function setPath(obj:unknown,path:string,value:unknown){if(!record(obj))return;const keys=String(path).split(".");if(keys.some(key=>["__proto__","prototype","constructor"].includes(key)))return;let cursor=obj;for(const key of keys.slice(0,-1)){if(!record(cursor[key]))cursor[key]={};cursor=cursor[key] as Dict;}cursor[keys[keys.length-1]]=value}
export function createMlFormController({state,ui,root,byId,onConfigEdited,renderFeaturePeriods,refreshFeatureSummary,jumpToError,fmtTime,fmtInt,fmtSig,isJobActive,updatePredictGenerateButton,dimsText}:Dependencies){
  function activeErrors() {
    if (!state.loaded) return [];
    if (state.serverErrorsHash === state.configHash && Array.isArray(state.serverErrors)) return state.serverErrors;
    return state.clientErrors;
  }
  function hasFreshServerValidation() {
    return state.serverErrorsHash === state.configHash;
  }

  function editDraftField(path:string,value:unknown) {
    if (!state.config || !state.fieldByPath.has(path) || getPath(state.config,path) === value) return;
    setPath(state.config,path,value);
    onConfigEdited();
  }
  function showIfOk(showIf:ShowIf|undefined) {
    if (!showIf?.path) return true;
    return (Array.isArray(showIf.in) ? showIf.in : []).includes(getPath(state.config,showIf.path));
  }
  function renderSectionFields(section:string) {
    const target = byId(section === "features" ? "mlFeatureForm" : `ml${section[0].toUpperCase()}${section.slice(1)}Form`);
    if (!target) return;
    const errors=activeErrors();
    const fields=state.fields.filter(field=>field.section===section).map(field=>({...field,value:getPath(state.config,field.path),visible:(Boolean(field.basic)||state.advanced[section]===true)&&showIfOk(field.show_if),error:errors.filter(error=>error.path===field.path).map(error=>error.message).join(" ")}));
    const candleTarget=section==="features"?byId("mlCandleWindowForm"):null;
    const architecture=state.config?.model?.architecture||"";
    if(candleTarget){
      ui.renderMlFields(candleTarget,section,fields.filter(field=>field.path==="features.candle_lookback"),architecture,editDraftField);
      ui.renderMlFields(target,section,fields.filter(field=>field.path!=="features.candle_lookback"),architecture,editDraftField);
    }else ui.renderMlFields(target,section,fields,architecture,editDraftField);
  }
  function renderAllForms() {
    for (const section of ["dataset","features","model","validation"]) renderSectionFields(section);
    renderAdvancedLabels();
  }
  function syncFormFromConfig() { renderAllForms(); }
  function applyFieldVisibility() { renderAllForms(); }
  function renderAdvancedLabels() {
    root.querySelectorAll<HTMLElement>("[data-ml-advanced]").forEach((button) => {
      const section = button.getAttribute("data-ml-advanced")||"";
      const count = state.fields.filter((field) => field.section === section && !field.basic).length;
      const on = state.advanced[section] === true;
      button.setAttribute("aria-pressed", String(on));
      button.textContent = on ? `Hide advanced (${count})` : `Advanced (${count})`;
      button.title = on ? "Hide advanced fields" : `Show ${count} advanced field${count === 1 ? "" : "s"}`;
    });
  }
  /* -- Error and save-state rendering -------------------------------------- */
  function renderErrors() {
    const errors=activeErrors();
    renderAllForms();renderFeaturePeriods();refreshFeatureSummary();
    const global=byId("mlConfigAlerts");
    if(global){global.hidden=!errors.length;ui.renderMlConfigAlerts(global,`${errors.length} configuration issue${errors.length===1?"":"s"} - fix before training`,errors,true,jumpToError);}
    for(const section of ["dataset","features","model","validation"]){
      const target=byId(`ml${section[0].toUpperCase()}${section.slice(1)}Alerts`);if(!target)continue;
      const own=errors.filter(error=>String(error.path||"").startsWith(section+"."));
      target.hidden=!own.length;ui.renderMlConfigAlerts(target,`${section[0].toUpperCase()}${section.slice(1)} configuration issues`,own,false,jumpToError);
    }
  }
  function isDirty() {
    return state.loaded && state.configHash !== state.lastSavedHash;
  }
  function renderSaveState() {
    const node = byId("mlSaveState");
    if (!node) return;
    node.classList.remove("is-saving", "is-saved", "is-error");
    let text = "Loading draft...";
    if (state.loaded) {
      if (state.saveError) { text = "Save failed - retry"; node.classList.add("is-error"); }
      else if (state.saving) { text = "Saving draft..."; node.classList.add("is-saving"); }
      else if (isDirty()) { text = "Unsaved changes"; }
      else { text = state.savedAt ? `Saved ${fmtTime(state.savedAt)}` : "Draft saved"; node.classList.add("is-saved"); }
    }
    node.textContent = text;
    node.title = state.saveError ? `Draft save failed: ${state.saveError}` : "The draft is saved automatically after edits; training always uses the current draft.";
  }
  function renderPresetHint() {
    const node = byId("mlPresetHint");
    if (!node) return;
    node.hidden = !state.presetHint;
    node.textContent = state.presetHint || "";
    node.classList.toggle("is-error", /error|fail|cannot|could not|invalid/i.test(state.presetHint || ""));
  }
  function setPresetHint(message:string) {
    state.presetHint = message || "";
    renderPresetHint();
  }

  /* -- Plan / save orchestration ------------------------------------------- */
  function planIsCurrent() {
    return state.planHash === state.configHash && !state.planLoading && !state.planError;
  }
  function actionBlockReason() {
    if (!state.loaded) return "The workspace is still loading.";
    if (state.activeJob) return `ML job ${state.activeJob.job_id || ""} is running. Wait for it to finish or cancel it first.`.trim();
    if (state.planError) return `Coverage check failed: ${state.planError}`;
    if (state.planLoading || state.planHash !== state.configHash) return "Checking coverage for the current draft...";
    const errors = activeErrors();
    if (errors.length) return "Fix the configuration issues before starting an ML job.";
    const plan = state.planData?.plan;
    if (!plan) return state.planData?.coverage_error ? `Coverage check failed: ${state.planData.coverage_error}` : "Coverage has not been verified for this draft.";
    if (!plan.counts || Number(plan.counts.eligible) <= 0) return "No eligible stocks for this configuration. Review Dataset exclusions.";
    return "";
  }
  function canStart() {
    return state.loaded && !actionBlockReason();
  }
  function syncActionButtons() {
    const can = canStart() && !state.starting;
    const reason = state.starting ? "Starting the ML job..." : actionBlockReason();
    for (const id of ["mlStartFromModel", "mlStartTraining", "mlPrepareDataset", "mlSyncData"]) {
      const button = byId(id) as HTMLButtonElement|null;
      if (!button) continue;
      button.disabled = !can;
      button.title = can ? "" : reason;
    }
    const selectedActive = Boolean(state.job && isJobActive(state.job.status));
    const restartButton = byId("mlRestartTraining") as HTMLButtonElement|null;
    const restartAllowed = can && Boolean(state.job && state.job.kind === "ml_train" && !selectedActive);
    if (restartButton) {
      restartButton.disabled = !restartAllowed;
      restartButton.title = restartAllowed ? "Start a fresh training job with the current draft configuration." : selectedActive ? "Wait for the running job to finish or cancel it first." : can ? "Restart is available after a training job has finished." : reason;
    }
    const cancelButton = byId("mlCancelTraining") as HTMLButtonElement|null;
    if (cancelButton) {
      cancelButton.disabled = !selectedActive;
      cancelButton.title = selectedActive ? "Request cancellation of the selected ML job." : "No active ML job selected.";
    }
    const retryButton = byId("mlRetryJob") as HTMLButtonElement|null;
    if (retryButton) {
      const retryable = Boolean(state.job && !selectedActive && ["failed", "cancelled", "interrupted"].includes(state.job.status));
      retryButton.hidden = !retryable;
      retryButton.disabled = !retryable || Boolean(state.activeJob);
      retryButton.title = retryable ? "Rerun the stored request for this job." : "";
    }
    updatePredictGenerateButton();
  }
  function renderValidationRatioHint() {
    const node = byId("mlSplitTotal");
    if (!node) return;
    const va = state.config?.validation || {};
    const total = [va.train_ratio, va.val_ratio, va.test_ratio].reduce<number>((sum, value) => sum + (isNum(value) ? value : 0), 0);
    const valid = Math.abs(total - 1.0) <= 0.005;
    node.textContent = `Sum: ${total.toFixed(2)} ${valid ? "| valid" : "| must equal 1.00"}`;
    node.classList.toggle("is-invalid", !valid);
    node.classList.toggle("is-valid", valid);
  }
  function renderRuntimeNote() {
    const target=byId("mlRuntimeNote");if(!target)return;
    const runtime=state.runtime||{};
    ui.renderMlRuntime(target,{...runtime,torch:runtime.torch?String(runtime.torch):undefined,lightgbm:runtime.lightgbm?String(runtime.lightgbm):undefined},state.config?.model?.architecture||"",state.config?.model?.device||"");
  }
  function renderModelSummary() {
    const target = byId("mlModelSummary");
    if (!target) return;
    const config = state.config || {};
    const model = config.model || {};
    const dataset = config.dataset || {};
    const validation = config.validation || {};
    const info = dimsText();
    const arch = model.architecture;
    const isGru = arch === "gru";
    const universeOption = state.universeOptions.find((option) => option.value === dataset.universe);
    const method = validation.method === "walk_forward" ? "Walk-forward folds" : "Chronological holdout";
    const monitor = validation.monitor === "val_rank_ic" ? "Validation Rank IC" : "Validation loss";
    const epochs = finite(model.epochs);
    const rows:[string,string,boolean?][] = [
      ["Architecture", isGru ? "GRU | sequence model" : "LightGBM | tabular benchmark", true],
      ["Input shape", isGru ? `GRU ${info.gru} (${info.lookback} sessions x ${info.channels} channels)` : `LightGBM ${info.lgbm} | ${info.lgbmNote}`],
      [isGru ? "Epoch cap" : "Boosting rounds", isGru ? `${fmtInt(epochs)} epochs` : `${fmtInt(epochs)} rounds`],
      ["Optimisation", isGru ? `${model.optimizer === "adam" ? "Adam" : "AdamW"} | ${model.loss === "huber" ? "Huber" : "MSE"} loss | lr ${fmtSig(model.learning_rate)}` : `LightGBM | ${model.loss === "huber" ? "Huber" : "MSE"} objective | lr ${fmtSig(model.learning_rate)}`],
      [isGru ? "Capacity" : "Tree complexity", isGru ? `hidden ${fmtInt(model.hidden_size)} | ${fmtInt(model.num_layers)} layer(s) | dropout ${fmtSig(model.dropout)}` : `${fmtInt(model.num_leaves)} leaves | max depth ${fmtInt(model.max_depth)} | min child ${fmtInt(model.min_child_samples)}`],
      ["Features", `${info.selectedCount} selected | ${info.channels} channels${info.flags ? ` (incl. ${info.flags} missing flags)` : ""}`],
      ["Dataset span", `${dataset.start || "-"} -> ${dataset.end || "-"} | horizon ${fmtInt(dataset.horizon)}`],
      ["Universe", universeOption ? universeOption.label : String(dataset.universe || "all"), true],
      ["Split", `${(Number(validation.train_ratio) || 0).toFixed(2)} / ${(Number(validation.val_ratio) || 0).toFixed(2)} / ${(Number(validation.test_ratio) || 0).toFixed(2)} | ${method}`],
      ["Early stopping", validation.early_stopping ? `On | ${monitor} | patience ${fmtInt(validation.patience)} | min delta ${fmtSig(validation.min_delta)}` : "Off", true],
      ["Random seed", `${fmtInt(model.seed)} | device ${model.device || "auto"}`],
    ];
    if (info.candleNote) rows.push(["Candle inputs",info.candleNote,true]);
    ui.renderMlModelSummary(target,rows,model.name||"-");
  }

return {activeErrors,hasFreshServerValidation,editDraftField,showIfOk,renderSectionFields,renderAllForms,syncFormFromConfig,applyFieldVisibility,renderAdvancedLabels,renderErrors,isDirty,renderSaveState,renderPresetHint,setPresetHint,planIsCurrent,actionBlockReason,canStart,syncActionButtons,renderValidationRatioHint,renderRuntimeNote,renderModelSummary};
}
