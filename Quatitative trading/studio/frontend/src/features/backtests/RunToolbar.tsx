import type {SavedRun} from '../../api/contracts';
import {finiteNumber} from '../../shared/format';
import {Icon} from '../../app/ShellControls';
export const sources=[['all','All runs'],['search','Search'],['replay','Replay'],['studio','Quick'],['favorites','Favorites'],['archived','Archived']] as const;
export const sorts=[['newest','Newest first'],['score','Highest score'],['return','Highest return'],['drawdown','Smallest drawdown'],['strategy','Strategy A–Z']] as const;
export interface ArchiveFilters {source:string;query:string;sort:string}
export function filterRuns(rows:SavedRun[],filters:ArchiveFilters,origin:(run:SavedRun)=>string){
 const query=filters.query.trim().toLowerCase();const visible=rows.filter(run=>{
  const metadata=run.metadata||{};
  if(metadata.archived&&filters.source!=='archived')return false;
  if(filters.source==='favorites'&&!metadata.favorite)return false;
  if(filters.source==='archived'&&!metadata.archived)return false;
  if(!['all','favorites','archived'].includes(filters.source)&&run.source!==filters.source)return false;
  return !query||[run.id,run.source,run.kind,run.status,run.best_strategy,run.best_run,run.source==='studio'?origin(run):''].join(' ').toLowerCase().includes(query);
 });
 const n=(value:unknown)=>finiteNumber(value)??-Infinity;
 visible.sort((left,right)=>{
  switch(filters.sort){case 'score':return n(right.best_score)-n(left.best_score);case 'return':return n(right.best_total_return)-n(left.best_total_return);case 'drawdown':return n(right.best_max_drawdown)-n(left.best_max_drawdown);case 'strategy':return String(left.best_strategy||'').localeCompare(String(right.best_strategy||''));default:return (Date.parse(right.created_at||'')||0)-(Date.parse(left.created_at||'')||0);}
 });return visible;
}
export function RunToolbar({filters,change}:{filters:ArchiveFilters;change:(patch:Partial<ArchiveFilters>)=>void}){
 return <><div className="source-tabs" id="sourceTabs" role="tablist" aria-label="Filter saved runs">{sources.map(([key,label])=><button key={key} className={filters.source===key?'is-active':undefined} data-source={key} type="button" onClick={event=>{event.stopPropagation();change({source:key})}}>{label}</button>)}</div><div className="archive-tools"><label className="search-box"><Icon name="search"/><input id="runSearch" type="search" autoComplete="off" placeholder="Run ID or strategy" aria-label="Search saved runs" value={filters.query} onChange={event=>{event.stopPropagation();change({query:event.currentTarget.value})}}/><kbd>/</kbd></label><label className="sort-box"><span>Sort</span><select id="runSort" className="run-sort" aria-label="Sort saved runs" value={filters.sort} onChange={event=>{event.stopPropagation();change({sort:event.currentTarget.value})}}>{sorts.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label></div></>;
}
