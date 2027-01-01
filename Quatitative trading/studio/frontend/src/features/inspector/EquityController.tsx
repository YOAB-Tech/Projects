import {mountMany,mount} from '../../app/portal-root';
import {ChartHost} from '../../shared/chart/ChartHost';
import type {TradingChart,TradingScale,TradingCrosshair,EquityTradingViews} from '../../shared/chart/ChartLink';
type Options=Record<string,unknown>;
interface EquityPoint{date:string;portfolio_value:unknown;profit?:unknown;[key:string]:unknown}
interface EquityPayload{points?:EquityPoint[]}
interface SeriesPoint{time:string;value:number}
interface LogicalRange{from:number;to:number}
interface EquityScale extends TradingScale{fitContent:()=>void;timeToCoordinate:(time:string)=>number|null;subscribeVisibleLogicalRangeChange:(handler:(range:LogicalRange|null)=>void)=>void;unsubscribeVisibleLogicalRangeChange:(handler:(range:LogicalRange|null)=>void)=>void;setVisibleLogicalRange:(range:LogicalRange)=>void}
interface Crosshair extends TradingCrosshair {point?:{x:number;y?:number}|null}
interface AreaSeries{setData:(points:SeriesPoint[])=>void;applyOptions:(opts:Options)=>void}
interface Chart extends TradingChart{timeScale:()=>EquityScale;subscribeCrosshairMove:(handler:(e:Crosshair)=>void)=>void;unsubscribeCrosshairMove:(handler:(e:Crosshair)=>void)=>void;addAreaSeries:(opts:Options)=>AreaSeries;applyOptions:(opts:Options)=>void;resize:(w:number,h:number)=>void;remove:()=>void}
interface Model{equity:SeriesPoint[];drawdown:SeriesPoint[];lookup:Map<string,EquityPoint&{drawdown:number}>;start:string;end:string}
interface ChartView{chart:Chart;series:AreaSeries;host:HTMLElement;model:Model}
type Format=(v:unknown,digits?:number)=>string;
interface Dependencies{createChart:(host:HTMLElement,opts:Options)=>Chart;chartOptions:(host:HTMLElement,showTime:boolean)=>Options;preferences:()=>{chart_line_width:number;area_fill:boolean};cssColor:(name:string,fallback:string)=>string;formatMoney:Format;formatPct:Format;setEquityLink:(views:EquityTradingViews|null)=>void}
export function equityModel(points:EquityPoint[]):Model{
 let peak=Number(points[0]?.portfolio_value||0)-Number(points[0]?.profit||0);const equity:SeriesPoint[]=[],drawdown:SeriesPoint[]=[],lookup=new Map<string,EquityPoint&{drawdown:number}>();
 for(const p of points){const value=Number(p.portfolio_value);if(!p.date||!Number.isFinite(value))continue;peak=Math.max(peak,value);const dd=peak>0?value/peak-1:0;equity.push({time:p.date,value});drawdown.push({time:p.date,value:dd});lookup.set(p.date,{...p,drawdown:dd})}
 return {equity,drawdown,lookup,start:points[0]?.date||'',end:points.at(-1)?.date||''}
}
export function createEquityController(d:Dependencies){
 const equityHost=document.querySelector<HTMLElement>('#equityChart')!,drawdownHost=document.querySelector<HTMLElement>('#drawdownChart')!,readout=document.querySelector<HTMLElement>('#equityReadout')!,range=document.querySelector<HTMLElement>('#chartRange')!;
 let first:ChartView|null=null,second:ChartView|null=null,current:Model|null=null,cleanupPair:(()=>void)|null=null;
 function disconnect(){cleanupPair?.();cleanupPair=null}
 function show(event:Crosshair,model:Model){const item=event.point&&model.lookup.get(String(event.time));readout.hidden=!item;if(!item)return;readout.querySelector('span')!.textContent=item.date;readout.querySelector('b')!.textContent=d.formatMoney(item.portfolio_value)+' · DD '+d.formatPct(item.drawdown);readout.classList.toggle('on-right',event.point!.x<equityHost.clientWidth/2)}
 function appearance(){if(!first||!second)return;const opts=d.chartOptions(equityHost,false),prefs=d.preferences(),accent=d.cssColor('--chart-equity',d.cssColor('--cyan','#e8a35d')),down=d.cssColor('--down','#e06370');first.chart.applyOptions({layout:opts.layout,grid:opts.grid,crosshair:opts.crosshair});second.chart.applyOptions({layout:opts.layout,grid:opts.grid,crosshair:opts.crosshair});first.series.applyOptions({lineColor:accent,topColor:prefs.area_fill?accent+'33':'transparent',bottomColor:'transparent',lineWidth:prefs.chart_line_width});second.series.applyOptions({topColor:'transparent',bottomColor:prefs.area_fill?down+'40':'transparent',lineColor:down})}
 function connect(){if(!first||!second||first.model!==second.model)return;disconnect();const a=first,b=second,model=a.model;let syncing=false,needsFit=true;
 const relay=(target:Chart)=>(r:LogicalRange|null)=>{if(syncing||!r)return;syncing=true;try{target.timeScale().setVisibleLogicalRange(r)}finally{syncing=false}};
 const toB=relay(b.chart),toA=relay(a.chart),cross=(event:Crosshair)=>show(event,model);a.chart.timeScale().subscribeVisibleLogicalRangeChange(toB);b.chart.timeScale().subscribeVisibleLogicalRangeChange(toA);a.chart.subscribeCrosshairMove(cross);b.chart.subscribeCrosshairMove(cross);
 d.setEquityLink({main:{chart:a.chart,series:a.series,values:new Map(model.equity.map(p=>[p.time,p.value])),readout:time=>show({time,point:time?{x:a.chart.timeScale().timeToCoordinate(time)??0}:null},model)},drawdown:{chart:b.chart,series:b.series,values:new Map(model.drawdown.map(p=>[p.time,p.value]))}});
 appearance();const resize=()=>{if(!equityHost.clientWidth)return;a.chart.resize(a.host.clientWidth,a.host.clientHeight);b.chart.resize(b.host.clientWidth,b.host.clientHeight);if(needsFit){needsFit=false;a.chart.timeScale().fitContent();b.chart.timeScale().fitContent()}};
 const observer=typeof ResizeObserver==='undefined'?null:new ResizeObserver(resize);observer?.observe(equityHost);
 cleanupPair=()=>{d.setEquityLink(null);observer?.disconnect();a.chart.timeScale().unsubscribeVisibleLogicalRangeChange(toB);b.chart.timeScale().unsubscribeVisibleLogicalRangeChange(toA);a.chart.unsubscribeCrosshairMove(cross);b.chart.unsubscribeCrosshairMove(cross)}
 }
 function create(drawdown:boolean){return (host:HTMLDivElement,model:Model)=>{let chart:Chart|undefined;try{chart=d.createChart(host,d.chartOptions(host,drawdown));const accent=d.cssColor('--chart-equity',d.cssColor('--cyan','#e8a35d')),down=d.cssColor('--down','#e06370'),series=chart.addAreaSeries(drawdown?{lineColor:down,lineWidth:1,topColor:down+'0D',bottomColor:down+'40',priceLineVisible:false,lastValueVisible:true,crosshairMarkerVisible:true,crosshairMarkerRadius:2,priceFormat:{type:'custom',minMove:.001,formatter:(value:number)=>(Number(value)*100).toFixed(1)+'%'}}:{lineColor:accent,lineWidth:d.preferences().chart_line_width,topColor:accent+'30',bottomColor:accent+'08',priceLineVisible:false,lastValueVisible:true,crosshairMarkerVisible:true,crosshairMarkerRadius:3,priceFormat:{type:'price',precision:2,minMove:.01}});series.setData(drawdown?model.drawdown:model.equity);chart.timeScale().fitContent();const view={chart,series,host,model};if(drawdown)second=view;else first=view;connect();return()=>{disconnect();chart!.remove();if(drawdown&&second===view)second=null;if(!drawdown&&first===view)first=null}}catch(error){chart?.remove();queueMicrotask(()=>{if(current===model){mountMany([[equityHost,<div className="chart-empty">{error instanceof Error?error.message:String(error)}</div>],[drawdownHost,null]])}})}}}
 const equity=create(false),drawdown=create(true);
 function render(payload:EquityPayload|null){const points=payload?.points||[];readout.hidden=true;if(!points.length){current=null;range.textContent='';mountMany([[equityHost,<div className="chart-empty">No saved equity curve is available for this selection.</div>],[drawdownHost,null]]);return}current=equityModel(points);range.textContent=current.start+' → '+current.end;mountMany([[equityHost,<ChartHost data={current} create={equity} empty="No saved equity curve is available for this selection."/>],[drawdownHost,<ChartHost data={current} create={drawdown} empty=""/>]])}
 return {render,appearance,hasCharts:()=>Boolean(first&&second)};
}
