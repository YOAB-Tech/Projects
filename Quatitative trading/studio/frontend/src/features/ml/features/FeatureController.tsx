import {mount} from '../../../app/portal-root';
import {FeatureRegistry} from './FeatureRegistry';
import {FeaturePeriods,type PeriodRow} from './FeaturePeriods';
import {FeatureSummary,type ConfigIssue} from '../config/StatusViews';
import {finiteNumber as finite} from '../../../shared/format';
interface Param{label?:string;min:number;max:number;step?:number;default:unknown;help?:string}
interface FeatureSpec{id:string;name:string;category:string;requires?:string;description?:string;requires_label?:string;params?:Record<string,Param>;default_selected?:boolean}
interface Config{features:{selected:string[];candle_lookback?:number;candle_price_encoding?:string;candle_volume_encoding?:string;periods?:Record<string,Record<string,unknown>>};dataset?:{lookback?:number;decision_phase?:string;missing_flags?:boolean;missing_policy?:string};model?:{architecture?:string;lgbm_input_mode?:string}}
interface Availability{sources?:Record<string,string>;daily?:{state?:string;ready?:number;total?:number};fundamentals?:{state?:string;ready?:number;total?:number}}
interface State{config:Config|null;featureList:FeatureSpec[];featureById:Map<string,FeatureSpec>;categories:{id:string;name:string;note?:string}[];features?:{default_selected?:string[]}|null;availability:Availability|null;configHash:string;planHash:string;planData?:{plan?:{features?:{channel_count?:number;warmup_sessions?:number;required_prehistory_sessions?:number}}|null}}
interface Dependencies{state:State;byId:(id:string)=>HTMLElement|null;formatInteger:(v:unknown)=>string;fmtInt:(v:unknown)=>string;activeErrors:()=>ConfigIssue[];onConfigEdited:()=>void;emitToast:(message:string,type?:string)=>void}
export function createMlFeatureController({state,byId,formatInteger,fmtInt,activeErrors,onConfigEdited,emitToast}:Dependencies){
  function selectedFeatureIds() {
    return Array.isArray(state.config?.features?.selected) ? state.config.features.selected : [];
  }
  function channelInfo(config = state.config) {
    const selected = Array.isArray(config?.features?.selected) ? config.features.selected : [];
    const flagMode = Boolean(config?.dataset?.missing_flags && config?.dataset?.missing_policy === "median_impute");
    const opening = config?.dataset?.decision_phase === "open";
    const base = selected.length + Number(opening);
    const flags = flagMode ? base : 0;
    const candles = selected.filter(id => state.featureById.get(id)?.category === "candles");
    return { selectedCount: selected.length, flags, channels: base + flags, flagMode, opening, candles };
  }
  function dimsText(config = state.config) {
    const info = channelInfo(config);
    const indicatorLookback = finite(config?.dataset?.lookback) ?? 0;
    const override = finite(config?.features?.candle_lookback) ?? 0;
    const candleLookback = override > 0 ? override : indicatorLookback;
    const candleChannels = info.candles.length * (info.flagMode ? 2 : 1);
    const otherChannels = info.channels - candleChannels;
    const lookback = candleChannels ? (otherChannels ? Math.max(indicatorLookback,candleLookback) : candleLookback) : indicatorLookback;
    const arch = config?.model?.architecture;
    const gru = `${lookback} x ${info.channels} = ${formatInteger(lookback * info.channels)} values`;
    const mode = config?.model?.lgbm_input_mode || "auto";
    const laggedCandles = mode === "summary_v1" ? 0 : candleChannels;
    const laggedOther = mode === "all_lags_v1" ? otherChannels : 0;
    const lagged = laggedCandles + laggedOther;
    const summarized = info.channels - lagged;
    const lgbm = `${formatInteger(candleLookback * laggedCandles + indicatorLookback * laggedOther + 6 * summarized)} columns`;
    const lgbmNote = [
      lagged && (candleLookback===indicatorLookback || !laggedCandles || !laggedOther ?
        `${laggedCandles?candleLookback:indicatorLookback} ordered lags × ${lagged}` :
        `${candleLookback} candle lags × ${laggedCandles} + ${indicatorLookback} other lags × ${laggedOther}`),
      summarized && `6 summaries × ${summarized}`,
    ].filter(Boolean).join(" + ") + (info.candles.length && !lagged ? " · Discards candle order" : "");
    const candleNote = [
      info.candles.length && override>0 && `${candleLookback} latest candle sessions; ${otherChannels?indicatorLookback+" other sessions":"candles only"}${otherChannels&&candleLookback!==indicatorLookback?" (GRU zero-pads outside each window)":""}`,
      info.candles.map(id => state.featureById.get(id)?.name).join(", "),
      info.candles.some(id=>id!=="ohlcv_volume") && (config?.features.candle_price_encoding==="raw_level"?"price levels":"relative to prior close"),
      info.candles.includes("ohlcv_volume") && (config?.features.candle_volume_encoding==="raw_volume"?"raw volume":"log(1 + volume)"),
    ].filter(Boolean).join(" · ");
    return { ...info, lookback, arch, gru, lgbm, lgbmNote, candleNote };
  }
  function worstSourceState(states:string[]) {
    const order = ["failed", "unavailable", "needs_sync", "partial", "ready"];
    const list = states.filter(Boolean);
    if (!list.length) return "unavailable";
    return order.find((item) => list.includes(item)) || "unavailable";
  }
  function sourceForFeature(spec:FeatureSpec|undefined) {
    return spec?.requires || "market";
  }
  function featureSourceState(spec:FeatureSpec|undefined, availability = state.availability) {
    const sources = availability?.sources || {};
    return sources[sourceForFeature(spec)] || "unavailable";
  }
  function availabilityForSelected() {
    const selected = selectedFeatureIds().map((id) => state.featureById.get(id)).filter((spec):spec is FeatureSpec=>spec!==undefined);
    const required = [...new Set(selected.map((spec) => sourceForFeature(spec)))];
    return required;
  }

  function featureCategoryState(categoryId:string) {
    const specs = state.featureList.filter((spec) => spec.category === categoryId);
    return worstSourceState(specs.map((spec) => featureSourceState(spec)));
  }
  function syncFeatureCheckboxes() {
    const target=byId("mlFeatureRegistry");
    if (!target) return;
    const rows=state.categories.map(category=>({...category,state:featureCategoryState(category.id),items:state.featureList.filter(spec=>spec.category===category.id).map(spec=>({...spec,source:featureSourceState(spec),hasParams:Object.keys(spec.params||{}).length>0}))}));
    mount(target,<FeatureRegistry rows={rows} selected={selectedFeatureIds()} actions={{toggle:toggleFeature,category:setCategoryFeatures}}/>);
  }
  function renderFeatureRegistry() { syncFeatureCheckboxes(); refreshFeatureSummary(); }
  function refreshFeatureSummary() {
    const target=byId("mlFeatureSummary");if(!target)return;
    const info=dimsText(),arch=state.config?.model?.architecture||"",hint=byId("mlFeatureRegistryHint");
    if(hint)hint.textContent=`${info.selectedCount} of ${state.featureList.length} selected`;
    const sources=state.availability?.sources||{},daily=state.availability?.daily||{},fundamentals=state.availability?.fundamentals||{};
    const planFresh=state.planHash===state.configHash&&state.planData?.plan,features=planFresh?state.planData?.plan?.features||{}:null;
    const flagsNote=`${info.selectedCount} selected${info.opening?" + opening gap":""}` +
      (info.flagMode?` + ${info.flags} missing flags`:(state.config?.dataset?.missing_flags?" · Flags ignored in drop-rows mode":""));
    const errors=activeErrors().filter(error=>error.path==="features.selected").map(error=>error.message);
    if(features?.channel_count!=null && features.channel_count!==info.channels)
      errors.push(`Coverage reports ${features.channel_count} channels. Recheck the input settings.`);
    const view={selected:`${info.selectedCount} / ${state.featureList.length}`,selectedNote:info.candleNote||selectedFeatureNamesSummary(),gru:info.gru,lgbm:info.lgbm,lgbmNote:info.lgbmNote,lookback:info.lookback,channels:info.channels,architecture:arch,flagsNote,
      warmup:features?.warmup_sessions,prehistory:features?.required_prehistory_sessions,market:sources.market||"ready",daily:sources.aux||daily.state||"unavailable",fundamentals:sources.fundamentals||fundamentals.state||"unavailable",
      dailyReady:`${fmtInt(daily.ready)}/${fmtInt(daily.total)}`,fundamentalsReady:`${fmtInt(fundamentals.ready)}/${fmtInt(fundamentals.total)}`,error:errors.join(" ")};mount(target,<FeatureSummary view={view}/>);
  }
  function selectedFeatureNamesSummary() {
    const selected = selectedFeatureIds().map((id) => state.featureById.get(id)).filter((spec):spec is FeatureSpec=>spec!==undefined);
    if (!selected.length) return "No features selected";
    const requiring = [...new Set(selected.map((spec) => spec.requires).filter((item) => item && item !== "market"))];
    if (!requiring.length) return "All selected features are market-only";
    return `Needs: ${requiring.join(", ")} cache`;
  }
  function renderFeaturePeriods() {
    const target=byId("mlFeaturePeriods");if(!target)return;
    const selected=selectedFeatureIds(),selectedSet=new Set(selected),errors=activeErrors();
    const withParams=selected.map(id=>state.featureById.get(id)).filter((spec):spec is FeatureSpec=>Boolean(spec&&Object.keys(spec.params||{}).length));
    const inactive=Object.keys(state.config?.features?.periods||{}).filter(id=>!selectedSet.has(id)).map(id=>state.featureById.get(id)).filter((spec):spec is FeatureSpec=>Boolean(spec&&Object.keys(spec.params||{}).length));
    const view=(spec:FeatureSpec):PeriodRow=>{
      const overrides=state.config?.features?.periods?.[spec.id]||{};
      return {id:spec.id,name:spec.name,params:Object.entries(spec.params||{}).map(([name,param])=>{
        const override=Object.hasOwn(overrides,name),path=`features.periods.${spec.id}.${name}`;
        return {name,label:param.label||name,value:override?overrides[name]:param.default,min:param.min,max:param.max,step:param.step??1,range:`${param.min}-${param.max}${Number(param.step)===1?"":" | step "+param.step}`,help:param.help||"",override,error:errors.filter(error=>error.path===path).map(error=>error.message).join(" ")};
      })};
    };
    mount(target,<FeaturePeriods active={withParams.map(view)} inactive={inactive.map(view)} actions={{edit:handlePeriodEdit,clear:clearPeriodOverride}}/>);
  }
  function applyFeatureSelection(nextIds:Iterable<string>, { renderPeriods = true } = {}) {
    if(!state.config)return;
    const wanted = new Set(nextIds);
    const canonical = state.featureList.filter((spec) => wanted.has(spec.id)).map((spec) => spec.id);
    state.config.features.selected = canonical;
    const periods = state.config.features.periods && typeof state.config.features.periods === "object" ? state.config.features.periods : {};
    for (const fid of Object.keys(periods)) {
      if (!wanted.has(fid)) delete periods[fid];
    }
    state.config.features.periods = periods;
    onConfigEdited();
    syncFeatureCheckboxes();
    refreshFeatureSummary();
    if (renderPeriods) renderFeaturePeriods();
  }
  function setAllFeatures(checked:boolean) {
    applyFeatureSelection(checked ? state.featureList.map((spec) => spec.id) : []);
  }
  function setCategoryFeatures(categoryId:string, checked:boolean) {
    const current = new Set(selectedFeatureIds());
    for (const spec of state.featureList.filter((item) => item.category === categoryId)) {
      if (checked) current.add(spec.id);
      else current.delete(spec.id);
    }
    applyFeatureSelection([...current]);
  }
  function setDefaultFeatures() {
    const defaults = state.features?.default_selected || state.featureList.filter((spec) => spec.default_selected).map((spec) => spec.id);
    applyFeatureSelection(defaults);
    emitToast("Default feature selection restored.");
  }
  function toggleFeature(fid:string, checked:boolean) {
    if (!fid) return;
    const current=new Set(selectedFeatureIds());
    if (checked) current.add(fid); else current.delete(fid);
    applyFeatureSelection([...current]);
  }
  function handlePeriodEdit(fid:string,name:string,value:unknown) {
    if(!state.config)return;
    const spec=state.featureById.get(fid);if(!spec||!name)return;
    if(!state.config.features.periods||typeof state.config.features.periods!=="object")state.config.features.periods={};
    if(!state.config.features.periods[fid]||typeof state.config.features.periods[fid]!=="object")state.config.features.periods[fid]={};
    if(state.config.features.periods[fid][name]===value)return;
    state.config.features.periods[fid][name]=value;
    onConfigEdited();
  }
  function clearPeriodOverride(fid:string) {
    if (!state.config?.features?.periods) return;
    delete state.config.features.periods[fid];
    onConfigEdited();
    renderFeaturePeriods();
  }

  return {selectedFeatureIds,channelInfo,dimsText,worstSourceState,sourceForFeature,featureSourceState,availabilityForSelected,featureCategoryState,syncFeatureCheckboxes,renderFeatureRegistry,refreshFeatureSummary,selectedFeatureNamesSummary,renderFeaturePeriods,applyFeatureSelection,setAllFeatures,setCategoryFeatures,setDefaultFeatures,toggleFeature,handlePeriodEdit,clearPeriodOverride};
}
