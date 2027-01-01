import {WORKSPACE_LABELS,navigate,type Route} from './router';
import type {Source} from '../api/contracts';
type Workspace=keyof typeof WORKSPACE_LABELS;
type Desk='quick'|'replay'|'search';
interface State {activeWorkspace:string;view:string;detail:unknown;researchTab:string;preferences:{start_workspace?:string}}
interface Dependencies {state:State;leaveInspection:()=>void;setActiveNav:(view:string)=>void;renderRail:(node:Element,name:Workspace,choose:(name:Workspace)=>void)=>void;renderTabs:(node:Element,name:Workspace,choose:(name:Workspace)=>void)=>void;openRun:(source:Source,id:string)=>Promise<boolean|undefined>;openDesk:(kind:Desk)=>void;openSettings:()=>void;openModal:(id:string)=>void;openCommandPalette:()=>void;showToast:(message:string,kind:string)=>void;openers:Partial<Record<Workspace,()=>unknown>>}
const get=<T extends HTMLElement=HTMLElement>(id:string)=>document.getElementById(id) as T|null;
const isWorkspace=(v:string|undefined):v is Workspace=>!!v&&Object.hasOwn(WORKSPACE_LABELS,v);
export function createWorkspaceController({state,leaveInspection,setActiveNav,renderRail,renderTabs,openRun,openDesk,openSettings,openModal,openCommandPalette,showToast,openers}:Dependencies){
 function showWorkspace(requested:string,options:{preserveLab?:boolean}={}){
  leaveInspection();
  const name=isWorkspace(requested)?requested:'home';
  if(name==='backtests'&&!options.preserveLab){
   document.body.dataset.backtestView='library';state.view='inspector';setActiveNav('inspector');
   const form=get('formView'),inspector=get('inspector'),empty=get('emptyState');
   if(form)form.hidden=true;if(inspector)inspector.hidden=!state.detail;if(empty)empty.hidden=Boolean(state.detail);
  }
  state.activeWorkspace=name;document.body.dataset.workspace=name;
  const rail=document.querySelector('.rail-scroll');if(rail)renderRail(rail,name,showWorkspace);
  document.querySelectorAll<HTMLElement>('.workspace-page').forEach(page=>page.hidden=page.id!==name+'Page');
  const caption=get('workspaceCaption'),tabs=get('workspaceTabs');
  if(caption)caption.textContent=WORKSPACE_LABELS[name];if(tabs)renderTabs(tabs,name,showWorkspace);
  if(!options.preserveLab)navigate({view:name},{replace:true});
  void openers[name]?.();
 }
 async function applyRoute(route:Route,initial=false){
  const {view}=route;
  if(view==='invalid-run'){showWorkspace('backtests');showToast('Invalid run link.','error');return}
  if(view==='run'){const hash=location.hash;const opened=await openRun(route.source,route.id);if(opened===false&&location.hash===hash)showWorkspace('backtests');return}
  if(view==='quick'||view==='replay'||view==='search')return openDesk(view);
  if(view==='research'&&route.tab)state.researchTab=route.tab;
  showWorkspace(isWorkspace(view)?view:state.preferences.start_workspace||'home');
  if(initial&&view==='settings')openSettings();if(initial&&view==='guide')openModal('helpModal');if(initial&&view==='commands')openCommandPalette();
 }
 return {showWorkspace,applyRoute};
}
