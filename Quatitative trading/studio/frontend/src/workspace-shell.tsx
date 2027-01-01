import { useLayoutEffect, useRef } from 'react';

const workspaces = [
  ['home', 'Home'], ['market', 'Chart'], ['backtests', 'Backtests'],
  ['research', 'Research'], ['forward', 'Forward'], ['ml', 'ML'], ['library', 'Library'],
] as const;

export function WorkspaceTabs({ workspace,open }: { workspace: string;open?:(name:string)=>void }) {
  const active = workspace === 'compare' ? 'research' :
    ['strategies', 'datasets'].includes(workspace) ? 'library' : workspace;
  const activeButton = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    if (activeButton.current?.getClientRects().length) activeButton.current.scrollIntoView({block:'nearest',inline:'nearest'});
  }, [active]);
  return <nav className="workspace-tabstrip" aria-label="Workspace tabs">
    {workspaces.map(([id,label]) => <button key={id} ref={id===active?activeButton:null}
      type="button" className={`workspace-tab${id===active?' is-active':''}`}
      data-workspace={id} onClick={open?event=>{event.stopPropagation();open(id)}:undefined} aria-current={id===active?'page':undefined}
      title={id==='market'?'Market Lab':id==='ml'?'Machine Learning':id==='forward'?'Forward testing':label}>{label}</button>)}
  </nav>;
}
