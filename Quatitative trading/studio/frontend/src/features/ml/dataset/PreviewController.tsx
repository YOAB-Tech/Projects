import {mount} from '../../../app/portal-root';
import {DatasetPreview, type CandleWindow} from './DatasetViews';
interface Channel{name:string;base?:string;is_flag?:boolean;label?:string}
interface Prepared{matches_current?:boolean;dataset?:{dataset_id?:string;channels?:Channel[]}}
export interface PreparedResponse{prepared?:Prepared|null;cache?:{error?:string}|null}
interface PreviewData{window?:CandleWindow|null;total?:number;preview_feature_columns?:string[];rows?:{date:string;symbol:string;name?:string;reference_value?:unknown;reference_close?:unknown;target_return?:unknown;target_value?:unknown;predicted_target_date?:string;features?:Record<string,unknown>}[]}
interface State{configHash:string;prepared:Prepared|null;preparedHash:string;cacheError:string|null;preview:{id:string|null;data:PreviewData|null;loading:boolean;error:string|null};previewSeq:number;tab:string}
interface Dependencies{state:State;byId:(id:string)=>HTMLElement|null;api:<T>(path:string,options?:RequestInit)=>Promise<T>;shortId:(v:unknown,head?:number,tail?:number)=>string;fmtInt:(v:unknown)=>string;fmtNum:(v:unknown,digits?:number)=>string;fmtPct:(v:unknown,digits?:number,signed?:boolean)=>string;fmtSig:(v:unknown,digits?:number)=>string}
function errText(error:unknown){return error instanceof Error?error.message:String(error||"Request failed")}
export function createMlPreviewController({state,byId,api,shortId,fmtInt,fmtNum,fmtPct,fmtSig}:Dependencies){
 let previewAbort:AbortController|null=null;
  function setPrepared(response:PreparedResponse) {
    state.prepared = response.prepared?.matches_current ? response.prepared : null;
    state.preparedHash = state.configHash;
    state.cacheError = response.cache?.error || null;
    if (state.preview.id !== previewDatasetId()) {
      previewAbort?.abort();state.previewSeq += 1;
      state.preview = { id: null, data: null, loading: false, error: null };
      renderPreview();
    }
  }
  function previewDatasetId() {
    if (!state.prepared?.matches_current || state.preparedHash !== state.configHash) return null;
    return state.prepared.dataset?.dataset_id || null;
  }
  function ensurePreviewForCurrentDataset() {
    const id = previewDatasetId();
    if (!id) { renderPreview(); return; }
    if (state.tab !== "dataset") return;
    if (state.preview.id === id && (state.preview.loading || state.preview.data || state.preview.error)) return;
    void ensureDatasetPreview();
  }
  async function ensureDatasetPreview(force = false, sample = 0) {
    const id = previewDatasetId();
    if (!id) {
      state.preview = { id: null, data: null, loading: false, error: null };
      renderPreview();
      return;
    }
    if (!force && state.preview.id === id && (state.preview.loading || state.preview.data)) {
      renderPreview();
      return;
    }
    previewAbort?.abort();const controller=previewAbort=new AbortController();
    const seq = ++state.previewSeq;
    state.preview = { id, data: null, loading: true, error: null };
    renderPreview();
    try {
      const data = await api<PreviewData>(`/api/ml/datasets/${encodeURIComponent(id)}/preview?limit=40${sample ? "&sample="+sample : ""}`,{signal:controller.signal});
      if (seq !== state.previewSeq || id !== previewDatasetId()) return;
      state.preview = { id, data, loading: false, error: null };
      renderPreview();
    } catch (error) {
      if (seq !== state.previewSeq || id !== previewDatasetId()) return;
      state.preview = { id, data: null, loading: false, error: errText(error) };
      renderPreview();
    }
  }
  function renderPreview() {
    const target=byId("mlPreviewWrap");if(!target)return;
    const id=previewDatasetId(),meta=byId("mlPreviewMeta");if(meta)meta.textContent="";
    const message=(text:string,title?:string)=>mount(target,<DatasetPreview model={null} message={{message:text,title,error:Boolean(title)}}/>);
    if(!id){message("No prepared dataset yet. Prepare a dataset to inspect its actual samples.");return;}
    if(state.preview.loading&&state.preview.id===id){message("Loading prepared samples...");return;}
    if(state.preview.error&&state.preview.id===id){message(state.preview.error,"Preview unavailable");return;}
    if(!state.preview.data||state.preview.id!==id){message("The sample preview loads when this tab is active and a prepared dataset is available.");return;}
    const data=state.preview.data,rows=Array.isArray(data.rows)?data.rows:[],featureColumns=Array.isArray(data.preview_feature_columns)?data.preview_feature_columns:[];
    const channels=state.prepared?.dataset?.channels||[],channelByBase=new Map<string,Channel>(),channelByName=new Map<string,Channel>();
    for(const channel of channels){channelByName.set(channel.name,channel);if(channel.base)channelByBase.set(channel.is_flag?"__missing__"+channel.base:channel.base,channel);}
    if(!rows.length){message("This prepared dataset has no previewable samples.");return;}
    mount(target,<DatasetPreview select={sample=>void ensureDatasetPreview(true,sample)} model={{id,window:data.window,shortId:shortId(id,12,6),total:fmtInt(data.total),featureCount:fmtInt(featureColumns.length),rowCount:fmtInt(rows.length),
      features:featureColumns.map(name=>({name,label:(channelByName.get(name)||channelByBase.get(name))?.label||name})),
      rows:rows.map(row=>({date:row.date,symbol:row.symbol,name:row.name||"",reference:fmtNum(row.reference_value??row.reference_close,2),target:row.target_return!=null?fmtPct(row.target_return,2,true):fmtNum(row.target_value,2),targetDate:row.predicted_target_date||"-",
        cells:featureColumns.map(name=>{const value=row.features?.[name];return value==null?{text:"-",title:"Missing",missing:true}:{text:fmtSig(value,4),title:String(value),missing:false};})}))}}/>);
  }

  return {setPrepared,previewDatasetId,ensurePreviewForCurrentDataset,ensureDatasetPreview,renderPreview};
}
