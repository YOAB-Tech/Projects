const actions:Record<string,string[]>={created:['start','stop','archive'],active:['run','refresh','pause','stop'],paused:['resume','stop','archive'],stopped:['resume','archive']};
export function ForwardActions({status,busy,act,canProcess=true,canUpgrade=false,checking=false}:{
 status:string;busy:boolean;act:(action:string)=>void;canProcess?:boolean;canUpgrade?:boolean;checking?:boolean
}){
 const buttons=[...(actions[status]||[]),'export'];
 if(canUpgrade)buttons.push('upgrade-engine');
 const labels:Record<string,string>={run:'Process next cached session',refresh:'Refresh & process next',export:'Export account','upgrade-engine':checking?'Checking engine…':'Upgrade Engine'};
 return <>{buttons.map(action=><button key={action} type="button" className={action==='run'?'button primary':'button'}
  data-forward-action={action} disabled={busy||(!canProcess&&(action==='run'||action==='refresh'))||(checking&&action==='upgrade-engine')}
  onClick={event=>{event.stopPropagation();act(action)}}>{labels[action]||action[0].toUpperCase()+action.slice(1)}</button>)}</>
}
