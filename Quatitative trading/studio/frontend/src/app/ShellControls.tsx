import {Fragment,useEffect,useState} from 'react';
import {formatPct,tone} from '../shared/format';
export const Icon=({name}:{name:string})=><svg className="icon" viewBox="0 0 20 20" aria-hidden="true"><use href={`#i-${name}`}/></svg>;
const groups=[
 ['Terminal',[['home','Home','home'],['market','Market Lab','chart'],['backtests','Backtests','backtests'],['forward','Forward testing','forward']]],
 ['Study',[['research','Research','research'],['library','Library','library']]],
 ['Learning',[['ml','Machine Learning','ml']]],
] as const;
export function Rail({workspace,open}:{workspace:string;open:(name:string)=>void}){
 const active=workspace==='compare'?'research':['strategies','datasets'].includes(workspace)?'library':workspace;
 return <>{groups.map(([group,items])=><div className="rail-group" key={group}><span className="rail-label">{group}</span><div className="rail-main">{items.map(([id,label,icon])=><button key={id} className={`rail-item${active===id?' is-active':''}`} data-workspace={id} aria-label={label} aria-current={active===id?'page':undefined} title={label} type="button" onClick={event=>{event.stopPropagation();open(id)}}><Icon name={icon}/><span>{label}</span></button>)}</div></div>)}</>;
}
export interface CommandItem {group:string;title:string;subtitle?:string;icon:string;action:string;returnValue?:number|null}
export function Commands({items,active,choose}:{items:CommandItem[];active:number;choose:(index:number)=>void}){
 return items.length?<>{items.map((item,index)=><Fragment key={index}>{(index===0||items[index-1].group!==item.group)&&<span className="command-group-label">{item.group}</span>}<button className={`command-result${index===active?' is-active':''}`} type="button" data-command-index={index} onClick={event=>{event.stopPropagation();choose(index)}}><i><Icon name={item.icon}/></i><span><strong>{item.title}</strong><small>{item.subtitle}{item.action==='run'&&<> · <span className={tone(item.returnValue)}>{formatPct(item.returnValue,2,true)}</span></>}</small></span><span>{item.group==='Market symbols'?'open chart':<Icon name="enter"/>}</span></button></Fragment>)}</>:<div className="panel-skeleton">No command, run or symbol matches that search.</div>;
}
const clockFormat=new Intl.DateTimeFormat('en-GB',{hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false});
export function Clock(){const [time,setTime]=useState(()=>clockFormat.format(new Date()));useEffect(()=>{const timer=window.setInterval(()=>setTime(clockFormat.format(new Date())),1000);return()=>window.clearInterval(timer)},[]);return <>{time}</>}
export interface ToastItem {id:number;message:string;type:string;expiresAt:number}
function Toast({item,expire}:{item:ToastItem;expire:(id:number)=>void}){
 useEffect(()=>{const timer=window.setTimeout(()=>expire(item.id),Math.max(0,item.expiresAt-Date.now()));return()=>window.clearTimeout(timer)},[item.id,item.expiresAt,expire]);
 return <div className={`toast ${item.type}`}>{item.message}</div>;
}
export function Toasts({rows,expire}:{rows:ToastItem[];expire:(id:number)=>void}){return <>{rows.map(item=><Toast key={item.id} item={item} expire={expire}/>)}</>}
