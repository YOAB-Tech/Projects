import { ApiError } from './client';

export const SOURCE_LABELS = {search:'SEARCH', replay:'REPLAY', studio:'QUICK', legacy:'LEGACY'} as const;
export type Source = keyof typeof SOURCE_LABELS;
export interface RunIdentity { source: Source; id: string }
export interface SavedRun extends RunIdentity {
  kind?: string;
  status?: string;
  created_at?: string | null;
  best_strategy?: string | null;
  best_run?: number | string | null;
  best_score?: number | null;
  best_total_return?: number | null;
  best_max_drawdown?: number | null;
  metadata?: {favorite?: boolean; archived?: boolean};
}

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

export function isSource(value: string): value is Source {
  return Object.hasOwn(SOURCE_LABELS, value);
}

function hasIdentity(value: unknown): value is SavedRun {
  return record(value) && typeof value.id === 'string' && typeof value.source === 'string' && isSource(value.source);
}

// Preserve extra fields and incomplete legacy rows. Only source and id identify a result.
export function readRuns(value: unknown): {runs: SavedRun[]} {
  if (!record(value) || !Array.isArray(value.runs) || !value.runs.every(hasIdentity)) {
    throw new ApiError('Invalid saved runs response.', 200);
  }
  return {runs:value.runs};
}

export function readInspection(value: unknown, source: Source, id: string) {
  if (!record(value) || !record(value.detail) || !hasIdentity(value.detail.run)
      || value.detail.run.source !== source || value.detail.run.id !== id
      || !record(value.equity) || !Array.isArray(value.operations) || !record(value.analytics)) {
    throw new ApiError('Invalid run inspection response.', 200);
  }
  return {detail:value.detail, equity:value.equity, operations:value.operations, analytics:value.analytics};
}
