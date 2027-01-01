import {createPortal,flushSync} from 'react-dom';
import {createRoot,type Root} from 'react-dom/client';
import type {ReactNode,ReactPortal} from 'react';

// One React owner for all migrated subtrees while the legacy shell still provides hosts.
// Portal identity remains stable when a sibling updates or a workspace is hidden.
const portals=new Map<Element,{id:string;view:ReactPortal}>();
let nextId=0;
let root:Root|undefined;
let shell:ReactNode=null;
function ensureRoot(){
  if(!root){
    let host=document.getElementById('studioApp');
    if(!host){host=document.createElement('div');host.dataset.studioReactRoot='';host.hidden=true;document.body.append(host);}
    root=createRoot(host);
  }
  return root;
}
function render(){
  const owner=ensureRoot();
  flushSync(()=>owner.render([shell,...[...portals.values()].map(entry=>entry.view)]));
}
export function mountMany(entries:ReadonlyArray<readonly [Element,ReactNode]>){
  for(const host of portals.keys())if(!host.isConnected)portals.delete(host);
  for(const [node,view] of entries){
    const previous=portals.get(node);
    if(!previous)node.replaceChildren();
    const id=previous?.id??String(++nextId);
    portals.set(node,{id,view:createPortal(view,node,id)});
  }
  render();
}
export function mount(node:Element,view:ReactNode){mountMany([[node,view]]);}
export function unmount(node:Element|null){if(node&&portals.delete(node))render();}

export function mountShell(view:ReactNode){if(shell!==null)return;shell=view;render();}
