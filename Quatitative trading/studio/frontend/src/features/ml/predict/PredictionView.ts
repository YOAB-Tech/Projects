import {savedInputs,type SavedDesign} from '../inputDesign';
import {finiteNumber as finite} from '../../../shared/format';
import type {DateContext} from './PredictionController';
import type {PredictionActions} from './PredictionResult';
import type {PredictionModel} from '../../../workspaces';
interface TargetSpec{output?:string;decision_phase?:string;reference_field?:string;target_field?:string}
interface Model{input_design?:SavedDesign|null;model_id:string;name?:string;architecture?:string;horizon?:number;target_spec?:TargetSpec;dataset?:{symbols?:{key:string}[];price_basis?:string;selected_logical_features?:string[]};config?:{dataset?:{horizon?:number}};split?:{model_ready_cutoff?:string;test_start?:string};created_at?:string}
interface PredictionWireRow extends Record<string,unknown>{code?:string;name?:string;sector?:string;direction?:string;target_date?:string;unit?:string}
interface PredictionRecord{input_design?:SavedDesign|null;prediction_id:string;model_id?:string;model_name?:string;architecture?:string;created_at?:string;prediction_date?:string;classification?:string;target_spec?:TargetSpec;target_date?:string;horizon?:number;universe?:string;count?:number;rows?:PredictionWireRow[];excluded?:Record<string,unknown>;uncertainty?:{supported?:boolean;half_width?:number;level?:number;n_validation_residuals?:number;method?:string};warnings?:string[];eligible_for_research?:boolean;price_basis?:string;target_date_reason?:string;opening_snapshot_id?:string;opening_source?:string;opening_observed_at?:string;model_ready_cutoff?:string;model_created_at?:string}
interface State{loaded:boolean;models:Model[];selectedModelId?:string;universeOptions:{value:string;label:string}[];predictions:PredictionRecord[];predict:{modelId:string|null;detail:Model|null;detailError:string|null;date:string;universe:string;detailLoading:boolean;loading:boolean;openingText?:string;list:PredictionRecord[];historyError:string;error:string|null;prediction:PredictionRecord|null;search:string;direction:string;sort:{key:string;dir:number}}}
type UI=Pick<typeof import('../../../index'),'renderMlOptions'|'renderMlModelInfo'|'renderMlHistory'|'renderMlStatusAlert'|'renderMlPredictResult'>;
interface Dependencies{state:State;ui:UI;byId:(id:string)=>HTMLElement|null;predictDateContext:()=>DateContext|null;validatePredictDate:(date:string,ctx:DateContext|null)=>string;openPrediction:(id:string)=>void;handleAction:(action:string,element:HTMLElement|null)=>unknown;archLabel:(arch:unknown)=>string;fmtDateTime:(value:unknown)=>string;fmtInt:(value:unknown)=>string;fmtNum:(value:unknown,digits?:number)=>string;fmtPct:(value:unknown,digits?:number,signed?:boolean)=>string;formatInteger:(value:unknown)=>string;tone:(value:unknown)=>string;emitToast:(message:string,type?:string)=>void}
export function createMlPredictionView({state,ui,byId,predictDateContext,validatePredictDate,openPrediction,handleAction,archLabel,fmtDateTime,fmtInt,fmtNum,fmtPct,formatInteger,tone,emitToast}:Dependencies){
  function syncPredictModelOptions() {
    const select = byId("mlPredictModel") as HTMLSelectElement|null;
    if (!select) return;
    let id = state.predict.modelId;
    if (!state.models.some((model) => model.model_id === id)) {
      const preferred = state.selectedModelId && state.models.some((model) => model.model_id === state.selectedModelId) ? state.selectedModelId : null;
      id = preferred || state.models[0]?.model_id || null;
    }
    if (state.predict.modelId !== id) {
      state.predict.detail = null;
      state.predict.detailError = null;
      state.predict.date = "";
    }
    state.predict.modelId = id;
    ui.renderMlOptions(select,state.models.length
      ? state.models.map((model) => ({value:model.model_id,label:`${model.name || model.model_id} | ${archLabel(model.architecture)}`}))
      : [{value:"",label:"No trained models"}],id||"");
    select.disabled = !state.models.length;
    if (id) select.value = id;
  }
  function renderPredictUniverseOptions() {
    const select = byId("mlPredictUniverse") as HTMLSelectElement|null;
    if (!select) return;
    const options = [{ value: "model", label: "Model universe (all supported stocks)" }, ...(state.universeOptions || []).filter((option) => option.value !== "model")];
    if (!options.some((option) => option.value === state.predict.universe)) state.predict.universe = "model";
    ui.renderMlOptions(select,options,state.predict.universe);
    updatePredictUniverseNote();
  }
  function updatePredictUniverseNote() {
    const note = byId("mlPredictUniverseNote");
    if (!note) return;
    const universe = state.predict.universe;
    const label = (state.universeOptions || []).find((option) => option.value === universe)?.label || universe;
    if (universe === "model") {
      note.textContent = "Model universe scores every stock the model supports on the chosen session. Predictions are always restricted to the model's trained universe.";
    } else if (universe === "all") {
      note.textContent = "All local stocks is intersected with the model's trained universe by the backend; stocks outside the model are counted as excluded. Choose a saved universe to narrow further.";
    } else {
      note.textContent = `The backend intersects ${label} with the model's trained universe. Stocks outside the model are reported as excluded (outside_model_universe). Predictions are restricted to stocks the model supports.`;
    }
  }
  function promptForModel() {
    if (state.predict.loading) return "Generating predictions...";
    if (!state.loaded) return "The workspace is still loading.";
    if (!state.models.length) return "Train a model before generating predictions.";
    if (!state.predict.modelId) return "Select a trained model.";
    if (state.predict.detailLoading) return "Loading the model's available dates...";
    if (state.predict.detailError) return `Model details unavailable: ${state.predict.detailError}`;
    if (!state.predict.detail) return "Select a trained model.";
    const ctx = predictDateContext();
    const dateError = validatePredictDate(state.predict.date, ctx);
    if (dateError) return dateError;
    if (state.predict.detail?.target_spec?.decision_phase === "open" && !(byId("mlPredictDiagnostic") as HTMLInputElement|null)?.checked)
      return "Enable diagnostics: opening quote provenance is not independently verified.";
    return "";
  }
  function updatePredictGenerateButton() {
    const button = byId("mlPredictGenerate") as HTMLButtonElement|null;
    if (!button) return;
    const reason = promptForModel();
    button.disabled = Boolean(reason);
    button.title = reason || "Generate predictions for the selected session.";
  }
  function updatePredictDateUI() {
    const input = byId("mlPredictDate") as HTMLInputElement|null;
    const errorNode = byId("mlPredictDateError");
    const ctx = predictDateContext();
    const detail = state.predict.detail;
    if (input) {
      input.disabled = !detail;
      if (detail && ctx) {
        if (ctx.spanStart) input.min = ctx.spanStart; else input.removeAttribute("min");
        if (ctx.maxDate) input.max = ctx.maxDate; else input.removeAttribute("max");
      } else {
        input.removeAttribute("min");
        input.removeAttribute("max");
      }
      if (input.value !== (state.predict.date || "")) input.value = state.predict.date || "";
      input.setAttribute("aria-invalid", String(Boolean(detail && validatePredictDate(state.predict.date, ctx))));
    }
    const message = !detail ? "" : validatePredictDate(state.predict.date, ctx);
    if (errorNode) {
      errorNode.hidden = !message;
      errorNode.textContent = message || "";
    }
    for (const id of ["mlPredictLatest", "mlPredictModelEnd"]) {
      const button = byId(id) as HTMLButtonElement|null;
      if (button) button.disabled = !detail;
    }
    updatePredictGenerateButton();
  }
  function updatePredictModelInfo() {
    const target=byId("mlPredictModelInfo");if(!target)return;
    const actions={edit:(value:string)=>{state.predict.openingText=value;},retry:()=>void handleAction("predict-reload-model",null)};
    const message=(text:string,error=false)=>ui.renderMlModelInfo(target,null,{text,error},actions);
    if(!state.models.length){message("No trained models yet. Train a model in the Training tab before running inference.");return;}
    if(state.predict.detailLoading){message("Loading selected model details and available dates...");return;}
    if(state.predict.detailError){message(state.predict.detailError,true);return;}
    const detail=state.predict.detail;if(!detail){message("Select a trained model to inspect its span and available prediction dates.");return;}
    const ctx=predictDateContext(),data=detail.dataset||{},stocks=Array.isArray(data.symbols)?data.symbols.length:null,savedUniverse=state.predict.universe;
    const universe=savedUniverse==="model"||!savedUniverse?"model's trained universe":savedUniverse==="all"?"all local stocks intersected with the model's trained universe":`${savedUniverse} intersected with the model's trained universe`;
    const afterPanel=state.predict.date&&ctx&&state.predict.date>ctx.panelEnd?`Selected date ${state.predict.date} is after the training panel end (${ctx.panelEnd}); inference will build an extended feature panel from the local cache on first use, which can take longer.`:"";
    const opening=detail.target_spec?.decision_phase==="open"?{text:state.predict.openingText||"",basis:data.price_basis||"",placeholder:JSON.stringify({session:state.predict.date||"YYYY-MM-DD",previous_session:"YYYY-MM-DD",observed_at:(state.predict.date||"YYYY-MM-DD")+"T09:30:00+08:00",basis:data.price_basis,source:"manual",prices:Object.fromEntries((data.symbols||[]).map(item=>[item.key,null]))},null,2)}:undefined;
    ui.renderMlModelInfo(target,{name:detail.name||detail.model_id||"",arch:archLabel(detail.architecture),inputs:savedInputs(detail.input_design),span:`${ctx?.spanStart||"-"} -> ${ctx?.panelEnd||"-"}`,horizon:`${fmtInt(detail.horizon??detail.config?.dataset?.horizon)}-session horizon | ${detail.target_spec?.decision_phase||"close"} → ${detail.target_spec?.output||"return"}`,support:stocks!==null?`${fmtInt(stocks)} supported stocks`:`${fmtInt(data.selected_logical_features?.length)} features`,latest:ctx?.latest||"-",cutoff:`Simulated label cutoff ${detail.split?.model_ready_cutoff||"unverified"} · Test starts ${detail.split?.test_start||"-"} · Model created ${fmtDateTime(detail.created_at)}`,universe,afterPanel,opening},null,actions);
  }
  function predictionUniverseLabel(value:unknown) {
    if (!value || value === "model") return "Model universe";
    const option = (state.universeOptions || []).find((item) => item.value === value);
    return option ? option.label : String(value);
  }
  function renderPredictHistory() {
    const target=byId("mlPredictHistory");if(!target)return;
    const list=Array.isArray(state.predict.list)?state.predict.list:state.predictions;
    ui.renderMlHistory(target,list.map(item=>({id:item.prediction_id,created:fmtDateTime(item.created_at),name:item.model_name||item.model_id||"-",architecture:archLabel(item.architecture),origin:item.prediction_date||"-",classification:item.classification||"unverified_legacy",target:item.target_spec?`${item.target_spec.decision_phase} → ${item.target_spec.output}`:"Legacy",targetDate:item.target_date||"-",horizon:fmtInt(item.horizon),universe:predictionUniverseLabel(item.universe),universeTitle:item.universe||"",count:fmtInt(item.count)})),state.predict.historyError,fmtInt(list.length),openPrediction);
  }
  function renderPredictError() {
    const node = byId("mlPredictError");
    if (!node) return;
    node.hidden = !state.predict.error;
    ui.renderMlStatusAlert(node,"Prediction failed",state.predict.error||"");
  }
  function predictionSortValue(row:PredictionWireRow, key:string) {
    const value = key==="reference_value" ? (row.reference_value ?? row.reference_close) : key==="predicted_value" ? (row.unit==="decimal_return" ? row.predicted_close : (row.predicted_value ?? row.predicted_close)) : key==="predicted_relative_move" ? (row.predicted_relative_move ?? row.predicted_return) : row[key];
    if (value === null || value === undefined) return null;
    if (["rank", "reference_close", "predicted_close", "predicted_return", "reference_value", "predicted_value", "predicted_relative_move", "uncertainty_return"].includes(key)) {
      const parsed = finite(value);
      return parsed === null ? null : parsed;
    }
    return String(value);
  }
  function filteredPredictionRows() {
    const prediction = state.predict.prediction;
    if (!prediction) return [];
    const needle = state.predict.search.trim().toLowerCase();
    const direction = state.predict.direction;
    let rows:(PredictionWireRow&{_index:number})[] = (Array.isArray(prediction.rows) ? prediction.rows : []).map((row, index) => ({ ...row, _index: index }));
    if (needle) rows = rows.filter((row) => [row.code, row.name].filter(Boolean).join(" ").toLowerCase().includes(needle));
    if (direction !== "all") rows = rows.filter((row) => String(row.direction || "").toLowerCase() === direction);
    const { key, dir } = state.predict.sort;
    rows.sort((a, b) => {
      const av = predictionSortValue(a, key);
      const bv = predictionSortValue(b, key);
      if (av === null && bv === null) return (a._index || 0) - (b._index || 0);
      if (av === null) return 1;
      if (bv === null) return -1;
      if (typeof av === "number" && typeof bv === "number") return (av - bv) * dir;
      return String(av).localeCompare(String(bv)) * dir;
    });
    return rows;
  }
  function predictionTableView(prediction:PredictionRecord):{count:string;table:PredictionModel} {
    const allRows = Array.isArray(prediction.rows) ? prediction.rows : [];
    const rows = filteredPredictionRows();
    const hasFilter=Boolean(state.predict.search.trim())||state.predict.direction!=="all";
    const count=hasFilter?`Showing ${formatInteger(rows.length)} of ${formatInteger(allRows.length)} ranked rows`:`${formatInteger(allRows.length)} ranked rows`;
    const sort = state.predict.sort;
    const targetSpec = prediction.target_spec || {output:"return",reference_field:"close",target_field:"close"};
    const headers = ([
      ["rank", "Rank", true], ["code", "Code", false], ["name", "Name", false],
      ["reference_value", `Reference ${targetSpec.reference_field}`, true], ["predicted_value", targetSpec.output === "return" ? "Implied close" : targetSpec.output === "excess_return" ? "Predicted excess return" : `Predicted ${targetSpec.target_field}`, true],
      ["predicted_relative_move", targetSpec.output === "return" ? "Predicted return" : "Relative move", true], ["direction", "Direction", false], ["uncertainty_return", "Uncertainty", true],
    ] as [string,string,boolean][]).map(([key, label, numeric]) => ({key, label, numeric, sorted: sort.key === key, dir: sort.dir}));
    const level = finite(prediction.uncertainty?.level);
    const levelLabel = level === null ? "Calibrated" : `${Math.round(level * 100)}%`;
    const body = rows.map((row) => {
      const rank = finite(row.rank) ?? (row._index + 1);
      const direction = String(row.direction || "Flat");
      const half = finite(row.uncertainty_return);
      let uncertaintyTitle = "";
      if (half !== null) {
        const low = finite(row.interval_low), high = finite(row.interval_high);
        uncertaintyTitle = low !== null && high !== null
          ? (targetSpec.output === "excess_return"
            ? `${levelLabel} excess interval ${fmtPct(low, 2, true)} to ${fmtPct(high, 2, true)}`
            : `${levelLabel} price interval ${fmtNum(low, 2)} to ${fmtNum(high, 2)} (reference ${fmtNum(row.reference_value ?? row.reference_close, 2)})`)
          : `${levelLabel} interval half-width +/-${fmtPct(half, 2, false)} of the reference price`;
      }
      return {
        key: `${row.code || ""}:${row._index}`, code: row.code || "", rank: fmtInt(rank), top: rank <= 3,
        name: row.name || "-", title: row.sector || row.name || "", reference: fmtNum(row.reference_value ?? row.reference_close, 2),
        predicted: targetSpec.output === "excess_return" ? fmtPct(row.predicted_value, 2, true) : fmtNum(targetSpec.output === "return" ? row.predicted_close : (row.predicted_value ?? row.predicted_close), 2), returnText: fmtPct(row.predicted_relative_move ?? row.predicted_return, 2, true), returnTone: tone(finite(row.predicted_relative_move ?? row.predicted_return)),
        direction, directionClass: direction.toLowerCase(), uncertaintyMissing: half === null,
        uncertaintyText: half === null ? "-" : `+/- ${fmtPct(half, 2, false)}`, uncertaintyTitle,
      };
    });
    return {count,table:{headers,rows:body,empty:!allRows.length?"This prediction run contains no ranked rows.":!rows.length?"No rows match the current search or direction filter.":""}};
  }
  function renderPredictResult() {
    const target = byId("mlPredictResult");
    if (!target) return;
    const actions:PredictionActions={
      search:value=>{state.predict.search=value;renderPredictResult();},
      direction:value=>{state.predict.direction=value;renderPredictResult();},
      sort:key=>{if(state.predict.sort.key===key)state.predict.sort.dir*=-1;else state.predict.sort={key,dir:["predicted_return","reference_close","predicted_close","uncertainty_return"].includes(key)?-1:1};renderPredictResult();}
    };
    const prediction = state.predict.prediction;
    if (!prediction) {
      ui.renderMlPredictResult(target,null,actions);
      return;
    }
    const rows = Array.isArray(prediction.rows) ? prediction.rows : [];
    const excluded = prediction.excluded && typeof prediction.excluded === "object" ? prediction.excluded : {};
    const excludedLabels:Record<string,string> = { outside_model_universe: "outside model universe", non_tradable: "non-tradable", incomplete_window: "incomplete window" };
    const excludedTotal = Object.values(excluded).reduce<number>((sum, value) => sum + (finite(value) || 0), 0);
    const excludedText = Object.entries(excluded).length
      ? Object.entries(excluded).map(([key, value]) => `${excludedLabels[key] || key.replaceAll("_", " ")} ${fmtInt(value)}`).join(" | ")
      : "none reported";
    const upCount = rows.filter((row) => String(row.direction).toLowerCase() === "up").length;
    const downCount = rows.filter((row) => String(row.direction).toLowerCase() === "down").length;
    const flatCount = rows.length - upCount - downCount;
    const uncertainty = prediction.uncertainty || {};
    const supported = uncertainty.supported === true && finite(uncertainty.half_width) !== null;
    const level = finite(uncertainty.level);
    const levelLabel = level === null ? "Calibrated" : `${Math.round(level * 100)}%`;
    const uncertaintyText = supported
      ? `${levelLabel} split-conformal interval with half-width +/-${fmtPct(uncertainty.half_width, 2, false)} in relative units, fitted on ${fmtInt(uncertainty.n_validation_residuals)} calibration residuals${uncertainty.method ? ` (${uncertainty.method})` : ""}. Hover or focus an uncertainty value for the interval.`
      : "Calibrated prediction intervals are unavailable for this model, so the uncertainty column shows -. Point forecasts are still shown.";
    const warnings = Array.isArray(prediction.warnings) ? prediction.warnings : [];
    const directionCounts = flatCount ? `${formatInteger(upCount)} up | ${formatInteger(downCount)} down | ${formatInteger(flatCount)} flat` : `${formatInteger(upCount)} up | ${formatInteger(downCount)} down`;
    ui.renderMlPredictResult(target,{id:prediction.prediction_id||"",name:prediction.model_name||prediction.model_id||"Model",architecture:prediction.architecture||"",architectureLabel:archLabel(prediction.architecture),
      origin:prediction.prediction_date||"-",target:prediction.target_date||rows[0]?.target_date||prediction.target_date_reason||"Unknown",
      horizon:`${fmtInt(prediction.horizon)}-session horizon | ${prediction.target_spec?.decision_phase||"close"} → ${prediction.target_spec?.output||"return"}`,
      basis:[prediction.price_basis||"Legacy basis",savedInputs(prediction.input_design)].filter(Boolean).join(" · "),universe:predictionUniverseLabel(prediction.universe),created:fmtDateTime(prediction.created_at),
      stats:[["Rows scored",fmtInt(prediction.count??rows.length),"stocks with a complete tradable window"],["Direction split",directionCounts,predictedCountLabel(flatCount)],["Excluded",fmtInt(excludedTotal),excludedText],
        [prediction.eligible_for_research?"Simulated research":"Diagnostic only",prediction.classification||"unverified_legacy",`Simulated cutoff ${prediction.model_ready_cutoff||"unverified"} · Model created ${fmtDateTime(prediction.model_created_at)}`]],
      snapshot:prediction.opening_snapshot_id?{id:prediction.opening_snapshot_id,source:prediction.opening_source||"",observed:prediction.opening_observed_at||""}:undefined,
      uncertainty:uncertaintyText,warnings,search:state.predict.search,direction:state.predict.direction,...predictionTableView(prediction)},actions);
  }
  function predictedCountLabel(flatCount:number) {
    return flatCount ? "includes flat (zero-return) forecasts" : "all forecasts are up or down";
  }
  function useQuickPredictDate(kind:string) {
    const ctx = predictDateContext();
    if (!ctx) { updatePredictDateUI(); return; }
    const target = kind === "latest" ? ctx.latest : (ctx.usable[ctx.usable.length - 1] || ctx.panelEnd);
    if (!target) { emitToast("No prediction date is available for this model.", "error"); return; }
    state.predict.date = target;
    const input = byId("mlPredictDate") as HTMLInputElement|null;
    if (input) input.value = target;
    state.predict.error = null;
    renderPredictError();
    updatePredictDateUI();
  }
return {syncPredictModelOptions,renderPredictUniverseOptions,updatePredictUniverseNote,promptForModel,updatePredictGenerateButton,updatePredictDateUI,updatePredictModelInfo,predictionUniverseLabel,renderPredictHistory,renderPredictError,predictionSortValue,filteredPredictionRows,predictionTableView,renderPredictResult,useQuickPredictDate};
}
