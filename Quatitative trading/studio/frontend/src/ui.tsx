export {createSubmissionController} from './features/backtests/SubmissionController';
export {createWorkspaceController} from './app/WorkspaceController';
export {createInspectionSelection} from './features/inspector/InspectionSelection';
export {createResearchController} from './features/research/ResearchController';
export {createActivityController,validJobs,activeJob} from './features/jobs/ActivityController';
export {createStudioFormats,numberValue} from './shared/studioFormats';
export {createStudioChartOptions,cssColor,seriesColor,strategyColor,bindStudioChartValues} from './shared/chart/StudioChartServices';
export {defaultPreferences,withLedgerDefaults,migrateLedgerAppearance,preferencePalette,fillPreferenceForm,readPreferenceForm,applyPreferenceStyles} from './features/settings/PreferencesController';
export {createAnalyticsController} from './features/inspector/AnalyticsController';
export {createEquityController,equityModel} from './features/inspector/EquityController';
import {StudioShell} from './app/StudioShell';
import {mountShell} from './app/portal-root';
import {DeskShell,TpeBounds,QuickSummary,type DeskShellView,type BoundRow} from './features/backtests/DeskShell';
import {RunKpis,TradeRows,TradeDetail,OptimizationTable,type RunKpi,type TradeRow,type TradeDetailView,type OptimizationCell} from './features/inspector/RunDetailViews';
export {createReplayController} from './features/inspector/ReplayController';
export {createMarketWorkspace} from './features/market/MarketWorkspace';
export {createCompareWorkspace} from './features/research/CompareWorkspace';
import {SelectOptions,type SelectOption} from './features/ml/config/SelectOptions';
export {createPanels} from './features/inspector/PanelCharts';
export {fitMarkerLabels} from './shared/chart/MarkerLayout';
export {createPanelLayout} from './features/inspector/PanelLayoutController';
import {PanelControls,DockHeader,ExperimentTabs,TrashList,type PanelLayout,type VisibilityMenu,type PanelControlActions,type ExperimentTab,type TrashRow} from './features/inspector/PanelControls';
export {builtInPanelLayout,validPanelLayout,panelProfiles} from './features/inspector/PanelControls';
export {linkTradingCharts} from './shared/chart/ChartLink';
export {createForwardEditor} from './features/forward/ForwardEditor';
export {resolveForwardDraft} from './features/forward/importValidation';
export {createStockManager} from './features/library/stockManager';
import {UniverseDialog,type UniverseDialogView,type UniverseDialogActions} from './features/library/UniverseDialog';
export {createRunEditor,parseExecutionTags,mergeExecutionDefaults} from './features/backtests/runEditor';
export {createExecutionSettings} from './features/settings/ExecutionSettings';
export {linkFills,inspectionStocks,completeInspection,matchingSearch,createOriginLookup,tradeResult} from './features/inspector/inspection';
export {createJobsDock,computeJobsGeometry} from './features/jobs/JobsDock';
import {ForwardPicker,type ForwardPickerView,type ForwardPickerActions} from './features/forward/ForwardPicker';
export {createForwardWorkspace} from './features/forward/controller';
import {ResearchWorkspace,type ResearchWorkspaceView,type ResearchWorkspaceActions} from './features/research/ResearchWorkspace';
import {Experiments,Notebook,type ExperimentsView,type NotebookView,type StoreActions} from './features/research/ResearchStore';
import {ResearchEvidence,type ResearchView,type ResearchActions} from './features/research/Evidence';
import {RiskPanel,MonthlyHeatmap,YearBars,Distribution,Facts,StrategyStack,FileManifest,DerivedMetrics,type RiskData,type RiskFormats,type RiskActions,type MonthlyRisk,type YearReturn,type DistributionBin} from './features/inspector/InspectorViews';
import {ExecutionUniverse,StrategyParameters,type ExecutionProduct,type ExecutionStrategy,type ExecutionOptions} from './features/backtests/ExecutionEditor';
import {DeskProducts,DeskUniverseOptions,DeskEngineFields,DeskStrategies,DeskScore,type DeskProduct,type DeskUniverse,type DeskEngine,type DeskStrategy} from './features/backtests/DeskFields';
import {DatasetTable,type DatasetRow,type DatasetActions} from './features/library/DatasetTable';
import {ChartHost,type ChartMount} from './shared/chart/ChartHost';
import {ComparePicker} from './features/research/ComparePicker';
import {StrategyCards,StrategySummary,DatasetKpis,type StrategyInfo} from './features/library/LibraryViews';
export {filterStrategies} from './features/library/LibraryViews';
import {ForwardActions} from './features/forward/ForwardActions';
import {Benchmarks,Watchlist,SectorTiles,SectorRows,type MarketQuote,type SectorQuote} from './features/market/MarketLists';
export {filterMarketStocks} from './features/market/MarketLists';
import {RunToolbar,type ArchiveFilters} from './features/backtests/RunToolbar';
export {filterRuns} from './features/backtests/RunToolbar';
import { Rail,Commands,Clock,Toasts,type CommandItem,type ToastItem } from './app/ShellControls';
import { mount, unmount } from './app/portal-root';
import { HomeRuns,HomeWork,type HomeRun,type HomeJob } from './features/home/HomeLists';
import type { SavedRun } from './api/contracts';
import { RunList, JobList, LeaderHeader, LeaderBody, Fills, type RunListContext, type RunActions, type JobRowModel, type JobActions, type LeaderColumn, type LeaderRowModel, type FillRowModel } from './components';

import { Metrics, ForwardLedger, ForwardRegistry, PredictionTable, type Metric, type LedgerModel, type ForwardAccount, type ForwardRegistryState, type ForwardRegistryActions, type PredictionModel } from './workspaces';
import { WorkspaceTabs } from './workspace-shell';

export { inspect, cancelInspection } from './api/queries';
export * as legacy from './legacy/studio';

export function renderWorkspaceTabs(node:Element, workspace:string, open?:(workspace:string)=>void) { mount(node,<WorkspaceTabs workspace={workspace} open={open}/>); }
export function renderHomeWork(node:Element,rows:HomeJob[],open:(id:string)=>void){mount(node,<HomeWork rows={rows} open={open}/>);}
export function renderHomeRuns(node:Element,rows:HomeRun[],open:(source:string,id:string)=>void){mount(node,<HomeRuns rows={rows} open={open}/>);}
export function renderRuns(node: Element, rows: SavedRun[], context: RunListContext, actions: RunActions) {
  mount(node, <RunList rows={rows} context={context} actions={actions}/>);
}
export function renderRunError(node: Element, message: string) { mount(node, <div className="no-results">{message}</div>); }
export function renderJobs(node: Element, rows: JobRowModel[], actions?:JobActions) { mount(node, <JobList rows={rows} actions={actions}/>); }
export function renderLeaderboard(head: Element, body: Element, columns: LeaderColumn[], rows: LeaderRowModel[]) {
  mount(head, <LeaderHeader columns={columns}/>); mount(body, <LeaderBody rows={rows}/>);
}
export function renderFills(node: Element, rows: FillRowModel[]) { mount(node, <Fills rows={rows}/>); }

export function renderMetrics(node: Element, rows: Metric[]) { mount(node, <Metrics rows={rows}/>); }
export function renderForwardLedger(node: Element, model: LedgerModel) { mount(node, <ForwardLedger model={model}/>); }
export function renderForwardRegistry(node: Element, rows: ForwardAccount[],context?:ForwardRegistryState,actions?:ForwardRegistryActions) { mount(node, <ForwardRegistry rows={rows} context={context} actions={actions}/>); }
export function renderPredictionTable(node: Element, model: PredictionModel | null) { mount(node, <PredictionTable model={model}/>); }
export { unmount };

export function renderRail(node:Element,workspace:string,open:(name:string)=>void){mount(node,<Rail workspace={workspace} open={open}/>);}
export function renderCommands(node:Element,items:CommandItem[],active:number,choose:(index:number)=>void){mount(node,<Commands items={items} active={active} choose={choose}/>);}
export function renderClock(node:Element){mount(node,<Clock/>);}
let toastId=0;
const toastRows=new WeakMap<Element,ToastItem[]>();
function showToasts(node:Element){mount(node,<Toasts rows={toastRows.get(node)??[]} expire={id=>{toastRows.set(node,(toastRows.get(node)??[]).filter(item=>item.id!==id));if(node.isConnected)showToasts(node)}}/>);}
export function pushToast(node:Element,message:string,type=''){toastRows.set(node,[...(toastRows.get(node)??[]),{id:++toastId,message,type,expiresAt:Date.now()+5200}]);showToasts(node);}

export function renderRunToolbar(node:Element,filters:ArchiveFilters,change:(patch:Partial<ArchiveFilters>)=>void){mount(node,<RunToolbar filters={filters} change={change}/>);}

type MarketFormat=(value:unknown,digits?:number)=>string;
export function renderMarketWatch(node:Element,rows:MarketQuote[],active:string,format:MarketFormat,open:(key:string)=>void){mount(node,<Watchlist rows={rows} active={active} format={format} open={open}/>);}
export function renderBenchmarks(node:Element,rows:MarketQuote[],format:MarketFormat,open:(key:string)=>void){mount(node,<Benchmarks rows={rows} format={format} open={open}/>);}
export function renderSectorTiles(node:Element,rows:SectorQuote[],format:MarketFormat,open:(key:string)=>void){mount(node,<SectorTiles rows={rows} format={format} open={open}/>);}
export function renderSectorRows(node:Element,rows:SectorQuote[],open:(key:string)=>void){mount(node,<SectorRows rows={rows} open={open}/>);}


export function renderForwardActions(node:Element,status:string,busy:boolean,act:(action:string)=>void){mount(node,<ForwardActions status={status} busy={busy} act={act}/>);}


export function renderComparePicker(node:Element,rows:SavedRun[],selected:string[],format:MarketFormat,toggle:(key:string,checked:boolean)=>void){mount(node,<ComparePicker rows={rows} selected={selected} format={format} toggle={toggle}/>);}
export function renderStrategyCards(node:Element,rows:StrategyInfo[],date:(v:unknown,includeTime?:boolean)=>string,integer:(v:unknown)=>string,use:(name:string)=>void){mount(node,<StrategyCards rows={rows} date={date} integer={integer} use={use}/>);}
export function renderStrategySummary(node:Element,rows:StrategyInfo[]){mount(node,<StrategySummary rows={rows}/>);}
export function renderDatasetKpis(node:Element,rows:[string,string|number|null][]){mount(node,<DatasetKpis rows={rows}/>);}

export function renderChartHost<T>(node:Element,data:T|null,create:ChartMount<T>,empty:string){mount(node,<ChartHost data={data} create={create} empty={empty}/>);}

export function renderDatasetTable(node:Element,rows:DatasetRow[],selected:string[],integer:(v:unknown)=>string,pct:(v:unknown,digits?:number)=>string,actions:DatasetActions){mount(node,<DatasetTable rows={rows} selected={selected} integer={integer} pct={pct} actions={actions}/>);}


export function renderDeskUniverseOptions(node:Element,rows:DeskUniverse[]){mount(node,<DeskUniverseOptions rows={rows}/>);if(node instanceof HTMLSelectElement)node.value='';}
export function renderDeskProducts(node:Element,kind:string,rows:DeskProduct[],selected:string[],universes:DeskUniverse[]){mount(node,<DeskProducts kind={kind} rows={rows} selected={selected}/>);const select=node.querySelector('[data-react-universe-options]');if(select)renderDeskUniverseOptions(select,universes);}
export function renderDeskEngine(node:Element,engine:DeskEngine){mount(node,<DeskEngineFields engine={engine}/>);}
export function renderDeskStrategies(node:Element,kind:string,rows:DeskStrategy[],selected:string[]){mount(node,<DeskStrategies kind={kind} rows={rows} selected={selected}/>);}
export function renderDeskScore(node:Element,kind:string,options:[string,string][],description:string){mount(node,<DeskScore kind={kind} options={options} description={description}/>);}

let executionRevision=0;
export function renderExecutionUniverse(node:Element,products:ExecutionProduct[],strategies:ExecutionStrategy[],options:ExecutionOptions,forward=false){mount(node,<ExecutionUniverse key={++executionRevision} products={products} strategies={strategies} options={options} forward={forward}/>);}
export function renderStrategyParameters(node:Element,strategies:ExecutionStrategy[],prefix=''){mount(node,<StrategyParameters key={++executionRevision} strategies={strategies} prefix={prefix}/>);}

export function renderInspectorRisk(node:Element,data:RiskData,month:string,formats:RiskFormats,actions:RiskActions){mount(node,<RiskPanel data={data} month={month} formats={formats} actions={actions}/>);}
export function renderInspectorHeatmap(node:Element,rows:MonthlyRisk[],years:YearReturn[],pct:RiskFormats['pct'],tone:RiskFormats['tone']){mount(node,<MonthlyHeatmap rows={rows} years={years} pct={pct} tone={tone}/>);}
export function renderInspectorYearBars(node:Element,rows:YearReturn[],pct:RiskFormats['pct'],tone:RiskFormats['tone']){mount(node,<YearBars rows={rows} pct={pct} tone={tone}/>);}
export function renderInspectorDistribution(node:Element,rows:DistributionBin[]){mount(node,<Distribution rows={rows}/>);}
export function renderInspectorFacts(node:Element,rows:[string,string|number|null|undefined][],storage=false){mount(node,<Facts rows={rows} storage={storage}/>);}
export function renderInspectorStack(node:Element,names:string[],exits:string[]){mount(node,<StrategyStack names={names} exits={exits}/>);}
export function renderInspectorFiles(node:Element,files:string[]){mount(node,<FileManifest files={files}/>);}
export function renderInspectorDerived(node:Element,rows:[string,string|number|null|undefined,string?][]){mount(node,<DerivedMetrics rows={rows}/>);}



export function renderResearchEvidence(node:Element,view:ResearchView,actions:ResearchActions){mount(node,<ResearchEvidence key={view.instanceKey} view={view} actions={actions}/>);}

let researchStoreRevision=0;
export function renderResearchExperiments(node:Element,view:ExperimentsView,actions:StoreActions){mount(node,<Experiments key={++researchStoreRevision} view={view} actions={actions}/>);}
export function renderResearchNotebook(node:Element,view:NotebookView,actions:StoreActions){mount(node,<Notebook key={++researchStoreRevision} view={view} actions={actions}/>);}

export function renderResearchWorkspace(node:Element,view:ResearchWorkspaceView,actions:ResearchWorkspaceActions){mount(node,<ResearchWorkspace view={view} actions={actions}/>);}

export function renderForwardPicker(node:Element,view:ForwardPickerView,actions:ForwardPickerActions){mount(node,<ForwardPicker view={view} actions={actions}/>);}






let universeRevision=0;
const universeFooters=new WeakSet<Element>();
export function renderUniverseDialog(body:Element,footer:Element,view:UniverseDialogView,actions:UniverseDialogActions){if(!universeFooters.has(footer)){footer.replaceChildren();universeFooters.add(footer)}mount(body,<UniverseDialog key={++universeRevision} view={view} footer={footer} actions={actions}/>);}

export function renderPanelControls(node:Element,panels:PanelLayout[],menus:VisibilityMenu[],actions:PanelControlActions){mount(node,<PanelControls panels={panels} menus={menus} actions={actions}/>);}
export function renderDockHeader(node:Element,item:PanelLayout,action:(kind:'fold'|'float'|'hide')=>void){mount(node,<DockHeader item={item} action={action}/>);}
export function renderExperimentTabs(node:Element,rows:ExperimentTab[],actions:{open:(key:string)=>void;close:(key:string)=>void}){mount(node,<ExperimentTabs rows={rows} actions={actions}/>);}
export function renderInspectorTrash(node:Element,rows:TrashRow[],restore:(key:string)=>void){mount(node,<TrashList rows={rows} restore={restore}/>);}


export function renderMlOptions(node:HTMLSelectElement,options:readonly SelectOption[],selected:string){
  mount(node,<SelectOptions options={options}/>);
  node.value=selected;
}

export function renderRunKpis(node:Element,rows:RunKpi[]){mount(node,<RunKpis rows={rows}/>);}
export function renderDerivedTradeRows(node:Element,rows:TradeRow[],selected:number|null,choose:(id:number)=>void){mount(node,<TradeRows rows={rows} selected={selected} choose={choose}/>);}
export function renderTradeDetail(node:Element,view:TradeDetailView,close:()=>void,step:(direction:number)=>void){mount(node,<TradeDetail view={view} close={close} step={step}/>);}
export function renderOptimizationTable(node:Element,columns:string[],rows:OptimizationCell[][]){mount(node,<OptimizationTable columns={columns} rows={rows}/>);}

let deskShellVersion=0,tpeBoundsVersion=0;
export function renderDeskShell(node:Element,view:DeskShellView){mount(node,<DeskShell key={++deskShellVersion} view={view}/>);const select=node.querySelector<HTMLSelectElement>("[data-preset-select]");if(select)renderMlOptions(select,[{value:"",label:"Load saved preset…"},...view.presets],"");}
export function renderTpeBounds(node:Element,groups:{strategy:string;rows:BoundRow[]}[]){mount(node,<TpeBounds key={++tpeBoundsVersion} groups={groups}/>);}
export function renderQuickSummary(node:Element,facts:[string,string][]){mount(node,<QuickSummary facts={facts}/>);}

export function mountStudioShell(){mountShell(<StudioShell key='studio-shell'/>);}

export function renderRuntimeFacts(node:Element,rows:[string,string][]){mount(node,<>{rows.map(([label,value])=><div key={label}><span>{label}</span><code>{value}</code></div>)}</>);}
