import type {CoveragePlan,AuxAvailability} from './Coverage';
import type {SplitModel} from './DatasetViews';
import {finiteNumber as finite} from '../../../shared/format';
interface Quarantined{date:string;present?:number;zero_volume?:number;flat_ratio?:number;reason?:string}
interface Plan extends CoveragePlan{counts?:{eligible?:number;total_considered?:number;excluded?:number;excluded_by_reason?:Record<string,number>;estimated_samples_upper_bound?:number};calendar?:{lookback?:number;window_ready?:boolean;sessions?:number;actual_start?:string;actual_end?:string;requested_start?:string;requested_end?:string;candidate_sample_dates?:number;quarantined_sessions?:Quarantined[]};universe?:string;warnings?:string[]}
interface Block{start?:string;end?:string;sessions?:number}
interface Split{error?:string;train?:Block;validation?:Block;test?:Block;method?:string;purge_sessions?:number;test_locked?:boolean;folds?:{fold:number|string;train?:Block;validation?:Block}[];published_fold?:number|string;requested_folds?:number}
interface Dataset{dataset_id?:string;counts?:{stocks?:number;span_sessions?:number;panel_sessions?:number;candidate_sample_dates?:number;samples_with_valid_target?:number};channels?:unknown[];created_at?:string;span_start?:string;span_end?:string;panel_start?:string;panel_end?:string;lookback?:number;candle_contract?:{lookback?:number}|null;horizon?:number;target_spec?:{decision_phase?:string;output?:string;encoding?:string};target_type?:string;feature_count?:number;selected_logical_features?:string[];missing_flags?:boolean;aux_sources?:string[];warmup_sessions?:number;required_prehistory_sessions?:number;calendar_warnings?:string[];aux_warnings?:string[];quarantined_sessions?:Quarantined[]}
interface State{planData?:{plan?:Plan|null;coverage_error?:string|null};planHash:string;configHash:string;planLoading:boolean;planError:string|null;lastPlan:Plan|null;coverageSearch:string;config?:{dataset?:{lookback?:number;horizon?:number};validation?:{embargo_sessions?:number}}|null;availability:AuxAvailability|null;universeWarning?:string|null;split:Split|null;splitHash:string;cacheError:string|null;prepared?:{dataset?:Dataset}|null}
type UI=Pick<typeof import('../../../index'),'renderMlCoverageKpis'|'renderMlCoverageDetail'|'renderMlAuxStatus'|'renderMlSplit'|'renderMlPrepared'|'renderMlDataQuality'>;
interface Dependencies{state:State;ui:UI;byId:(id:string)=>HTMLElement|null;fmtInt:(v:unknown)=>string;fmtPct:(v:unknown,digits?:number,signed?:boolean)=>string;fmtDateTime:(v:unknown)=>string;fmtIsoDate:(v:unknown)=>string;shortId:(v:unknown,head?:number,tail?:number)=>string;activeErrors:()=>unknown[];previewDatasetId:()=>string|null}
export function createMlCoverageController({state,ui,byId,fmtInt,fmtPct,fmtDateTime,fmtIsoDate,shortId,activeErrors,previewDatasetId}:Dependencies){
  function coveragePlan() {
    const current = state.planData?.plan || null;
    if (current) return { plan: current, stale: state.planHash !== state.configHash || state.planLoading, current: state.planHash === state.configHash && !state.planLoading };
    if (state.lastPlan) return { plan: state.lastPlan, stale: true, current: false };
    return { plan: null, stale: false, current: false };
  }
  function renderCoverage() {
    const kpiTarget=byId("mlCoverageKpis"), detailTarget=byId("mlCoverageDetail");
    if (!kpiTarget || !detailTarget) return;
    const {plan, stale}=coveragePlan();
    if (!plan) {
      kpiTarget.hidden=true;
      ui.renderMlCoverageKpis(kpiTarget, [], []);
      let message;
      if (state.planLoading) message={message:"Checking coverage for this configuration..."};
      else if (state.planError) message={title:"Coverage check failed",message:state.planError};
      else if (activeErrors().length) message={message:"Coverage is unavailable until the configuration issues above are fixed."};
      else if (state.planData?.coverage_error) message={title:"Coverage could not be computed",message:state.planData.coverage_error};
      else message={message:"Coverage has not been computed yet."};
      ui.renderMlCoverageDetail(detailTarget,null,"",state.config?.dataset?.lookback,fmtInt,fmtPct,message);
      return;
    }
    kpiTarget.hidden=false;
    const counts=plan.counts || {}, calendar=plan.calendar || {}, notes=[];
    if (stale) {
      if (state.planError) notes.push(`Coverage refresh failed: ${state.planError}. Showing the previous figures.`);
      else if (state.planLoading) notes.push("Refreshing coverage for the current draft - these figures are for the previous settings.");
      else if (activeErrors().length) notes.push("Coverage shown for the last valid draft. Fix the current configuration issues to recompute.");
      else notes.push("Coverage shown for the previous settings while the current draft is being checked.");
    }
    if (calendar.window_ready === false) notes.push("Not enough sessions exist before the effective start for the configured lookback window.");
    ui.renderMlCoverageKpis(kpiTarget,notes,[
      ["Eligible stocks",fmtInt(counts.eligible),`of ${fmtInt(counts.total_considered)} in universe`],
      ["Excluded",fmtInt(counts.excluded),counts.excluded ? Object.entries(counts.excluded_by_reason||{}).map(([key,value])=>`${key.replaceAll("_"," ")}: ${value}`).join(" | ") : "no exclusions"],
      ["Sessions",fmtInt(calendar.sessions),`${calendar.actual_start||"-"} -> ${calendar.actual_end||"-"}`],
      ["Candidate dates",fmtInt(calendar.candidate_sample_dates),"sessions with a known future target"],
      ["Estimated samples",fmtInt(counts.estimated_samples_upper_bound),"upper bound before tradability & trimming"],
      ["Requested span",`${calendar.requested_start||"-"} -> ${calendar.requested_end||"-"}`,`${String(plan.universe||"all")} universe`,true]
    ]);
    renderCoverageTables(plan);
  }
  function renderCoverageTables(plan:Plan|null = null) {
    const target=byId("mlCoverageDetail");
    if (target) {const current=plan||coveragePlan().plan;ui.renderMlCoverageDetail(target,current,state.coverageSearch,current?.calendar?.lookback??state.config?.dataset?.lookback,fmtInt,fmtPct);}
  }
  function renderAuxStatus() {
    const target=byId("mlAuxStatus");
    if (target) ui.renderMlAuxStatus(target,state.availability,state.universeWarning||"",fmtInt,fmtIsoDate);
  }

  /* -- Prepared dataset & splits ------------------------------------------- */
  function currentSplit() {
    if (!state.split || !previewDatasetId()) return null;
    if (state.splitHash && state.splitHash !== state.configHash) return null;
    return state.split;
  }
  function splitView(split:Split):SplitModel {
    if(split.error)return {error:split.error};
    const blocks:[string,string,Block][]=[["train","Train",split.train||{}],["validation","Selection validation",split.validation||{}],["test","Test | locked",split.test||{}]];
    const counts=blocks.map(([, ,info])=>Number(info.sessions)||0),total=counts.reduce((sum,count)=>sum+count,0)||1;
    const segments=blocks.map(([name,label,info],i)=>({name,label,count:counts[i],range:`${info.start||"-"} -> ${info.end||"-"}`,sessionText:`${fmtInt(info.sessions)} sessions${counts[i]?" | "+(counts[i]/total*100).toFixed(0)+"%":""}`,title:`${name}: ${info.sessions??0} sessions | ${info.start||"-"} -> ${info.end||"-"}`}));
    const horizon=finite(state.config?.dataset?.horizon),embargo=finite(state.config?.validation?.embargo_sessions),purge=finite(split.purge_sessions);
    const folds=Array.isArray(split.folds)?split.folds:[];
    return {segments,method:split.method==="walk_forward"?"Walk-forward folds":"Chronological holdout",
      purge:`${fmtInt(purge)} session${purge===1?"":"s"}${horizon!==null||embargo!==null?` (horizon ${fmtInt(horizon)} + embargo ${fmtInt(embargo)})`:""}`,
      testLocked:Boolean(split.test_locked),walk:split.method==="walk_forward",
      folds:folds.map(fold=>({id:fold.fold,published:fold.fold===split.published_fold,train:`train ${fold.train?.start||"-"} -> ${fold.train?.end||"-"} | ${fold.train?.sessions??"-"} sessions`,validation:`validation ${fold.validation?.start||"-"} -> ${fold.validation?.end||"-"} | ${fold.validation?.sessions??"-"} sessions`})),
      requested:split.requested_folds??folds.length,published:split.published_fold??folds.length};
  }
  function emptySplitMessage() {
    if(state.planLoading)return {message:"Checking the split preview for the current draft..."};
    if(state.planError)return {error:true,title:"Split preview unavailable",message:"Coverage check failed: "+state.planError};
    if(state.cacheError)return {error:true,message:state.cacheError};
    if(!previewDatasetId())return {message:"Prepare the dataset for these settings to preview the split."};
    if(activeErrors().length)return {message:"Fix the configuration issues above to preview the split."};
    if(state.planData?.coverage_error)return {error:true,title:"Split preview unavailable",message:state.planData.coverage_error};
    return {message:"No split preview is available yet. Prepare the dataset and refresh coverage."};
  }
  function renderSplit(target:HTMLElement|null,validation:boolean) {
    if(!target)return;
    const split=currentSplit();
    ui.renderMlSplit(target,split?splitView(split):null,validation,split?undefined:emptySplitMessage());
  }
  function renderValidationSplit(){renderSplit(byId("mlValidationSplit"),true);}
  function renderDatasetSplit(){renderSplit(byId("mlDatasetSplit"),false);}
  function renderPrepared() {
    const target=byId("mlPreparedSummary");if(!target)return;
    if(state.cacheError){ui.renderMlPrepared(target,null,{error:true,message:state.cacheError});return;}
    if(!previewDatasetId()){ui.renderMlPrepared(target,null,{title:"No prepared dataset yet",message:"Configure the scope, then use Prepare dataset. Training also prepares the dataset automatically when the current fingerprint is missing."});return;}
    const dataset=state.prepared?.dataset||{},counts=dataset.counts||{},channels=Array.isArray(dataset.channels)?dataset.channels.length:null,id=dataset.dataset_id||"";
    ui.renderMlPrepared(target,{id,shortId:shortId(id,12,6),fingerprint:shortId(id,18,8),warmup:fmtInt(dataset.warmup_sessions),prehistory:fmtInt(dataset.required_prehistory_sessions),facts:[
      ["Created",fmtDateTime(dataset.created_at)],["Effective span",`${dataset.span_start||"-"} -> ${dataset.span_end||"-"}`],["Panel window",`${dataset.panel_start||"-"} -> ${dataset.panel_end||"-"}`],
      ["Lookback / horizon",`${fmtInt(dataset.lookback)} lookback / ${fmtInt(dataset.horizon)} ahead${dataset.candle_contract?.lookback!==undefined?" | "+fmtInt(dataset.candle_contract.lookback)+" candle sessions":""}`],["Target",dataset.target_spec?`${dataset.target_spec.decision_phase} → ${dataset.target_spec.output} | ${dataset.target_spec.encoding}`:dataset.target_type||"-"],
      ["Stocks",fmtInt(counts.stocks)],["Span / panel sessions",`${fmtInt(counts.span_sessions)} / ${fmtInt(counts.panel_sessions)}`],["Candidate dates",fmtInt(counts.candidate_sample_dates)],["Valid-target samples",fmtInt(counts.samples_with_valid_target)],
      ["Channels / logical features",`${fmtInt(channels??dataset.feature_count)} / ${fmtInt((dataset.selected_logical_features||[]).length)}`],["Missing flags",dataset.missing_flags?"On":"Off"],["Aux sources",(dataset.aux_sources||[]).join(", ")||"market"]
    ]});
  }
  function renderDataQuality() {
    const target = byId("mlDataQuality");
    if (!target) return;
    const { plan } = coveragePlan();
    const dataset = state.prepared?.dataset || {};
    const warnings:{text:string;kind:string}[] = [];
    const pushWarning = (text:unknown, kind = "warn") => {
      if (!text) return;
      const value = String(text);
      if (!warnings.some((item) => item.text === value)) warnings.push({ text: value, kind });
    };
    if (state.universeWarning) pushWarning(state.universeWarning, "warn");
    for (const warning of plan?.warnings || []) pushWarning(warning, "warn");
    for (const warning of dataset.calendar_warnings || []) pushWarning(warning, "warn");
    for (const warning of dataset.aux_warnings || []) pushWarning(warning, "warn");
    const quarantined = plan?.calendar?.quarantined_sessions || dataset.quarantined_sessions || [];
    const rows = quarantined.filter((item) => item && item.date);
    const planStale = Boolean(plan && state.planHash !== state.configHash);
    ui.renderMlDataQuality(target,warnings,rows.map(item=>({date:item.date,present:fmtInt(item.present),zero:fmtInt(item.zero_volume),flat:fmtPct(item.flat_ratio,1,false),reason:item.reason||"-"})),planStale);
  }

return {coveragePlan,renderCoverage,renderCoverageTables,renderAuxStatus,currentSplit,splitView,renderSplit,renderValidationSplit,renderDatasetSplit,renderPrepared,renderDataQuality};
}
