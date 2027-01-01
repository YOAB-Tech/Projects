import {mount} from '../../app/portal-root';
export {renderMlOptions} from '../../ui';
import {ConfigAlerts,FeatureSummary,DataQuality,RuntimeNote,ModelSummary,ModelInfo,StatusAlert,type ConfigIssue,type FeatureSummaryView,type QualityRow,type RuntimeView,type ModelInfoView,type ModelInfoMessage} from './config/StatusViews';
import {ModelCompare,type ModelCompareView,type ModelCompareMessage} from './models/ModelCompare';
import {PredictionResult,type PredictionResultView,type PredictionActions} from './predict/PredictionResult';
import {Plot,Evaluation,type PlotModel,type PlotKind,type EvalView,type EvalActions,type EvalMessage} from './evaluation/Evaluation';
import {FeaturePeriods,type PeriodRow,type PeriodActions} from './features/FeaturePeriods';
import {DatasetPreview,SplitPanel,PreparedSummary,type PreviewModel,type SplitModel,type PreparedModel,type DatasetMessage} from './dataset/DatasetViews';
import {CoverageKpis,CoverageDetail,AuxStatus,type CoveragePlan,type CoverageMessage,type AuxAvailability} from './dataset/Coverage';
import {TrainingSummary,type TrainingView,type TrainingActions} from './training/TrainingSummary';
import {MlJobs,MlModels,MlHistory,type MlJobView,type MlModelView,type ModelActions,type PredictionHistoryView} from './models/MlLists';
import {FeatureRegistry,type FeatureCategory,type FeatureActions} from './features/FeatureRegistry';
import {MlFields,type MlField} from './config/MlFields';
export {createMlFormController,getPath,setPath} from './config/FormController';
export {createMlEvaluationView} from './evaluation/EvaluationView';
export {createMlTrainingView} from './training/TrainingView';
export {createMlCoverageController} from './dataset/CoverageController';
export {createMlBootstrapController} from './config/BootstrapController';
export {createMlPredictionView} from './predict/PredictionView';
export {createMlPreviewController} from './dataset/PreviewController';
export {createMlFeatureController} from './features/FeatureController';
export {createMlModelController} from './models/ModelController';
export {createMlPredictionController} from './predict/PredictionController';
export {createMlJobController} from './training/JobController';
export {epochLineChartSvg,stockPriceChartSvg,scatterChartSvg,residualHistogramSvg,fmtAxis} from './evaluation/PlotModels';
export {createMlDraftController} from './config/DraftController';
export {validateMlDraft} from './config/validateDraft';
export function renderMlFields(node:Element,section:string,fields:MlField[],architecture:string,edit:(path:string,value:unknown)=>void){mount(node,<MlFields section={section} fields={fields} architecture={architecture} edit={edit}/>);}
export function renderMlRegistry(node:Element,rows:FeatureCategory[],selected:string[],actions:FeatureActions){mount(node,<FeatureRegistry rows={rows} selected={selected} actions={actions}/>);}
export function renderMlJobs(node:Element,rows:MlJobView[],loaded:boolean,open:(id:string)=>void){mount(node,<MlJobs rows={rows} loaded={loaded} open={open}/>);}
export function renderMlModels(node:Element,rows:MlModelView[],hasModels:boolean,search:string,actions:ModelActions){mount(node,<MlModels rows={rows} hasModels={hasModels} search={search} actions={actions}/>);}
export function renderMlHistory(node:Element,rows:PredictionHistoryView[],error:string,total:string,open:(id:string)=>void){mount(node,<MlHistory rows={rows} error={error} total={total} open={open}/>);}
export function renderMlTraining(node:Element,view:TrainingView,actions:TrainingActions){mount(node,<TrainingSummary view={view} actions={actions}/>);}
export function renderMlCoverageKpis(node:Element,notes:string[],rows:[string,string,string,boolean?][]){mount(node,<CoverageKpis notes={notes} rows={rows}/>);}
export function renderMlCoverageDetail(node:Element,plan:CoveragePlan|null,query:string,lookback:number|undefined,integer:(v:unknown)=>string,pct:(v:unknown,digits:number,signed?:boolean)=>string,message?:CoverageMessage){mount(node,<CoverageDetail plan={plan} query={query} lookback={lookback} integer={integer} pct={pct} message={message}/>);}
export function renderMlAuxStatus(node:Element,availability:AuxAvailability|null,warning:string,integer:(v:unknown)=>string,date:(v:unknown)=>string){mount(node,<AuxStatus availability={availability} warning={warning} integer={integer} date={date}/>);}
export function renderMlDatasetPreview(node:Element,model:PreviewModel|null,message?:DatasetMessage){mount(node,<DatasetPreview model={model} message={message}/>);}
export function renderMlSplit(node:Element,model:SplitModel|null,validation:boolean,message?:DatasetMessage){mount(node,<SplitPanel model={model} validation={validation} message={message}/>);}
export function renderMlPrepared(node:Element,model:PreparedModel|null,message?:DatasetMessage){mount(node,<PreparedSummary model={model} message={message}/>);}
export function renderMlPeriods(node:Element,active:PeriodRow[],inactive:PeriodRow[],actions:PeriodActions){mount(node,<FeaturePeriods active={active} inactive={inactive} actions={actions}/>);}
export function renderMlPlot(node:Element,view:PlotModel,kind:PlotKind){mount(node,<Plot view={view} kind={kind}/>);}
export function renderMlEvaluation(node:Element,view:EvalView|null,actions:EvalActions,message?:EvalMessage){mount(node,<Evaluation view={view} actions={actions} message={message}/>);}
export function renderMlPredictResult(node:Element,view:PredictionResultView|null,actions:PredictionActions){mount(node,<PredictionResult view={view} actions={actions}/>);}
export function renderMlModelCompare(node:Element,view:ModelCompareView|null,close:()=>void,message?:ModelCompareMessage){mount(node,<ModelCompare view={view} close={close} message={message}/>);}
export function renderMlConfigAlerts(node:Element,title:string,errors:ConfigIssue[],jump:boolean,select:(path:string)=>void){mount(node,<ConfigAlerts title={title} errors={errors} jump={jump} select={select}/>);}
export function renderMlFeatureSummary(node:Element,view:FeatureSummaryView){mount(node,<FeatureSummary view={view}/>);}
export function renderMlDataQuality(node:Element,warnings:{text:string;kind:string}[],rows:QualityRow[],stale:boolean){mount(node,<DataQuality warnings={warnings} rows={rows} stale={stale}/>);}
export function renderMlRuntime(node:Element,runtime:RuntimeView,arch:string,device:string){mount(node,<RuntimeNote runtime={runtime} arch={arch} device={device}/>);}
export function renderMlModelSummary(node:Element,rows:[string,string,boolean?][],name:string){mount(node,<ModelSummary rows={rows} name={name}/>);}
export function renderMlModelInfo(node:Element,view:ModelInfoView|null,message:ModelInfoMessage|null,actions:{edit:(value:string)=>void;retry:()=>void}){mount(node,<ModelInfo view={view} message={message} actions={actions}/>);}
export function renderMlStatusAlert(node:Element,title:string,message:string,retry?:()=>void){mount(node,<StatusAlert title={title} message={message} retry={retry}/>);}
