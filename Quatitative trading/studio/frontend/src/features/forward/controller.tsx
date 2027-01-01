import {mountMany} from '../../app/portal-root';
import {ForwardHeader,ForwardRegistryHeading,ForwardRegistryControls,ForwardDetail,type EngineCompatibility,type ForwardViewKind,type ForwardDetailView,type ForwardRouteView,type ForwardRouteActions} from './ForwardWorkspace';
import type {ForwardAccount,LedgerModel,Metric} from '../../workspaces';
type Format=(value:unknown)=>string;
type Api=<T>(path:string,options?:RequestInit)=>Promise<T>;
interface ForwardReport {portfolio:{daily_pnl:unknown;current_equity:unknown;position_value:unknown;cumulative_pnl:unknown};activity:{new_signals:number;new_orders:number;executed_orders:number}}
interface ForwardSession {trading_date:string;status:string;error?:string;report?:ForwardReport|null}
interface AccountSummary {instance_id:string;status:string;database_path?:string;equity?:number;last_processed_session?:string}
interface EnginePlan extends EngineCompatibility {instance_id:string;expected_checkpoint:string;effective_after:string|null}
interface AccountDetail extends AccountSummary {engine_compatibility?:EngineCompatibility;sessions:ForwardSession[];config?:{data_warnings?:unknown[];parameters?:unknown;strategy_specs?:{strategy_id:string;scope:unknown}[]};start_date?:string;symbols?:unknown;assumptions?:{data_provider?:string;[key:string]:unknown};processing_status?:string;next_available_session?:string;cash?:number;initial_capital?:number;realized_pnl?:number;unrealized_pnl?:number;last_error?:string}
interface MutationResult {instance?:AccountDetail;directory?:string;message?:string;trading_date?:string;status?:string}
interface AccountEditor {open:(fresh:boolean)=>void;reset:()=>void;error:(message:string)=>void;read:()=>Record<string,unknown>;fromRun:(detail:unknown)=>unknown}
interface EditorContext {form:HTMLFormElement;el:(id:string)=>HTMLElement;state:unknown;editor:unknown;api:Api}
interface ForwardDependencies {api:Api;tone:Format;formatMoney:Format;formatNumber:Format;formatInteger:Format;ensureDirectory:(directory:string)=>Promise<boolean>;createEditor:(context:EditorContext)=>AccountEditor;state:unknown;editor:unknown}
const msg=(error:unknown)=>error instanceof Error?error.message:String(error);
const plain=(v:unknown)=>String(v??'—');
const base='/api/forward-tests';
type Column=[string,string,Format?,Format?];
export function createForwardWorkspace({api,tone,formatMoney,formatNumber,formatInteger,ensureDirectory,createEditor,editor,state}:ForwardDependencies){
 const root=document.querySelector<HTMLElement>('#forwardPage');if(!root)throw new Error('Forward workspace is missing');
 const el=<T extends HTMLElement=HTMLElement,>(id:string):T=>{const node=root.querySelector<T>('#'+id);if(!node)throw new Error('Forward control is missing: '+id);return node};
 const form=el<HTMLFormElement>('forwardCreate'),statusHost=el('forwardStatus'),detailHost=el('forwardDetail'),header=el('forwardHeader'),registryHeading=el('forwardRegistryHeading'),registryControls=el('forwardRegistryControls');
 const draft=createEditor({form,el,state,editor,api});
 const columns:Record<Exclude<ForwardViewKind,'report'>,Column[]>={
  positions:[['product_key','Symbol'],['quantity','Shares',formatInteger],['average_entry_price','Average entry',formatMoney],['valuation_price','Mark',formatMoney],['unrealized_pnl','Unrealized P&L',formatMoney,tone]],
  signals:[['signal_id','Signal'],['product_key','Symbol'],['strategy_id','Strategy'],['side','Side'],['order_phase','Phase']],
  orders:[['order_id','Order'],['product_key','Symbol'],['side','Side'],['status','Status'],['reason','Reason']],
  executions:[['execution_id','Fill'],['product_key','Symbol'],['strategy_id','Strategy'],['side','Side'],['quantity','Shares',formatInteger],['fill_price','Fill price',formatNumber]]
 };
 let accountId='',sessionDate='',kind:ForwardViewKind='report',detail:AccountDetail|null=null,accountRows:ForwardAccount[]=[],busy=false,accountRequest=0,ledgerRequest=0,noticeText='',noticeError=false,ledger:LedgerModel={kind:'message',text:''};
 let checking:AccountDetail|null=null;
 const selectedArchived=new Set<string>();
 const actions:ForwardRouteActions={refresh:()=>void refresh(),select:selectAccount,toggle:selectArchived,remove:deleteAccounts,session:date=>{sessionDate=date;void renderLedger()},view:value=>{kind=value;void renderLedger()},action:runAccountAction};
 const path=(id:string,suffix='')=>base+'/'+encodeURIComponent(id)+suffix;
 const post=<T,>(url:string,body:Record<string,unknown>={})=>api<T>(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 const metrics=(fields:[string,unknown,Format?][]):Metric[]=>fields.map(([label,value,color])=>({label,text:formatMoney(value),tone:color?color(value):''}));
 function detailView(data:AccountDetail):ForwardDetailView{const latest=[...data.sessions].reverse().find(item=>item.report)?.report;return {engine:data.engine_compatibility,checking:checking===data,id:data.instance_id,status:data.status,context:[data.status,data.assumptions?.data_provider||'yfinance',data.processing_status?.replaceAll('_',' '),'Last session '+(data.last_processed_session||'—'),'Next cached session '+(data.next_available_session||'—')].filter(Boolean).join(' · '),database:data.database_path?'Account database: '+data.database_path:'',snapshot:JSON.stringify({warnings:data.config?.data_warnings||[],start:data.start_date,symbols:data.symbols,parameters:data.config?.parameters,scopes:Object.fromEntries((data.config?.strategy_specs||[]).map(spec=>[spec.strategy_id,spec.scope])),assumptions:data.assumptions},null,2),metrics:metrics([['Equity',data.equity],['Daily P&L',latest?.portfolio.daily_pnl,tone],['Cash',data.cash],['Initial capital',data.initial_capital],['Realized P&L',data.realized_pnl,tone],['Unrealized P&L',data.unrealized_pnl,tone]]),sessions:[...data.sessions].reverse().map(row=>({date:row.trading_date,label:row.trading_date+' · '+row.status}))}}
 function render(){const view:ForwardRouteView={accounts:accountRows,selected:[...selectedArchived],accountId,busy,detail:detail?detailView(detail):null,sessionDate,kind,ledger};detailHost.hidden=!detail;statusHost.classList.toggle('negative',noticeError);mountMany([[header,<ForwardHeader busy={busy} refresh={actions.refresh}/>],[statusHost,noticeText],[registryHeading,<ForwardRegistryHeading view={view} remove={actions.remove}/>],[registryControls,<ForwardRegistryControls view={view} actions={actions}/>],[detailHost,<ForwardDetail view={view} actions={actions}/>]]);}
 function notice(message:string,error=false){noticeText=message;noticeError=error;render()}
 function ledgerMessage(text:string){ledger={kind:'message',text};render()}
 async function renderLedger(){const request=++ledgerRequest,selected=detail?.sessions.find(item=>item.trading_date===sessionDate),view=kind,id=accountId,date=sessionDate;if(view==='report'){const report=selected?.report;if(!report)ledgerMessage(selected?.error||(selected?'Session status: '+selected.status:'No completed sessions yet.'));else {ledger={kind:'report',metrics:metrics([['Daily P&L',report.portfolio.daily_pnl,tone],['Ending equity',report.portfolio.current_equity],['Position value',report.portfolio.position_value],['Cumulative P&L',report.portfolio.cumulative_pnl,tone]]),text:report.activity.new_signals+' signals · '+report.activity.new_orders+' orders · '+report.activity.executed_orders+' filled orders'};render()}return}
  if(!selected){ledgerMessage('No sessions yet.');return}ledgerMessage('Loading '+view+'…');try{const payload=await api<Partial<Record<ForwardViewKind,Record<string,unknown>[]>>>(path(id,'/'+view+'?date='+encodeURIComponent(date)));if(request!==ledgerRequest)return;const rows=payload[view]||[];if(!rows.length){ledgerMessage('No '+view+' for this session.');return}const fields=columns[view];ledger={kind:'table',headers:fields.map(([,label,format])=>({text:label,numeric:Boolean(format)})),rows:rows.map(row=>fields.map(([key,,display=plain,color])=>({text:String(display(row[key])??''),className:(display===plain?'':'num')+(color?' '+color(row[key]):'')})))};render()}catch(error){if(request===ledgerRequest)ledgerMessage(msg(error))}}
 async function loadAccount({latest=false}:{latest?:boolean}={}){const request=++accountRequest;++ledgerRequest;const id=accountId,previous=detail?.instance_id===id&&!latest?sessionDate:'';detail=null;sessionDate='';ledger={kind:'message',text:''};if(!id){notice('No paper accounts. Create one to get started.');return}notice('Loading account…');try{const data=await api<AccountDetail>(path(id));if(request!==accountRequest)return;detail=data;sessionDate=previous&&data.sessions.some(row=>row.trading_date===previous)?previous:data.sessions.at(-1)?.trading_date||'';notice(data.last_error||'',Boolean(data.last_error));await renderLedger()}catch(error){if(request===accountRequest)notice(msg(error),true)}}
 function selectArchived(row:ForwardAccount,checked:boolean){if(busy||row.archiveDatabase===undefined)return;const first=accountRows.find(item=>selectedArchived.has(item.id));if(checked&&first&&first.archiveDatabase!==row.archiveDatabase)return;if(checked)selectedArchived.add(row.id);else selectedArchived.delete(row.id);render()}
 async function refresh(preferred=accountId,options:{latest?:boolean;afterDelete?:boolean}={}){const request=++accountRequest;try{const {instances}=await api<{instances:AccountSummary[]}>(base);if(request!==accountRequest)return;accountRows=instances.map(item=>({id:item.instance_id,archiveDatabase:item.status==='archived'?item.database_path||'':undefined,values:[item.instance_id,item.status,formatMoney(item.equity),item.last_processed_session||'—']}));accountId=accountRows.some(row=>row.id===preferred)?preferred:accountRows[0]?.id||'';selectedArchived.clear();await loadAccount(options)}catch(error){if(request!==accountRequest)return;if(options.afterDelete){accountRows=[];accountId='';selectedArchived.clear();await loadAccount();notice('Deletion succeeded. Refresh accounts to reload the list. '+msg(error),true)}else notice(msg(error),true)}}
 const submitButton=()=>form.querySelector<HTMLButtonElement>('[type="submit"]');
 async function mutate(message:string,action:()=>Promise<void>){if(busy)return;busy=true;const button=submitButton();if(button)button.disabled=true;notice(message);try{await action()}catch(error){notice(msg(error),true)}finally{busy=false;const current=submitButton();if(current)current.disabled=false;render()}}
 function selectAccount(id:string){if(busy)return;accountId=id;kind='report';void loadAccount()}
 function deleteAccounts(){const ids=[...selectedArchived];if(busy||!ids.length)return;if(!window.confirm('Permanently delete '+ids.length+' archived paper account'+(ids.length===1?'':'s')+' and all associated history?\n\n'+ids.join('\n')+'\n\nThis cannot be undone.'))return;void mutate('Deleting archived accounts…',async()=>{await post(base+'/delete',{instance_ids:ids,confirmed:true});if(ids.includes(accountId))kind='report';await refresh(accountId,{afterDelete:true})})}
 async function reviewEngine(selected:AccountDetail){
  if(checking===selected||!selected.engine_compatibility?.can_upgrade)return;
  const id=selected.instance_id,request=accountRequest;
  checking=selected;render();
  try{
   const plan=await api<EnginePlan>(path(id,'/engine-compatibility'));
   if(request!==accountRequest||selected!==detail||busy)return;
   if(plan.instance_id!==id||plan.old_fingerprint!==selected.engine_compatibility.old_fingerprint||plan.new_fingerprint!==selected.engine_compatibility.new_fingerprint)
    throw new Error('Engine details changed. Refresh accounts and review again.');
   if(!plan.can_upgrade||!plan.transition_id||!plan.expected_checkpoint)throw new Error(plan.reason||'Upgrade unavailable.');
   const boundary=plan.effective_after?' after '+plan.effective_after:'';
   if(!window.confirm([
    'Upgrade the engine for paper account '+id+'?',plan.reason,
    'Stored '+plan.old_version+' · '+plan.old_fingerprint,
    'Running '+plan.new_version+' · '+plan.new_fingerprint,
    'The account ID, balances, holdings and history will stay unchanged.',
    'The new engine starts with the next unprocessed session'+boundary+'. No session will run now.'
   ].join('\n\n')))return;
   await mutate('Upgrading engine…',async()=>{
    try{
     await post(path(id,'/upgrade-engine'),{transition_id:plan.transition_id,expected_old_fingerprint:plan.old_fingerprint,
      expected_new_fingerprint:plan.new_fingerprint,expected_checkpoint:plan.expected_checkpoint,confirmed:true,
      reason:'Approved in Studio. '+plan.reason});
    }finally{
     if(accountId===id)await loadAccount();
    }
   });
  }catch(error){if(request===accountRequest&&selected===detail&&!busy)notice(msg(error),true)}
  finally{if(checking===selected){checking=null;render()}}
 }
 function runAccountAction(action:string){if(!action||busy||!detail)return;
  if(action==='upgrade-engine'){void reviewEngine(detail);return}
  if((action==='run'||action==='refresh')&&!detail.engine_compatibility?.can_process)return;
  if(action==='archive'&&!window.confirm('Archive this paper account? Its history will remain available.'))return;const run=action==='run'||action==='refresh',provider=action==='refresh'?detail.assumptions?.data_provider||'yfinance':'cached',id=accountId;void mutate(run?'Processing the next session…':'Updating account…',async()=>{const result=await post<MutationResult>(path(id,'/'+(run?'run':action)),run?{next:true,provider}:{});if(action==='export'){notice('Saved account export to '+result.directory);return}await refresh(id,{latest:run});if(run)notice(result.message||(result.trading_date?result.trading_date+' · '+result.status:result.status||''),result.status==='failed')})}
 form.addEventListener('submit',event=>{event.preventDefault();draft.error('');let options:Record<string,unknown>;try{options=draft.read()}catch(error){draft.error(msg(error));return}const values=new FormData(form);const payload:Record<string,unknown>={start_date:values.get('start_date'),initial_capital:Number(values.get('initial_capital')),...options,output_directory:String(values.get('output_directory')??'').trim()};const id=String(values.get('instance_id')??'').trim();if(id)payload.instance_id=id;void mutate('Creating paper account…',async()=>{if(!await ensureDirectory(String(payload.output_directory))){notice('');return}let result:MutationResult;try{result=await post<MutationResult>(base,payload)}catch(error){draft.error(msg(error));return}if(!result.instance)throw new Error('Created account response omitted the account.');form.reset();draft.reset();el<HTMLDetailsElement>('forwardCreatePanel').open=false;kind='report';await refresh(result.instance.instance_id)})});
 render();
 return {fromRun:draft.fromRun,open(){draft.open(!el('forwardFields').childElementCount);if(!busy)void refresh()}};
}
