import {mount,mountMany} from '../../app/portal-root';
import {Icon} from '../../app/ShellControls';
import {PanelControls,DockHeader,builtInPanelLayout,validPanelLayout,panelProfiles,type PanelLayout,type VisibilityMenu,type PanelControlActions} from './PanelControls';
import type {ReactNode} from 'react';
interface LayoutDependencies{onVisible:(candles:boolean,comparison:boolean)=>void;showWorkspace:(workspace:string)=>void;openActivity:(open:boolean)=>void}
interface SavedLayout{active?:string;panels?:unknown;custom?:Record<string,unknown>;hiddenFields?:string[];colorByPnl?:boolean}
const storageKey='studio.panels.v6',railKey='studio.rail.v7';
function get<T extends HTMLElement=HTMLElement>(selector:string,root:ParentNode=document):T{const node=root.querySelector<T>(selector);if(!node)throw Error('Inspector layout control missing: '+selector);return node}
const pressed=(button:HTMLElement,value:boolean)=>{button.classList.toggle('is-active',value);button.setAttribute('aria-pressed',String(value))};
const heightClamp=(value:number)=>Math.max(220,Math.min(1600,Math.round(value)));
const widthClamp=(value:number)=>Math.max(3,Math.min(12,Math.round(value)));
export function createPanelLayout({onVisible,showWorkspace,openActivity}:LayoutDependencies){
 const grid=get('#inspector .analysis-column'),controls=get('#layoutTools'),preset=get<HTMLSelectElement>('#layoutPreset');
 const elements=new Map([...grid.querySelectorAll<HTMLElement>('[data-panel]')].map(el=>[el.dataset.panel!,el] as const)),ids=[...elements.keys()];
 const headers=new Map<string,HTMLElement>(),maxButtons=new Map<string,HTMLButtonElement>(),grips=new Map<string,HTMLElement>();
 const builtIn=(name:string)=>builtInPanelLayout(ids,name),valid=(items:unknown):items is PanelLayout[]=>validPanelLayout(items,ids);
 let saved:SavedLayout={};try{saved=JSON.parse(localStorage.getItem(storageKey)||'{}')||{}}catch{/* invalid storage */}
 const custom=new Map<string,PanelLayout[]>();for(const [name,items] of Object.entries(saved.custom||{}))if(valid(items))custom.set(name,items);
 let active=typeof saved.active==='string'&&(Object.hasOwn(panelProfiles,saved.active)||custom.has(saved.active))?saved.active:'Focus',panels=valid(saved.panels)?saved.panels:builtIn('Focus'),editing=false,dragged:string|null=null,maximizedPanel:string|null=null,colorByPnl=saved.colorByPnl!==false;
 const hiddenFields=new Set(Array.isArray(saved.hiddenFields)?saved.hiddenFields:[]),fieldStyles=document.createElement('style');document.head.append(fieldStyles);
 const listeners=new AbortController(),listen={signal:listeners.signal};
 function panel(id:string){const item=panels.find(row=>row.id===id);if(!item)throw Error('Unknown panel: '+id);return item}
 function persist(){try{localStorage.setItem(storageKey,JSON.stringify({active,panels,colorByPnl,hiddenFields:[...hiddenFields],custom:Object.fromEntries(custom)}))}catch{/* memory-only layout */}}
 function fieldMenus():VisibilityMenu[]{const rules:string[]=[],menus:VisibilityMenu[]=[];for(const [label,id] of [['Metrics','kpiStrip'],['Trades','derivedTradesTable'],['Fills','tradesTable'],['Leaderboard','leaderboardTable']]){const kpi=id==='kpiStrip',fields=[...get('#'+id).querySelectorAll(kpi?'.kpi span':'thead th')];if(!fields.length)continue;menus.push({label,items:fields.map((header,index)=>{const name=(header.textContent||'').trim(),key=id+'/'+index+'/'+name,hidden=hiddenFields.has(key);if(hidden)rules.push(`#inspector #${id} ${kpi?'.kpi':'tr > *'}:nth-child(${index+1}) { display:none !important }`);return {key,title:id==='derivedTradesTable'&&[7,8].includes(index)?name+' price':name,visible:!hidden}})})}fieldStyles.textContent=rules.join('\n');return menus}
 const actions:PanelControlActions={toggle:(id,checked)=>{panel(id).hidden=!checked;render()},visibility:(key,checked)=>{if(checked)hiddenFields.delete(key);else hiddenFields.add(key);mount(controls,<PanelControls panels={panels} menus={fieldMenus()} actions={actions}/>);persist()},save:()=>{const name=prompt('Layout name',active+' copy')?.trim();if(!name||Object.hasOwn(panelProfiles,name))return;if(custom.has(name)&&!confirm('Replace saved layout '+name+'?'))return;active=name;custom.set(name,structuredClone(panels));render()},reset:()=>{maximizedPanel=null;hiddenFields.clear();active='Focus';panels=builtIn(active);render()}};
 function dockAction(id:string,action:'fold'|'float'|'hide'){const item=panel(id);if(action==='fold')item.collapsed=!item.collapsed;else if(action==='hide')item.hidden=true;else item.floating=!item.floating;render()}
 function restoreMaximized(){if(maximizedPanel===null)return;maximizedPanel=null;render()}
 function toggleMaximized(id:string){if(panel(id).hidden)return;maximizedPanel=maximizedPanel===id?null:id;render()}
 function render(){
  if(maximizedPanel&&panel(maximizedPanel).hidden)maximizedPanel=null;if(maximizedPanel)grid.dataset.maximized=maximizedPanel;else delete grid.dataset.maximized;
  preset.replaceChildren(...[...Object.keys(panelProfiles),...custom.keys()].map(name=>new Option(name,name)));preset.value=active;controls.hidden=!editing;grid.classList.toggle('editing',editing);
  const entries:Array<readonly [Element,ReactNode]>=[[controls,<PanelControls panels={panels} menus={fieldMenus()} actions={actions}/>]];
  const blotter=panel('Blotter');get('#toggleBlotter').textContent=blotter.collapsed?'Expand':'Collapse';
  const visibleCharts=panels.filter(item=>item.id!=='Blotter'&&!item.hidden&&!item.collapsed&&!item.floating),singleFocus=active==='Focus'&&visibleCharts.length===1&&visibleCharts[0].width===12,blotterOpen=!blotter.hidden&&!blotter.collapsed&&!blotter.floating;
  panels.forEach((item,index)=>{const el=elements.get(item.id)!,header=headers.get(item.id)!,maximize=maxButtons.get(item.id)!,grip=grips.get(item.id)!;el.style.order=String(index);el.hidden=item.hidden;el.style.gridColumn='span '+item.width;
   const adaptive=singleFocus&&!item.floating&&!item.height&&item.width===12?(item.id==='Blotter'&&blotterOpen?'var(--inspector-blotter-size)':item===visibleCharts[0]?(blotterOpen?'var(--inspector-focus-open-size)':'var(--inspector-focus-size)'):null):null;
   el.style.setProperty('--panel-size',item.height?item.height+'px':adaptive||'clamp(315px, 48vh, 690px)');const maximized=item.id===maximizedPanel;el.classList.toggle('folded',item.collapsed&&!maximized);el.classList.toggle('floating',item.floating);el.classList.toggle('panel-maximized',maximized);
   maximize.setAttribute('aria-pressed',String(maximized));maximize.setAttribute('aria-label',`${maximized?'Restore':'Maximize'} ${item.id} panel`);maximize.title=maximized?'Restore previous layout (Esc)':'Temporarily maximize this panel';entries.push([maximize,<Icon name={maximized?'restore':'maximize'}/>]);
   grip.title=editing?'Drag to resize width and height; double-click resets height':'Drag to resize height; double-click resets height';grip.setAttribute('aria-valuenow',String(item.height||heightClamp(el.getBoundingClientRect().height)));
   el.style.left=item.floating&&Number.isFinite(item.left)?item.left+'px':'';el.style.top=item.floating&&Number.isFinite(item.top)?item.top+'px':'';header.draggable=editing;entries.push([header,<DockHeader item={item} action={action=>dockAction(item.id,action)}/>])
  });
  mountMany(entries);get('#editLayout').textContent=editing?'Done':'Edit layout';for(const [id,button] of [['Equity','#viewEquity'],['Candles','#viewPrice'],['Comparison','#splitCompare']]){const item=panel(id);pressed(get(button),!item.hidden&&!item.collapsed)}
  onVisible(!panel('Candles').hidden,!panel('Comparison').hidden);persist();
 }
 function expand(id:string){if(maximizedPanel===id)return;maximizedPanel=null;Object.assign(panel(id),{hidden:false,collapsed:false});render()}
 function focus(id:string){maximizedPanel=null;const other=id==='Equity'?'Candles':'Equity';if(active==='Focus')panel(other).hidden=true;expand(id)}
 get('#toggleBlotter').addEventListener('click',()=>{if(maximizedPanel==='Blotter'){restoreMaximized();return}const item=panel('Blotter');item.collapsed=!item.collapsed;render()},listen);
 get('#viewPrice').addEventListener('click',()=>focus('Candles'),listen);get('#viewEquity').addEventListener('click',()=>focus('Equity'),listen);
 get('#splitCompare').addEventListener('click',()=>{maximizedPanel=null;const comparison=panel('Comparison');comparison.hidden=!comparison.hidden;comparison.collapsed=false;comparison.width=6;const main=panel('Equity').hidden?panel('Candles'):panel('Equity');main.width=comparison.hidden?12:6;if(!comparison.hidden){panels=panels.filter(p=>p!==comparison);panels.splice(panels.indexOf(main)+1,0,comparison)}render()},listen);
 get('#editLayout').addEventListener('click',()=>{maximizedPanel=null;editing=!editing;render()},listen);
 preset.addEventListener('change',()=>{maximizedPanel=null;active=preset.value;panels=custom.has(active)?structuredClone(custom.get(active)!):builtIn(active);render();if(active==='Research')document.querySelector<HTMLElement>('[data-tab="analytics"]')?.click();if(active==='Terminal')document.querySelector<HTMLElement>('[data-tab="trades"]')?.click();if(active==='Portfolio')showWorkspace('forward')},listen);
 for(const [id,el] of elements){
  const header=document.createElement('div');header.className='dock-head';el.prepend(header);headers.set(id,header);mount(header,<DockHeader item={panel(id)} action={action=>dockAction(id,action)}/>);
  header.addEventListener('dragstart',event=>{if(!editing){event.preventDefault();return}dragged=id;event.dataTransfer?.setData('text/plain',id)},listen);
  el.addEventListener('dragover',event=>{if(editing&&dragged)event.preventDefault()},listen);
  el.addEventListener('drop',event=>{if(!editing||!dragged)return;event.preventDefault();const target=panels.indexOf(panel(id)),item=panel(dragged);panels.splice(panels.indexOf(item),1);panels.splice(target,0,item);render()},listen);
  header.addEventListener('dragend',event=>{const item=panel(id);if(editing&&item.floating&&event.clientX){item.left=Math.max(0,Math.min(innerWidth-260,event.clientX-90));item.top=Math.max(50,Math.min(innerHeight-90,event.clientY-14));render()}dragged=null},listen);
  const panelHeader=get('.chart-panel-head, .v5-section-title, .data-tabs',el),maximize=document.createElement('button');maximize.type='button';maximize.className='small-button panel-maximize-button';maximize.dataset.panelMaximize=id;panelHeader.append(maximize);maxButtons.set(id,maximize);maximize.addEventListener('click',()=>toggleMaximized(id),listen);
  panelHeader.addEventListener('dblclick',event=>{if(event.target instanceof Element&&event.target.closest('button,input,select,textarea,a,label'))return;toggleMaximized(id)},listen);
  const grip=document.createElement('div');grip.className='panel-grip';grip.tabIndex=0;grip.setAttribute('role','separator');grip.setAttribute('aria-orientation','horizontal');grip.setAttribute('aria-valuemin','220');grip.setAttribute('aria-valuemax','1600');grip.setAttribute('aria-label',`Resize ${id} panel height. Use Up, Down or Home to reset.`);el.append(grip);grips.set(id,grip);
  const canResize=()=>!maximizedPanel&&!panel(id).collapsed&&(!panel(id).floating||editing),currentHeight=()=>panel(id).height||el.getBoundingClientRect().height;
  grip.addEventListener('pointerdown',event=>{if(event.button!==0||!canResize())return;const item=panel(id),rect=el.getBoundingClientRect(),height=currentHeight(),startY=event.clientY;event.preventDefault();grip.setPointerCapture(event.pointerId);grip.onpointermove=e=>{if(editing)item.width=widthClamp((e.clientX-rect.left)*12/grid.clientWidth);item.height=heightClamp(height+e.clientY-startY);el.style.gridColumn='span '+item.width;el.style.setProperty('--panel-size',item.height+'px');grip.setAttribute('aria-valuenow',String(item.height))};grip.onlostpointercapture=()=>{grip.onpointermove=null;render()}},listen);
  grip.addEventListener('dblclick',event=>{if(!canResize())return;event.preventDefault();panel(id).height=0;render()},listen);
  grip.addEventListener('keydown',event=>{if(!canResize())return;const item=panel(id);if(event.key==='Home')item.height=0;else if(event.key==='ArrowUp'||event.key==='ArrowDown')item.height=heightClamp(currentHeight()+(event.key==='ArrowDown'?24:-24));else if(editing&&(event.key==='ArrowLeft'||event.key==='ArrowRight'))item.width=widthClamp(item.width+(event.key==='ArrowRight'?1:-1));else return;event.preventDefault();event.stopPropagation();render()},listen)
 }
 function zen(enabled:boolean){if(enabled)restoreMaximized();document.body.classList.toggle('zen',enabled);get('#zenMode').textContent=enabled?'Exit Zen':'Zen'}
 get('#zenMode').addEventListener('click',()=>zen(!document.body.classList.contains('zen')),listen);document.addEventListener('keydown',e=>{if(e.key==='Escape'){restoreMaximized();zen(false)}},listen);document.addEventListener('click',event=>{if(event.target instanceof Element&&event.target.closest('button[data-workspace],[data-nav]')){restoreMaximized();zen(false)}},listen);
 function rail(collapsed:boolean){document.body.classList.toggle('rail-collapsed',collapsed);const toggle=get('#toggleRail');toggle.setAttribute('aria-expanded',String(!collapsed));toggle.title=collapsed?'Expand navigation':'Collapse navigation'}
 get('#toggleRail').addEventListener('click',()=>{const collapsed=!document.body.classList.contains('rail-collapsed');rail(collapsed);try{localStorage.setItem(railKey,String(collapsed))}catch{/* optional */}},listen);let collapsed=true;try{collapsed=localStorage.getItem(railKey)!=='false'}catch{/* default */}rail(collapsed);get('#railJobs').addEventListener('click',()=>openActivity(true),listen);
 return {render,expand,focus,clearMaximized:()=>{maximizedPanel=null},colorByPnl:()=>colorByPnl,toggleColorByPnl(){colorByPnl=!colorByPnl;persist()},dispose(){listeners.abort();fieldStyles.remove()}};
}
