import {savedInputs,type SavedDesign} from '../inputDesign';
import {finiteNumber as finite} from '../../../shared/format';
import {epochLineChartSvg,stockPriceChartSvg,scatterChartSvg,residualHistogramSvg,fmtAxis} from './PlotModels';
import type {EvalView,EvalCell,EvalTable,EvalActions,EvalMessage,PlotModel} from './Evaluation';
import type {ModelCompareMessage,CompareCell,CompareRow} from '../models/ModelCompare';
import type {MlModelView} from '../models/MlLists';
type Metrics=Record<string,unknown>;
interface Baseline{label?:string;description?:string;skipped?:boolean;metrics?:Metrics}
type Baselines=Record<string,Baseline|string|undefined>&{model_common_cohort?:Baseline;error?:string};
interface Config{dataset?:Record<string,unknown>;features?:Record<string,unknown>&{selected?:string[]};model?:Record<string,unknown>;validation?:Record<string,unknown>}
interface Manifest{input_design?:SavedDesign|null;model_id?:string;name?:string;architecture?:string;created_at?:string;dataset_id?:string;horizon?:number;lookback?:number;target_spec?:{output?:string;decision_phase?:string};dataset?:{price_basis?:string};training?:Metrics;split?:{split_version?:number;test_start?:string;test_end?:string;train_start?:string;train_end?:string;validation_start?:string;validation_end?:string;purge_sessions?:number;method?:string;folds?:unknown[]};calibration?:Calibration;metrics?:Metrics;validation?:Metrics;baselines?:Baselines;walk_forward_validation?:{folds?:number};importance_method?:string;config?:Config}
interface Calibration{supported?:boolean;level?:number;half_width?:number;n?:number;method?:string;reason?:string}
interface Model extends Manifest{model_id:string;description?:string;duration_seconds?:number;train_samples?:number;validation_samples?:number;test_samples?:number}
interface EvalRow{symbol?:string;name?:string;date?:string;target_date?:string;unit?:string;reference_value?:unknown;reference_close?:unknown;predicted_value?:unknown;actual_value?:unknown;predicted_close?:unknown;actual_close?:unknown;predicted_relative_move?:unknown;actual_relative_move?:unknown;predicted_return?:unknown;actual_return?:unknown}
interface Evaluation{manifest?:Manifest;metrics?:{test?:Metrics;validation?:Metrics;walk_forward_validation?:{metrics?:Metrics;samples?:number};baselines?:Baselines;calibration?:Calibration;counts?:Metrics};test_rows?:EvalRow[];test_meta?:{rows?:number;test_start?:string;test_end?:string};history?:{epochs?:{epoch?:number;train_loss?:number;val_loss?:number;best_epoch?:number}[];published_fold?:number};importance?:{features?:{importance?:unknown;label?:string;feature?:string}[];method?:string;error?:string}}
interface State{models:Model[];eval:{modelId:string|null;data:Evaluation|null;loading:boolean;error:string|null;symbol:string|null};modelsUi:{compare:Set<string>;compareData:{results:{id:string;evaluation?:Evaluation;error?:string}[]}|null;compareLoading:boolean;compareError:string|null;search:string;sort:string;highlight:string|null};modelActionError?:string}
type UI=Pick<typeof import('../../../index'),'renderMlOptions'|'renderMlPlot'|'renderMlEvaluation'|'renderMlStatusAlert'|'renderMlModels'|'renderMlModelCompare'>;
type Format=(v:unknown,digits?:number,signed?:boolean)=>string;
interface Dependencies{state:State;ui:UI;byId:(id:string)=>HTMLElement|null;fmtInt:Format;fmtNum:Format;fmtPct:Format;fmtRaw:Format;fmtSigned:Format;fmtSig:Format;fmtDateTime:Format;fmtDuration:Format;fmtIsoDate:Format;shortId:(v:unknown,head?:number,tail?:number)=>string;metricText:(key:string,value:unknown,kind:string)=>string;handleAction:(action:string,element:HTMLElement|null)=>unknown;goToTab:(tab:string)=>void;handleModelAction:(action:string,id:string)=>void;emitToast:(message:string,type?:string)=>void;fieldTitles:Record<string,string>}
export function createMlEvaluationView({state,ui,byId,fmtInt,fmtNum,fmtPct,fmtRaw,fmtSigned,fmtSig,fmtDateTime,fmtDuration,fmtIsoDate,shortId,metricText,handleAction,goToTab,handleModelAction,emitToast,fieldTitles}:Dependencies){
  function renderEvalToolbar() {
    const select = byId("mlEvalModel") as HTMLSelectElement|null;
    if (!select) return;
    const models = state.models;
    let id = state.eval.modelId;
    if (!models.some((model) => model.model_id === id)) {
      id = models[0]?.model_id || null;
      state.eval.modelId = id;
    }
    ui.renderMlOptions(select,models.length
      ? models.map((model) => ({value:model.model_id,label:`${model.name || model.model_id} | ${model.architecture === "gru" ? "GRU" : "LightGBM"} | ${fmtIsoDate(model.created_at)}`}))
      : [{value:"",label:"No trained models"}],id||"");
    select.disabled = !models.length || state.eval.loading;
    const reload = byId("mlEvalReload") as HTMLButtonElement|null;
    if (reload) reload.disabled = !models.length || state.eval.loading;
    const meta = byId("mlEvalMeta");
    if (meta) {
      if (!models.length) meta.textContent = "No saved models yet. Train a model in the Training tab.";
      else if (state.eval.loading) meta.textContent = "Loading evaluation...";
      else if (state.eval.error) meta.textContent = "Evaluation unavailable - reload or pick another model.";
      else if (state.eval.data) meta.textContent = `${state.eval.data.manifest?.name || id} | evaluated on the locked test block | ${fmtInt(state.eval.data.test_rows?.length)} test rows`;
      else meta.textContent = "Select a model to load its evaluation.";
    }
  }
  function evalUniqueSymbols(rows:EvalRow[]) {
    const seen = new Map<string,{symbol:string;name:string}>();
    for (const row of rows) {
      if (!row || !row.symbol || seen.has(row.symbol)) continue;
      seen.set(row.symbol, { symbol: row.symbol, name: row.name || row.symbol });
    }
    return [...seen.values()].sort((a, b) => String(a.symbol).localeCompare(String(b.symbol)));
  }
  function renderEvalStockChart() {
    const wrap=byId("mlEvalStockWrap");if(!wrap)return;
    const data=state.eval.data;
    if(!data){ui.renderMlPlot(wrap,{},"stock");return;}
    const rows=Array.isArray(data.test_rows)?data.test_rows:[],symbol=state.eval.symbol;
    const stockRows=rows.filter(row=>row.symbol===symbol).sort((a,b)=>String(a.date||"").localeCompare(String(b.date||"")));
    if(!stockRows.length){ui.renderMlPlot(wrap,{message:"No test rows for this stock."},"stock");return;}
    const chart=stockPriceChartSvg(stockRows,fmtNum);
    if(stockRows[0].unit==="decimal_excess_return"){
      ui.renderMlPlot(wrap,{chart,legend:[["key-pred","Predicted excess"],["key-actual","Actual excess"]],note:"Excess return (%) over the model benchmark across the forecast horizon."},"stock");return;
    }
    ui.renderMlPlot(wrap,chart?{chart,legend:[["key-ref","Reference price"],["key-pred","Predicted target price"],["key-actual","Actual target price"]],
      note:`${stockRows[0].name||symbol} (${symbol}) | ${stockRows.length} test forecasts | prices in the model adjusted basis (not raw execution prices). The reference uses the selected decision clock; predicted and actual target prices resolve at the chosen target date. Hover points for values.`}:{message:"Not enough price observations to draw this stock."},"stock");
  }
  function renderEval() {
    const target=byId("mlEvalContent");if(!target)return;
    renderEvalToolbar();
    const actions:EvalActions={action:action=>void handleAction(action,null),goto:goToTab,symbol:symbol=>{state.eval.symbol=symbol;renderEvalStockChart();}};
    const empty=(kind:EvalMessage["kind"],message:string)=>ui.renderMlEvaluation(target,null,actions,{kind,message});
    if(!state.models.length){empty("no-model","Evaluation becomes available as soon as a training run completes.");return;}
    if(state.eval.loading){empty("empty","Loading evaluation for the selected model...");return;}
    if(state.eval.error){empty("error",state.eval.error);return;}
    const data=state.eval.data;if(!data){empty("empty","Select a trained model to inspect its evaluation.");return;}
    const manifest=data.manifest||{},metrics=data.metrics||{},test=metrics.test||manifest.metrics||{},validation=metrics.validation||manifest.validation||{};
    const walkForward=metrics.walk_forward_validation||null,baselines=metrics.baselines||manifest.baselines||{},history=data.history||{},importance=data.importance||{};
    const rows=Array.isArray(data.test_rows)?data.test_rows:[],testMeta=data.test_meta||{},training=manifest.training||{},split=manifest.split||{};
    const calibration=(manifest.split?.split_version??0)>=3?(manifest.calibration||metrics.calibration||{}):{supported:false,reason:"Legacy selection residuals are not independent calibration."};
    const isGru=(manifest.architecture||"gru")==="gru",modelName=manifest.name||manifest.model_id||"Model",counts=metrics.counts||{};
    const excess=manifest.target_spec?.output==="excess_return",nTest=finite(test.n)??finite(testMeta.rows)??rows.length;
    const testStart=testMeta.test_start||split.test_start||"-",testEnd=testMeta.test_end||split.test_end||"-";
    const kpi=(label:string,value:string,small:string,options:Partial<EvalView["kpis"][number]>={})=>({label,value,small,...options});
    const kpis=[
      kpi("MAE",metricText("mae",test.mae,"pct"),`mean absolute relative error | raw ${fmtRaw(test.mae,5)}`),
      kpi("RMSE",metricText("rmse",test.rmse,"pct"),`root mean squared error | raw ${fmtRaw(test.rmse,5)}`),
      kpi("R2",metricText("r2",test.r2,"r2"),"1 = perfect; 0 = test mean"),
      kpi("Directional accuracy",metricText("directional_accuracy",test.directional_accuracy,"acc"),"share of rows matching target move sign"),
      kpi("IC",test.ic==null?"-":fmtSigned(test.ic,4),"mean daily cross-sectional Pearson IC"),
      kpi("Rank IC",test.rank_ic==null?"-":fmtSigned(test.rank_ic,4),"mean daily cross-sectional Spearman IC"),
      kpi("Test rows",fmtInt(nTest),`${fmtInt(counts.test_samples??rows.length)} saved test predictions`),
      kpi("Test window",`${testStart} -> ${testEnd}`,"locked chronological holdout | scored once",{text:true})
    ];
    const disclosures:EvalView["disclosures"]=[{title:"Validation vs test disclosure.",detail:`The validation block (${fmtInt(validation.n??training.validation_samples)} rows) selected the checkpoint and early stopping; uncertainty calibration uses a separate later purged block. The chronological test window (${fmtInt(nTest)} rows, ${testStart} -> ${testEnd}) was locked during training and is scored once below; baselines fit training data only and calibration uses its separate block. Do not tune on test results.`}];
    if(manifest.walk_forward_validation||walkForward)disclosures.push({title:"Walk-forward published fold:",warn:true,detail:`the reported model uses the last fold's best checkpoint (fold ${manifest.walk_forward_validation?.folds??split.folds?.length??"-"}). ${walkForward?.metrics?`Out-of-sample walk-forward metrics over ${fmtInt(walkForward.samples)} rows: MAE ${metricText("mae",walkForward.metrics.mae,"pct")}, R2 ${metricText("r2",walkForward.metrics.r2,"r2")}, Rank IC ${walkForward.metrics.rank_ic==null?"-":fmtSigned(walkForward.metrics.rank_ic,4)}.`:""} The test block remains isolated and is reported separately.`});
    const cell=(text:unknown,cls?:string,title?:string,strong?:boolean):EvalCell=>({text:String(text??""),cls,title,strong});
    const validationTable={headers:["Metric","Validation","Test (locked)",...(walkForward?.metrics?["Walk-forward OOS"]:[])],
      rows:[["MAE","mae","pct"],["RMSE","rmse","pct"],["R2","r2","r2"],["Directional accuracy","directional_accuracy","acc"],["IC","ic","corr"],["Rank IC","rank_ic","corr"],["N","n","n"]].map(([label,key,kind])=>({cells:[cell(label),cell(metricText(key,validation[key],kind),"num"),cell(metricText(key,test[key],kind),"num",undefined,true),...(walkForward?.metrics?[cell(metricText(key,walkForward.metrics[key],kind),"num")]:[])]})),
      note:"Validation metrics come from the published checkpoint's validation block. Errors use relative moves. R2 compares against the test mean. Raw MAE/RMSE are shown in the KPI cards."};
    const calibrationText=calibration.supported?`${fmtPct(calibration.level??0.9,0,false)} interval | half-width +/-${fmtPct(calibration.half_width,2,false)} | ${fmtInt(calibration.n)} calibration residuals | ${calibration.method||"split conformal"}`:`Not available${calibration.reason?" | "+calibration.reason:""}`;
    const fact=(label:string,text:unknown,opts:Partial<EvalView["facts"][number]>={})=>({label,text:String(text??""),...opts});
    const facts=[
      fact("Model",modelName,{cls:"is-text"}),fact("Architecture",isGru?"GRU | sequence model":"LightGBM | tabular benchmark",{cls:"is-text"}),
      ...(manifest.input_design ? [fact("Saved inputs",savedInputs(manifest.input_design),{cls:"is-text"})] : []),
      fact("Created",fmtDateTime(manifest.created_at)),fact("Dataset",shortId(manifest.dataset_id||"",12,6),{title:manifest.dataset_id||""}),
      fact("Target",`${manifest.target_spec?.decision_phase||"close"} → ${manifest.target_spec?.output||"return"} · ${fmtInt(manifest.horizon)} sessions · ${manifest.dataset?.price_basis||"legacy"}`),
      ...(test.price_mae!=null?[fact("Price MAE / RMSE",`${fmtNum(test.price_mae,4)} / ${fmtNum(test.price_rmse,4)} adjusted units`)]:[]),
      split.train_start||split.validation_start||split.test_start?{label:"Split window",lines:[`train ${split.train_start||"-"} -> ${split.train_end||split.train_start||"-"}`,`validation ${split.validation_start||"-"} -> ${split.validation_end||split.validation_start||"-"}`,`test ${split.test_start||"-"} -> ${split.test_end||"-"}`]}:fact("Split window","-"),
      fact("Purge / method",`${fmtInt(split.purge_sessions)} sessions | ${split.method==="walk_forward"?"walk-forward":"chronological holdout"}`),
      fact("Epochs / rounds run",`${fmtInt(training.epochs_run)}${isGru?" epochs":" rounds"} | best ${fmtInt(training.best_epoch)}${training.early_stopping?" | patience "+fmtInt(training.patience):" | no early stopping"}`),
      fact("Duration / device",`${fmtDuration(training.duration_seconds)} | ${training.device||"-"} | seed ${fmtInt(training.seed)}`),
      fact("Samples",`${fmtInt(training.train_samples)} train | ${fmtInt(training.validation_samples)} validation | ${fmtInt(training.test_samples)} test`),fact("Calibration",calibrationText)
    ];
    const epochs=Array.isArray(history.epochs)?history.epochs:[];
    let loss:PlotModel={message:"No training history was recorded for this model."};
    if(epochs.length){
      const bestEpoch=finite(epochs.at(-1)?.best_epoch),chart=epochLineChartSvg({series:[
        {name:"Train loss",className:"ml-line-train",dotClass:"ml-dot-train",points:epochs.map(entry=>({x:Number(entry.epoch),y:finite(entry.train_loss)}))},
        {name:"Validation loss",className:"ml-line-val",dotClass:"ml-dot-val",points:epochs.map(entry=>({x:Number(entry.epoch),y:finite(entry.val_loss)}))}
      ],bestEpoch:bestEpoch===null?undefined:bestEpoch,xLabel:isGru?"Epoch":"Boosting round",yLabel:"Loss (standardised)",ariaLabel:"Train and validation loss for the published model"});
      loss=chart?{chart,legend:[["key-train","Train loss"],["key-val","Validation loss"]],heading:`${isGru?"Published fold":"Published model"} | ${epochs.length} ${isGru?"epochs":"rounds"}${history.published_fold?" | fold "+history.published_fold:""}${bestEpoch!==null?" | best "+fmtInt(bestEpoch):""}`,note:"Loss is in standardised target space; lower is better. The dashed marker shows the best epoch/round kept for the published checkpoint."}:{message:"No finite loss history was recorded for this model."};
    }
    const scatterChart=scatterChartSvg(rows);
    const scatter:PlotModel=scatterChart?{chart:scatterChart,metrics:[["Points",fmtInt(rows.length)],["MAE",metricText("mae",test.mae,"pct")],["IC pooled",test.ic_pooled==null?"-":fmtSigned(test.ic_pooled,4)],["<- closer to the diagonal is better; hover points for stock, date and returns"]]}:{message:"No finite predicted/actual return pairs in the saved test rows."};
    const baselineKeys=baselines&&typeof baselines==="object"?Object.entries(baselines):[],skipped:[string,Baseline][]=[],active:(Baseline&{key:string})[]=[];
    for(const [key,item] of baselineKeys){if(!item||typeof item!=="object"||key==="model_common_cohort")continue;if(item.skipped||!item.metrics){skipped.push([key,item]);continue;}active.push({key,...item});}
    let baselineTable:EvalTable;
    if(!baselineKeys.length||typeof baselines.error==="string")baselineTable={message:baselines?.error||"No baseline comparison was recorded for this model."};
    else if(!active.length)baselineTable={message:"All baselines were skipped."+(skipped.length?" "+skipped.map(([key,item])=>`${item.label||key}: ${item.description||"skipped"}`).join(" | "):"")};
    else {
      const defs:[string,string,string,boolean][]=[["mae","MAE","pct",true],["rmse","RMSE","pct",true],["r2","R2","r2",false],["directional_accuracy","Dir. acc","acc",false],["ic","IC","corr",false],["rank_ic","Rank IC","corr",false]];
      const shared=baselines.model_common_cohort?.metrics??test,contenders=[shared,...active.map(item=>item.metrics)],best:Record<string,number>={};
      for(const [key,,,lower] of defs){const values=contenders.map(m=>finite(m?.[key])).filter((value):value is number=>value!==null);if(values.length)best[key]=lower?Math.min(...values):Math.max(...values);}
      const metricCell=(m:Metrics|undefined,key:string,kind:string)=>{const value=finite(m?.[key]),isBest=value!==null&&best[key]!==undefined&&Math.abs(value-best[key])<=1e-12;return cell(metricText(key,m?.[key],kind),"num"+(isBest?" ml-best ml-best-cell":""),(fieldTitles[key]||"")+(isBest?" | best on test":""));};
      baselineTable={headers:["Strategy (test window)",...defs.map(([,label])=>label),"N"],rows:[
        {rowClass:"ml-baseline-row is-model",cells:[cell("This model"),...defs.map(([key,,kind])=>metricCell(shared,key,kind)),cell(fmtInt(shared.n??nTest),"num")]},
        ...active.map(item=>({rowClass:"ml-baseline-row",cells:[cell(item.label||item.key,"ml-wrap",item.description||""),...defs.map(([key,,kind])=>metricCell(item.metrics,key,kind)),cell(fmtInt(item.metrics?.n),"num")]}))
      ],note:"Baselines are scored on the same locked test rows. Highlighted cells are the best value in each column (lower is better for MAE/RMSE)."+(skipped.length?" Skipped: "+skipped.map(([key,item])=>`${item.label||key} - ${item.description||"not available"}`).join("; ")+".":"")+(active.some(item=>item.key==="zero_return")?" Zero-return's near-zero directional accuracy follows from sign(0) never matching a non-zero actual sign; compare MAE/RMSE instead.":"")};
    }
    const symbols=evalUniqueSymbols(rows);if(!symbols.some(item=>item.symbol===state.eval.symbol))state.eval.symbol=symbols[0]?.symbol||"";
    const stock={options:symbols.map(item=>({symbol:item.symbol,label:`${item.name} | ${item.symbol}`})),selected:state.eval.symbol||"",excess};
    const importanceFeatures=Array.isArray(importance.features)?importance.features.filter(item=>item&&finite(item.importance)!==null):[],maxImportance=importanceFeatures.reduce((max,item)=>Math.max(max,finite(item.importance)??0),0)||1,topFeatures=importanceFeatures.slice(0,14);
    const method=importance.method||manifest.importance_method||"";
    const importanceNote=method==="permutation_validation_mse"?"Increase in validation MSE when the feature's channels are permuted on validation windows. Higher is more important; the test block is not used.":method==="lightgbm_gain"?"Total LightGBM split gain attributed to this feature's input columns. Gain is not a direction of effect.":"Feature importance recorded with the saved model. Importance does not imply a direction of effect.";
    const importanceView=importance.error?{method,error:importance.error}:!topFeatures.length?{method,message:"No feature importance was recorded for this model."}:{method,rows:topFeatures.map(item=>{const value=finite(item.importance)??0,pct=Math.max(1,Math.min(100,value/maxImportance*100)),display=Math.abs(value)>=100?fmtNum(value,1):Math.abs(value)>=1?fmtRaw(value,3):fmtRaw(value,5);return {label:item.label||item.feature||"-",feature:item.feature||"",display,raw:String(item.importance),width:pct.toFixed(1)+"%",trackTitle:`${item.label||item.feature||""}: ${display}`};}),note:`${importanceNote} Top ${topFeatures.length} of ${importanceFeatures.length} feature${importanceFeatures.length===1?"":"s"} shown${importanceFeatures.length>topFeatures.length?" (by importance)":""}.`};
    const histChart=residualHistogramSvg(rows);
    let hist:PlotModel={message:"No finite residual pairs in the saved test rows."};
    if(histChart){
      const errors=rows.map(row=>{const predicted=finite(row.predicted_relative_move??row.predicted_return),actual=finite(row.actual_relative_move??row.actual_return);return predicted!==null&&actual!==null?(predicted-actual)*100:null;}).filter((value):value is number=>value!==null&&Number.isFinite(value));
      const mean=errors.reduce((sum,value)=>sum+value,0)/errors.length;
      hist={chart:histChart,metrics:[["mean residual",fmtAxis(mean)+"%"],["rows",fmtInt(errors.length)]],note:"Residual = predicted relative move - actual relative move in percentage points. A symmetric distribution centred near zero suggests little directional bias; heavy tails flag rows where the model missed large moves."};
    }
    ui.renderMlEvaluation(target,{disclosures,kpis,validation:validationTable,facts,loss,scatter,baselines:baselineTable,stock,importance:importanceView,hist},actions);
    renderEvalStockChart();
  }
  /* -- Model library ------------------------------------------------------- */
  function archLabel(arch:unknown) {
    return arch === "lightgbm" ? "LightGBM" : arch === "gru" ? "GRU" : String(arch || "-");
  }
  function setModelsAlert(message:string) {
    state.modelActionError = message || "";
    const target = byId("mlModelsAlert");
    if (!target) return;
    target.hidden = !message;
    ui.renderMlStatusAlert(target,"Model action failed",message||"");
  }
  function updateCompareBar() {
    const size = state.modelsUi.compare.size;
    const count = byId("mlModelCompareCount");
    if (count) count.textContent = `${size} of 3 selected for comparison`;
    const run = byId("mlModelCompareRun") as HTMLButtonElement|null;
    if (run) {
      run.disabled = size < 2 || size > 3 || state.modelsUi.compareLoading;
      run.textContent = state.modelsUi.compareLoading ? "Comparing..." : "Compare selected";
      run.title = size < 2 ? "Select two or three models to compare." : size > 3 ? "Compare up to three models." : "Compare test metrics and key configuration side by side.";
    }
    const clear = byId("mlModelCompareClear") as HTMLButtonElement|null;
    if (clear) clear.disabled = size === 0 || state.modelsUi.compareLoading;
  }
  function sortedModels(models:Model[]) {
    const list = models.slice();
    const metric = (model:Model, key:string) => finite(model.metrics?.[key]);
    const compareDesc = (a:number|null, b:number|null) => {
      if (a === null && b === null) return 0;
      if (a === null) return 1;
      if (b === null) return -1;
      return b - a;
    };
    const compareAsc = (a:number|null, b:number|null) => {
      if (a === null && b === null) return 0;
      if (a === null) return 1;
      if (b === null) return -1;
      return a - b;
    };
    switch (state.modelsUi.sort) {
      case "name": list.sort((a, b) => String(a.name || a.model_id).localeCompare(String(b.name || b.model_id))); break;
      case "r2": list.sort((a, b) => compareDesc(metric(a, "r2"), metric(b, "r2"))); break;
      case "mae": list.sort((a, b) => compareAsc(metric(a, "mae"), metric(b, "mae"))); break;
      case "rank_ic": list.sort((a, b) => compareDesc(metric(a, "rank_ic"), metric(b, "rank_ic"))); break;
      default: list.sort((a, b) => String(b.created_at || "").localeCompare(String(a.created_at || "")));
    }
    return list;
  }
  function modelCardView(model:Model):MlModelView {
    const test=model.metrics||{},selected=state.modelsUi.compare.has(model.model_id);
    return {id:model.model_id,name:model.name||model.model_id,description:model.description||"No experiment description saved with this model.",descriptionTitle:model.description||"",architecture:model.architecture||"",archLabel:archLabel(model.architecture),inputs:savedInputs(model.input_design),created:fmtDateTime(model.created_at),duration:fmtDuration(model.duration_seconds),horizon:fmtInt(model.horizon),lookback:fmtInt(model.lookback),selected,full:state.modelsUi.compare.size>=3&&!selected,highlight:state.modelsUi.highlight===model.model_id,metrics:[["MAE",metricText("mae",test.mae,"pct"),`Raw ${fmtRaw(test.mae,5)}`],["RMSE",metricText("rmse",test.rmse,"pct"),`Raw ${fmtRaw(test.rmse,5)}`],["R2",metricText("r2",test.r2,"r2"),"Test R2"],["Rank IC",test.rank_ic===null||test.rank_ic===undefined?"-":fmtSigned(test.rank_ic,4),"Test Rank IC"]],train:fmtInt(model.train_samples),validation:fmtInt(model.validation_samples),test:fmtInt(model.test_samples)};
  }
  function renderModelsList() {
    const target=byId("mlModelGrid");if(!target)return;
    const ids=new Set(state.models.map(model=>model.model_id));for(const id of [...state.modelsUi.compare])if(!ids.has(id))state.modelsUi.compare.delete(id);
    updateCompareBar();const needle=state.modelsUi.search.trim().toLowerCase();const filtered=sortedModels(state.models).filter(model=>!needle||[model.name,model.model_id,model.architecture,model.description].filter(Boolean).join(" ").toLowerCase().includes(needle));
    ui.renderMlModels(target,filtered.map(modelCardView),Boolean(state.models.length),state.modelsUi.search.trim(),{action:handleModelAction,toggle:toggleModelCompare,goto:()=>goToTab("training")});
  }
  function clearModelCompare() {
    state.modelsUi.compare.clear();
    state.modelsUi.compareData = null;
    state.modelsUi.compareError = null;
    state.modelsUi.compareLoading = false;
    renderModelsList();
    renderCompare();
  }
  function toggleModelCompare(id:string, checked:boolean) {
    if (!id || !state.models.some((model) => model.model_id === id)) return;
    if (checked) {
      if (state.modelsUi.compare.size >= 3) {
        renderModelsList();
        emitToast("Compare up to three models at a time.", "error");
        return;
      }
      state.modelsUi.compare.add(id);
    } else {
      state.modelsUi.compare.delete(id);
    }
    state.modelsUi.compareData = null;
    state.modelsUi.compareError = null;
    renderModelsList();
    renderCompare();
  }
  function renderCompare() {
    const target = byId("mlModelCompare");
    if (!target) return;
    updateCompareBar();
    const close=()=>void handleAction("compare-clear",null);
    const empty=(message?:ModelCompareMessage)=>ui.renderMlModelCompare(target,null,close,message);
    if(state.modelsUi.compareLoading){empty({loading:true,message:"Loading evaluations for comparison..."});return;}
    if(state.modelsUi.compareError){empty({title:"Comparison failed",message:state.modelsUi.compareError});return;}
    const data=state.modelsUi.compareData;
    if(!data){empty();return;}
    const failed = data.results.filter((item) => item.error || !item.evaluation);
    const items = data.results.filter((item) => item.evaluation).map((item) => {
      const evaluation = item.evaluation!;
      const manifest = evaluation.manifest || {};
      const metrics = evaluation.metrics || {};
      return {
        id: item.id,
        manifest,
        config: manifest.config || {},
        test: metrics.test || manifest.metrics || {},
        validation: metrics.validation || manifest.validation || {},
        training: manifest.training || {},
        split: manifest.split || {},
        name: manifest.name || item.id,
      };
    });
    const warning=failed.map(item=>`${state.models.find(model=>model.model_id===item.id)?.name||item.id}: ${item.error||"missing evaluation"}`).join(" | ");
    if(items.length<2){empty({title:"Comparison unavailable",message:"At least two models need a readable evaluation. "+warning});return;}
    const columns=items.map(item=>({id:item.id,name:item.name,meta:`${archLabel(item.manifest.architecture)} | ${shortId(item.id,10,4)} | ${fmtIsoDate(item.manifest.created_at)}`}));
    type Item=typeof items[number];
    const display=(value:unknown)=>String(value??"");
    const row=(label:string,fn:(item:Item)=>CompareCell):CompareRow=>({label,cells:items.map(fn)});
    const sectionRow=(section:string):CompareRow=>({section});
    const metricRow=(label:string,key:string,kind:string,source:"test"|"validation")=>row(label,item=>display(metricText(key,item[source]?.[key],kind)));
    const config = (item:Item) => item.config || {};
    const modelCfg = (item:Item) => config(item).model || {};
    const dataCfg = (item:Item) => config(item).dataset || {};
    const valCfg = (item:Item) => config(item).validation || {};
    const featCfg = (item:Item) => config(item).features || {};
    const arch = (item:Item) => item.manifest.architecture;
    const testRows = [
      sectionRow("Test metrics (locked holdout)"),
      metricRow("MAE", "mae", "pct", "test"),
      metricRow("RMSE", "rmse", "pct", "test"),
      metricRow("R2", "r2", "r2", "test"),
      metricRow("Directional accuracy", "directional_accuracy", "acc", "test"),
      metricRow("IC", "ic", "corr", "test"),
      metricRow("Rank IC", "rank_ic", "corr", "test"),
      row("Test samples", (item) => display(fmtInt(item.training.test_samples ?? item.test.n))),
      sectionRow("Validation block"),
      metricRow("MAE", "mae", "pct", "validation"),
      metricRow("RMSE", "rmse", "pct", "validation"),
      metricRow("R2", "r2", "r2", "validation"),
      metricRow("Rank IC", "rank_ic", "corr", "validation"),
      sectionRow("Key configuration"),
      row("Architecture", (item) => display(archLabel(arch(item)))),
      row("Saved inputs", (item) => display(savedInputs(item.manifest.input_design)||"Legacy")),
      row("Horizon / lookback", (item) => display(`${fmtInt(dataCfg(item).horizon ?? item.manifest.horizon)} / ${fmtInt(dataCfg(item).lookback ?? item.manifest.lookback)} sessions`)),
      row("Dataset span", (item) => display(`${dataCfg(item).start || "-"} -> ${dataCfg(item).end || "-"}`)),
      row("Universe", (item) => display(String(dataCfg(item).universe || "all"))),
      row("Features selected", (item) => display(`${(featCfg(item).selected || []).length} | ${(featCfg(item).selected || []).join(", ") || "-"}`)),
      row("Normalisation", (item) => display(String(featCfg(item).normalization || "-"))),
      row("Missing policy", (item) => display(`${String(dataCfg(item).missing_policy || "-")}${dataCfg(item).missing_flags ? " | flags on" : ""}`)),
      row("Loss", (item) => display(String(modelCfg(item).loss || "-"))),
      row("Optimiser / LR", (item) => display(`${arch(item) === "gru" ? String(modelCfg(item).optimizer || "-") : "LightGBM"} | lr ${fmtSig(modelCfg(item).learning_rate)}`)),
      row(arch(items[0]) === "lightgbm" ? "Epochs / boosting cap" : "Epoch cap", (item) => display(`${fmtInt(modelCfg(item).epochs)} ${arch(item) === "lightgbm" ? "rounds" : "epochs"} | ran ${fmtInt(item.training.epochs_run)} | best ${fmtInt(item.training.best_epoch)}`)),
      row("Capacity", (item) => arch(item) === "lightgbm"
        ? display(`${fmtInt(modelCfg(item).num_leaves)} leaves | min child ${fmtInt(modelCfg(item).min_child_samples)} | max depth ${fmtInt(modelCfg(item).max_depth)}`)
        : display(`hidden ${fmtInt(modelCfg(item).hidden_size)} | ${fmtInt(modelCfg(item).num_layers)} layer(s) | dropout ${fmtSig(modelCfg(item).dropout)}`)),
      row("Regularisation", (item) => arch(item) === "lightgbm"
        ? display(`feature fraction ${fmtSig(modelCfg(item).feature_fraction)} | bagging ${fmtSig(modelCfg(item).bagging_fraction)} / freq ${fmtInt(modelCfg(item).bagging_freq)} | lambda1 ${fmtSig(modelCfg(item).lambda_l1)} | lambda2 ${fmtSig(modelCfg(item).lambda_l2)}`)
        : display(`weight decay ${fmtSig(modelCfg(item).weight_decay)} | grad clip ${fmtSig(modelCfg(item).grad_clip)} | scheduler ${display(String(modelCfg(item).scheduler || "-"))}`)),
      row("Validation", (item) => display(`${String(valCfg(item).method || "-")} | ${Number(valCfg(item).train_ratio).toFixed(2)} / ${Number(valCfg(item).val_ratio).toFixed(2)} / ${Number(valCfg(item).test_ratio).toFixed(2)} | embargo ${fmtInt(valCfg(item).embargo_sessions)}`)),
      row("Early stopping", (item) => display(`${valCfg(item).early_stopping ? "on" : "off"} | ${String(valCfg(item).monitor || "-")} | patience ${fmtInt(valCfg(item).patience)} | min delta ${fmtSig(valCfg(item).min_delta)}`)),
      row("Seed / device / duration", (item) => display(`${fmtInt(modelCfg(item).seed)} | ${String(item.training.device || modelCfg(item).device || "-")} | ${fmtDuration(item.training.duration_seconds)}`)),
      row("Dataset fingerprint",item=>({title:item.manifest.dataset_id||"",code:shortId(item.manifest.dataset_id||"-",12,6)})),
    ];
    ui.renderMlModelCompare(target,{columns,rows:testRows,warning},close);
  }
return {renderEvalToolbar,evalUniqueSymbols,renderEvalStockChart,renderEval,archLabel,setModelsAlert,updateCompareBar,sortedModels,modelCardView,renderModelsList,clearModelCompare,toggleModelCompare,renderCompare};
}
