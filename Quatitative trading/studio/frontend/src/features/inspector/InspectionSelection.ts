import {inspectionPath,cancelInspection,getInspection} from '../../api/queries';
import type {Source} from '../../api/contracts';
type Payload=Awaited<ReturnType<typeof getInspection>>;
interface Dependencies {load:(source:Source,id:string,candidate:number|null)=>Promise<Payload>;accept:(payload:Payload,source:Source,id:string,candidate:number|null)=>void;reject:(error:unknown)=>void;busy:(value:boolean)=>void;cancel?:(path:string)=>unknown}
export function createInspectionSelection({load,accept,reject,busy,cancel=cancelInspection}:Dependencies){
 let generation=0,pending:string|null=null;
 function leaveInspection(){if(!pending)return;++generation;void cancel(pending);pending=null;busy(false)}
 async function openRun(source:Source,id:string,candidate:number|null=null){
  const turn=++generation;busy(true);
  try{
   const path=inspectionPath(source,id,candidate);
   if(pending&&pending!==path)void cancel(pending);pending=path;
   const payload=await load(source,id,candidate);if(turn!==generation)return;
   pending=null;accept(payload,source,id,candidate);return true;
  }catch(error){if(turn!==generation)return;reject(error);return false}
  finally{if(turn===generation){pending=null;busy(false)}}
 }
 return {leaveInspection,openRun};
}
