import {mount,mountMany} from '../../app/portal-root';
import {Icon} from '../../app/ShellControls';
interface Snapshot{date:string;portfolio_value:number|null;cash:number|null;position_value:number|null;drawdown:number|null}
interface Fill{date:string;name:string;buy:boolean;volume:number;price:number}
type Format=(value:unknown,digits?:number)=>string;
interface Dependencies{timeline:()=>Snapshot[];operations:()=>Fill[];stockLabel:(key:string)=>{name:string};formatMoney:(v:unknown,signed?:boolean)=>string;formatInteger:Format;formatNumber:Format;formatPct:Format;tone:(v:unknown)=>string}
const get=<T extends HTMLElement=HTMLElement>(id:string)=>document.getElementById(id) as T;
export function createReplayController(d:Dependencies){
 let index=0,running=false,timer:ReturnType<typeof setInterval>|null=null;
 const play=get<HTMLButtonElement>('replayPlay'),slider=get<HTMLInputElement>('replaySlider'),speed=get<HTMLSelectElement>('replaySpeed');
 const stop=()=>{if(timer!==null)clearInterval(timer);timer=null};
 function playLabel(){if(play)mount(play,<><Icon name={running?'pause':'play'}/>{running?'Pause':'Play'}</>)}
 function reset(){stop();running=false;index=0;playLabel()}
 function setIndex(value:unknown){const timeline=d.timeline(),state=get('replayState'),fills=get('replayFills');if(!timeline.length){mountMany([[state,'No saved daily snapshots are available for this run.'],[fills,null]]);return}index=Math.max(0,Math.min(timeline.length-1,Number(value)||0));slider.value=String(index);const point=timeline[index],latest=d.operations().filter(o=>String(o.date)<=point.date).slice(-8).reverse();mountMany([[state,<><span><small>DATE</small><b>{point.date}</b></span><span><small>PORTFOLIO</small><b>{d.formatMoney(point.portfolio_value,true)}</b></span><span><small>CASH</small><b>{d.formatMoney(point.cash,true)}</b></span><span><small>POSITIONS</small><b>{d.formatMoney(point.position_value,true)}</b></span><span><small>DRAWDOWN</small><b className={d.tone(point.drawdown)}>{d.formatPct(point.drawdown,2)}</b></span></>],[fills,latest.length?<>{latest.map((o,i)=><span key={i} className={o.buy?'side-buy':'side-sell'}>{o.date} · {o.buy?'BUY':'SELL'} {d.stockLabel(o.name).name} · {d.formatInteger(o.volume)} @ {d.formatNumber(o.price,2)}</span>)}</>:<span className="muted">No fills at or before this date.</span>]])}
 function render(){if(!slider)return;const last=Math.max(0,d.timeline().length-1);slider.max=String(last);slider.value=String(index);setIndex(Math.min(index,last))}
 function toggle(force?:boolean){const timeline=d.timeline();if(!timeline.length)return;const shouldRun=force??!running;stop();running=shouldRun;playLabel();if(!shouldRun)return;if(index>=timeline.length-1)setIndex(0);const n=Number(speed.value), delay=Math.max(30,Math.round(650/(Number.isFinite(n)?n:1)));timer=setInterval(()=>{if(index>=timeline.length-1){toggle(false);return}setIndex(index+1)},delay)}
 const buttons:Record<string,()=>void>={replayPlay:()=>toggle(),replayJumpStart:()=>{toggle(false);setIndex(0)},replayJumpEnd:()=>{toggle(false);setIndex(d.timeline().length-1)},replayStepBack:()=>{toggle(false);setIndex(index-1)},replayStepForward:()=>{toggle(false);setIndex(index+1)}};
 for(const [id,action] of Object.entries(buttons)){const el=get(id);if(el)el.onclick=e=>{e.stopPropagation();action()}}
 if(slider)slider.oninput=e=>{e.stopPropagation();toggle(false);setIndex(slider.value)};if(speed)speed.onchange=e=>{e.stopPropagation();if(running){toggle(false);toggle(true)}};
 return {reset,render,setIndex,toggle,index:()=>index};
}
