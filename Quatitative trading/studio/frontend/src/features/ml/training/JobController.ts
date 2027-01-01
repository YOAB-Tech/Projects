interface MlJob{job_id:string;kind?:string;status:string;model_id?:string;result?:{model_id?:string;name?:string};[key:string]:unknown}
interface LogResponse{log?:unknown}
interface TrainingResponse{job?:MlJob;history?:unknown[]}
interface JobsResponse{jobs?:MlJob[]}
interface JobResponse{job?:MlJob}
interface JobState{config:unknown;starting:boolean;trainingActionError:string;job: MlJob|null;jobHistory:unknown[];trainingFold:number|null;jobLog:string;jobLogJobId:string|null;jobLoadError:string|null;jobSeq:number;jobPollTimer:ReturnType<typeof setTimeout>|null;jobPollBusy:boolean;selectedJobId:string|null;activeJob:MlJob|null;jobs:MlJob[];jobsSeq:number;jobsLoaded:boolean;bootstrapTraining?:MlJob|null;handledTerminals:Set<string>;eval:{modelId:string|null;data:unknown;error:unknown;symbol:string|null};modelsUi:{highlight:string|null};predict:{modelId:string|null;detail:unknown;date:string};preview:{id:string|null;data:unknown;loading:boolean;error:unknown};tab:string}
type Callback=()=>void;
interface Dependencies{state:JobState;api:<T>(path:string,options?:RequestInit)=>Promise<T>;postJson:<T>(path:string,body:unknown)=>Promise<T>;postEmpty:<T>(path:string)=>Promise<T>;isVisible:()=>boolean;isJobActive:(status:string)=>boolean;canStart:()=>boolean;actionBlockReason:()=>string;renderLog:Callback;renderTrainingSummary:Callback;renderTraining:Callback;syncActionButtons:Callback;renderRecentJobs:Callback;refreshMeta:()=>Promise<unknown>;ensureDatasetPreview:()=>unknown;ensureEvaluation:(force:boolean)=>unknown;preparePredictTab:()=>unknown;setTab:(tab:string)=>void;emitToast:(message:string,type?:string)=>void;jobKindLabel:(job:MlJob)=>string}
function clone<T>(value:T):T{return value===undefined?value:JSON.parse(JSON.stringify(value)) as T}
function errText(error:unknown){return error instanceof Error?error.message:String(error||"Request failed")}
export function createMlJobController({state,api,postJson,postEmpty,isVisible,isJobActive,canStart,actionBlockReason,renderLog,renderTrainingSummary,renderTraining,syncActionButtons,renderRecentJobs,refreshMeta,ensureDatasetPreview,ensureEvaluation,preparePredictTab,setTab,emitToast,jobKindLabel}:Dependencies){
  async function fetchJobLog(jobId:string, seq:number) {
    try {
      const data = await api<LogResponse>(`/api/jobs/${encodeURIComponent(jobId)}/log`);
      if (seq !== state.jobSeq || state.selectedJobId !== jobId) return;
      state.jobLog = typeof data.log === "string" ? data.log : "";
      state.jobLogJobId = jobId;
      renderLog();
    } catch {
      if (seq === state.jobSeq && state.selectedJobId === jobId) {
        state.jobLog = "";
        state.jobLogJobId = jobId;
        renderLog();
      }
    }
  }

  /* -- Training center: job lifecycle & polling ----------------------------- */
  function setTrainingActionError(message:string) {
    state.trainingActionError = message || "";
    renderTrainingSummary();
  }
  function stopJobPolling() {
    if (state.jobPollTimer) {
      clearTimeout(state.jobPollTimer);
      state.jobPollTimer = null;
    }
  }
  function scheduleJobPoll(delay = 900) {
    stopJobPolling();
    if (!state.selectedJobId || !isVisible()) return;
    state.jobPollTimer = setTimeout(() => {
      state.jobPollTimer = null;
      void pollSelectedJob();
    }, delay);
  }
  function resumePolling() {
    if (state.job && isJobActive(state.job.status)) scheduleJobPoll(700);
  }
  function syncJobToList(job:MlJob|null) {
    if (!job || !job.job_id) return;
    const index = state.jobs.findIndex((item) => item.job_id === job.job_id);
    if (index >= 0) state.jobs[index] = { ...state.jobs[index], ...job };
    const active = state.jobs.find((item) => isJobActive(item.status));
    state.activeJob = active || (isJobActive(job.status) ? job : null);
  }
  async function attachJob(jobId:string, { knownJob = null }:{knownJob?:MlJob|null} = {}) {
    if (!jobId) return;
    const changed = state.selectedJobId !== jobId;
    state.selectedJobId = jobId;
    stopJobPolling();
    if (changed) {
      state.job = knownJob || null;
      state.jobHistory = [];
      state.trainingFold = null;
      state.jobLog = "";
      state.jobLogJobId = null;
      state.jobLoadError = null;
      state.trainingActionError = "";
    }
    const seq = ++state.jobSeq;
    if (changed) { renderTraining(); }
    try {
      const data = await api<TrainingResponse>(`/api/ml/training/${encodeURIComponent(jobId)}`);
      if (seq !== state.jobSeq || state.selectedJobId !== jobId) return;
      state.job = data.job || state.job;
      state.jobHistory = Array.isArray(data.history) ? data.history : [];
      state.jobLoadError = null;
      syncJobToList(state.job);
      renderTraining();
      void fetchJobLog(jobId, seq);
      if (state.job && isJobActive(state.job.status)) scheduleJobPoll(800);
      else syncActionButtons();
    } catch (error) {
      if (seq !== state.jobSeq || state.selectedJobId !== jobId) return;
      state.jobLoadError = errText(error);
      renderTraining();
      syncActionButtons();
    }
  }
  async function pollSelectedJob() {
    const jobId = state.selectedJobId;
    if (!jobId || !isVisible()) return;
    if (state.jobPollBusy) { scheduleJobPoll(900); return; }
    state.jobPollBusy = true;
    const seq = state.jobSeq;
    const previousStatus = state.job?.status || "";
    try {
      const data = await api<TrainingResponse>(`/api/ml/training/${encodeURIComponent(jobId)}`);
      if (seq !== state.jobSeq || state.selectedJobId !== jobId) { state.jobPollBusy = false; return; }
      state.job = data.job || state.job;
      state.jobHistory = Array.isArray(data.history) ? data.history : [];
      state.jobLoadError = null;
      syncJobToList(state.job);
      renderTraining();
      void fetchJobLog(jobId, seq);
      state.jobPollBusy = false;
      if (state.job && isJobActive(state.job.status)) {
        scheduleJobPoll(1000);
      } else {
        await handleJobTerminal(previousStatus, state.job);
      }
    } catch (error) {
      state.jobPollBusy = false;
      if (seq === state.jobSeq) {
        state.jobLoadError = errText(error);
        renderTraining();
        scheduleJobPoll(2400);
      }
    }
  }
  async function handleJobTerminal(previousStatus:string, job:MlJob|null) {
    if (!job) return;
    const key = `${job.job_id}:${job.status}`;
    state.trainingActionError = "";
    const cleanupActive = state.activeJob && state.activeJob.job_id === job.job_id && !isJobActive(job.status);
    if (cleanupActive) state.activeJob = null;
    if (state.handledTerminals.has(key)) { renderTraining(); return; }
    state.handledTerminals.add(key);
    const wasActive = isJobActive(previousStatus);
    if (!wasActive && job.status !== "failed" && job.status !== "cancelled" && job.status !== "interrupted") {
      // Initial attach to an already-finished job: nothing to refresh, just make sure buttons reflect it.
      syncActionButtons();
      return;
    }
    const newModelId = job.kind === "ml_train" && job.status === "completed" ? (job.model_id || job.result?.model_id || null) : null;
    if (newModelId) {
      state.eval.modelId = newModelId;
      state.eval.data = null;
      state.eval.error = null;
      state.eval.symbol = null;
      state.modelsUi.highlight = newModelId;
      state.predict.modelId = newModelId;
      state.predict.detail = null;
      state.predict.date = "";
    }
    if (job.kind === "ml_train" && job.status === "completed") {
      emitToast(`Training completed${job.result?.name ? `: ${job.result.name}` : ""}.`, "success");
    } else if (job.kind === "ml_prepare" && job.status === "completed") {
      emitToast("Dataset preparation completed.", "success");
    } else if (job.kind === "ml_sync" && job.status === "completed") {
      emitToast("Auxiliary data refresh completed.", "success");
    } else if (job.status === "failed") {
      emitToast(`${jobKindLabel(job)} failed. Review the error and log tail.`, "error");
    } else if (job.status === "cancelled") {
      emitToast("ML job cancelled.", "");
    }
    if (job.status === "completed") {
      try { await refreshMeta(); } catch { /* metadata refresh is best-effort */ }
      if (job.kind === "ml_prepare" || job.kind === "ml_sync") {
        state.preview = { id: null, data: null, loading: false, error: null };
        if (state.tab === "dataset") void ensureDatasetPreview();
      }
      if (newModelId) {
        if (state.tab === "evaluation") ensureEvaluation(true);
        if (state.tab === "predict") void preparePredictTab();
      }
    }
    try { await refreshJobs({ silent: true, attachActive: false }); } catch { /* keep last list */ }
    renderTraining();
    syncActionButtons();
  }
  async function refreshJobs({ silent = false, attachActive = true } = {}) {
    const seq = ++state.jobsSeq;
    try {
      const data = await api<JobsResponse>("/api/jobs");
      if (seq !== state.jobsSeq) return;
      const all = Array.isArray(data.jobs) ? data.jobs : [];
      const mlJobs = all.filter((job) => String(job.kind || "").startsWith("ml_"));
      state.jobs = mlJobs.slice(0, 10);
      state.jobsLoaded = true;
      state.activeJob = mlJobs.find((job) => isJobActive(job.status)) || null;
      if (attachActive) {
        const selected = state.jobs.find((job) => job.job_id === state.selectedJobId);
        if (!state.selectedJobId) {
          const initial = state.activeJob || state.bootstrapTraining || state.jobs[0] || null;
          if (initial) { void attachJob(initial.job_id, { knownJob: initial }); return; }
        } else if (state.activeJob && state.activeJob.job_id !== state.selectedJobId && (!state.job || !isJobActive(state.job.status))) {
          void attachJob(state.activeJob.job_id, { knownJob: state.activeJob });
          return;
        } else if (selected && state.job && selected.job_id === state.job.job_id) {
          // Keep the selected job's richer detail; if it finished while we were away, polling will collect terminal state.
        }
      }
      renderRecentJobs();
      syncActionButtons();
      if (!silent) emitToast("Recent ML jobs refreshed.");
    } catch (error) {
      if (!silent) emitToast(`Could not refresh jobs: ${errText(error)}`, "error");
    }
  }
  async function startTraining({ restart = false } = {}) {
    if (state.starting) return;
    if (!canStart()) {
      setTrainingActionError(actionBlockReason() || "Cannot start training yet.");
      emitToast(actionBlockReason() || "Cannot start training yet.", "error");
      return;
    }
    state.starting = true;
    state.trainingActionError = "";
    syncActionButtons();
    try {
      const data = await postJson<JobResponse>("/api/ml/train", { config: clone(state.config) });
      const job = data.job;
      if (!job || !job.job_id) throw new Error("The server did not return a training job.");
      state.activeJob = job;
      state.job = job;
      state.jobHistory = [];
      state.trainingFold = null;
      state.jobLog = "";
      state.jobLogJobId = null;
      state.jobLoadError = null;
      state.selectedJobId = job.job_id;
      state.starting = false;
      await refreshJobs({ silent: true, attachActive: false });
      setTab("training");
      renderTraining();
      syncActionButtons();
      emitToast(restart ? "Training restarted with the current draft." : "Training started.", "success");
      void attachJob(job.job_id, { knownJob: job });
    } catch (error) {
      state.starting = false;
      const message = `Could not start training: ${errText(error)}`;
      setTrainingActionError(message);
      emitToast(message, "error");
      try { await refreshJobs({ silent: true, attachActive: false }); } catch { /* ignore */ }
      syncActionButtons();
    }
  }
  async function startDataJob(kind:"sync"|"prepare") {
    if (state.starting) return;
    if (!canStart()) {
      const reason = actionBlockReason() || "Cannot start this data job yet.";
      setTrainingActionError(reason);
      emitToast(reason, "error");
      return;
    }
    state.starting = true;
    state.trainingActionError = "";
    syncActionButtons();
    const path = kind === "sync" ? "/api/ml/data/sync" : "/api/ml/dataset/prepare";
    try {
      const data = await postJson<JobResponse>(path, { config: clone(state.config) });
      const job = data.job;
      if (!job || !job.job_id) throw new Error("The server did not return a job.");
      state.activeJob = job;
      state.job = job;
      state.jobHistory = [];
      state.trainingFold = null;
      state.jobLog = "";
      state.jobLogJobId = null;
      state.jobLoadError = null;
      state.selectedJobId = job.job_id;
      state.starting = false;
      await refreshJobs({ silent: true, attachActive: false });
      setTab("training");
      renderTraining();
      syncActionButtons();
      emitToast(kind === "sync" ? "Data refresh started." : "Dataset preparation started.", "success");
      void attachJob(job.job_id, { knownJob: job });
    } catch (error) {
      state.starting = false;
      const message = `Could not start ${kind === "sync" ? "data refresh" : "dataset preparation"}: ${errText(error)}`;
      setTrainingActionError(message);
      emitToast(message, "error");
      try { await refreshJobs({ silent: true, attachActive: false }); } catch { /* ignore */ }
      syncActionButtons();
    }
  }
  async function cancelSelectedJob() {
    const job = state.job;
    if (!job || !isJobActive(job.status)) return;
    try {
      const data = await postEmpty<JobResponse>(`/api/jobs/${encodeURIComponent(job.job_id)}/cancel`);
      if (data.job) { state.job = data.job; syncJobToList(state.job); }
      state.trainingActionError = "";
      emitToast("Cancellation requested. The worker will stop at its next safe checkpoint.");
      renderTraining();
      scheduleJobPoll(500);
    } catch (error) {
      const message = `Could not cancel job: ${errText(error)}`;
      setTrainingActionError(message);
      emitToast(message, "error");
    }
  }
  async function retrySelectedJob() {
    const job = state.job;
    if (!job || state.activeJob || isJobActive(job.status)) {
      emitToast(state.activeJob ? "Another ML job is active. Wait for it to finish first." : "This job is not in a retryable state.", "error");
      return;
    }
    try {
      const data = await postEmpty<JobResponse>(`/api/jobs/${encodeURIComponent(job.job_id)}/retry`);
      const next = data.job;
      if (!next || !next.job_id) throw new Error("The server did not return the retried job.");
      state.activeJob = next;
      state.job = next;
      state.jobHistory = [];
      state.trainingFold = null;
      state.jobLog = "";
      state.jobLogJobId = null;
      state.jobLoadError = null;
      state.trainingActionError = "";
      state.selectedJobId = next.job_id;
      await refreshJobs({ silent: true, attachActive: false });
      setTab("training");
      renderTraining();
      syncActionButtons();
      emitToast("Retry started with the job's stored configuration snapshot.", "success");
      void attachJob(next.job_id, { knownJob: next });
    } catch (error) {
      const message = `Could not retry job: ${errText(error)}`;
      setTrainingActionError(message);
      emitToast(message, "error");
    }
  }

  return {fetchJobLog,setTrainingActionError,stopJobPolling,scheduleJobPoll,resumePolling,syncJobToList,attachJob,pollSelectedJob,handleJobTerminal,refreshJobs,startTraining,startDataJob,cancelSelectedJob,retrySelectedJob};
}
