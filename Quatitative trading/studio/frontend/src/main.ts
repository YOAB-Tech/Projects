import {startStudioRuntime} from './app/StudioRuntime';
const stop=startStudioRuntime();
window.addEventListener('pagehide',event=>{if(!event.persisted)stop();});
