// Client-side preflight mirrors existing Studio draft checks. The backend remains authoritative.
export interface ValidationIssue {path:string;message:string}
export interface FeatureParameter {label?:string;min:number;max:number;step?:number;default:unknown}
export interface FeatureSpec {params?:Record<string,FeatureParameter>}
function record(value:unknown):Record<string,unknown>{return value!==null&&typeof value==='object'?value as Record<string,unknown>:{}}
function oneOf(values:readonly unknown[],value:unknown):boolean{return values.includes(value)}
function isNum(value:unknown):value is number{return typeof value==='number'&&Number.isFinite(value)}
export function validateMlDraft(config:unknown, featureById:ReadonlyMap<unknown,FeatureSpec>):ValidationIssue[] {
  const errors:ValidationIssue[] = [];
  const add = (path:string, message:string) => { errors.push({ path, message }); };
  if (!config || typeof config !== "object") {
    add("", "Configuration must be a JSON object.");
    return errors;
  }
  const ds = record(record(config).dataset);
  const md = record(record(config).model);
  const va = record(record(config).validation);
  const ft = record(record(config).features);
  const numberInRange = (value:unknown, path:string, label:string, minimum:number, maximum:number, whole = false) => {
    if (!isNum(value)) { add(path, `${label} must be a number.`); return false; }
    if (whole && !Number.isInteger(value)) { add(path, `${label} must be a whole number.`); return false; }
    if (value < minimum || value > maximum) { add(path, `${label} must be between ${minimum} and ${maximum}.`); return false; }
    return true;
  };
  const dateOk = (value:unknown):value is string => {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const parsed = new Date(`${value}T00:00:00Z`);
    return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
  };

  if (!dateOk(ds.start)) add("dataset.start", "Use a valid date (YYYY-MM-DD).");
  if (!dateOk(ds.end)) add("dataset.end", "Use a valid date (YYYY-MM-DD).");
  if (dateOk(ds.start) && dateOk(ds.end) && ds.start >= ds.end) add("dataset.start", "Effective span start must be before its end.");
  numberInRange(ds.lookback, "dataset.lookback", "Lookback", 5, 252, true);
  numberInRange(ds.horizon, "dataset.horizon", "Prediction horizon", 0, 252, true);
  if (!oneOf(["close","open"],ds.decision_phase || "close")) add("dataset.decision_phase","Choose a decision time.");
  if (!oneOf(["return","open","high","low","close","excess_return"],ds.output || "return")) add("dataset.output","Choose a forecast target.");
  if (ds.output === "excess_return" && (ds.decision_phase !== "close" || ds.target !== "simple_return")) add("dataset.output","Excess return requires after-close simple relative encoding.");
  if (ds.horizon === 0 && ((ds.decision_phase || "close") !== "open" || ds.output === "open")) add("dataset.horizon","Same-session target requires opening mode and an unknown target.");
  numberInRange(ds.min_coverage, "dataset.min_coverage", "Minimum coverage", 0.5, 1.0);
  numberInRange(ds.max_forward_fill, "dataset.max_forward_fill", "Max forward fill", 0, 20, true);
  numberInRange(ds.target_clip, "dataset.target_clip", "Training target clip", 0.0, 0.5);
  if (!oneOf(["simple_return", "log_return"],ds.target)) add("dataset.target", "Choose simple_return or log_return.");
  if (!oneOf(["median_impute", "drop_rows"],ds.missing_policy)) add("dataset.missing_policy", "Choose median_impute or drop_rows.");
  if (ds.frequency !== "1d") add("dataset.frequency", "Only daily (1d) data is available in the local cache.");
  if (!oneOf(["forward_adjusted", "tushare_causal_adjusted"],ds.adjustment)) add("dataset.adjustment", "Choose a supported adjusted price basis.");

  const selected = ft.selected;
  if (ft.candle_lookback !== undefined) numberInRange(ft.candle_lookback, "features.candle_lookback", "Candle lookback", 0, 252, true);
  if (ft.candle_price_encoding !== undefined && !oneOf(["previous_close_relative","raw_level"],ft.candle_price_encoding))
    add("features.candle_price_encoding","Choose a supported candle price encoding.");
  if (ft.candle_volume_encoding !== undefined && !oneOf(["log1p","raw_volume"],ft.candle_volume_encoding))
    add("features.candle_volume_encoding","Choose a supported candle volume encoding.");
  if (md.lgbm_input_mode !== undefined && !oneOf(["auto","summary_v1","all_lags_v1","candle_lags_plus_summaries_v1"],md.lgbm_input_mode))
    add("model.lgbm_input_mode","Choose a supported LightGBM input design.");
  let selectedList:unknown[] = [];
  if (!Array.isArray(selected) || !selected.length) {
    add("features.selected", "Select at least one feature.");
  } else {
    selectedList = selected;
    const unknown = selected.filter((item) => !featureById.has(item));
    if (unknown.length) add("features.selected", `Unknown feature(s): ${unknown.slice(0, 5).join(", ")}.`);
    const duplicates = [...new Set(selected.filter((item, index) => selected.indexOf(item) !== index))];
    if (duplicates.length) add("features.selected", `Feature selected more than once: ${duplicates.join(", ")}.`);
  }
  if (!oneOf(["train_zscore", "train_robust", "cs_zscore", "cs_rank", "none"],ft.normalization)) add("features.normalization", "Choose a supported normalisation method.");
  if (typeof ft.winsorize !== "boolean") add("features.winsorize", "Winsorise must be true or false.");
  const lowOk = numberInRange(ft.winsor_lower, "features.winsor_lower", "Lower winsor quantile", 0.0, 0.2);
  const highOk = numberInRange(ft.winsor_upper, "features.winsor_upper", "Upper winsor quantile", 0.8, 1.0);
  if (lowOk && highOk && Number(ft.winsor_lower) >= Number(ft.winsor_upper)) add("features.winsor_lower", "Lower winsor quantile must be below the upper quantile.");
  const periods = record(ft.periods);
  for (const [featureId, values] of Object.entries(periods)) {
    const spec = featureById.get(featureId);
    if (!spec) continue;
    const params = spec.params || {};
    if (!values || typeof values !== "object") continue;
    for (const [name, value] of Object.entries(record(values))) {
      const param = params[name];
      if (!param) continue;
      const path = `features.periods.${featureId}.${name}`;
      const label = param.label || name;
      if (!isNum(value)) {
        add(path, `Enter a number between ${param.min} and ${param.max}.`);
      } else if (value < param.min || value > param.max) {
        add(path, `Must be between ${param.min} and ${param.max}.`);
      } else if (param.step === 1 && !Number.isInteger(value)) {
        add(path, "Enter a whole number.");
      }
    }
  }
  const momSpec = featureById.get("mom_60_5");
  if (momSpec && periods.mom_60_5) {
    const resolved:Record<string,unknown> = {};
    for (const [name, param] of Object.entries(momSpec.params || {})) resolved[name] = param.default;
    for (const [name, value] of Object.entries(record(periods.mom_60_5))) {
      if (name in resolved && isNum(value)) resolved[name] = value;
    }
    if (Number(resolved.skip) >= Number(resolved.lookback)) add("features.periods.mom_60_5.skip", "Skip must be smaller than lookback.");
  }

  const arch = md.architecture;
  if (!oneOf(["gru", "lightgbm"],arch)) add("model.architecture", "Choose GRU or LightGBM.");
  if (typeof md.name !== "string" || md.name.trim().length < 1 || md.name.trim().length > 80) add("model.name", "Model name must contain 1-80 characters.");
  const description = md.description === undefined ? "" : md.description;
  if (typeof description !== "string" || description.length > 500) add("model.description", "Description must be at most 500 characters.");
  numberInRange(md.seed, "model.seed", "Seed", 0, 4294967295, true);
  if (!oneOf(["auto", "cpu", "cuda"],md.device)) add("model.device", "Choose auto, cpu or cuda.");
  if (!oneOf(["adam", "adamw"],md.optimizer)) add("model.optimizer", "Choose Adam or AdamW.");
  if (!oneOf(["mse", "huber"],md.loss)) add("model.loss", "Choose MSE or Huber.");
  numberInRange(md.learning_rate, "model.learning_rate", "Learning rate", 0.00001, 0.2);
  numberInRange(md.epochs, "model.epochs", "Epochs / boosting rounds", 1, 2000, true);
  numberInRange(md.batch_size, "model.batch_size", "Batch size", 16, 4096, true);
  numberInRange(md.hidden_size, "model.hidden_size", "Hidden size", 8, 512, true);
  numberInRange(md.num_layers, "model.num_layers", "GRU layers", 1, 4, true);
  numberInRange(md.dropout, "model.dropout", "Dropout", 0.0, 0.9);
  if (!oneOf(["none", "cosine", "plateau"],md.scheduler)) add("model.scheduler", "Choose none, cosine or plateau.");
  numberInRange(md.weight_decay, "model.weight_decay", "Weight decay", 0.0, 0.5);
  numberInRange(md.grad_clip, "model.grad_clip", "Gradient clipping", 0.0, 20.0);
  numberInRange(md.num_leaves, "model.num_leaves", "Number of leaves", 2, 255, true);
  numberInRange(md.max_depth, "model.max_depth", "Max tree depth", -1, 32, true);
  numberInRange(md.min_child_samples, "model.min_child_samples", "Minimum child samples", 5, 1000, true);
  numberInRange(md.feature_fraction, "model.feature_fraction", "Feature fraction", 0.1, 1.0);
  numberInRange(md.bagging_fraction, "model.bagging_fraction", "Bagging fraction", 0.1, 1.0);
  numberInRange(md.bagging_freq, "model.bagging_freq", "Bagging frequency", 0, 20, true);
  numberInRange(md.lambda_l1, "model.lambda_l1", "L1 regularisation", 0.0, 100.0);
  numberInRange(md.lambda_l2, "model.lambda_l2", "L2 regularisation", 0.0, 100.0);

  if (!oneOf(["chronological", "walk_forward"],va.method)) add("validation.method", "Choose chronological or walk_forward.");
  let ratiosOk = true;
  for (const [key, label] of [["train_ratio", "Training proportion"], ["val_ratio", "Validation proportion"], ["test_ratio", "Testing proportion"]]) {
    const ok = numberInRange(va[key], `validation.${key}`, label, 0.05, 0.9);
    ratiosOk = ratiosOk && ok;
  }
  if (ratiosOk) {
    const total = Number(va.train_ratio) + Number(va.val_ratio) + Number(va.test_ratio);
    if (Math.abs(total - 1.0) > 0.005) add("validation.train_ratio", `Training + validation + testing proportions must sum to 1.00 (currently ${total.toFixed(2)}).`);
  }
  if (typeof va.early_stopping !== "boolean") add("validation.early_stopping", "Early stopping must be true or false.");
  numberInRange(va.patience, "validation.patience", "Patience", 1, 200, true);
  numberInRange(va.min_delta, "validation.min_delta", "Minimum improvement", 0.0, 1.0);
  if (!oneOf(["val_loss", "val_rank_ic"],va.monitor)) add("validation.monitor", "Choose val_loss or val_rank_ic.");
  if (arch === "lightgbm" && va.monitor === "val_rank_ic") add("validation.monitor", "LightGBM early stopping supports validation loss only. Choose GRU to monitor Rank IC.");
  numberInRange(va.embargo_sessions, "validation.embargo_sessions", "Embargo", 0, 50, true);
  if (va.method === "walk_forward") {
    numberInRange(va.wf_folds, "validation.wf_folds", "Walk-forward folds", 2, 10, true);
    numberInRange(va.wf_val_sessions, "validation.wf_val_sessions", "Validation window", 5, 252, true);
    numberInRange(va.wf_step_sessions, "validation.wf_step_sessions", "Fold step", 1, 252, true);
  }
  // Keep the selected list referenced so linters know it is intentionally derived.
  void selectedList;
  return errors;
}

