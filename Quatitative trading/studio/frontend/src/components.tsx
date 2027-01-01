import { memo } from 'react';
import { SOURCE_LABELS, type RunIdentity, type SavedRun, type Source } from './api/contracts';
import { formatPct, statusLabel, tone } from './shared/format';

export interface RunListContext {
  active: RunIdentity | null;
  selected: ReadonlySet<string>;
  date: (value: SavedRun['created_at']) => string;
  origin: (run: SavedRun) => string | null;
}

export interface RunActions {
  open: (source: Source, id: string) => void;
  favorite: (source: Source, id: string) => void;
  // The legacy selection set also drives compare and trash. Return its accepted state.
  select: (key: string, checked: boolean) => boolean;
}

interface RunRowProps extends RunIdentity {
  active: boolean; selected: boolean; selectionKey: string; disabled: boolean;
  strategy: string; strategyTitle: string; origin: string | null; date: string;
  totalReturn: SavedRun['best_total_return']; drawdown: SavedRun['best_max_drawdown'];
  status: string; favorite: boolean; actions: RunActions;
}

const RunRow = memo(function RunRow(row: RunRowProps) {
  return <div className="v5-run-row">
    <input type="checkbox" data-library-select={row.selectionKey} aria-label={`Compare run ${row.id}`} defaultChecked={row.selected} disabled={row.disabled}
      ref={input => { if (input) input.checked = row.selected; }}
      onChange={event => {
        const input = event.currentTarget;
        input.checked = row.actions.select(row.selectionKey, input.checked);
      }} />
    <button className={`run-item${row.active ? ' is-active' : ''}`} type="button" data-run-source={row.source} data-run-id={row.id}
      onClick={() => row.actions.open(row.source, row.id)}>
      <span className="v5-run-name"><b>{row.id}</b><small>{SOURCE_LABELS[row.source]}</small></span>
      <span className="v5-run-strategy" title={row.strategyTitle}>{row.strategy}{row.origin !== null && <small className="quick-origin">{row.origin}</small>}</span>
      <span className="v5-run-date">{row.date}</span>
      <span className={`v5-run-return ${tone(row.totalReturn)}`}>{formatPct(row.totalReturn, 2, true)}</span>
      <span className={`v5-run-drawdown ${tone(row.drawdown)}`}>{formatPct(row.drawdown)}</span>
      <span className={`v5-run-state status-dot ${row.status}`}>{statusLabel(row.status)}</span>
      <span className={`run-favorite${row.favorite ? ' is-active' : ''}`} data-favorite-run={`${row.source}|${row.id}`} title="Favorite"
        onClick={event => { event.stopPropagation(); row.actions.favorite(row.source, row.id); }}><svg className="icon" viewBox="0 0 20 20" aria-hidden="true"><use href="#i-star"/></svg></span>
    </button>
  </div>;
});

export function RunList({ rows, context, actions }: {rows: SavedRun[]; context: RunListContext; actions: RunActions}) {
  if (!rows.length) return <div className="no-results">No saved runs match this filter.</div>;
  return <>{rows.map(run => {
    const key = `${run.source}:${run.id}`;
    const status = String(run.status || 'unknown').toLowerCase();
    const strategy = run.source === 'replay' ? `Top-N · winner #${run.best_run}`
      : (run.best_strategy || run.kind || run.id).replaceAll('Strategy', '').replaceAll('+', ' · ');
    return <RunRow key={key} selectionKey={key} id={run.id} source={run.source} actions={actions}
      active={context.active?.source === run.source && context.active.id === run.id}
      selected={context.selected.has(key)} disabled={status !== 'completed' || Boolean(run.metadata?.archived)}
      strategy={strategy} strategyTitle={run.best_strategy || ''} origin={run.source === 'studio' ? context.origin(run) : null}
      date={context.date(run.created_at)} totalReturn={run.best_total_return} drawdown={run.best_max_drawdown}
      status={status} favorite={Boolean(run.metadata?.favorite)} />;
  })}</>;
}

export interface JobRowModel {
  id: string; selected: boolean; label: string; status: string; statusLabel: string; meta: string;
  runId: string | null; kind: string; cancel: boolean; cancelDisabled: boolean; cancelLabel: string; result: boolean;
}
export interface JobActions {select:(id:string)=>void; cancel:(id:string)=>void; open:(source:string,id:string)=>void}
const JobRow = memo(function JobRow(row: JobRowModel & {actions?:JobActions}) {
  return <div className="v5-job-row">
    <button className={`job-item${row.selected ? ' is-selected' : ''}`} type="button" data-job-id={row.id} onClick={row.actions?event=>{event.stopPropagation();row.actions!.select(row.id)}:undefined}>
      <div className="job-item-top"><span className="job-kind">{row.label}</span><span className={`job-state ${row.status}`}>{row.statusLabel}</span></div>
      <div className="job-item-meta">{row.meta}{row.runId ? ` \u00b7 run ${row.runId}` : ''}</div>
    </button>
    {row.cancel && <button type="button" className="button v5-stop" data-cancel-job={row.id} aria-label={row.cancelLabel} disabled={row.cancelDisabled} onClick={row.actions?event=>{event.stopPropagation();row.actions!.cancel(row.id)}:undefined}>Stop</button>}
    {row.result && <button type="button" className="text-button" data-run-source={row.kind === 'quick' ? 'studio' : row.kind} data-run-id={row.runId} onClick={row.actions?event=>{event.stopPropagation();if(row.runId)row.actions!.open(row.kind==='quick'?'studio':row.kind,row.runId)}:undefined}>Open result</button>}
  </div>;
});
export function JobList({rows,actions}: {rows: JobRowModel[];actions?:JobActions}) {
  return rows.length ? <>{rows.map(row => <JobRow key={row.id} {...row} actions={actions}/>)}</> : <div className="activity-empty">No studio jobs yet. Configure a backtest from one of the desks above.</div>;
}

export interface LeaderColumn {key: string; label: string; numeric: boolean}
export interface LeaderCell {text: string; className: string; title: string; tone: string | null}
export interface LeaderRowModel {key: string; candidate: string; selected: boolean; clickable: boolean; cells: LeaderCell[]}
export function LeaderHeader({columns}: {columns: LeaderColumn[]}) {
  return columns.length ? <tr>{columns.map(column => <th key={column.key} className={column.numeric ? 'num' : ''}>{column.label}</th>)}</tr> : null;
}
export function LeaderBody({rows}: {rows: LeaderRowModel[]}) {
  return <>{rows.map(row => <tr key={row.key} className={`leaderboard-row${row.selected ? ' is-selected' : ''}`} data-candidate={row.candidate} data-clickable={String(row.clickable)}>{row.cells.map((cell,i) => <td key={i} className={cell.className} title={cell.title}>{cell.tone !== null ? <span className={cell.tone}>{cell.text}</span> : cell.text}</td>)}</tr>)}</>;
}

export interface FillRowModel {key: string; date: string; side: string; name: string; code: string; strategy: string; strategyId: string; price: string; volume: string; total: string; result: string; resultTone: string}
export function Fills({rows}: {rows: FillRowModel[]}) {
  return <>{rows.map(row => <tr key={row.key}>
    <td>{row.date}</td><td>{row.side}</td><td title={row.code}>{row.name}</td><td title={row.strategyId}>{row.strategy}</td><td className="num">{row.price}</td><td className="num">{row.volume}</td><td className="num">{row.total}</td><td className={row.resultTone}>{row.result}</td>
  </tr>)}</>;
}
