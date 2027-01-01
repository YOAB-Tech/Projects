import {finiteNumber as finite} from '../../../shared/format';
import {epochLineChartSvg} from '../evaluation/PlotModels';
import type {TrainingView,TrainingJobView} from './TrainingSummary';
interface Progress{percent?:number;folds?:number;fold?:number;epochs?:number;epoch?:number;train_loss?:number;val_loss?:number;elapsed_seconds?:number;eta_seconds?:number;best_epoch?:number;total?:number;done?:number}
interface TrainingJob{job_id:string;kind?:string;status:string;label?:string;model_id?:string;model_name?:string;dataset_id?:string;created_at?:string;progress?:Progress;result?:{architecture?:string;model_id?:string;folds?:number;name?:string;dataset_id?:string;metrics?:Record<string,number>;counts?:{samples_with_valid_target?:number}};stage?:string;elapsed_seconds?:number;eta_seconds?:number;error?:string}
interface HistoryEntry{fold?:number;epoch?:number;train_loss?:number;val_loss?:number;best_epoch?:number}
interface State{job:TrainingJob|null;activeJob:TrainingJob|null;jobs:TrainingJob[];jobsLoaded:boolean;selectedJobId:string|null;models:{model_id:string;architecture?:string}[];jobHistory:HistoryEntry[];trainingFold:number|null;jobLog:string;jobLogJobId:string|null;trainingActionError?:string;jobLoadError?:string|null}
type UI=Pick<typeof import('../../../index'),'renderMlJobs'|'renderMlTraining'|'renderMlOptions'|'renderMlPlot'>;
type Format=(v:unknown,digits?:number,signed?:boolean)=>string;
interface Dependencies{state:State;ui:UI;byId:(id:string)=>HTMLElement|null;root:HTMLElement;isJobActive:(status:string|undefined)=>boolean;jobStatusClass:(status:string)=>string;jobStatusLabel:(status:string)=>string;fmtInt:Format;fmtDateTime:Format;fmtSig:Format;fmtDuration:Format;fmtEta:Format;fmtPct:Format;shortId:(v:unknown,head?:number,tail?:number)=>string;handleAction:(action:string,element:HTMLElement|null)=>unknown;goToTab:(tab:string)=>void;attachJob:(id:string)=>void;syncActionButtons:()=>void}
export function createMlTrainingView({state,ui,byId,root,isJobActive,jobStatusClass,jobStatusLabel,fmtInt,fmtDateTime,fmtSig,fmtDuration,fmtEta,fmtPct,shortId,handleAction,goToTab,attachJob,syncActionButtons}:Dependencies){
  function isVisible() {
    return !root.hidden && Boolean(byId("mlWorkspaceBody") && !byId("mlWorkspaceBody")!.hidden);
  }
  function jobKindLabel(job:TrainingJob|null) {
    if (!job) return "ML job";
    if (job.kind === "ml_train") return "Training";
    if (job.kind === "ml_sync") return "Data sync";
    if (job.kind === "ml_prepare") return "Dataset preparation";
    return "ML job";
  }
  function jobArchitecture(job:TrainingJob|null) {
    if (!job) return null;
    if (job.result?.architecture) return job.result.architecture;
    const modelId = job.model_id || job.result?.model_id;
    const model = state.models.find((item) => item.model_id === modelId);
    return model?.architecture || null;
  }
  function progressInfo(job:TrainingJob|null) {
    const progress = job?.progress || {};
    let percent = finite(progress.percent);
    if (percent === null) {
      if (job?.status === "completed") percent = 100;
      else if (isJobActive(job?.status) && job?.kind === "ml_train") {
        const folds = Math.max(1, finite(progress.folds) || 1);
        const fold = Math.max(0, finite(progress.fold) || 0);
        const epochs = finite(progress.epochs) || 0;
        const epoch = finite(progress.epoch) || 0;
        percent = epochs > 0 ? Math.min(99, ((Math.max(0, fold - 1) + epoch / epochs) / folds) * 100) : 0;
      } else percent = job?.status === "running" ? 2 : 0;
    }
    return Math.max(0, Math.min(100, percent));
  }
  function renderRecentJobs(){
    const target=byId("mlRecentJobs");if(!target)return;
    ui.renderMlJobs(target,state.jobs.slice(0,8).map(job=>({id:job.job_id,selected:job.job_id===state.selectedJobId,label:job.label||`${jobKindLabel(job)} | ${job.job_id}`,meta:`${fmtDateTime(job.created_at)} | ${jobKindLabel(job)} | ${job.job_id}`,statusClass:jobStatusClass(job.status),statusLabel:jobStatusLabel(job.status)})),state.jobsLoaded,attachJob);
  }
  function renderTrainingSummary() {
    const target = byId("mlTrainingSummary");
    if (!target) return;
    const view:TrainingView = {job:null, activeJob:state.activeJob?.job_id || "", actionError:state.trainingActionError || "", loadError:state.jobLoadError || ""};
    const actions = {action:(action:string)=>void handleAction(action,null), goto:goToTab};
    const job = state.job;
    if (!job) { ui.renderMlTraining(target, view, actions); return; }
    const progress = job.progress || {};
    const percent = progressInfo(job);
    const active = isJobActive(job.status);
    const arch = jobArchitecture(job);
    const isTrain = job.kind === "ml_train";
    const result = job.result || {};
    const modelId = job.model_id || result.model_id || null;
    const stageText = job.stage || (job.status === "queued" ? "Queued" : jobStatusLabel(job.status));
    const elapsed = finite(job.elapsed_seconds ?? progress.elapsed_seconds);
    const eta = finite(job.eta_seconds ?? progress.eta_seconds);
    const foldLabel = progress.folds !== undefined ? `${fmtInt(progress.fold)} / ${fmtInt(progress.folds)}` : (result.folds ?? "-");
    const epochLabel = arch === "lightgbm" ? "Boosting round" : arch === "gru" ? "Epoch" : "Epoch / round";
    const epochValue = progress.epochs !== undefined ? `${fmtInt(progress.epoch)} / ${fmtInt(progress.epochs)}` : "-";
    const trainLoss = finite(progress.train_loss);
    const valLoss = finite(progress.val_loss);
    const stats:TrainingJobView["stats"] = isTrain ? [
      ["Status",jobStatusLabel(job.status),job.kind || ""],
      [epochLabel,epochValue,"current of cap"],
      ["Fold",foldLabel,"walk-forward / published fold"],
      ["Train loss",trainLoss === null ? "-" : fmtSig(trainLoss,5),"standardised target"],
      ["Validation loss",valLoss === null ? "-" : fmtSig(valLoss,5),"monitored on validation"],
      ["Best epoch",progress.best_epoch !== undefined && progress.best_epoch !== null ? fmtInt(progress.best_epoch) : "-","checkpoint kept"],
      ["Elapsed",fmtDuration(elapsed),"wall clock"],
      ["ETA",active ? (eta === null ? "estimating..." : fmtEta(eta)) : "-",active ? "remaining estimate" : "job finished"],
    ] : [
      ["Status",jobStatusLabel(job.status),job.kind || ""],
      ["Stage",job.stage || "-","current phase"],
      ["Completed",progress.total !== undefined ? `${fmtInt(progress.done)} / ${fmtInt(progress.total)}` : "-","items in phase"],
      ["Elapsed",fmtDuration(elapsed),"wall clock"],
    ];
    let resultTitle = "", resultDetail = "";
    if (job.status === "completed") {
      if (isTrain) {
        const name=result.name || job.model_name || "model", test=result.metrics || {};
        resultTitle="Training completed" + (name ? " | " + name : "");
        resultDetail=[`MAE ${fmtPct(test.mae,2,false)}`,`RMSE ${fmtPct(test.rmse,2,false)}`,`R2 ${fmtSig(test.r2,3)}`,`Rank IC ${fmtSig(test.rank_ic,4)}`].join(" | ") + (modelId ? " | model " + shortId(modelId,12,6) : "");
      } else if (job.kind === "ml_prepare") {
        const datasetId=job.dataset_id || result.dataset_id || "";
        resultTitle="Dataset prepared";
        resultDetail=(datasetId ? "fingerprint " + shortId(datasetId,16,8) : "Prepared dataset is ready.") + " " + (result.counts?.samples_with_valid_target !== undefined ? "| " + fmtInt(result.counts.samples_with_valid_target) + " valid-target samples" : "");
      } else if (job.kind === "ml_sync") {
        resultTitle="Data sync completed";
        resultDetail="Auxiliary caches were refreshed for the selected universe. Availability badges and coverage reflect the new state.";
      }
    }
    view.job={id:job.job_id, kind:job.kind || "",kindLabel:jobKindLabel(job),label:job.label || `${jobKindLabel(job)} | ${job.job_id}`,
      status:job.status,statusClass:jobStatusClass(job.status),statusLabel:jobStatusLabel(job.status),stage:stageText,percent,active,
      architecture:arch || "",modelId:modelId ? shortId(modelId,12,6) : "",stats,error:job.error || "",resultTitle,resultDetail};
    ui.renderMlTraining(target, view, actions);
  }
  function renderLossPanel() {
    const chartTarget = byId("mlLossChart");
    const select = byId("mlLossFold") as HTMLSelectElement|null;
    if (!chartTarget || !select) return;
    const job = state.job;
    const history = Array.isArray(state.jobHistory) ? state.jobHistory : [];
    const groups = new Map<number,HistoryEntry[]>();
    for (const entry of history) {
      if (!entry) continue;
      const fold = Number.isFinite(Number(entry.fold)) ? Number(entry.fold) : 1;
      if (!groups.has(fold)) groups.set(fold, []);
      groups.get(fold)!.push(entry);
    }
    const folds = [...groups.keys()].sort((a, b) => a - b);
    if (!folds.length || !job) {
      select.disabled = true;
      ui.renderMlOptions(select,[{value:"",label:"-"}],"");
      state.trainingFold = null;
      ui.renderMlPlot(chartTarget,{message:job?"No loss history has been logged yet. Values stream while training runs.":"Start training to stream train and validation loss."},"loss");
      return;
    }
    const currentFold = finite(job.progress?.fold);
    const publishedFold = job.kind === "ml_train" && job.status === "completed" ? folds[folds.length - 1] : null;
    let selected = Number(state.trainingFold);
    if (!folds.includes(selected)) {
      selected = currentFold!==null && currentFold!==0 && folds.includes(currentFold) ? currentFold : folds[folds.length - 1];
    }
    state.trainingFold = selected;
    select.disabled = folds.length < 2;
    ui.renderMlOptions(select,folds.map((fold) => {
      const tags = [];
      if (fold === currentFold && isJobActive(job.status)) tags.push("current");
      if (fold === publishedFold || (fold === folds[folds.length - 1] && folds.length > 1 && job.status === "completed")) tags.push("published");
      return {value:String(fold),label:`Fold ${fold}${tags.length ? ` | ${tags.join(" / ")}` : ""}`};
    }),String(selected));
    const entries = groups.get(selected)!.slice().sort((a, b) => Number(a.epoch) - Number(b.epoch));
    const trainPoints = entries.map((entry) => ({ x: Number(entry.epoch), y: finite(entry.train_loss) }));
    const valPoints = entries.map((entry) => ({ x: Number(entry.epoch), y: finite(entry.val_loss) }));
    const last = entries[entries.length - 1] || {};
    const bestEpoch = finite(last.best_epoch);
    const arch = jobArchitecture(job);
    const totalFolds = Math.max(folds.length, finite(job.progress?.folds) || 0);
    const svg = epochLineChartSvg({
      series: [
        { name: "Train loss", className: "ml-line-train", dotClass: "ml-dot-train", points: trainPoints },
        { name: "Validation loss", className: "ml-line-val", dotClass: "ml-dot-val", points: valPoints },
      ],
      bestEpoch: bestEpoch === null ? undefined : bestEpoch,
      xLabel: arch === "lightgbm" ? "Boosting round" : "Epoch",
      yLabel: "Loss (standardised)",
      ariaLabel: `Train and validation loss for fold ${selected}`,
    });
    if (!svg) {
      ui.renderMlPlot(chartTarget,{message:"Loss history exists but contains no finite values yet."},"loss");
      return;
    }
    const foldNote = folds.length > 1
      ? `Fold ${selected} of ${totalFolds || folds.length}${selected === publishedFold ? " | published fold" : ""}${isJobActive(job.status) && selected === currentFold ? " | currently training" : ""}`
      : `Single ${job.kind === "ml_train" ? "chronological" : "training"} fold`;
    ui.renderMlPlot(chartTarget,{chart:svg,legend:[["key-train","Train loss"],["key-val","Validation loss"]],
      heading:`${foldNote} | ${entries.length} ${arch==="lightgbm"?"rounds":"epochs"} logged${bestEpoch!==null?" | best "+fmtInt(bestEpoch):""}`,
      note:`Axis: ${arch==="lightgbm"?"boosting round":"epoch"} against loss in standardised target space (lower is better). Hover points for values. ${folds.length>1?"Use the Fold selector to inspect another walk-forward fold.":""}`},"loss");
  }
  function renderLog() {
    const pre = byId("mlTrainingLog");
    const meta = byId("mlTrainingLogMeta");
    if (!pre || !meta) return;
    const job = state.job;
    if (!job) {
      meta.textContent = "No job selected";
      pre.textContent = "No log output yet.";
      return;
    }
    meta.textContent = `${job.job_id} | ${jobStatusLabel(job.status)}`;
    if (state.jobLogJobId !== job.job_id) {
      pre.textContent = "Loading log tail...";
      return;
    }
    const atBottom = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 36;
    pre.textContent = state.jobLog && state.jobLog.trim() ? state.jobLog : "No log output yet.";
    if (atBottom || pre.dataset.job !== job.job_id) {
      pre.scrollTop = pre.scrollHeight;
      pre.dataset.job = job.job_id;
    }
  }
  function renderTraining() {
    renderTrainingSummary();
    renderRecentJobs();
    renderLossPanel();
    renderLog();
    syncActionButtons();
  }
return {isVisible,jobKindLabel,jobArchitecture,progressInfo,renderRecentJobs,renderTrainingSummary,renderLossPanel,renderLog,renderTraining};
}
