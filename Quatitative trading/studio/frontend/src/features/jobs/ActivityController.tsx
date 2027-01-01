import {mount} from '../../app/portal-root';
import {JobList} from '../../components';
export interface StudioJob{job_id:string;kind:string;status:string;label?:string;cancellable?:boolean;elapsed_seconds?:number;started_at?:string;created_at?:string;stage?:string;run_id?:string;error?:string;output_directory?:string;log_file?:string;[key:string]:unknown}
function isStudioJob(value:unknown):value is StudioJob{if(!value||typeof value!=='object')return false;const v=value as Record<string,unknown>;return [v.job_id,v.kind,v.status].every(x=>typeof x==='string'&&Boolean(x.trim()))}
export const validJobs=(jobs:unknown)=>Array.isArray(jobs)?jobs.filter(isStudioJob):[];
export const activeJob=(job:StudioJob)=>['queued','running','cancellation_requested'].includes(job.status);
interface State{jobs:StudioJob[];drawerOpen:boolean;selectedJobId:string|null;knownJobStates:Map<string,string>;activeWorkspace:string;view:string}
interface LogView{jobId:string;following:boolean;start:number;loadingEarlier:boolean}
interface LogPayload{job?:StudioJob;log?:string;log_start?:number}
interface Dependencies{state:State;api:<T>(path:string,options?:RequestInit)=>Promise<T>;showToast:(message:string,type:string)=>void;formatDate:(v:unknown)=>string;openRun:(source:string,id:string)=>unknown;layout:()=>void;renderHome:()=>void;onHistoryRefresh:()=>Promise<unknown>;loadRuns:()=>Promise<unknown>}
const get=<T extends HTMLElement=HTMLElement>(selector:string,root:ParentNode=document)=>root.querySelector<T>(selector)!;
const errorText=(error:unknown)=>error instanceof Error?error.message:String(error);
export function createActivityController({state,api,showToast,formatDate,openRun,layout,renderHome,onHistoryRefresh,loadRuns}:Dependencies){
  function setDrawer(open:boolean) {
    state.drawerOpen = Boolean(open);
    const drawer = get("#activityDrawer");
    drawer.classList.toggle("is-open", state.drawerOpen);
    drawer.setAttribute("aria-hidden", String(!state.drawerOpen));
    get("#activityButton").setAttribute("aria-expanded", String(state.drawerOpen));
    drawer.inert = !state.drawerOpen;
    layout();
    if (state.drawerOpen) {
      if (get<HTMLDetailsElement>("#logConsole").open) void loadSelectedLog();
      else get<HTMLDetailsElement>("#logConsole").open = true;
    }
  }

  function openActivity(force = false) {
    if (force || !state.drawerOpen) setDrawer(true);
  }

  function jobElapsed(job:StudioJob) {
    if (typeof job.elapsed_seconds==="number" && Number.isFinite(job.elapsed_seconds)) return `${job.elapsed_seconds.toFixed(1)} s`;
    const started = job.started_at || job.created_at;
    const date = started ? new Date(started) : null;
    if (!date || Number.isNaN(date.getTime())) return "";
    if (!activeJob(job)) return "";
    return `${Math.max(0, Math.round((Date.now() - date.getTime()) / 1000))} s elapsed`;
  }

  const pendingStops = new Set<string>();

  async function selectJob(id:string) {
    state.selectedJobId = id;
    renderActivity();
    if (get<HTMLDetailsElement>("#logConsole").open) await loadSelectedLog();
    else get<HTMLDetailsElement>("#logConsole").open = true;
  }

  async function cancelJob(id:string) {
    const job = state.jobs.find(item => item.job_id === id);
    if (!job?.cancellable || pendingStops.has(id)) return;
    if (!window.confirm(`Stop ${job.label} (${id}) at its next safe checkpoint?`)) return;
    pendingStops.add(id);
    renderActivity();
    try {
      const result = await api<{job:StudioJob}>(`/api/jobs/${encodeURIComponent(id)}/cancel`, {method:"POST"});
      state.jobs = state.jobs.map(item => item.job_id === id ? result.job : item);
    } catch (error) { showToast(errorText(error), "error"); }
    finally { pendingStops.delete(id); renderActivity(); }
  }

  const jobActions = {select:selectJob,cancel:cancelJob,open:openRun};

  function renderActivity() {
    const list = get("#activityList");
    const active = state.jobs.filter((job) => activeJob(job)).length;
    const badge = get("#activeJobCount");
    badge.hidden = active === 0;
    badge.textContent = String(active);
    get("#activityButton > span").textContent = active ? "Active jobs" : "Jobs";
    if (!state.jobs.length) {
      mount(list,<JobList rows={[]} actions={jobActions}/>);
      renderLogEmpty();
      return;
    }
    if (!state.selectedJobId || !state.jobs.some((job) => job.job_id === state.selectedJobId)) {
      state.selectedJobId = state.jobs[0].job_id;
    }
    const rows=state.jobs.map(job => ({
      id: job.job_id, selected: job.job_id === state.selectedJobId, label: job.label || job.kind,
      status: job.status, statusLabel: job.status.replaceAll("_", " "),
      meta: [job.stage, jobElapsed(job)].filter(Boolean).join(" · ") || formatDate(job.created_at),
      runId: job.run_id || null, kind: job.kind, cancel: Boolean(job.cancellable),
      cancelDisabled: pendingStops.has(job.job_id), cancelLabel: `Stop ${job.label ?? ""} ${job.job_id}`,
      result: job.status === "completed" && Boolean(job.run_id),
    }));mount(list,<JobList rows={rows} actions={jobActions}/>);
  }

  let logView:LogView|null = null;

  function renderLogEmpty() {
    if (logView) {
      // A Page Up animation can outlive the job it started on.
      const output = get("#logOutput");
      output.replaceWith(output.cloneNode(false));
    }
    logView = null;
    get("#logLatest").hidden = true;
    get("#logJobLabel").textContent = "No job selected";
    get("#logStatus").textContent = "";
    get("#logStage").textContent = "No active stage";
    get("#logDirectory").textContent = "";
    const retry = get("#retryJob");
    if (retry) retry.hidden = true;
  }

  function extractStage(log:unknown) {
    const lines = String(log || "").split(/\r?\n/).filter(Boolean);
    for (let index = lines.length - 1; index >= 0; index -= 1) {
      const line = lines[index].trim();
      if (/^\[(STAGE|PREPARE|QUICK|REPLAY|SEARCH|STUDIO|DONE|RUN)/i.test(line)) {
        return line.slice(0, 180);
      }
    }
    return "Worker starting";
  }

  function followLog() {
    if (!logView) return;
    logView.following = true;
    get("#logLatest").hidden = true;
    const output = get("#logOutput");
    output.scrollTop = output.scrollHeight;
    void loadSelectedLog();
  }

  async function onLogScroll(event:Event) {
    const view = logView;
    const output = event.currentTarget as HTMLElement;
    if (!view || !output.clientHeight) return;
    if (output.scrollHeight - output.scrollTop - output.clientHeight <= 2) {
      if (!view.following) followLog();
      return;
    }
    view.following = false;
    get("#logLatest").hidden = false;
    if (output.scrollTop > 48 || !view.start || view.loadingEarlier) return;
    view.loadingEarlier = true;
    try {
      const page = await api<LogPayload>(`/api/jobs/${encodeURIComponent(view.jobId)}/log?before=${view.start}`);
      if (view !== logView || view.following || !output.clientHeight) return;
      const height = output.scrollHeight;
      const top = output.scrollTop;
      output.prepend(document.createTextNode(page.log||""));
      view.start = page.log_start||0;
      output.scrollTop = top + output.scrollHeight - height;
    } catch (error) {
      if (view === logView) showToast(errorText(error), "error");
    } finally {
      view.loadingEarlier = false;
    }
  }

  async function loadSelectedLog() {
    const job = state.jobs.find((item) => item.job_id === state.selectedJobId);
    if (!job) {
      renderLogEmpty();
      return;
    }
    if (logView?.jobId !== job.job_id) {
      renderLogEmpty();
      logView = { jobId: job.job_id, following: true, start: 0, loadingEarlier: false };
      get("#logOutput").addEventListener("scroll", onLogScroll);
    }
    const view = logView;
    const output = get("#logOutput");
    get("#logJobLabel").textContent = `${job.label || job.kind} · ${job.job_id}`;
    get("#logStatus").textContent = job.status;
    try {
      const payload = await api<LogPayload>(`/api/jobs/${encodeURIComponent(job.job_id)}/log`);
      if (view !== logView || state.selectedJobId !== job.job_id) return;
      const latest = payload.job || job;
      get("#logDirectory").textContent = [
        latest.output_directory && `Run output: ${latest.output_directory}`,
        latest.log_file && `Log: ${latest.log_file}`,
      ].filter(Boolean).join("\n");
      get("#logStatus").textContent = latest.status;
      const retry = get("#retryJob");
      if (retry) retry.hidden = !["failed", "cancelled", "interrupted"].includes(latest.status);
      get("#logStage").textContent = latest.error || latest.stage || extractStage(payload.log);
      // The live tail can slide forward on every poll. Keep the reader's page intact.
      if (!view.following) return;
      const text = payload.log || (
        latest.status === "queued"
          ? "The worker is queued."
          : "The worker has not written output yet."
      );
      if (output.textContent !== text) output.textContent = text;
      view.start = payload.log_start || 0;
      output.scrollTop = output.scrollHeight;
    } catch (error) {
      if (view !== logView) return;
      get("#logStatus").textContent = "unavailable";
      if (!output.textContent) output.textContent = errorText(error);
    }
  }

  let jobsPolling = false;
  async function refreshJobs() {
    if (jobsPolling) return;
    jobsPolling = true;
    try {
      const payload = await api<{jobs:unknown}>("/api/jobs");
      const previous = state.knownJobStates;
      let completedNew = false;
      let completedJob:StudioJob|null = null;
      let historyUpdated = false;
      const jobs = validJobs(payload.jobs);
      for(const job of jobs){
        const old = previous.get(job.job_id);
        if (old && old !== job.status) {
          if (job.status === "completed") {
            showToast(`${job.label} completed${job.run_id ? ` · ${job.run_id}` : ""}.`, "success");
            if (job.kind === "refresh") {
              historyUpdated = true;
            } else {
              completedNew = true;
              if (job.job_id === state.selectedJobId) completedJob = job;
            }
          } else if (job.status === "cancelled") {
            showToast(`${job.label} cancelled.`, "success");
          } else if (["failed", "interrupted"].includes(job.status)) {
            showToast(`${job.label} failed: ${job.error || "check Activity log"}`, "error");
          }
        }
        previous.set(job.job_id, job.status);
      }
      state.jobs = jobs;
      renderActivity();
      renderHome();
      if (state.drawerOpen && get<HTMLDetailsElement>("#logConsole").open) await loadSelectedLog();
      if (historyUpdated) {
        await onHistoryRefresh();
      }
      if (completedNew) {
        await loadRuns();
        if (completedJob?.run_id && state.activeWorkspace === "backtests" && ["quick", "replay", "search"].includes(state.view) && completedJob.job_id === state.selectedJobId) {
          const source = completedJob.kind === "quick"
            ? "studio"
            : completedJob.kind === "replay"
              ? "replay"
              : "search";
          await openRun(source, completedJob.run_id);
        }
      }
    } catch {
      // The connection indicator already reports server failures.
    } finally {
      jobsPolling = false;
    }
  }

  function bindControls(){
    get("#activityButton").addEventListener("click",()=>setDrawer(!state.drawerOpen));
    get("#closeActivity").addEventListener("click",()=>setDrawer(false));
    get<HTMLDetailsElement>("#logConsole").addEventListener("toggle",()=>{if(get<HTMLDetailsElement>("#logConsole").open)void loadSelectedLog()});
    window.addEventListener("resize",()=>{const output=get("#logOutput");if(logView?.following&&output.clientHeight)output.scrollTop=output.scrollHeight});
    get("#logLatest").addEventListener("click",()=>{get("#logOutput").focus({preventScroll:true});followLog()});
  }
  return {setDrawer,openActivity,selectJob,cancelJob,renderActivity,loadSelectedLog,refreshJobs,bindControls};
}
