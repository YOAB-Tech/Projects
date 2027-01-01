import {mount} from '../../app/portal-root';
import {ResearchWorkspace,type ResearchWorkspaceView,type ResearchWorkspaceActions,type ResearchContext} from './ResearchWorkspace';
import {ResearchEvidence,type ResearchView,type ResearchActions,type ResearchBlock,type ResearchCard,type ResearchKpi} from './Evidence';
import {Experiments,Notebook,type StoreActions,type Collection,type Lineage,type NotebookEntry} from './ResearchStore';
import {SOURCE_LABELS,type SavedRun,type Source} from '../../api/contracts';
import {ChartHost} from '../../shared/chart/ChartHost';
import type {StudioJob} from '../jobs/ActivityController';
type Value=string|number|null|undefined;
interface MetricRow extends Record<string,unknown>{label?:string;return?:number|null;start_date?:string;end_date?:string;warning?:string}
interface EvidenceColumn{label:string;numeric?:boolean;signed?:string;value:(row:MetricRow)=>unknown}
interface Point{date:string;value:number}
interface Risk extends Record<string,unknown>{benchmark?:Record<string,unknown>&{methodology?:string};definitions?:Record<string,string>;underwater_curve?:Point[];rolling_volatility?:Point[]}
interface Regime{available?:boolean;rows?:MetricRow[];definitions?:Record<string,string>;reason?:string}
interface Repro{source?:string;run_id?:string;strategy?:string;engine_version?:Value;timeframe?:Value;random_seed?:Value;execution_timestamp?:string;dataset?:{identifier?:string;sha256?:string;bytes?:number;modified_at?:string;version?:string};missing?:string[];assumptions?:unknown;limitation?:string}
interface ResearchPayload{source:string;run_id:string;base_metrics?:MetricRow;concentration?:MetricRow;warnings?:{severity:string;code:string;message:string}[];cost_scenarios?:{source_run?:string;variants?:{id:string;label:string;engine:{commission?:number;stamp?:number;slippage?:number}}[];note?:string};parameter_sensitivity?:{rows?:MetricRow[];reason?:string};unsupported?:Record<string,string>;subperiods?:Record<string,MetricRow[]|MetricRow|undefined>&{custom?:MetricRow};trade_analytics?:{distribution?:MetricRow;maximum_winning_streak?:number;maximum_losing_streak?:number;largest_winners?:MetricRow[];largest_losers?:MetricRow[];exit_weekday?:MetricRow[]};mae_mfe?:{average_mae?:number;average_mfe?:number;available?:boolean;sample_size?:number;trades?:MetricRow[];convention?:string;reason?:string};risk?:Risk;regimes?:Regime;regimes_retrospective?:Regime;reproducibility?:Repro;warning_thresholds?:unknown}
interface Store{collections:(Omit<Collection,'updated'>&{updated_at?:string})[];notebook:(NotebookEntry&{updated_at?:string})[];lineage:Lineage[]}
interface State{runs:SavedRun[];selectedRun:SavedRun|null;research:ResearchPayload|null;researchRunKey:string;researchTab:string;researchPeriod:string;researchStore:Store;researchOptions?:{key:string;label:string}[];researchSelectedKey?:string;researchDates?:{start?:string;end?:string};researchContext?:ResearchContext;researchAbort?:AbortController;researchLoading?:boolean;researchError?:string|null;regimeMode?:string;notebookEditingId?:string|null;jobs:StudioJob[];selectedJobId?:string|null}
interface Series{setData:(points:{time:string;value:number}[])=>void}
interface Chart{addAreaSeries:(o:Record<string,unknown>)=>Series;timeScale:()=>{fitContent:()=>void};remove:()=>void}
interface Dependencies{state:State;api:<T>(path:string,options?:RequestInit)=>Promise<T>;formatInteger:(v:unknown)=>string;formatNumber:(v:unknown,digits?:number)=>string;formatMoney:(v:unknown,compact?:boolean)=>string;formatPct:(v:unknown,digits?:number,signed?:boolean)=>string;formatDate:(v:unknown,time?:boolean)=>string;tone:(v:unknown)=>string;showWorkspace:(name:string)=>void;showToast:(message:string,type:string)=>void;createValueChart:(host:HTMLElement)=>Chart;bindChartValues:(chart:Chart,entries:[Series,string][],format:(v:unknown)=>string)=>void;cssColor:(name:string,fallback:string)=>string;renderActivity:()=>void;openActivity:(force?:boolean)=>void;loadSelectedLog:()=>Promise<unknown>;exportFile:(filename:string,content:string)=>Promise<unknown>}
const get=(selector:string)=>document.querySelector<HTMLElement>(selector)!;
const errorText=(e:unknown)=>e instanceof Error?e.message:String(e);
export function createResearchController({state,api,formatInteger,formatNumber,formatMoney,formatPct,formatDate,tone,showWorkspace,showToast,createValueChart,bindChartValues,cssColor,renderActivity,openActivity,loadSelectedLog,exportFile}:Dependencies){
  function researchKey(source:string, id:string) {
    return `${source}:${id}`;
  }

  function researchCompletedRuns() {
    return state.runs.filter(
      (run) => run.status === "completed" && !run.metadata?.archived,
    );
  }

  function drawResearchShell() {
    const view:ResearchWorkspaceView={runs:state.researchOptions||[],selected:state.researchSelectedKey||"",tab:state.researchTab,
      start:state.researchDates?.start||"",end:state.researchDates?.end||"",context:state.researchContext||{kind:"message",message:"Select a completed run to begin."}};
    const actions:ResearchWorkspaceActions={
      run:key=>void loadResearchRun(key),
      date:(name,value)=>{state.researchDates={...state.researchDates,[name]:value};drawResearchShell();},
      tab:tab=>{state.researchTab=tab;renderResearchWorkspace();},
      analyze:()=>void loadResearchRun(state.researchSelectedKey||state.researchRunKey),
      compare:()=>showWorkspace("compare"),
    };mount(get("#researchPage"),<ResearchWorkspace view={view} actions={actions}/>);
  }

  async function openResearchWorkspace() {
    const allRuns=researchCompletedRuns(),searchRuns=allRuns.filter(run=>run.source==="search");
    const runs=searchRuns.length?[...searchRuns,...allRuns.filter(run=>run.source!=="search")]:allRuns;
    state.researchOptions=runs.map(run=>({key:researchKey(run.source,run.id),label:`${SOURCE_LABELS[run.source]||run.source} · ${run.id} · ${run.best_strategy||run.kind}`}));
    if (!runs.length) {
      state.researchSelectedKey="";
      state.researchContext={kind:"message",message:"No completed saved runs are available."};
      drawResearchShell();
      return;
    }
    const selected=state.selectedRun?researchKey(state.selectedRun.source,state.selectedRun.id):state.researchRunKey;
    const hasKey=(key:string)=>state.researchOptions!.some(run=>run.key===key);
    if (!state.researchRunKey||!hasKey(state.researchRunKey)) state.researchRunKey=hasKey(selected)?selected:state.researchOptions[0].key;
    state.researchSelectedKey=state.researchRunKey;
    if (!state.research||researchKey(state.research.source,state.research.run_id)!==state.researchRunKey) await loadResearchRun(state.researchRunKey);
    else renderResearchWorkspace();
  }

  async function loadResearchRun(key:string) {
    if(!key)return;
    state.researchAbort?.abort();
    const controller=state.researchAbort=new AbortController();
    state.researchSelectedKey=key;
    state.researchLoading=true;
    state.researchError=null;
    state.researchContext={kind:"message",message:"Calculating derived diagnostics from saved results…"};
    drawResearchShell();
    const separator=String(key).indexOf(":"),source=key.slice(0,separator),id=key.slice(separator+1);
    const start=state.researchDates?.start,end=state.researchDates?.end,query=new URLSearchParams();
    if(start)query.set("start_date",start);
    if(end)query.set("end_date",end);
    const suffix=query.toString()?`?${query}`:"";
    try{
      const result=await api<ResearchPayload>(`/api/runs/${encodeURIComponent(source)}/${encodeURIComponent(id)}/research${suffix}`,{signal:controller.signal});
      if(state.researchAbort!==controller)return;
      state.research=result;
      state.researchRunKey=key;
      state.researchLoading=false;
      renderResearchWorkspace();
    }catch(error){
      if(controller.signal.aborted||state.researchAbort!==controller)return;
      state.researchLoading=false;state.researchError=errorText(error);
      state.researchContext={kind:"error",message:errorText(error)};drawResearchShell();showToast(errorText(error),"error");
    }
  }

  function renderResearchWorkspace() {
    const data=state.research;
    if(data&&!state.researchLoading&&!state.researchError){
      const run=state.runs.find(item=>researchKey(item.source,item.id)===state.researchRunKey);
      const strategy=String(run?.best_strategy||"saved best strategy");
      state.researchContext={kind:"ready",source:SOURCE_LABELS[data.source as Source]||data.source,runId:data.run_id,strategy,shortStrategy:strategy.length>90?strategy.slice(0,90)+"…":strategy};
    }
    drawResearchShell();
    if(!data)return;
    const renderers:Record<string,()=>void>={robustness:renderResearchRobustness,subperiods:renderResearchSubperiods,trades:renderResearchTrades,risk:renderResearchRisk,experiments:renderResearchExperiments,notebook:renderResearchNotebook,reproducibility:renderResearchReproducibility};
    renderers[state.researchTab]?.();
  }

  const researchKpi = (label:string, value:Value, detail?:string, cls?:string, detailClass?:string):ResearchKpi => ({label,value,detail,cls,detailClass});
  const evidenceCard = (title:string,subtitle:string,blocks:ResearchBlock[],wide=false):ResearchCard => ({title,subtitle,blocks,wide});
  function evidenceTable(columns:EvidenceColumn[],rows:MetricRow[],empty="No data."):ResearchBlock {
    return {kind:"table",columns:columns.map(({label,numeric})=>({label,numeric})),
      rows:rows.map(row=>columns.map(column=>({text:String(column.value(row)??""),cls:(column.numeric?"num":"")+(column.signed?" "+tone(row[column.signed]):"")}))),empty};
  }
  function drawResearchEvidence(pane:string, view:ResearchView) {
    const actions:ResearchActions={
      period:period=>{state.researchPeriod=period;renderResearchSubperiods();},
      scenario:launchResearchCost,
      regime:mode=>{state.regimeMode=mode;renderResearchRisk();},
      export:()=>void exportResearchManifest()
    };mount(get("#research-pane-"+pane),<ResearchEvidence key={state.researchRunKey} view={{...view,instanceKey:state.researchRunKey}} actions={actions}/>);
  }

  function renderResearchRobustness() {
    const data=state.research;if(!data)return;const base=data.base_metrics||{},concentration=data.concentration||{},warnings=data.warnings||[];
    const cost=data.cost_scenarios||{},sensitivity=data.parameter_sensitivity||{};
    drawResearchEvidence("robustness",{kpis:[
      researchKpi("Closed trades",formatInteger(base.trade_count),"Derived average cost"),
      researchKpi("Expectancy",formatMoney(base.expectancy,true),"Per closed trade",tone(base.expectancy)),
      researchKpi("Top 5 trade share",formatPct(concentration.top_5_positive_trade_share,1),"Positive trade contribution"),
      researchKpi("Warnings",warnings.length,`${warnings.filter(w=>w.severity==="high").length} high-priority`)
    ],cards:[
      evidenceCard("Research diagnostics","Evidence, not a robustness verdict",[{kind:"warnings",rows:warnings.map(w=>({severity:w.severity,code:w.code.replaceAll("_"," "),message:w.message}))}],true),
      evidenceCard("Transaction-cost scenarios","Executed by existing replay worker",[{kind:"scenarios",rows:(cost.variants||[]).map(v=>({id:v.id,label:v.label,detail:`fee ${formatPct(v.engine.commission,3)} · stamp ${formatPct(v.engine.stamp,3)} · slip ${formatPct(v.engine.slippage,3)}`,enabled:Boolean(cost.source_run)})),note:(cost.note||"")+" "+(cost.source_run?"":"A full-search source run is required for top-configuration replay.")}]),
      evidenceCard("Observed parameter sensitivity","Saved leaderboard groups",[evidenceTable([
        {label:"Parameter",value:r=>r.parameter},{label:"Value",value:r=>r.value},
        {label:"Samples",numeric:true,value:r=>formatInteger(r.samples)},{label:"Mean score",numeric:true,value:r=>formatNumber(r.mean_score,3)},
        {label:"Best score",numeric:true,value:r=>formatNumber(r.best_score,3)}
      ],(sensitivity.rows||[]).slice(0,80),sensitivity.reason||"No parameter groups reached minimum sample size.")],true),
      evidenceCard("Walk-forward","Backend capability audit",[{kind:"unsupported",strong:"Unsupported by the current saved backend format.",message:data.unsupported?.walk_forward||""}],true)
    ]});
  }

  function renderResearchSubperiods() {
    const periods=state.research?.subperiods||{},selected=state.researchPeriod||"yearly",selectedRows=periods[selected],rows=Array.isArray(selectedRows)?selectedRows:[],custom=periods.custom;
    const columns:EvidenceColumn[]=[
      {label:"Period",value:r=>r.label},{label:"Start",value:r=>r.start_date},{label:"End",value:r=>r.end_date},
      {label:"Return",numeric:true,signed:"return",value:r=>formatPct(r.return,2,true)},
      {label:"Trades",numeric:true,value:r=>formatInteger(r.trade_count)},{label:"Win rate",numeric:true,value:r=>formatPct(r.win_rate,1)},
      {label:"Max DD",numeric:true,signed:"max_drawdown",value:r=>formatPct(r.max_drawdown,2)},
      {label:"Sharpe",numeric:true,value:r=>formatNumber(r.sharpe,2)},{label:"Observations",numeric:true,value:r=>formatInteger(r.observations)}
    ];
    drawResearchEvidence("subperiods",{period:{selected,bars:rows.slice(-12).map(row=>({label:String(row.label??""),value:formatPct(row.return,2,true),width:row.return?Math.max(2,Math.min(100,Math.abs(row.return)*250)):0,cls:tone(row.return),negative:(row.return||0)<0}))},cards:[
      evidenceCard(selected[0].toUpperCase()+selected.slice(1)+" periods","Returns and transaction activity",[evidenceTable(columns,rows,"No periods are available.")],true),
      evidenceCard("Custom date range","Derived from daily saved equity",[custom?{kind:"custom",range:`${custom.start_date} → ${custom.end_date}`,kpis:[
        researchKpi("Return",formatPct(custom.return,2,true),undefined,tone(custom.return)),
        researchKpi("Trades",formatInteger(custom.trade_count)),researchKpi("Max DD",formatPct(custom.max_drawdown,2),undefined,tone(custom.max_drawdown)),researchKpi("Sharpe",formatNumber(custom.sharpe,2))],warning:custom.warning}:{kind:"custom"}],true)
    ]});
  }

  function renderResearchTrades() {
    const data=state.research;if(!data)return;const trade=data.trade_analytics||{},distribution=trade.distribution||{},mae=data.mae_mfe||{};
    const trades:EvidenceColumn[]=[{label:"#",value:r=>r.trade_id},{label:"Symbol",value:r=>String(r.symbol).toUpperCase()},{label:"Exit",value:r=>r.exit_date},{label:"Net P&L",numeric:true,signed:"net_pnl",value:r=>formatMoney(r.net_pnl,true)},{label:"Return",numeric:true,signed:"return",value:r=>formatPct(r.return,2,true)}];
    drawResearchEvidence("trades",{kpis:[
      researchKpi("Closed trades",formatInteger(data.base_metrics?.trade_count),"Average-cost derived"),
      researchKpi("Median trade P&L",formatMoney(distribution.median,true),"Q1 "+formatMoney(distribution.q1,true),tone(distribution.median),tone(distribution.q1)),
      researchKpi("Maximum winning streak",formatInteger(trade.maximum_winning_streak),"Consecutive closes"),
      researchKpi("Maximum losing streak",formatInteger(trade.maximum_losing_streak),"Consecutive closes"),
      researchKpi("Average MAE",formatPct(mae.average_mae,2),"Daily low convention",tone(mae.average_mae)),
      researchKpi("Average MFE",formatPct(mae.average_mfe,2),"Daily high convention",tone(mae.average_mfe))
    ],cards:[
      evidenceCard("Largest winners","Net P&L",[evidenceTable(trades,trade.largest_winners||[])]),
      evidenceCard("Largest losers","Net P&L",[evidenceTable(trades,trade.largest_losers||[])]),
      evidenceCard("Exit weekday behavior","Saved exit date only",[evidenceTable([{label:"Weekday",value:r=>r.label},{label:"Trades",numeric:true,value:r=>formatInteger(r.trades)},{label:"Net P&L",numeric:true,signed:"net_pnl",value:r=>formatMoney(r.net_pnl,true)}],trade.exit_weekday||[])],true),
      evidenceCard("MAE / MFE analysis",mae.available?`${mae.sample_size} daily-bar observations`:"Unavailable",mae.available?[
        evidenceTable([{label:"#",value:r=>r.trade_id},{label:"Symbol",value:r=>String(r.symbol).toUpperCase()},{label:"MAE",numeric:true,signed:"mae",value:r=>formatPct(r.mae,2)},{label:"MFE",numeric:true,signed:"mfe",value:r=>formatPct(r.mfe,2)},{label:"Net return",numeric:true,signed:"net_return",value:r=>formatPct(r.net_return,2,true)},{label:"MFE giveback",numeric:true,value:r=>formatPct(r.mfe_giveback,2)}],(mae.trades||[]).slice(0,120),"No overlapping price rows."),
        {kind:"note",message:mae.convention||""}]:[{kind:"unsupported",message:mae.reason||"Not available."}],true),
      evidenceCard("Unsupported trade dimensions","Backend output limits",[{kind:"unsupported",message:[data.unsupported?.intraday_mae_mfe,data.unsupported?.long_short,data.unsupported?.exit_reason].map(x=>x||"").join(" ")}],true)
    ]});
  }

  function renderResearchRisk() {
    const risk=state.research?.risk||{},benchmark=risk.benchmark||{},retrospective=state.regimeMode==="retrospective";
    const regimes=(retrospective?state.research?.regimes_retrospective:state.research?.regimes)||{};
    const fact=(label:string,value:Value,cls?:string)=>({label,value,cls});
    disposeResearchCharts();
    drawResearchEvidence("risk",{kpis:[
      researchKpi("Volatility",formatPct(risk.annualized_volatility,2),"Annualized daily σ"),
      researchKpi("Downside deviation",formatPct(risk.downside_deviation,2),"Negative returns only"),
      researchKpi("CVaR 95",formatPct(risk.cvar_95,2),"Tail average daily loss",tone(risk.cvar_95)),
      researchKpi("Longest underwater",formatInteger(risk.longest_underwater_observations),"Trading observations"),
      researchKpi("Beta",formatNumber(benchmark.beta,3),"vs saved benchmark"),
      researchKpi("Correlation",formatNumber(benchmark.correlation,3),"Daily returns")
    ],cards:[
      evidenceCard("Underwater equity curve",risk.definitions?.cvar_95?"Drawdown from running peak":"Derived",[{kind:"chart",id:"researchUnderwaterChart"}],true),
      evidenceCard("Rolling volatility","20-session annualized",[{kind:"chart",id:"researchRollingVolChart"}],true),
      evidenceCard("Benchmark risk","Documented methodology",[{kind:"facts",rows:[
        fact("Beta",formatNumber(benchmark.beta,3)),fact("Correlation",formatNumber(benchmark.correlation,3)),fact("Tracking error",formatPct(benchmark.tracking_error,2)),fact("Alpha",formatPct(benchmark.alpha_annualized,2,true),tone(benchmark.alpha_annualized))],note:benchmark.methodology||"Insufficient common benchmark observations."}]),
      evidenceCard("Tail and recovery metrics","Derived definitions",[{kind:"facts",rows:[
        fact("Tail loss 95",formatPct(risk.tail_loss_95,2),tone(risk.tail_loss_95)),fact("CVaR 95",formatPct(risk.cvar_95,2),tone(risk.cvar_95)),fact("Maximum recovery",formatInteger(risk.maximum_recovery_days)+" calendar days"),fact("Average exposure",formatPct(risk.exposure_average,1))],note:risk.definitions?.downside_deviation||""}]),
      evidenceCard("Market regime performance",regimes.available?(retrospective?"Full sample":"Historical only"):"Unavailable",regimes.available?[
        {kind:"regime",selected:retrospective?"retrospective":"historical"},
        evidenceTable([{label:"Family",value:r=>r.family},{label:"Regime",value:r=>r.regime},{label:"Observations",numeric:true,value:r=>formatInteger(r.observations)},{label:"Avg day",numeric:true,signed:"average_daily_return",value:r=>formatPct(r.average_daily_return,3,true)},{label:"Sharpe",numeric:true,value:r=>formatNumber(r.annualized_sharpe,2)},{label:"Win days",numeric:true,value:r=>formatPct(r.win_day_rate,1)},{label:"Max DD",numeric:true,signed:"max_drawdown",value:r=>formatPct(r.max_drawdown,2)}],regimes.rows||[],"No regime rows."),
        {kind:"note",message:Object.values(regimes.definitions||{}).join(" ")}]:[{kind:"unsupported",message:regimes.reason||"Unavailable."}],true)
    ]});
    renderResearchRiskCharts(risk);
  }

  function disposeResearchCharts(){for(const id of ["researchUnderwaterChart","researchRollingVolChart"]){const host=document.getElementById(id);if(host)mount(host,null)}}
  function riskChart(host:HTMLDivElement,view:{points:Point[];color:string;label:string}){const chart=createValueChart(host);const series=chart.addAreaSeries({lineColor:view.color,topColor:view.color+"20",bottomColor:view.color+"04",lineWidth:1.5,priceLineVisible:false,priceFormat:{type:"custom",minMove:.001,formatter:(value:number)=>(value*100).toFixed(1)+"%"}});series.setData(view.points.map(p=>({time:p.date,value:p.value})));bindChartValues(chart,[[series,view.label]],formatPct);chart.timeScale().fitContent();return ()=>chart.remove()}
  function renderResearchRiskCharts(risk:Risk){for(const [id,label,points,color] of [["researchUnderwaterChart","Drawdown",risk.underwater_curve||[],cssColor("--down","#e06370")],["researchRollingVolChart","Volatility",risk.rolling_volatility||[],cssColor("--cyan","#e8a35d")]] as const){const host=document.getElementById(id);if(host?.clientWidth)mount(host,<ChartHost data={{points,label,color}} create={riskChart} empty="No saved risk data."/>)}}
  function researchRunOptions() {
    return researchCompletedRuns().map(run=>({key:researchKey(run.source,run.id),label:`${SOURCE_LABELS[run.source]||run.source} · ${run.id}`}));
  }

  let storeRevision=0;
  const researchStoreActions:StoreActions={
    save:saveResearchItem,
    remove:removeResearchItem,
    edit:id=>{state.notebookEditingId=id;renderResearchNotebook();},
    clear:()=>{state.notebookEditingId=null;renderResearchNotebook({});},
    compare:()=>showWorkspace("compare"),
  };

  function renderResearchExperiments() {
    const store=state.researchStore||{collections:[],lineage:[]};
    const view={
      runs:researchRunOptions(),
      collections:(store.collections||[]).map(item=>({...item,updated:formatDate(item.updated_at,true)})),
      lineage:store.lineage||[],
    };mount(get("#research-pane-experiments"),<Experiments key={++storeRevision} view={view} actions={researchStoreActions}/>);
  }

  function renderResearchNotebook(editing:NotebookEntry|null=null) {
    const store=state.researchStore||{notebook:[]}, notes=store.notebook||[];
    const entry=editing||notes.find(item=>item.id===state.notebookEditingId)||{};
    const view={
      runs:researchRunOptions(),entry,notes:notes.map(item=>({...item,updated:formatDate(item.updated_at,true)})),
    };mount(get("#research-pane-notebook"),<Notebook key={++storeRevision} view={view} actions={researchStoreActions}/>);
  }

  async function saveResearchItem(kind:string,data:FormData) {
    const runKeys=data.get("runKey")?[data.get("runKey")]:[];
    const payload=kind==="collection"?{name:data.get("name"),description:data.get("description"),tags:String(data.get("tags")||"").split(",").map(item=>item.trim()).filter(Boolean),run_keys:runKeys}
      :kind==="lineage"?{parent:data.get("parent"),child:data.get("child"),relationship:data.get("relationship"),rationale:data.get("rationale")}
      :{id:data.get("id")||undefined,title:data.get("title"),question:data.get("question"),hypothesis:data.get("hypothesis"),objective:data.get("objective"),observations:data.get("observations"),conclusion:data.get("conclusion"),run_keys:runKeys};
    try {
      await api("/api/research/"+kind,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
      await reloadResearchStore();
      if(kind==="notebook"){state.notebookEditingId=null;renderResearchNotebook({});showToast("Research note saved locally.","success");}
      else {renderResearchExperiments();showToast(kind==="collection"?"Experiment collection saved.":"Experiment lineage linked.","success");}
    } catch(error){showToast(errorText(error),"error");}
  }

  async function removeResearchItem(store:string,id:string) {
    try {
      await api("/api/research/delete",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({store,id})});
      await reloadResearchStore();renderResearchWorkspace();showToast("Research item removed.","success");
    } catch(error){showToast(errorText(error),"error");}
  }

  function renderResearchReproducibility() {
    const repro=state.research?.reproducibility||{},dataset=repro.dataset||{},missing=repro.missing||[],fact=(label:string,value:Value,title?:string)=>({label,value,title});
    drawResearchEvidence("reproducibility",{cards:[
      evidenceCard("Reproducibility manifest","Available saved metadata",[{kind:"facts",rows:[
        fact("Run",`${repro.source??""}:${repro.run_id??""}`),fact("Strategy",repro.strategy||"—"),fact("Engine/package version",repro.engine_version),fact("Timeframe",repro.timeframe),fact("Random seed",repro.random_seed??"not stored for this run"),fact("Executed",repro.execution_timestamp||"—")],button:true}]),
      evidenceCard("Dataset fingerprint",dataset.identifier||"Unavailable",[{kind:"facts",rows:[
        fact("SHA-256",(dataset.sha256||"—").slice(0,24)+"…",dataset.sha256||""),fact("Bytes",formatInteger(dataset.bytes)),fact("Modified",dataset.modified_at||"—")],note:dataset.version?"Frozen daily prices and indicator history saved with this run.":"Current local cache only. The original market data was not archived."}]),
      evidenceCard("Saved assumptions","Engine configuration snapshot",[{kind:"code",text:JSON.stringify(repro.assumptions||{},null,2)}]),
      evidenceCard("Transparency warnings",missing.length?`${missing.length} missing field(s)`:"No missing snapshot fields detected",[
        {kind:"body",blocks:[{kind:"unsupported",strong:"Not a full reproducibility claim.",message:repro.limitation||"",inside:false},...(missing.length?[{kind:"warnings" as const,rows:missing.map(message=>({severity:"high",code:"",message})),missing:true}]:[])]}]),
      evidenceCard("Unsupported research backend features","Smallest required extension",[{kind:"unsupported",message:"",lines:[
        {label:"Walk-forward:",message:state.research?.unsupported?.walk_forward||""},{label:"Intraday MAE/MFE:",message:state.research?.unsupported?.intraday_mae_mfe||""},{label:"Exit reason:",message:state.research?.unsupported?.exit_reason||""}]}],true)
    ]});
  }

  async function launchResearchCost(id:string) {
    const scenario=state.research?.cost_scenarios;
    const variant=scenario?.variants?.find(item=>item.id===id);
    if (!variant || !scenario?.source_run) { showToast("Cost variants require a full-search source run.","error"); return false; }
    try {
      const payload=await api<{job:StudioJob}>("/api/jobs/replay",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({options:{source_run:scenario.source_run,cost_scenario:variant.id,engine:{refresh:false}}})});
      state.jobs.unshift(payload.job);
      state.selectedJobId=payload.job.job_id;
      renderActivity();openActivity(true);
      await loadSelectedLog();
      showToast(`${variant.label} replay started with the existing worker.`,"success");
      return true;
    } catch(error) { showToast(errorText(error),"error"); return false; }
  }

  async function exportResearchManifest() {
    if (!state.research) return;
    const manifest={exported_at:new Date().toISOString(),...state.research.reproducibility,derived_evidence:{warnings:state.research.warnings,warning_thresholds:state.research.warning_thresholds,unsupported:state.research.unsupported}};
    await exportFile(`quant-reproducibility-${state.research.source}-${state.research.run_id}.json`,JSON.stringify(manifest,null,2));
  }

  async function reloadResearchStore() {
    const payload = await api<Store>("/api/research-store");
    state.researchStore = payload;
  }

return {openResearchWorkspace,loadResearchRun,renderResearchWorkspace,renderResearchNotebook,reloadResearchStore};
}
