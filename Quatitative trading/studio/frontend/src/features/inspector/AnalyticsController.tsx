import {mountMany} from '../../app/portal-root';
import {ChartHost} from '../../shared/chart/ChartHost';
type Options=Record<string,unknown>;
interface Point{date:string;value:number|null}
interface AnalyticsData{normalized_portfolio?:{date:string;portfolio:number}[];benchmark?:Point[];rolling?:{date:string;return_20d:number|null;return_60d:number|null}[];exposure?:Point[]}
interface Series{setData:(data:{time:string;value:number|null}[])=>void}
interface Chart{addLineSeries:(o:Options)=>Series;addAreaSeries:(o:Options)=>Series;applyOptions:(o:Options)=>void;timeScale:()=>{fitContent:()=>void};remove:()=>void}
interface Dependencies{createValueChart:(host:HTMLElement)=>Chart;chartOptions:(host:HTMLElement,time:boolean)=>Options;cssColor:(name:string,fallback:string)=>string;seriesColor:(index:number)=>string;lineWidth:()=>number;bindChartValues:(chart:Chart,entries:[Series,string][],format?:(v:unknown)=>string)=>void;formatPct:(v:unknown)=>string}
type Kind='benchmark'|'rolling'|'exposure';
const kinds:Kind[]=['benchmark','rolling','exposure'];
export function createAnalyticsController(d:Dependencies){
 const refs=new Map<Kind,{chart:Chart;host:HTMLElement}>();
 function build(kind:Kind){return (host:HTMLDivElement,data:AnalyticsData)=>{const chart=d.createValueChart(host),up=d.cssColor('--up','#35b98a'),accent=d.cssColor('--cyan','#e8a35d'),second=d.seriesColor(2),third=d.seriesColor(4);const percent={type:'custom',minMove:.001,formatter:(v:number)=>(v*100).toFixed(1)+'%'};
 if(kind==='benchmark'){const p=chart.addLineSeries({color:accent,lineWidth:d.lineWidth(),priceLineVisible:false}),b=chart.addLineSeries({color:second,lineWidth:1.5,priceLineVisible:false});p.setData((data.normalized_portfolio||[]).map(x=>({time:x.date,value:x.portfolio})));b.setData((data.benchmark||[]).map(x=>({time:x.date,value:x.value})));d.bindChartValues(chart,[[p,'Portfolio'],[b,'Benchmark']])}
 else if(kind==='rolling'){const twenty=chart.addLineSeries({color:third,lineWidth:1.5,priceLineVisible:false,priceFormat:percent}),sixty=chart.addLineSeries({color:accent,lineWidth:1.5,priceLineVisible:false,priceFormat:percent});twenty.setData((data.rolling||[]).filter(x=>x.return_20d!=null).map(x=>({time:x.date,value:x.return_20d})));sixty.setData((data.rolling||[]).filter(x=>x.return_60d!=null).map(x=>({time:x.date,value:x.return_60d})));d.bindChartValues(chart,[[twenty,'20D'],[sixty,'60D']],d.formatPct)}
 else{const series=chart.addAreaSeries({lineColor:up,topColor:up+'33',bottomColor:up+'08',lineWidth:1.5,priceLineVisible:false,priceFormat:{type:'custom',minMove:.01,formatter:(v:number)=>(v*100).toFixed(0)+'%'}});series.setData((data.exposure||[]).filter(x=>x.value!=null).map(x=>({time:x.date,value:x.value})));d.bindChartValues(chart,[[series,'Exposure']],d.formatPct)}
 chart.timeScale().fitContent();const ref={chart,host};refs.set(kind,ref);return()=>{try{chart.remove()}catch{/* already removed */}if(refs.get(kind)===ref)refs.delete(kind)}}}
 const creators={benchmark:build('benchmark'),rolling:build('rolling'),exposure:build('exposure')};
 function render(data:AnalyticsData|null){const entries=kinds.flatMap(kind=>{const host=document.querySelector<HTMLElement>('#'+kind+'Chart');return host&&host.clientWidth?[[host,data?<ChartHost data={data} create={creators[kind]} empty="No saved analytics."/>:null] as const]:[]});if(entries.length)mountMany(entries)}
 function appearance(){for(const {chart,host} of refs.values()){const opts=d.chartOptions(host,true);chart.applyOptions({layout:opts.layout,grid:opts.grid,crosshair:opts.crosshair})}}
 return {render,appearance};
}
