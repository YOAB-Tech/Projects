export interface SavedDesign {
  mode:string;lookback:number;width:number;channels?:string[];
  sequence_length?:number;channel_lookbacks?:number[];
  candle_contract?:{price_encoding:string;volume_encoding:string;lookback?:number}|null;
}

export function savedInputs(design?:SavedDesign|null) {
  if (!design) return "";
  const {mode,lookback,width,channels,candle_contract:contract}=design;
  const label = mode==="gru_sequence_v1" ? `${design.sequence_length??lookback} sessions × ${width} channels` :
    `${width} columns · ${mode==="summary_v1"?"summaries":mode==="all_lags_v1"?"all lags":"ordered candles + factor summaries"}`;
  if(!contract)return label;
  const candles=(channels??[]).filter(name=>name.startsWith("ohlcv_")).map(name=>name.slice(6));
  return [
    label, contract.lookback!==undefined && `${contract.lookback} candle sessions / ${lookback} indicator lookback`, candles.join(", "),
    candles.some(name=>name!=="volume") && (contract.price_encoding==="raw_level"?"price levels":"relative to prior close"),
    candles.includes("volume") && (contract.volume_encoding==="raw_volume"?"raw volume":"log(1 + volume)"),
  ].filter(Boolean).join(" · ");
}
