// Link actual trading-session labels rather than logical bar indexes.
export interface TradingRange{from:string;to:string}
export interface TradingCrosshair{time?:string;sourceEvent?:unknown}
export interface TradingScale{getVisibleRange:()=>TradingRange|null;setVisibleRange:(range:TradingRange)=>void;subscribeVisibleTimeRangeChange:(handler:(range:TradingRange|null)=>void)=>void;unsubscribeVisibleTimeRangeChange:(handler:(range:TradingRange|null)=>void)=>void}
export interface TradingChart{chartElement:()=>HTMLElement;timeScale:()=>TradingScale;subscribeCrosshairMove:(handler:(event:TradingCrosshair)=>void)=>void;unsubscribeCrosshairMove:(handler:(event:TradingCrosshair)=>void)=>void;clearCrosshairPosition:()=>void;setCrosshairPosition:(value:number,time:string,series:unknown)=>void}
export interface TradingView{chart:TradingChart;series:unknown;values:Map<string,number>;readout?:(date?:string)=>void}
export interface EquityTradingViews{main:TradingView;drawdown:TradingView}
export function linkTradingCharts(equity:EquityTradingViews,candles:TradingView){
 const views=[equity.main,equity.drawdown,candles],datesByView=new Map(views.map(view=>[view,[...view.values.keys()]])),cleanups:(()=>void)[]=[];
 let driver=equity.main,hovered:TradingView|null=null,disposed=false;
 const selectDriver=(view:TradingView)=>{driver=view===equity.drawdown?equity.main:view};
 function relayRange(source:TradingView,range:TradingRange|null){if(!range||driver!==source||disposed)return;const target=source===candles?equity.main:candles,dates=datesByView.get(target)||[],inRange=dates.filter(date=>date>=range.from&&date<=range.to),from=inRange[0],to=inRange.at(-1);if(!from||!to)return;const scale=target.chart.timeScale(),current=scale.getVisibleRange();if(current?.from!==from||current?.to!==to)scale.setVisibleRange({from,to})}
 function clear(target:TradingView){target.chart.clearCrosshairPosition();target.readout?.()}
 for(const view of views){
  const host=view.chart.chartElement(),activate=()=>selectDriver(view),hover=()=>{hovered=view},leave=()=>{if(hovered===view)hovered=null;views.filter(target=>target!==view).forEach(clear)};
  host.addEventListener('wheel',activate,true);host.addEventListener('pointerdown',activate,true);host.addEventListener('pointermove',hover,true);host.addEventListener('pointerleave',leave);
  const crosshair=(event:TradingCrosshair)=>{if(disposed||(!event.sourceEvent&&hovered!==view))return;for(const target of views){if(target===view)continue;const value=event.time?target.values.get(event.time):undefined;if(value===undefined||!Number.isFinite(value)||!event.time){clear(target);continue}target.chart.setCrosshairPosition(value,event.time,target.series);target.readout?.(event.time)}};
  view.chart.subscribeCrosshairMove(crosshair);cleanups.push(()=>{host.removeEventListener('wheel',activate,true);host.removeEventListener('pointerdown',activate,true);host.removeEventListener('pointermove',hover,true);host.removeEventListener('pointerleave',leave);view.chart.unsubscribeCrosshairMove(crosshair);clear(view)});
 }
 for(const view of [equity.main,candles]){const scale=view.chart.timeScale(),change=(range:TradingRange|null)=>relayRange(view,range);scale.subscribeVisibleTimeRangeChange(change);cleanups.push(()=>scale.unsubscribeVisibleTimeRangeChange(change))}
 const frame=requestAnimationFrame(()=>relayRange(equity.main,equity.main.chart.timeScale().getVisibleRange()));
 return {driveCandles(){driver=candles},dispose(){if(disposed)return;disposed=true;cancelAnimationFrame(frame);for(const cleanup of cleanups)cleanup()}};
}
