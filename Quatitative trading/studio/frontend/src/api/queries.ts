import { QueryClient } from '@tanstack/query-core';
import { request } from './client';
import { readInspection, readRuns, type Source } from './contracts';

const query = new QueryClient({defaultOptions:{queries:{retry:false, staleTime:0, gcTime:0}}});

export function getRuns() {
  return query.fetchQuery({
    queryKey:['runs'],
    queryFn:async ({signal}) => readRuns(await request('/api/runs', {signal})),
  });
}

// The full encoded URL is the identity, including a candidate of zero.
export function inspectionPath(source: Source, id: string, candidate: number | null = null) {
  const suffix = candidate == null ? '' : '?candidate=' + encodeURIComponent(candidate);
  return `/api/runs/${source}/${encodeURIComponent(id)}/inspection${suffix}`;
}

const inspectionKey = (path: string) => ['inspection', path] as const;
export function inspect<T>(path: string, load: (signal: AbortSignal) => Promise<T>) {
  return query.fetchQuery({queryKey: inspectionKey(path), queryFn: ({signal}) => load(signal)});
}
export function cancelInspection(path: string) {
  return query.cancelQueries({queryKey:inspectionKey(path), exact:true});
}

export function getInspection(source: Source, id: string, candidate: number | null) {
  const path = inspectionPath(source, id, candidate);
  return inspect(path, async signal => readInspection(await request(path, {signal}), source, id));
}
