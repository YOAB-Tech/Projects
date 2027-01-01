export interface DatasetMessage{message:string;title?:string;error?:boolean}
function Message({value}:{value:DatasetMessage}){return value.error?<div className="ml-alert error" role={value.title?'alert':undefined}>{value.title?<><strong>{value.title}</strong><span>{value.message}</span></>:value.message}</div>:<div className="ml-empty">{value.title&&<strong>{value.title}</strong>}{value.message}</div>}
export interface CandleWindow {
  sample:number;shape:[number,number];channels:string[];open_gap:number|null;candle_lookback?:number;
  candle_contract:{price_encoding:string;volume_encoding:string;price_basis:string};
  rows:{date:string;observed:boolean;values:(number|null)[]}[];
}
export interface PreviewModel{window?:CandleWindow|null;id:string;shortId:string;total:string;rowCount:string;featureCount:string;features:{name:string;label:string}[];rows:{date:string;symbol:string;name:string;reference:string;target:string;targetDate:string;cells:{text:string;title:string;missing:boolean}[]}[]}
function CandleTable({model,select}:{model:PreviewModel;select?:(sample:number)=>void}){
  const w=model.window;
  if(!w)return null;
  const row=model.rows[w.sample], contract=w.candle_contract;
  const prices=contract.price_encoding==="raw_level"?"Price levels":"Relative to prior close";
  const volume=contract.volume_encoding==="log1p"?"Log(1 + volume)":"Raw volume";
  return <>
    <div className="ml-table-caption">
      <label>Candle sample <select aria-label="Candle sample" value={w.sample} onChange={e=>select?.(Number(e.currentTarget.value))}>
        {model.rows.map((item,i)=><option key={i} value={i}>{item.date} · {item.symbol} {item.name}</option>)}
      </select></label>
      <span>Full input window {w.shape[0]} sessions × {w.shape[1]} channels</span>
    </div>
    <p className="ml-footnote">{w.candle_lookback!==undefined && `Latest ${w.candle_lookback} candle sessions. `}Completed candles before preprocessing · {contract.price_basis.replaceAll("_"," ")}
      {w.channels.some(name=>name!=="ohlcv_volume")&&" · "+prices}
      {w.channels.includes("ohlcv_volume")&&" · "+volume}
    </p>
    <div className="ml-table-scroll ml-table-short">
      <table className="data-table" aria-label="Completed candles">
        <thead><tr><th scope="col">Completed session</th><th scope="col">Bar</th>
          {w.channels.map(name=><th key={name} scope="col" className="num">{model.features.find(f=>f.name===name)?.label||name}</th>)}
        </tr></thead>
        <tbody>{w.rows.map(day=><tr key={day.date}>
          <td><code>{day.date}</code></td><td>{day.observed?"Observed":"Missing"}</td>
          {day.values.map((value,i)=><td key={i} className="num" title={value===null?"Missing":String(value)}>{value===null?"—":Number(value.toPrecision(7))}</td>)}
        </tr>)}</tbody>
      </table>
    </div>
    <p className="ml-footnote">Origin {row.date} · Reference {row.reference}
      {w.open_gap!==null&&" · Known opening gap "+(100*w.open_gap).toFixed(3)+"%"}
      {" · Target "+row.target+" on "+row.targetDate}
    </p>
  </>;
}
export function DatasetPreview({model,message,select}:{model:PreviewModel|null;message?:DatasetMessage;select?:(sample:number)=>void}){if(!model)return message?<Message value={message}/>:null;return <><CandleTable model={model} select={select}/><div className="ml-table-caption"><span>Showing <strong>{model.rowCount}</strong> of <strong>{model.total}</strong> prepared samples | dataset <code title={model.id}>{model.shortId}</code></span><span>Latest input row per sample · before preprocessing</span></div><div className="ml-table-scroll ml-table-tall"><table className="data-table"><thead><tr><th scope="col">Date</th><th scope="col">Symbol</th><th scope="col">Name</th><th scope="col" className="num">Reference price</th><th scope="col" className="num">Target value</th><th scope="col">Target date</th>{model.features.map(f=><th key={f.name} scope="col" className="num" title={f.name}>{f.label}</th>)}</tr></thead><tbody>{model.rows.map((row,i)=><tr key={i}><td><code>{row.date}</code></td><td><code>{row.symbol}</code></td><td>{row.name}</td><td className="num">{row.reference}</td><td className="num">{row.target}</td><td><code>{row.targetDate}</code></td>{row.cells.map((cell,j)=><td key={j} className={cell.missing?'num muted':'num'} title={cell.title}>{cell.text}</td>)}</tr>)}</tbody></table></div><p className="ml-footnote">Feature columns are the dataset channels in stored order ({model.featureCount} columns); missing indicators appear as their own channels when enabled. Preview rows are a bounded, evenly-spaced selection and are not a training batch.</p></>}
export interface SplitSegment{name:string;label:string;count:number;sessionText:string;range:string;title?:string}
export type SplitModel={error:string}|SplitDetails;
interface SplitDetails{segments:SplitSegment[];method:string;purge:string;testLocked:boolean;walk:boolean;folds:{id:number|string;published:boolean;train:string;validation:string}[];requested:number;published:number|string}
export function SplitPanel({model,validation,message}:{model:SplitModel|null;validation:boolean;message?:DatasetMessage}){if(!model)return message?<Message value={message}/>:null;return <>{"error" in model?<div className="ml-warning-list"><div className="ml-warning-list"><li className="is-error"><strong>Split preview unavailable:</strong> {model.error}</li></div></div>:<div className="ml-split"><div className="ml-split-bar" role="img" aria-label={'Split timeline: '+model.segments.map(s=>s.count+' '+s.name).join(', ')+' sessions'}>{model.segments.map(s=><span key={s.name} className={'ml-split-seg '+s.name} style={{flex:Math.max(1,s.count)+' 1 0'}} title={s.title||`${s.name}: ${s.count} sessions | ${s.range}`}/>)}</div><dl className="ml-split-legend">{model.segments.map(s=><div key={s.name} className={s.name}><dt>{s.label}</dt><dd>{s.range}<small>{s.sessionText}</small></dd></div>)}</dl><ul className="ml-split-notes"><li><strong>Method:</strong> {model.method} | <strong>Purge:</strong> {model.purge}.</li><li><strong>Boundary purge:</strong> labels that would resolve on or after the next split's first session are removed from the earlier block before fitting.</li><li><strong>Test isolation:</strong> {model.testLocked?'the test block was locked during training and is scored once after the published checkpoint is chosen.':'the test block is held out from training and validation.'}</li></ul>{model.walk&&<><div className="ml-subhead">Walk-forward folds ({model.folds.length} of {model.requested} requested)</div><p className="ml-footnote">Overlapping validation windows count each stock and date once in the aggregate, using the most recent fold.</p>{model.folds.length?<ul className="ml-fold-list">{model.folds.map(fold=><li className={fold.published?'is-published':''} key={fold.id}><b>Fold {fold.id}{fold.published?' | published':''}</b><span>{fold.train}</span><span>{fold.validation}</span></li>)}</ul>:<p className="ml-footnote">The plan contains no walk-forward folds.</p>}<p className="ml-footnote">The published model uses the last fold's best checkpoint (fold {model.published}). The test block remains the final chronological block and is scored once.</p></>}</div>}{validation&&<p className="ml-footnote">The final test block is isolated. Walk-forward publishes its last fold.</p>}</>}
export interface PreparedModel{id:string;shortId:string;facts:[string,string][];fingerprint:string;warmup:string;prehistory:string}
export function PreparedSummary({model,message}:{model:PreparedModel|null;message?:DatasetMessage}){if(!model)return message?<Message value={message}/>:null;return <><div className="ml-prepared-head"><div><span className="section-index">Prepared dataset</span><strong title={model.id}>{model.shortId}</strong><br/><code title={model.id}>{model.id||'-'}</code></div><div><span className="ml-badge ready">Matches draft</span></div></div><dl className="ml-facts">{model.facts.map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl><p className="ml-footnote">Dataset fingerprint <code title={model.id}>{model.fingerprint}</code> | {model.warmup} warm-up sessions | {model.prehistory} required pre-history. Filename and seed are recorded with every trained model.</p></>}
