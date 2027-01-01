import {numberValue} from '../../shared/studioFormats';
type Dict=Record<string,unknown>;
type Origin=Dict&{type:string;tuned?:boolean};
type DeskForm=HTMLFormElement&{benchmark?:unknown;configOrigin?:Origin;loadedSettings?:string};
interface Dependencies{editor:{collect:(form:ParentNode)=>Dict;readParameters:(form:ParentNode)=>unknown};readTpeBounds:(form:DeskForm)=>unknown;ensureDirectory:(path:string)=>Promise<boolean>;submitJob:(kind:string,options:Dict)=>Promise<unknown>;showToast:(message:string,kind:string)=>void}
const errorText=(e:unknown)=>e instanceof Error?e.message:String(e);
const input=(root:ParentNode,selector:string)=>root.querySelector<HTMLInputElement>(selector);
const values=(kind:string,type:'product'|'strategy')=>[...document.querySelectorAll<HTMLInputElement>(`[data-${type}-grid="${CSS.escape(kind)}"] input[data-${type}]:checked`)].map(node=>node.dataset[type]).filter((v):v is string=>v!==undefined);
export function createSubmissionController({editor,readTpeBounds,ensureDirectory,submitJob,showToast}:Dependencies){
 const selectedProducts=(kind:string)=>values(kind,'product'),selectedStrategies=(kind:string)=>values(kind,'strategy');
 function collectEngine(form:DeskForm){const engine:Dict={};for(const node of form.querySelectorAll<HTMLInputElement>('[data-engine]')){const key=node.dataset.engine;if(!key||node.value===node.dataset.implicitDefault)continue;engine[key]=node.type==='checkbox'?node.checked:node.value!==''?node.value:null}return engine}
 const collectScore=(form:DeskForm)=>input(form,'[data-score-preset]')?.value||'config';
 function formPayload(form:DeskForm):Dict&{products:string[];strategies?:string[]}{
  const kind=form.dataset.kind||'';
  if(kind==='quick'){
   const options={...editor.collect(form),benchmark_index_weights:form.benchmark,products:selectedProducts(kind),strategies:selectedStrategies(kind),engine:collectEngine(form),score_preset:collectScore(form),strategy_parameters:editor.readParameters(form)};
   const origin={...(form.configOrigin||{type:'manual'})};
   if(origin.type==='run')origin.tuned=Boolean(origin.tuned||(form.loadedSettings&&form.loadedSettings!==JSON.stringify(options)));
   return {...options,configuration_origin:origin};
  }
  if(kind==='replay'){
   const source=input(form,'[data-replay-source]')?.value;if(!source)throw new Error('Select a completed source search.');
   return {...editor.collect(form),source_run:source,top_n:numberValue(input(form,'[data-replay="top_n"]')?.value,10),unique:Boolean(input(form,'[data-replay="unique"]')?.checked),products:selectedProducts(kind),engine:collectEngine(form),score_preset:collectScore(form)};
  }
  const confirmed=Boolean(input(form,'[data-search-confirm]')?.checked);if(!confirmed)throw new Error('Confirm the full-search warning before starting.');
  return {...editor.collect(form),confirmed,stage1_activated:input(form,'[data-stage-one]')!.checked,
   stage2_optimizer:input(form,'[data-search=stage2_optimizer]')!.value,tpe_space:input(form,'[data-search=tpe_space]')!.value,
   ...(form.querySelector<HTMLElement>('[data-tpe-bounds]')!.hidden?{}:{tpe_bounds:readTpeBounds(form)}),
   ...Object.fromEntries([...form.querySelectorAll<HTMLInputElement>('[data-optimizer] input:enabled')].map(node=>[node.dataset.search,Number(node.value)])),
   products:selectedProducts(kind),strategies:selectedStrategies(kind),engine:collectEngine(form),score_preset:collectScore(form),
   random_configurations:numberValue(input(form,'[data-search="random_configurations"]')?.value,3),top_subsets:numberValue(input(form,'[data-search="top_subsets"]')?.value,3),
   saved_equities:numberValue(input(form,'[data-search="saved_equities"]')?.value,10),random_seed:input(form,'[data-search="random_seed"]')?.value,stage1_defaults:Boolean(input(form,'[data-search="stage1_defaults"]')?.checked)};
 }
 async function submitDesk(form:DeskForm,button:HTMLButtonElement){
  const kind=form.dataset.kind||'';let options:ReturnType<typeof formPayload>;const output=input(form,'[data-output-kind]')?.value.trim()||'';
  try{options=formPayload(form);options.output_directory=output;if(!options.products.length)throw new Error('Select at least one product.');if(kind!=='replay'&&!options.strategies?.length)throw new Error('Select at least one entry strategy.')}
  catch(error){showToast(errorText(error),'error');return}
  const original=button.textContent;button.disabled=true;button.textContent='Starting worker…';
  try{if(await ensureDirectory(output))await submitJob(kind,options)}catch(error){showToast(errorText(error),'error')}finally{button.disabled=false;button.textContent=original}
 }
 return {selectedProducts,selectedStrategies,collectEngine,collectScore,formPayload,submitDesk};
}
