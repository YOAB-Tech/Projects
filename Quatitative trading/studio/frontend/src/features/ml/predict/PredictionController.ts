interface ModelDetail{model_id:string;lookback?:number;input_design?:{sequence_length?:number};dataset?:{dates?:string[];span_start?:string;panel_end?:string};config?:{dataset?:{start?:string;end?:string;lookback?:number}};target_spec?:{decision_phase?:string};[key:string]:unknown}
interface Prediction{count?:number;prediction_date?:string;[key:string]:unknown}
interface PredictState{modelId:string|null;detail:ModelDetail|null;detailSeq:number;detailLoading:boolean;detailError:string|null;date:string;universe:string;loading:boolean;prediction:Prediction|null;sort:{key:string;dir:number};search:string;direction:string;error:string|null;list:Prediction[];historyError:string;openLoading:string|null}
export interface DateContext{dates:string[];usable:string[];spanStart:string;panelEnd:string;latest:string|null;maxDate:string;lookback:number}
interface State{latestSession:string|null;predictions:Prediction[];predict:PredictState}
interface ModelResponse{model?:ModelDetail}
interface HistoryResponse{predictions?:Prediction[]}
interface PredictResponse{prediction?:Prediction;predictions?:Prediction[]}
type Callback=()=>void;
interface Dependencies{state:State;byId:(id:string)=>HTMLElement|null;api:<T>(path:string,options?:RequestInit)=>Promise<T>;postJson:<T>(path:string,body:unknown)=>Promise<T>;updatePredictModelInfo:Callback;updatePredictDateUI:Callback;promptForModel:()=>string;renderPredictError:Callback;updatePredictGenerateButton:Callback;renderPredictResult:Callback;renderPredictHistory:Callback;syncPredictModelOptions:Callback;renderPredictUniverseOptions:Callback;emitToast:(message:string,type?:string)=>void;fmtInt:(v:unknown)=>string}
function errText(error:unknown){return error instanceof Error?error.message:String(error||"Request failed")}
export function createMlPredictionController({state,byId,api,postJson,updatePredictModelInfo,updatePredictDateUI,promptForModel,renderPredictError,updatePredictGenerateButton,renderPredictResult,renderPredictHistory,syncPredictModelOptions,renderPredictUniverseOptions,emitToast,fmtInt}:Dependencies){
 let detailAbort:AbortController|null=null;
  function predictDateContext():DateContext|null {
    const detail = state.predict.detail;
    if (!detail) return null;
    const dataset = detail.dataset || {};
    const dates = Array.isArray(dataset.dates) ? dataset.dates : [];
    const spanStart = dataset.span_start || detail.config?.dataset?.start || dates[0] || "";
    const panelEnd = dataset.panel_end || dates[dates.length - 1] || detail.config?.dataset?.end || "";
    const lookback = Math.max(1, Number(detail.input_design?.sequence_length || detail.lookback || detail.config?.dataset?.lookback || 1));
    const usable = dates.length ? dates.slice(Math.min(dates.length, Math.max(0, lookback - 1))) : [];
    const latest = state.latestSession || null;
    const candidates = [latest, panelEnd].filter((date):date is string=>Boolean(date)).sort();
    const maxDate = detail.target_spec?.decision_phase === "open"
      ? new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Shanghai",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date())
      : candidates[candidates.length - 1] || panelEnd;
    return { dates, usable, spanStart, panelEnd, latest, maxDate, lookback };
  }
  function validatePredictDate(dateStr:string, ctx:DateContext|null) {
    if (!ctx) return "Select a trained model first.";
    if (!dateStr || !/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) return "Choose a prediction date (YYYY-MM-DD).";
    if (ctx.spanStart && dateStr < ctx.spanStart) return `Prediction date must be on or after ${ctx.spanStart} (the model's effective span start).`;
    if (ctx.maxDate && dateStr > ctx.maxDate) return `Prediction date cannot be after ${ctx.maxDate} (latest local session / model panel end).`;
    if (ctx.panelEnd && dateStr <= ctx.panelEnd) {
      if (ctx.usable.length && dateStr < ctx.usable[0]) return `Not enough panel history for the model's ${ctx.lookback}-session lookback on ${dateStr}.`;
      if (ctx.dates.length && !ctx.dates.includes(dateStr)) {
        const prior = ctx.dates.filter((item) => item <= dateStr).pop();
        return `${dateStr} is not a trading session in this model's panel.` + (prior ? ` Latest session on or before that date: ${prior}.` : "");
      }
    }
    return "";
  }
  async function loadPredictDetail(id:string|null, { force = false } = {}) {
    if (!id) {
      detailAbort?.abort();state.predict.detailSeq++;
      state.predict.detail = null;
      state.predict.detailLoading = false;
      state.predict.detailError = null;
      updatePredictModelInfo();
      updatePredictDateUI();
      return;
    }
    if (!force && state.predict.detail?.model_id === id) {
      updatePredictModelInfo();
      updatePredictDateUI();
      return;
    }
    detailAbort?.abort();const controller=detailAbort=new AbortController();
    const seq = (state.predict.detailSeq || 0) + 1;
    state.predict.detailSeq = seq;
    state.predict.modelId = id;
    state.predict.detail = null;
    state.predict.detailLoading = true;
    state.predict.detailError = null;
    updatePredictModelInfo();
    updatePredictDateUI();
    try {
      const data = await api<ModelResponse>(`/api/ml/models/${encodeURIComponent(id)}`,{signal:controller.signal});
      if (state.predict.detailSeq !== seq || state.predict.modelId !== id) return;
      state.predict.detail = data.model || null;
      state.predict.detailLoading = false;
      state.predict.detailError = state.predict.detail ? null : "The server returned no model details.";
      const ctx = predictDateContext();
      if (ctx) {
        let date = state.predict.date;
        const invalid = !date || validatePredictDate(date, ctx) || (ctx.usable.length && date < ctx.usable[0]);
        if (invalid) {
          // Default to the model's latest usable panel session so the first forecast
          // reuses the training dataset; "Latest local session" is one click away for
          // dates beyond the training panel (which build an extended panel on demand).
          const preferred = ctx.usable[ctx.usable.length - 1] || ctx.panelEnd || ctx.latest || "";
          date = preferred || "";
        }
        state.predict.date = date;
        const input = byId("mlPredictDate") as HTMLInputElement|null;
        if (input) input.value = date;
      }
      updatePredictModelInfo();
      updatePredictDateUI();
    } catch (error) {
      if (state.predict.detailSeq !== seq || state.predict.modelId !== id) return;
      state.predict.detailLoading = false;
      state.predict.detail = null;
      state.predict.detailError = errText(error);
      updatePredictModelInfo();
      updatePredictDateUI();
    }
  }
  async function preparePredictTab() {
    syncPredictModelOptions();
    renderPredictUniverseOptions();
    renderPredictHistory();
    if (state.predict.detailLoading) { updatePredictModelInfo(); updatePredictDateUI(); return; }
    const id = state.predict.modelId;
    if (!id) {
      detailAbort?.abort();state.predict.detailSeq++;
      state.predict.detail = null;
      updatePredictModelInfo();
      updatePredictDateUI();
      return;
    }
    if (!state.predict.detail || state.predict.detail.model_id !== id) await loadPredictDetail(id);
    else { updatePredictModelInfo(); updatePredictDateUI(); }
  }
  async function refreshPredictions({ silent = false, toast = false } = {}) {
    try {
      const data = await api<HistoryResponse>("/api/ml/predictions");
      state.predictions = Array.isArray(data.predictions) ? data.predictions : [];
      state.predict.list = state.predictions;
      state.predict.historyError = "";
      renderPredictHistory();
      if (toast) emitToast("Prediction history refreshed.");
    } catch (error) {
      state.predict.historyError = errText(error);
      renderPredictHistory();
      if (!silent) emitToast(`Could not load prediction history: ${errText(error)}`, "error");
    }
  }
  async function generatePrediction() {
    const reason = promptForModel();
    if (reason) {
      state.predict.error = reason;
      renderPredictError();
      updatePredictGenerateButton();
      return;
    }
    if (state.predict.loading) return;
    state.predict.loading = true;
    state.predict.error = null;
    renderPredictError();
    updatePredictGenerateButton();
    const button = byId("mlPredictGenerate");
    if (button) button.textContent = "Generating...";
    try {
      const snapshotText=(byId("mlOpeningSnapshot") as HTMLTextAreaElement|null)?.value?.trim();
      const openingSnapshot:unknown=snapshotText ? JSON.parse(snapshotText) : undefined;
      const data = await postJson<PredictResponse>("/api/ml/predict", { model_id: state.predict.modelId, prediction_date: state.predict.date, universe: state.predict.universe || "model", diagnostic: (byId("mlPredictDiagnostic") as HTMLInputElement).checked, opening_snapshot: openingSnapshot });
      const prediction = data.prediction;
      if (!prediction) throw new Error("The server did not return a prediction record.");
      state.predict.prediction = prediction;
      state.predict.sort = { key: "rank", dir: 1 };
      state.predict.search = "";
      state.predict.direction = "all";
      state.predict.error = null;
      if (Array.isArray(data.predictions)) {
        state.predict.list = data.predictions;
        state.predictions = data.predictions;
      }
      state.predict.loading = false;
      if (button) button.textContent = "Generate predictions";
      renderPredictResult();
      renderPredictHistory();
      updatePredictGenerateButton();
      emitToast(`Prediction generated: ${fmtInt(prediction.count)} ranked stocks for ${prediction.prediction_date}.`, "success");
    } catch (error) {
      state.predict.loading = false;
      state.predict.error = errText(error);
      if (button) button.textContent = "Generate predictions";
      renderPredictError();
      updatePredictGenerateButton();
      emitToast(`Prediction failed: ${state.predict.error}`, "error");
    }
  }
  async function openPrediction(id:string) {
    if (!id || state.predict.openLoading) return;
    state.predict.openLoading = id;
    try {
      const data = await api<PredictResponse>(`/api/ml/predictions/${encodeURIComponent(id)}`);
      if (!data.prediction) throw new Error("Prediction not found.");
      state.predict.prediction = data.prediction;
      state.predict.sort = { key: "rank", dir: 1 };
      state.predict.search = "";
      state.predict.direction = "all";
      state.predict.error = null;
      renderPredictResult();
      renderPredictError();
      const result = byId("mlPredictResult");
      if (result && typeof result.scrollIntoView === "function") result.scrollIntoView({ block: "start", behavior: "auto" });
      emitToast(`Opened saved prediction ${id}.`);
    } catch (error) {
      state.predict.error = errText(error);
      renderPredictError();
      emitToast(`Could not open prediction: ${state.predict.error}`, "error");
    } finally {
      state.predict.openLoading = null;
    }
  }

  return {predictDateContext,validatePredictDate,loadPredictDetail,preparePredictTab,refreshPredictions,generatePrediction,openPrediction};
}
