import {useLayoutEffect,useRef} from 'react';
export type ChartMount<T>=(host:HTMLDivElement,data:T)=>void|(()=>void);
export function ChartHost<T>({data,create,empty}:{data:T|null;create:ChartMount<T>;empty:string}){
 const host=useRef<HTMLDivElement>(null);
 useLayoutEffect(()=>{if(data===null||!host.current)return;return create(host.current,data);},[data,create]);
 return data===null?<div key="empty" className="chart-empty">{empty}</div>:<div key="chart" ref={host} style={{width:'100%',height:'100%',minHeight:0}}/>;
}
