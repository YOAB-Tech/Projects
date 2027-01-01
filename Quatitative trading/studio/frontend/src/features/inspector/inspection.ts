interface FillIdentity{execution_id?:string|number;date?:string;price?:number;volume?:number;strategy_id?:string}
interface Operation extends FillIdentity{name:string;buy:boolean}
interface Trade{symbol:string;stock_name?:string;net_pnl:number;exit_execution_id?:string|number;exit_date?:string;exit_price?:number;quantity?:number;exit_strategy_id?:string;entry_fills?:FillIdentity[]}
type TradeResult='Profit'|'Loss'|'Flat'|'Mixed'|null;
interface FillLink{result:TradeResult;trades:Trade[]}
export function tradeResult(trade:{net_pnl?:number|null}):TradeResult{if(typeof trade.net_pnl!=='number'||!Number.isFinite(trade.net_pnl))return null;return trade.net_pnl>0?'Profit':trade.net_pnl<0?'Loss':'Flat';}

// Preserve original operation identity. A single buy can participate in multiple exits.
export function linkFills(operations:Operation[],trades:Trade[]){
 const byKey=new Map<string,Operation|null>(),links=new Map<Operation,FillLink>();
 const key=(symbol:string,buy:boolean,id?:string|number,date?:string,price?:number,volume?:number,strategy?:string)=>JSON.stringify(id?[symbol,buy,id]:[symbol,buy,date,Number(price).toFixed(6),volume,strategy]);
 for(const row of operations){const id=key(row.name,row.buy,row.execution_id,row.date,row.price,row.volume,row.strategy_id);byKey.set(id,byKey.has(id)?null:row);}
 function link(id:string,trade:Trade){const row=byKey.get(id);if(!row)return;const result=tradeResult(trade),previous=links.get(row);if(!previous){links.set(row,{result,trades:[trade]});return;}previous.trades.push(trade);if(result&&previous.result!==result)previous.result=previous.result?'Mixed':result;}
 for(const trade of trades){link(key(trade.symbol,false,trade.exit_execution_id,trade.exit_date,trade.exit_price,trade.quantity,trade.exit_strategy_id),trade);for(const fill of trade.entry_fills||[])link(key(trade.symbol,true,fill.execution_id,fill.date,fill.price,fill.volume,fill.strategy_id),trade);}
 return links;
}
interface RunConfig{settings?:RunConfig;stocks?:Record<string,unknown>;products?:Record<string,unknown>;engine_settings?:{cash?:number;[key:string]:unknown};strategy_scopes?:Record<string,unknown>;configuration_origin?:unknown;[key:string]:unknown}
interface RunRecord{id:string;source?:string;status?:string;created_at?:string;completed_at?:string;best_run?:number}
interface RunDetail{run?:RunRecord;run_config?:RunConfig;best_strategy?:{configuration?:Record<string,unknown>};metrics?:{operations?:number;initial_cash?:number;run?:number}}
interface Product{key:string;name:string;canonical?:string;symbol?:string;ticker?:string}
interface StockLabel{name:string;code:string}
export function inspectionStocks(detail:RunDetail,products:Product[],trades:Trade[]){
 const stocks=new Map<string,StockLabel>();
 for(const stock of products){const label={name:stock.name,code:stock.canonical||stock.symbol||stock.key};for(const alias of [stock.key,stock.canonical,stock.symbol,stock.ticker])if(alias&&stock.name)stocks.set(alias,label);}
 const saved=detail.run_config?.settings||detail.run_config||{};
 for(const [key,code] of Object.entries(saved.stocks||saved.products||{}))if(!stocks.has(key)&&typeof code==='string')stocks.set(key,stocks.get(code)||{name:key,code:code.replace(/\.SS$/,'.SH')});
 // Server-resolved labels also cover inactive products.
 for(const {symbol,stock_name} of trades)if(stock_name&&stock_name!=='名称未记录'&&stocks.get(symbol)?.name!==stock_name)stocks.set(symbol,{name:stock_name,code:stocks.get(symbol)?.code||symbol});
 return stocks;
}
interface StockSummary{symbol:string;name?:string;trade_count:number;net_pnl:number;wins:number}
interface StockResult{symbol:string;name?:string;trade_count:number;net_pnl:number;win_rate:number}
interface Summary{trade_count:number;wins:number;net_pnl:number;stocks:Map<string,StockSummary>}
interface Month{year:number;month:number;equity_pnl?:number|null;trade_count?:number|null;win_rate?:number|null;realized_pnl?:number|null;stocks?:StockResult[]}
interface Analytics{monthly_returns?:Month[];trades?:Trade[];symbol_pnl?:StockResult[];fills_unavailable?:boolean;derived_metrics?:{initial_cash?:number}}
interface InspectionPayload{detail:RunDetail;analytics:Analytics;equity:{points?:{date:string;portfolio_value:number}[]};operations?:Operation[]}
// Existing compatibility path only: preserve the server's matched fills and monthly evidence.
export function completeInspection({detail,analytics,equity,operations}:InspectionPayload,stocks:Map<string,StockLabel>){
 const monthly=analytics.monthly_returns||[],trades=analytics.trades||[];
 if(monthly.every(row=>Object.hasOwn(row,'equity_pnl'))&&(analytics.symbol_pnl||[]).every(row=>row.name&&Object.hasOwn(row,'trade_count')))return;
 const saved=detail.run_config?.settings||detail.run_config||{},noFills=analytics.fills_unavailable||(!operations?.length&&Number(detail.metrics?.operations)>0),byMonth=new Map<string|undefined,Summary>();
 const summary=():Summary=>({trade_count:0,wins:0,net_pnl:0,stocks:new Map()});const all=summary();
 function add(group:Summary,trade:Trade){const symbol=trade.symbol;let row=group.stocks.get(symbol);if(!row){row={symbol,name:trade.stock_name,trade_count:0,net_pnl:0,wins:0};group.stocks.set(symbol,row)}for(const item of [group,row]){item.net_pnl+=trade.net_pnl;item.trade_count++;if(trade.net_pnl>0)item.wins++}}
 function breakdown(group:Summary):StockResult[]{return [...group.stocks.values()].map(({wins,...row})=>({...row,win_rate:wins/row.trade_count})).sort((a,b)=>b.net_pnl-a.net_pnl)}
 for(const trade of trades){trade.stock_name=stocks.get(trade.symbol)?.name||trade.symbol;const month=trade.exit_date?.slice(0,7);let group=byMonth.get(month);if(!group){group=summary();byMonth.set(month,group)}add(group,trade);add(all,trade)}
 analytics.symbol_pnl=noFills?[]:breakdown(all);analytics.fills_unavailable=Boolean(noFills);
 const closes=new Map<string,number>();for(const point of equity.points||[])closes.set(point.date.slice(0,7),point.portfolio_value);
 let previous=analytics.derived_metrics?.initial_cash??detail.metrics?.initial_cash??saved.engine_settings?.cash;
 for(const month of monthly){const key=month.year+'-'+String(month.month).padStart(2,'0'),group=byMonth.get(key)||summary(),close=closes.get(key);month.equity_pnl=close==null||previous==null?null:close-previous;previous=close;month.trade_count=noFills?null:group.trade_count;month.win_rate=noFills||!group.trade_count?null:group.wins/group.trade_count;month.realized_pnl=noFills?null:group.net_pnl;month.stocks=noFills?[]:breakdown(group)}
}
function equal(a:unknown,b:unknown):boolean{if(a===b)return true;if(!a||!b||typeof a!=='object'||typeof b!=='object')return false;const left=a as Record<string,unknown>,right=b as Record<string,unknown>;return Object.keys(left).length===Object.keys(right).length&&Object.keys(left).every(key=>Object.hasOwn(right,key)&&equal(left[key],right[key]));}
// Never infer provenance from partial configuration matches.
export function matchingSearch(quick:RunDetail,search:RunDetail){const q=quick.run_config,s=search.run_config,config=quick.best_strategy?.configuration,base=search.best_strategy?.configuration;if(!q?.stocks||!s?.stocks||!config||!base||!Object.keys(config).length||!search.run)return null;const fields=['stocks','indexes','stock_tags','data_provider','benchmark_index_weights','engine_settings','score_preset'];if(!fields.every(key=>equal(q[key],s[key])))return null;for(const key of Object.keys(config))if(!equal(config[key],base[key])||!equal(q.strategy_scopes?.[key],s.strategy_scopes?.[key]))return null;return {type:'match',source:'search',id:search.run.id,candidate:search.metrics?.run??search.run.best_run,retained:Object.keys(config).length,omitted:Object.keys(base).filter(key=>!Object.hasOwn(config,key))};}
export function createOriginLookup(api:(path:string)=>Promise<RunDetail>){
 const cache=new Map<string,Promise<RunDetail|null>>();
 function read(run:RunRecord){const path='/api/runs/'+run.source+'/'+encodeURIComponent(run.id);if(!cache.has(path))cache.set(path,api(path).then(({run,run_config,best_strategy,metrics})=>({run,run_config,best_strategy,metrics})).catch(()=>{cache.delete(path);return null}));return cache.get(path)!}
 return async(quick:RunRecord,runs:RunRecord[])=>{const detail=await read(quick);if(!detail)return null;if(detail.run_config?.configuration_origin)return detail.run_config.configuration_origin;const previous=runs.find(item=>item.source==='search'&&item.status==='completed'&&typeof item.created_at==='string'&&typeof quick.created_at==='string'&&item.created_at<quick.created_at&&(!item.completed_at||item.completed_at<=quick.created_at));if(!previous)return null;const search=await read(previous);return search&&matchingSearch(detail,search)};
}
