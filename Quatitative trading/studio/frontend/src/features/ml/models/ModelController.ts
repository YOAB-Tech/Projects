interface Model{model_id:string;name?:string;config?:{model?:{name?:string}};[key:string]:unknown}
interface Evaluation{manifest?:Model;test_rows?:{symbol:string;[key:string]:unknown}[];[key:string]:unknown}
interface Job{job_id:string;status:string;[key:string]:unknown}
interface ModelResponse{model?:Model;models?:Model[]}
interface ConfigResponse{config:unknown;validation?:{valid?:boolean;errors?:import('../config/validateDraft').ValidationIssue[]}}
interface JobResponse{job?:Job}
interface ModelState{models:Model[];selectedModelId?:string;eval:{seq:number;modelId:string|null;data:Evaluation|null;loading:boolean;error:string|null;symbol:string|null};modelsUi:{compare:Set<string>;compareLoading:boolean;compareError:string|null;compareData:{ids:string[];results:{id:string;evaluation?:Evaluation;error?:string}[]}|null;highlight:string|null};predict:{modelId:string|null;detail:Model|null;detailError:string|null;date:string};tab:string;activeJob:Job|null;job:Job|null;jobHistory:unknown[];trainingFold:number|null;jobLog:string;jobLogJobId:string|null;jobLoadError:string|null;trainingActionError:string;selectedJobId:string|null}
type Callback=()=>void;
interface Dependencies{state:ModelState;api:<T>(path:string,options?:RequestInit)=>Promise<T>;postJson:<T>(path:string,body:unknown)=>Promise<T>;postEmpty:<T>(path:string)=>Promise<T>;renderEvalToolbar:Callback;renderEval:Callback;renderCompare:Callback;updateCompareBar:Callback;renderModelsList:Callback;setModelsAlert:(value:string)=>void;syncPredictModelOptions:Callback;updatePredictModelInfo:Callback;updatePredictDateUI:Callback;updatePredictGenerateButton:Callback;setTab:(tab:string)=>void;emitToast:(message:string,type?:string)=>void;adoptServerConfig:(config:unknown,options:{saved:boolean;savedAt:string;validation:ConfigResponse["validation"]})=>unknown;refreshJobs:(options:{silent:boolean;attachActive:boolean})=>Promise<unknown>;renderTraining:Callback;syncActionButtons:Callback;attachJob:(id:string,options:{knownJob:Job})=>unknown;preparePredictTab:()=>unknown}
function errText(error:unknown){return error instanceof Error?error.message:String(error||"Request failed")}
export function createMlModelController({state,api,postJson,postEmpty,renderEvalToolbar,renderEval,renderCompare,updateCompareBar,renderModelsList,setModelsAlert,syncPredictModelOptions,updatePredictModelInfo,updatePredictDateUI,updatePredictGenerateButton,setTab,emitToast,adoptServerConfig,refreshJobs,renderTraining,syncActionButtons,attachJob,preparePredictTab}:Dependencies){
 let evaluationAbort:AbortController|null=null;
  function ensureEvaluation(force = false) {
    renderEvalToolbar();
    if (!state.models.length) {
      state.eval.modelId = null;
      state.eval.data = null;
      state.eval.loading = false;
      state.eval.error = null;
      renderEval();
      return;
    }
    const id = state.eval.modelId || state.models[0].model_id;
    if (!force && state.eval.data && state.eval.data.manifest?.model_id === id && !state.eval.error) {
      renderEvalToolbar();
      renderEval();
      return;
    }
    void loadEvaluation(id);
  }
  async function loadEvaluation(id:string|null) {
    if (!id) { ensureEvaluation(); return; }
    evaluationAbort?.abort();const controller=evaluationAbort=new AbortController();
    const seq = ++state.eval.seq;
    state.eval.modelId = id;
    state.eval.loading = true;
    state.eval.error = null;
    state.eval.data = null;
    renderEvalToolbar();
    renderEval();
    try {
      const data = await api<Evaluation>(`/api/ml/models/${encodeURIComponent(id)}/evaluation`,{signal:controller.signal});
      if (seq !== state.eval.seq || state.eval.modelId !== id) return;
      state.eval.data = data;
      state.eval.loading = false;
      state.eval.error = null;
      const rows = Array.isArray(data.test_rows) ? data.test_rows : [];
      if (!state.eval.symbol || !rows.some((row) => row.symbol === state.eval.symbol)) {
        state.eval.symbol = rows[0]?.symbol || null;
      }
      renderEvalToolbar();
      renderEval();
    } catch (error) {
      if (seq !== state.eval.seq || state.eval.modelId !== id) return;
      state.eval.loading = false;
      state.eval.data = null;
      state.eval.error = errText(error);
      renderEvalToolbar();
      renderEval();
    }
  }
  async function runModelCompare() {
    const ids = [...state.modelsUi.compare].slice(0, 3);
    if (ids.length < 2 || state.modelsUi.compareLoading) return;
    state.modelsUi.compareLoading = true;
    state.modelsUi.compareError = null;
    state.modelsUi.compareData = null;
    renderCompare();
    updateCompareBar();
    const results = await Promise.all(ids.map(async (id) => {
      try {
        const evaluation = await api<Evaluation>(`/api/ml/models/${encodeURIComponent(id)}/evaluation`);
        return { id, evaluation };
      } catch (error) {
        return { id, error: errText(error) };
      }
    }));
    state.modelsUi.compareLoading = false;
    state.modelsUi.compareData = { ids, results };
    updateCompareBar();
    renderCompare();
  }
  async function refreshModelsList({ toast = false } = {}) {
    try {
      const data = await api<ModelResponse>("/api/ml/models");
      applyModelList(data.models || []);
      if (toast) emitToast("Model library refreshed.");
    } catch (error) {
      setModelsAlert(`Could not refresh models: ${errText(error)}`);
      if (toast) emitToast(`Could not refresh models: ${errText(error)}`, "error");
    }
  }
  function applyModelList(models:Model[]) {
    state.models = Array.isArray(models) ? models : [];
    const ids = new Set(state.models.map((model) => model.model_id));
    for (const id of [...state.modelsUi.compare]) if (!ids.has(id)) state.modelsUi.compare.delete(id);
    if (state.eval.modelId && !ids.has(state.eval.modelId)) {
      state.eval.modelId = state.models[0]?.model_id || null;
      state.eval.data = null;
      state.eval.error = null;
      state.eval.symbol = null;
    }
    if (state.predict.modelId && !ids.has(state.predict.modelId)) {
      state.predict.modelId = null;
      state.predict.detail = null;
      state.predict.detailError = null;
      state.predict.date = "";
    }
    if (state.modelsUi.highlight && !ids.has(state.modelsUi.highlight)) state.modelsUi.highlight = null;
    renderModelsList();
    renderCompare();
    renderEvalToolbar();
    syncPredictModelOptions();
    if (state.tab === "evaluation") ensureEvaluation();
    if (state.tab === "predict") { updatePredictModelInfo(); updatePredictDateUI(); }
    updatePredictGenerateButton();
  }
  async function handleModelAction(action:string, id:string) {
    const model = state.models.find((item) => item.model_id === id);
    if (!model) { setModelsAlert("That model no longer exists. Refresh the model library."); return; }
    setModelsAlert("");
    try {
      if (action === "load") {
        state.selectedModelId = id;
        state.eval.modelId = id;
        state.eval.data = null;
        state.eval.error = null;
        state.eval.symbol = null;
        state.predict.modelId = id;
        state.predict.detail = null;
        state.predict.detailError = null;
        state.predict.date = "";
        state.modelsUi.highlight = id;
        renderModelsList();
        renderEvalToolbar();
        syncPredictModelOptions();
        setTab("evaluation");
        emitToast(`Loaded ${model.name || id} for evaluation and prediction.`);
        return;
      }
      if (action === "rename") {
        const suggested = model.name || "";
        const entered = window.prompt("Rename model", suggested);
        if (entered === null) return;
        const name = entered.trim();
        if (name.length < 1 || name.length > 80) {
          setModelsAlert("Model name must contain 1-80 characters.");
          emitToast("Model name must contain 1-80 characters.", "error");
          return;
        }
        if (name === suggested) return;
        const data = await postJson<ModelResponse>(`/api/ml/models/${encodeURIComponent(id)}/rename`, { name });
        if (state.eval.data?.manifest?.model_id === id && data.model) state.eval.data.manifest = { ...state.eval.data.manifest, ...data.model };
        if (state.predict.detail?.model_id === id && data.model) {
          state.predict.detail = { ...state.predict.detail, ...data.model };
          if (state.predict.detail.config?.model) state.predict.detail.config.model.name = data.model.name;
        }
        applyModelList(data.models || state.models.map((item) => (item.model_id === id ? { ...item, name } : item)));
        if (state.tab === "evaluation") { renderEval(); }
        if (state.tab === "predict") { updatePredictModelInfo(); }
        emitToast(`Model renamed to ${name}.`);
        return;
      }
      if (action === "duplicate" || action === "restore") {
        const data = await postJson<ConfigResponse>("/api/ml/config/from-model", { model_id: id, duplicate: action === "duplicate" });
        await adoptServerConfig(data.config, { saved: true, savedAt: new Date().toISOString(), validation: data.validation || { valid: true, errors: [] } });
        setTab("model");
        emitToast(action === "duplicate" ? `Duplicated the configuration of ${model.name || id} into the draft.` : `Restored settings from ${model.name || id} into the draft.`);
        return;
      }
      if (action === "retrain") {
        if (state.activeJob) { setModelsAlert(`ML job ${state.activeJob.job_id} is already running. Wait for it to finish before retraining.`); return; }
        const data = await postEmpty<JobResponse>(`/api/ml/models/${encodeURIComponent(id)}/retrain`);
        const job = data.job;
        if (!job || !job.job_id) throw new Error("The server did not start a retrain job.");
        state.activeJob = job;
        state.job = job;
        state.jobHistory = [];
        state.trainingFold = null;
        state.jobLog = "";
        state.jobLogJobId = null;
        state.jobLoadError = null;
        state.trainingActionError = "";
        state.selectedJobId = job.job_id;
        await refreshJobs({ silent: true, attachActive: false });
        setTab("training");
        renderTraining();
        syncActionButtons();
        emitToast(`Retraining ${model.name || id} with its saved configuration. A new model will be created.`, "success");
        void attachJob(job.job_id, { knownJob: job });
        return;
      }
      if (action === "delete") {
        const confirmed = window.confirm(`Delete model ${model.name || id}? Its files move to the model library trash; saved predictions remain.`);
        if (!confirmed) return;
        const data = await postJson<ModelResponse>(`/api/ml/models/${encodeURIComponent(id)}/delete`, {});
        if (state.eval.modelId === id) { state.eval.data = null; state.eval.symbol = null; state.eval.error = null; }
        if (state.predict.modelId === id) { state.predict.detail = null; state.predict.date = ""; }
        if (state.modelsUi.highlight === id) state.modelsUi.highlight = null;
        applyModelList(data.models || state.models.filter((item) => item.model_id !== id));
        if (state.tab === "evaluation") ensureEvaluation();
        if (state.tab === "predict") { void preparePredictTab(); }
        emitToast(`Deleted model ${model.name || id}.`);
      }
    } catch (error) {
      const message = errText(error);
      setModelsAlert(message);
      emitToast(message, "error");
    }
  }

  return {ensureEvaluation,loadEvaluation,runModelCompare,refreshModelsList,applyModelList,handleModelAction};
}
