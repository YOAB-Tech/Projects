import { isSource, type RunIdentity } from '../api/contracts';

export const WORKSPACE_LABELS = {
  home:'Home', library:'Library', market:'Market lab', backtests:'Backtests',
  research:'Research Lab', compare:'Run comparison', strategies:'Strategy library',
  datasets:'Dataset explorer', forward:'Forward testing', ml:'Machine Learning',
} as const;
const tabs = ['robustness','subperiods','trades','risk','experiments','notebook','reproducibility'] as const;
type ResearchTab = typeof tabs[number];
export type Route =
  | ({view:'run'} & RunIdentity)
  | {view:'research'; tab?:ResearchTab}
  | {view:Exclude<keyof typeof WORKSPACE_LABELS,'research'> | 'search' | 'replay' | 'quick'
      | 'settings' | 'guide' | 'commands' | 'default' | 'invalid-run'};

export function parseHash(hash: string): Route {
  const [view, sub = '', id] = hash.replace(/^#/, '').split('/');
  if (view === 'run' && isSource(sub) && id) {
    try { return {view, source:sub, id:decodeURIComponent(id)}; }
    catch { return {view:'invalid-run'}; }
  }
  if (view === 'research') {
    const tab = tabs.find(name => name === sub);
    return tab ? {view, tab} : {view};
  }
  if (Object.hasOwn(WORKSPACE_LABELS, view)) return {view:view as keyof typeof WORKSPACE_LABELS};
  switch (view) {
    case 'quick': case 'replay': case 'search':
    case 'settings': case 'guide': case 'commands': return {view};
    default: return {view:'default'};
  }
}

export function formatHash(route: Route): string {
  if (route.view === 'run') return `#run/${route.source}/${encodeURIComponent(route.id)}`;
  if (route.view === 'research' && route.tab) return '#research/' + route.tab;
  if (route.view === 'invalid-run') return '#backtests';
  if (route.view === 'home' || route.view === 'default') return '';
  return '#' + route.view;
}

export function navigate(route: Route, {replace = false} = {}) {
  const hash = formatHash(route);
  if (replace) history.replaceState(null, '', location.pathname + location.search + hash);
  else location.hash = hash;
}
