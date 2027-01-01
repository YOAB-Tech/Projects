import {mount,unmount} from '../../app/portal-root';
export type JobsPosition='bottom'|'right'|'left'|'floating';
export interface JobsGeometry{x:number;y:number;w:number;h:number}
interface JobsPreferences{jobs_position?:string;jobs_font_size?:number;jobs_wrap?:boolean}
interface JobsState{preferences:JobsPreferences;drawerOpen:boolean}
interface DockDependencies{state:JobsState;api:(path:string,options?:RequestInit)=>Promise<unknown>;showToast:(message:string,kind:string)=>void}
const positions=['bottom','right','left','floating'] as const;
const modeOf=(value:unknown):JobsPosition=>positions.includes(value as JobsPosition)?value as JobsPosition:'bottom';
const clamp=(n:number,low:number,high:number)=>Math.min(high,Math.max(low,n));
function limits(mode:JobsPosition,width:number,height:number,top:number){const available=Math.max(1,height-top),side=mode==='left'||mode==='right',floating=mode==='floating',maxHeight=mode==='bottom'?Math.max(200,available-160):available,minHeight=Math.min(210,maxHeight),maxWidth=side&&width>=1000?width-660:width,minWidth=Math.min(330,maxWidth);return {available,side,floating,maxHeight,minHeight,maxWidth,minWidth}}
export function computeJobsGeometry(mode:JobsPosition,previous:Partial<JobsGeometry>,width:number,height:number,top:number):JobsGeometry{
 const {available,side,floating,minWidth,maxWidth,minHeight,maxHeight}=limits(mode,width,height,top);
 const w=mode==='bottom'?width:clamp(Number(previous.w)||(floating?740:410),minWidth,maxWidth);
 const h=side?available:clamp(Number(previous.h)||(floating?420:Math.max(260,available*.36)),minHeight,maxHeight);
 const x=floating?clamp(Number(previous.x??(width-w)/2),0,width-w):mode==='right'?width-w:0;
 const y=floating?clamp(Number(previous.y??(height-h)/2),top,height-h):mode==='bottom'?height-h:top;
 return {x,y,w,h};
}
function DockControls({mode,busy,change,reset}:{mode:JobsPosition;busy:boolean;change:(mode:JobsPosition)=>void;reset:()=>void}){return <><select id="jobsPosition" aria-label="Jobs panel position" value={mode} disabled={busy} onChange={e=>change(modeOf(e.currentTarget.value))}>{positions.map(pos=><option key={pos} value={pos}>{pos[0].toUpperCase()+pos.slice(1)}</option>)}</select><button id="jobsReset" className="text-button" type="button" title="Reset size and location" onClick={e=>{e.stopPropagation();reset()}}>Reset</button></>}
export function createJobsDock({state,api,showToast}:DockDependencies){
 const root=document.documentElement,el=(id:string)=>{const node=document.getElementById(id);if(!node)throw new Error('Jobs dock control missing: '+id);return node};
 const drawer=el('activityDrawer'),host=el('jobsControlHost'),handle=el('jobsHandle'),grip=el('jobsResize');
 const key='studio.jobs.geometry';let saved:Partial<Record<JobsPosition,Partial<JobsGeometry>>>={};
 try{saved=JSON.parse(localStorage.getItem(key)||'{}')||{}}catch{/* optional browser storage */}
 let mode:JobsPosition='bottom',busy=false,size:JobsGeometry={x:0,y:0,w:0,h:0},drag:{x:number;y:number;initial:JobsGeometry}|null=null;
 const events=new AbortController(),options={signal:events.signal};
 function layout(){
  const top=document.querySelector<HTMLElement>('.topbar')?.offsetHeight||0,{side,floating,minWidth,maxWidth,minHeight,maxHeight}=limits(mode,innerWidth,innerHeight,top);
  size=computeJobsGeometry(mode,saved[mode]||{},innerWidth,innerHeight,top);
  for(const [prop,value] of Object.entries(size))root.style.setProperty('--jobs-'+prop,Math.round(value)+'px');
  root.dataset.jobs=mode;root.dataset.jobsOpen=String(state.drawerOpen);drawer.dataset.wide=String(size.w>=680&&!side);
  grip.setAttribute('aria-orientation',side?'vertical':'horizontal');
  for(const [name,value] of [['min',side?minWidth:minHeight],['max',side?maxWidth:maxHeight],['now',side?size.w:size.h]] as const)grip.setAttribute('aria-value'+name,String(Math.round(value)));
  handle.tabIndex=floating?0:-1;handle.title=floating?'Drag or use arrow keys to move Jobs':'Jobs';
 }
 function persist(){try{localStorage.setItem(key,JSON.stringify(saved))}catch{/* in-memory only */}}
 function adjust(initial:JobsGeometry,dx:number,dy:number,move:boolean){const {x,y,w,h}=initial;saved[mode]=move?{...initial,x:x+dx,y:y+dy}:mode==='floating'?{...initial,w:Math.min(w+dx,innerWidth-x),h:Math.min(h+dy,innerHeight-y)}:mode==='bottom'?{h:h-dy}:{w:w+(mode==='left'?dx:-dx)};layout();saved[mode]=size}
 function reset(){delete saved[mode];layout();persist()}
 function controls(){mount(host,<DockControls mode={mode} busy={busy} change={value=>void change(value)} reset={reset}/>)}
 function apply(p:JobsPreferences){mode=modeOf(p.jobs_position);root.style.setProperty('--jobs-font',(p.jobs_font_size||13)+'px');drawer.dataset.wrap=String(p.jobs_wrap!==false);layout();controls()}
 async function change(value:JobsPosition){if(busy)return;state.preferences.jobs_position=value;busy=true;apply(state.preferences);try{await api('/api/preferences',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({preferences:{jobs_position:value}})})}catch(error){showToast('Position changed for this session only. '+(error instanceof Error?error.message:String(error)),'error')}finally{busy=false;controls()}}
 for(const node of [handle,grip]){
  const move=node===handle;
  node.addEventListener('pointerdown',e=>{if(e.button!==0||(move&&mode!=='floating'))return;drag={x:e.clientX,y:e.clientY,initial:size};node.setPointerCapture(e.pointerId);e.preventDefault()},options);
  node.addEventListener('pointermove',e=>{if(drag&&node.hasPointerCapture(e.pointerId))adjust(drag.initial,e.clientX-drag.x,e.clientY-drag.y,move)},options);
  node.addEventListener('lostpointercapture',()=>{drag=null;persist()},options);
  node.addEventListener('keydown',e=>{if(!e.key.startsWith('Arrow')||(move&&mode!=='floating'))return;e.preventDefault();e.stopPropagation();const step=e.shiftKey?48:12;adjust(size,e.key==='ArrowLeft'?-step:e.key==='ArrowRight'?step:0,e.key==='ArrowUp'?-step:e.key==='ArrowDown'?step:0,move);persist()},options);
 }
 window.addEventListener('resize',layout,options);apply(state.preferences);
 return {apply,layout,dispose(){events.abort();unmount(host)}};
}
