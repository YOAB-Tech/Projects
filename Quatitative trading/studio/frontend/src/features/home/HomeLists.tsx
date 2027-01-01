import {formatPct,tone} from '../../shared/format';
export interface HomeJob {id:string;label:string;status:string}
export interface HomeRun {source:string;id:string;strategy:string;date:string;totalReturn?:number|null}
export function HomeWork({rows,open}:{rows:HomeJob[];open:(id:string)=>void}){
 return rows.length?<>{rows.map(row=><button key={row.id} type="button" className="v5-link-row" data-home-job={row.id} onClick={event=>{event.stopPropagation();open(row.id)}}><span>{row.label}</span><small>{row.status.replaceAll('_',' ')}</small><svg className="icon" viewBox="0 0 20 20" aria-hidden="true"><use href="#i-arrow"/></svg></button>)}</>:<p className="muted">No active jobs</p>;
}
export function HomeRuns({rows,open}:{rows:HomeRun[];open:(source:string,id:string)=>void}){
 return rows.length?<>{rows.map(row=><button key={`${row.source}:${row.id}`} className="recent-item" type="button" data-run-source={row.source} data-run-id={row.id} onClick={event=>{event.stopPropagation();open(row.source,row.id)}}><span><strong>{row.strategy}</strong><small>{row.id} · {row.date}</small></span><span className={`recent-return ${tone(row.totalReturn)}`}>{formatPct(row.totalReturn,2,true)}</span></button>)}</>:<p className="muted">No completed runs yet</p>;
}
