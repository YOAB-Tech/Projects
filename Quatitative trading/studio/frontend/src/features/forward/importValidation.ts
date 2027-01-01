// Validate imported run/preset/JSON snapshots without a DOM or account side effects.
export interface ForwardImportState{strategies:{class_name:string;function_defaults:Record<string,unknown>;sizer_defaults:Record<string,unknown>}[];products:{key:string;symbol?:string;canonical?:string;ticker?:string;name?:string}[];defaults:{engine:Record<string,unknown>}}
export interface DraftInput{config:unknown;ids:unknown;stocks?:unknown;settings:Record<string,unknown>;title:string;manual?:boolean}
function record(value:unknown):value is Record<string,unknown>{return Boolean(value)&&typeof value==='object'&&!Array.isArray(value)}
export function resolveForwardDraft(state:ForwardImportState,defaults:Record<string,unknown>,input:DraftInput){
 const {config,ids,settings,manual=false}=input;let {stocks,title}=input;
 const catalog=new Map(state.strategies.map(item=>[item.class_name,item]));
 if(!record(config)||!Array.isArray(ids)||(!ids.length&&!manual))throw Error('Select a configuration with at least one strategy.');
 const invalid:string[]=[];
 for(const id of new Set([...ids,...Object.keys(config)])){
  const item=typeof id==='string'?catalog.get(id):undefined;
  if(!item||!ids.includes(id)){invalid.push(String(id));continue}
  const spec=Object.hasOwn(config,id)?config[id]:{};
  if(!record(spec))throw Error('Expected signal and sizing groups for '+id);
  for(const [group,values] of Object.entries(spec)){
   const allowed=group==='functionparameter'?item.function_defaults:group==='sizerparameter'?item.sizer_defaults:null;
   if(!allowed||!record(values))throw Error('Unknown parameter group '+id+'.'+group);
   for(const [key,value] of Object.entries(values))if(!Object.hasOwn(allowed,key)||!Number.isFinite(value))invalid.push(id+'.'+key);
  }
 }
 if(stocks===undefined){stocks=state.products.map(item=>item.key);title+=' No stock list supplied. All '+(stocks as string[]).length+' configured stocks selected.';}
 if(!Array.isArray(stocks)&&!record(stocks))throw Error('Expected a stock list or name-to-symbol mapping.');
 const entries=Array.isArray(stocks)?stocks:Object.keys(stocks);
 if(!manual&&!entries.length)throw Error('The supplied stock list is empty.');
 const keys:string[]=[];
 for(const entry of entries){
  const key=record(entry)?entry.product_key:entry;
  const symbol=Array.isArray(stocks)?(record(entry)?entry.symbol:undefined):typeof key==='string'?stocks[key]:undefined;
  const product=typeof key==='string'?state.products.find(item=>item.key===key||item.symbol===key||item.canonical===key||item.ticker===key||item.name===key):undefined;
  if(!product||(symbol!==undefined&&symbol!==product.symbol&&symbol!==product.canonical))invalid.push(String(key));else keys.push(product.key);
 }
 const options={...defaults,...settings};
 if(options.data_provider!=='tushare'&&options.data_provider!=='yfinance')invalid.push('price provider');
 for(const [name,values] of [['stock_tags',options.stock_tags],['strategy_scopes',options.strategy_scopes]] as const){
  if(!record(values))throw Error('Invalid '+name);
  for(const [key,value] of Object.entries(values)){if(value===null&&name==='strategy_scopes')continue;if(!Array.isArray(value)||value.some(v=>typeof v!=='string'))invalid.push(name+'.'+key)}
 }
 if(invalid.length)throw Error('Review unavailable or invalid settings: '+invalid.join(', '));
 const engine={...state.defaults.engine,...(record(settings.engine_settings)?settings.engine_settings:record(settings.engine)?settings.engine:{})};
 if(engine.mode!=='t+1'&&engine.mode!=='t+0')throw Error('Unknown settlement mode');
 return {config,ids:ids as string[],keys,options,engine,title};
}
