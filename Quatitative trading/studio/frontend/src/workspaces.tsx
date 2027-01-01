export interface Metric {label:string; text:string; tone:string}
export function Metrics({rows}: {rows: Metric[]}) {
  return <>{rows.map(row => <div key={row.label}><dt>{row.label}</dt><dd className={row.tone}>{row.text}</dd></div>)}</>;
}
export type LedgerModel = {kind:'message';text:string} | {kind:'report';metrics:Metric[];text:string} | {
  kind:'table';headers:{text:string;numeric:boolean}[];rows:{text:string;className:string}[][];
};
export function ForwardLedger({model}: {model:LedgerModel}) {
  if(model.kind==='message') return <>{model.text}</>;
  if(model.kind==='report') return <><dl className="forward-metrics"><Metrics rows={model.metrics}/></dl><p>{model.text}</p></>;
  return <table className="data-table"><thead><tr>{model.headers.map((head,i)=><th scope="col" className={head.numeric?'num':''} key={i}>{head.text}</th>)}</tr></thead><tbody>{model.rows.map((row,i)=><tr key={i}>{row.map((cell,j)=><td className={cell.className} key={j}>{cell.text}</td>)}</tr>)}</tbody></table>;
}
export interface ForwardAccount {id:string;values:string[];archiveDatabase?:string}
export interface ForwardRegistryState {selected:string[];busy:boolean}
export interface ForwardRegistryActions {open:(id:string)=>void;toggle:(row:ForwardAccount,checked:boolean)=>void}
export function ForwardRegistry({rows,context,actions}: {rows:ForwardAccount[];context?:ForwardRegistryState;actions?:ForwardRegistryActions}) {
  const chosen=rows.find(row=>context?.selected.includes(row.id));
  return <>{rows.map(row=>{const otherDatabase=Boolean(chosen&&chosen.archiveDatabase!==row.archiveDatabase);return <div key={`${row.archiveDatabase??''}:${row.id}`} className="forward-account-row">
    {row.archiveDatabase !== undefined && <label title={otherDatabase?'Delete accounts from one database at a time':''}>
      <input type="checkbox" value={row.id} data-database={row.archiveDatabase} aria-label={`Select ${row.id} for deletion`} checked={context?context.selected.includes(row.id):undefined} disabled={Boolean(context?.busy||otherDatabase)} onChange={actions?event=>{event.stopPropagation();actions.toggle(row,event.currentTarget.checked)}:undefined}/>
    </label>}
    <button type="button" className="v5-link-row" data-account={row.id} title={row.id} disabled={context?.busy} onClick={actions?event=>{event.stopPropagation();actions.open(row.id)}:undefined}>{row.values.map((value,i)=><span key={i}>{value}</span>)}</button>
  </div>})}</>;
}
export interface PredictionHeader {key:string;label:string;numeric:boolean;sorted:boolean;dir:number}
export interface PredictionRow {
  key:string;code:string;rank:string;top:boolean;name:string;title:string;reference:string;predicted:string;
  returnText:string;returnTone:string;direction:string;directionClass:string;
  uncertaintyText:string;uncertaintyTitle:string;uncertaintyMissing:boolean;
}
export interface PredictionModel {headers:PredictionHeader[];rows:PredictionRow[];empty:string}
export function PredictionTable({model,sort}:{model:PredictionModel|null;sort?:(key:string)=>void}) {
  if(!model) return null;
  return <table className="data-table ml-pred-table"><thead><tr>{model.headers.map(head=><th key={head.key} scope="col" className={head.numeric?'num':undefined}>
    <button className={`ml-sort-btn${head.sorted?' is-sorted':''}`} type="button" data-ml-pred-sort={head.key} onClick={sort?event=>{event.stopPropagation();sort(head.key)}:undefined} aria-label={`Sort by ${head.label}${head.sorted?`, currently ${head.dir===1?'ascending':'descending'}`:''}`}>
      {head.label}<svg className="icon ml-sort-arrow" viewBox="0 0 20 20" aria-hidden="true"><use href={head.sorted ? (head.dir === 1 ? '#i-up' : '#i-down') : '#i-sort'}/></svg>
    </button></th>)}</tr></thead><tbody>
    {model.empty?<tr><td colSpan={8}><div className="ml-table-empty">{model.empty}</div></td></tr>:model.rows.map(row=><tr key={row.key} data-ml-pred-row={row.code}>
      <td className="num"><span className={`ml-rank${row.top?' is-top':''}`}>{row.rank}</span></td>
      <td><code>{row.code||'-'}</code></td><td title={row.title}>{row.name}</td><td className="num">{row.reference}</td><td className="num">{row.predicted}</td>
      <td className="num"><span className={`ml-return ${row.returnTone}`}>{row.returnText}</span></td><td><span className={`ml-direction ${row.directionClass}`}>{row.direction}</span></td>
      <td className="num">{row.uncertaintyMissing?<span className="ml-uncertainty is-missing" title="Calibrated intervals are not available for this model">-</span>:<span className="ml-uncertainty" tabIndex={0} role="note" aria-label={row.uncertaintyTitle} title={row.uncertaintyTitle}>{row.uncertaintyText}</span>}</td>
    </tr>)}
  </tbody></table>;
}
