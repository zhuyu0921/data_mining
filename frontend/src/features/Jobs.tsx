import { useCallback, useEffect, useRef, useState } from 'react';
import type { PageProps } from '../app/types';
import type { Job, Schedule, WorkflowRun } from '../api/types';

const terminal = new Set(['success', 'succeeded', 'failed', 'cancelled', 'canceled', 'skipped']);

export function Jobs({ api, project }: PageProps) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [workflows, setWorkflows] = useState<Array<{ id: string; name: string }>>([]);
  const [workflowId, setWorkflowId] = useState('');
  const [cron, setCron] = useState('0 * * * *');
  const [filter, setFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);
  const [runs, setRuns] = useState<WorkflowRun[]>([]);
  const requestVersion = useRef(0);
  const detailVersion = useRef(0);
  const canWrite = project.access !== 'view';

  const refresh = useCallback(async () => {
    const version = ++requestVersion.current;
    setLoading(true);
    try {
      const [jobItems, scheduleItems, workflowItems] = await Promise.all([
        api.request<Job[]>(`/jobs?project_id=${encodeURIComponent(project.id)}`),
        api.request<Schedule[]>(`/schedules?project_id=${encodeURIComponent(project.id)}`),
        api.request<Array<{ id: string; name: string }>>(`/workflows?project_id=${encodeURIComponent(project.id)}`),
      ]);
      if (requestVersion.current !== version) return;
      setJobs(jobItems); setSchedules(scheduleItems); setWorkflows(workflowItems); setError('');
    } catch (cause) { if (requestVersion.current === version) setError(cause instanceof Error ? cause.message : '无法加载任务'); }
    finally { if (requestVersion.current === version) setLoading(false); }
  }, [api, project.id]);

  useEffect(() => { void refresh(); }, [refresh]);

  async function cancel(job: Job) {
    setBusy(job.id); setError('');
    try { await api.request<Job>(`/jobs/${job.id}/cancel`, { method: 'POST' }); await refresh(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not cancel job'); }
    finally { setBusy(''); }
  }

  async function createSchedule(event: React.FormEvent) {
    event.preventDefault();
    if (!canWrite || !workflowId.trim()) return;
    setBusy('create'); setError('');
    try { await api.request<Schedule>(`/workflows/${encodeURIComponent(workflowId.trim())}/schedule`, { method: 'POST', body: JSON.stringify({ cron }) }); setWorkflowId(''); await refresh(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not create schedule'); }
    finally { setBusy(''); }
  }

  async function toggle(schedule: Schedule) {
    setBusy(schedule.id); setError('');
    try { await api.request<Schedule>(`/schedules/${schedule.id}`, { method: 'PATCH', body: JSON.stringify({ enabled: !schedule.enabled }) }); await refresh(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not update schedule'); }
    finally { setBusy(''); }
  }

  async function inspect(job: Job) {
    const version = ++detailVersion.current;
    setBusy(`detail:${job.id}`); setError(''); setRuns([]);
    try {
      const detail = await api.request<Job>(`/jobs/${job.id}`);
      if (detailVersion.current !== version) return;
      setSelectedJob(detail);
      if (detail.workflow_id) {
        const nextRuns = await api.request<WorkflowRun[]>(`/workflows/${detail.workflow_id}/runs`);
        if (detailVersion.current === version) setRuns(nextRuns);
      }
    } catch (cause) { if (detailVersion.current === version) setError(cause instanceof Error ? cause.message : '无法加载任务详情'); }
    finally { if (detailVersion.current === version) setBusy(''); }
  }

  const visibleJobs = filter === 'all' ? jobs : jobs.filter((job) => job.status.toLowerCase() === filter);

  return <div className="stack">
    <div className="page-heading"><div><span className="eyebrow">任务编排</span><h1>任务与调度</h1></div><button className="button" onClick={() => void refresh()} disabled={loading}>刷新</button></div>
    {error && <div className="error" role="alert">{error}</div>}
    {loading ? <div className="empty-state">正在载入任务和调度…</div> : <>
      <section className="panel"><div className="panel-header"><h2>任务记录</h2><label className="field">状态筛选<select value={filter} onChange={(event) => setFilter(event.target.value)}><option value="all">全部</option>{[...new Set(jobs.map((job) => job.status.toLowerCase()))].sort().map((state) => <option key={state} value={state}>{state}</option>)}</select></label></div><div className="panel-body">{visibleJobs.length === 0 ? <div className="empty-state">没有匹配的任务记录。</div> : <div className="table-wrap"><table className="data-table"><thead><tr><th>任务</th><th>工作流</th><th>状态</th><th>创建时间</th><th>错误</th><th>操作</th></tr></thead><tbody>{visibleJobs.map((job) => <tr key={job.id}><td><button className="button" aria-label={`查看任务 ${job.id}`} disabled={busy === `detail:${job.id}`} onClick={() => void inspect(job)}>{job.id}</button></td><td>{job.workflow_id ?? '—'}</td><td><span className={`tag ${['success', 'succeeded'].includes(job.status.toLowerCase()) ? 'success' : job.status === 'failed' ? 'warning' : ''}`}>{job.status}</span></td><td>{new Date(job.created_at).toLocaleString()}</td><td>{job.error ?? '—'}</td><td>{canWrite && !terminal.has(job.status.toLowerCase()) && <button className="button danger" aria-label={`取消任务 ${job.id}`} disabled={busy === job.id} onClick={() => void cancel(job)}>取消</button>}</td></tr>)}</tbody></table></div>}</div></section>
      {selectedJob && <section className="panel"><div className="panel-header"><h2>任务详情 · {selectedJob.id}</h2><button className="button" onClick={() => setSelectedJob(null)}>关闭</button></div><div className="panel-body stack"><p>状态：{selectedJob.status} · 类型：{selectedJob.kind}</p>{selectedJob.error && <div className="error" role="alert">{selectedJob.error}</div>}<h3>工作流运行历史</h3>{!selectedJob.workflow_id ? <p className="muted">此任务没有关联工作流。</p> : runs.length === 0 ? <p className="muted">没有工作流运行记录。</p> : runs.map((run) => <article className="panel" key={run.id}><div className="panel-header"><strong>{run.id}</strong><span className="tag">{run.status}</span></div><div className="panel-body"><time>{new Date(run.created_at).toLocaleString()}</time>{run.error && <p className="error">{run.error}</p>}<pre>{JSON.stringify(run.node_results, null, 2)}</pre></div></article>)}</div></section>}
      <div className="split"><section className="panel"><div className="panel-header"><h2>定时调度</h2><span className="muted">Cron 按 UTC 解释</span></div><div className="panel-body">{schedules.length === 0 ? <div className="empty-state">暂无调度。</div> : <div className="table-wrap"><table className="data-table"><thead><tr><th>工作流</th><th>Cron（UTC）</th><th>状态</th><th>操作</th></tr></thead><tbody>{schedules.map((schedule) => <tr key={schedule.id}><td>{workflows.find((workflow) => workflow.id === schedule.workflow_id)?.name ?? schedule.workflow_id}</td><td>{schedule.cron}</td><td>{schedule.enabled ? '已启用' : '已停用'}</td><td>{canWrite && <button className="button" aria-label={`${schedule.enabled ? '停用' : '启用'}调度 ${schedule.id}`} disabled={busy === schedule.id} onClick={() => void toggle(schedule)}>{schedule.enabled ? '停用' : '启用'}</button>}</td></tr>)}</tbody></table></div>}</div></section>
        <form className="panel" onSubmit={createSchedule}><div className="panel-header"><h2>创建调度</h2></div><div className="panel-body stack"><label className="field">工作流<select aria-label="工作流" value={workflowId} onChange={(event) => setWorkflowId(event.target.value)} required disabled={!canWrite || workflows.length === 0}><option value="">选择工作流</option>{workflows.map((workflow) => <option key={workflow.id} value={workflow.id}>{workflow.name}</option>)}</select></label><label className="field">Cron（UTC）<input aria-label="cron" value={cron} onChange={(event) => setCron(event.target.value)} required disabled={!canWrite} /></label><button className="button primary" type="submit" disabled={!canWrite || !workflowId || busy === 'create'}>创建调度</button>{workflows.length === 0 && <span className="muted">当前项目没有可调度的工作流。</span>}{!canWrite && <span className="muted">只读成员无法更改调度。</span>}</div></form>
      </div>
    </>}
  </div>;
}
