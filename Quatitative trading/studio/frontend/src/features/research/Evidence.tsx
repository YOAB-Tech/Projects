import {useState,type ReactNode} from 'react';
type Value=string|number|null|undefined;
export interface ResearchKpi {label:string;value:Value;detail?:string;cls?:string;detailClass?:string}
export interface ResearchCell {text:Value;cls?:string}
export interface ResearchColumn {label:string;numeric?:boolean}
export interface ResearchFact {label:string;value:Value;cls?:string;title?:string}
export interface ResearchBar {label:string;value:string;width:number;cls:string;negative:boolean}
export type ResearchBlock =
 | {kind:'table';columns:ResearchColumn[];rows:ResearchCell[][];empty:string}
 | {kind:'warnings';rows:{severity:string;code:string;message:string}[];inside?:boolean;missing?:boolean}
 | {kind:'scenarios';rows:{id:string;label:string;detail:string;enabled:boolean}[];note:string}
 | {kind:'unsupported';strong?:string;message:string;lines?:{label:string;message:string}[];inside?:boolean}
 | {kind:'note';message:string;inside?:boolean}
 | {kind:'facts';rows:ResearchFact[];note?:string;button?:boolean}
 | {kind:'code';text:string}
 | {kind:'chart';id:string}
 | {kind:'regime';selected:string}
 | {kind:'body';blocks:ResearchBlock[]}
 | {kind:'custom';range?:string;kpis?:ResearchKpi[];warning?:string};
export interface ResearchCard {title:string;subtitle:string;wide?:boolean;blocks:ResearchBlock[]}
export interface ResearchView {instanceKey?:string;kpis?:ResearchKpi[];period?:{selected:string;bars:ResearchBar[]};cards:ResearchCard[]}
export interface ResearchActions {period:(name:string)=>void;scenario:(id:string)=>Promise<boolean>;regime:(name:string)=>void;export:()=>void}
function Kpis({rows,compact=false}:{rows:ResearchKpi[];compact?:boolean}){return <div className="research-kpis" style={compact?{gridTemplateColumns:'repeat(4,1fr)'}:undefined}>{rows.map(row=><div key={row.label}><span>{row.label}</span><strong className={row.cls}>{row.value??''}</strong>{row.detail!==undefined&&<small className={row.detailClass}>{row.detail}</small>}</div>)}</div>}
function Scenarios({block,launch}:{block:Extract<ResearchBlock,{kind:'scenarios'}>;launch:ResearchActions['scenario']}){const [pending,setPending]=useState<string[]>([]);return <><div className="scenario-list">{block.rows.map(row=><div className="scenario-card" key={row.id}><span><strong>{row.label}</strong><small>{row.detail}</small></span><button className="small-button" type="button" data-research-cost={row.id} disabled={!row.enabled||pending.includes(row.id)} onClick={async e=>{e.stopPropagation();setPending(p=>[...p,row.id]);let started=false;try{started=await launch(row.id);}finally{if(!started)setPending(p=>p.filter(id=>id!==row.id));}}}>{pending.includes(row.id)?'Starting…':'Launch'}</button></div>)}</div><p className="derived-note" style={{padding:'0 10px 10px'}}>{block.note}</p></>}
function Block({block,actions}:{block:ResearchBlock;actions:ResearchActions}){const body=(children:ReactNode)=><div className="research-card-body">{children}</div>;switch(block.kind){
 case 'body':return body(block.blocks.map((child,i)=><Block key={i} block={child} actions={actions}/>));
 case 'table':return block.rows.length?<div className="research-scroll"><table className="data-table"><thead><tr>{block.columns.map((col,i)=><th key={i} className={col.numeric?'num':''}>{col.label}</th>)}</tr></thead><tbody>{block.rows.map((row,i)=><tr key={i}>{row.map((cell,j)=><td key={j} className={cell.cls||''}>{cell.text??''}</td>)}</tr>)}</tbody></table></div>:<div className="table-empty">{block.empty}</div>;
 case 'warnings':{const warnings=<div className="warning-list">{block.rows.map((row,i)=><div key={i} className={'research-warning '+row.severity}><b>{block.missing?'Missing':row.severity}</b><span>{!block.missing&&<><strong>{row.code}</strong> — </>}{row.message}</span></div>)}</div>;return block.inside?body(warnings):warnings;}
 case 'scenarios':return <Scenarios block={block} launch={actions.scenario}/>;
 case 'unsupported':{const v=<div className="research-unsupported">{block.strong&&<><strong>{block.strong}</strong>{' '}</>}{block.message}{block.lines?.map((line,i)=><span key={i}>{i>0&&<><br/><br/></>}<strong>{line.label}</strong> {line.message}</span>)}</div>;return block.inside===false?v:body(v);}
 case 'note':{const n=<p className="derived-note">{block.message}</p>;return block.inside===false?n:body(n);}
 case 'facts':return body(<><dl className="compact-facts">{block.rows.map(row=><div key={row.label}><dt>{row.label}</dt><dd className={row.cls} title={row.title}>{row.value??''}</dd></div>)}</dl>{block.note!==undefined&&<p className="derived-note">{block.note}</p>}{block.button&&<div style={{marginTop:10}}><button className="button primary" id="exportReproManifest" type="button" onClick={e=>{e.stopPropagation();actions.export()}}>Export reproducibility manifest</button></div>}</>);
 case 'code':return body(<pre className="code-view">{block.text}</pre>);
 case 'chart':return <div id={block.id} className="research-chart"/>;
 case 'regime':return <label className="research-card-body">Thresholds <select id="regime-mode" value={block.selected} onChange={e=>actions.regime(e.currentTarget.value)}><option value="historical">Historical only</option><option value="retrospective">Retrospective</option></select></label>;
 case 'custom':return body(block.range?<><p className="derived-note">{block.range}</p><Kpis rows={block.kpis||[]} compact/>{block.warning&&<div className="research-unsupported" style={{marginTop:10}}>{block.warning}</div>}<p className="derived-note">Set dates in the Research Lab header and click Analyze run.</p></>:<p className="derived-note">Choose custom start and end dates above, then click Analyze run.</p>);
 }}
export function ResearchEvidence({view,actions}:{view:ResearchView;actions:ResearchActions}){return <>{view.kpis&&<Kpis rows={view.kpis}/>}{view.period&&<div className="research-card"><header className="research-card-head"><h2>Subperiod analysis</h2><div className="segmented" id="researchPeriodTabs">{['monthly','quarterly','yearly'].map(period=><button key={period} className={view.period!.selected===period?'is-active':''} data-research-period={period} type="button" onClick={e=>{e.stopPropagation();actions.period(period)}}>{period[0].toUpperCase()+period.slice(1)}</button>)}</div></header><div className="research-card-body"><div className="year-bars">{view.period.bars.map((row,i)=><div className="year-bar-row" key={i}><span>{row.label}</span><div className="year-track"><i className={row.negative?'loss':'gain'} style={{width:row.width+'%'}}/></div><strong className={row.cls}>{row.value}</strong></div>)}</div></div></div>}<div className="research-grid">{view.cards.map(card=><section className={'research-card'+(card.wide?' wide':'')} key={card.title}><header className="research-card-head"><h2>{card.title}</h2><span>{card.subtitle}</span></header>{card.blocks.map((block,i)=><Block key={i} block={block} actions={actions}/>)}</section>)}</div></>}
