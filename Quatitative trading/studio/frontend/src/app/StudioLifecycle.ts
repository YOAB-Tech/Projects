export function createStudioLifecycle(){
 const abort=new AbortController();const intervals=new Set<ReturnType<typeof setInterval>>();
 function listen(target:EventTarget|null,type:string,callback:EventListenerOrEventListenerObject,capture=false){
  if(!target)throw new Error('Missing app event target: '+type);
  target.addEventListener(type,callback,{capture,signal:abort.signal});
 }
 function interval(callback:()=>void,ms:number){const timer=setInterval(callback,ms);intervals.add(timer);return timer;}
 function dispose(){abort.abort();for(const timer of intervals)clearInterval(timer);intervals.clear();}
 return {listen,interval,dispose};
}
