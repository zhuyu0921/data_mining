import { Activity, Database, GitBranch, ListChecks } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import type { PageProps } from '../app/types';
import type { Dataset, Job, Workflow } from '../api/types';
import { EmptyState, ErrorState, LoadingState } from '../components/AsyncState';
import { Button, PageHeading } from '../components/ui';

type OverviewData = { datasets: Dataset[]; workflows: Workflow[]; jobs: Job[] };

export function Overview({ api, project }: PageProps) {
  const [data, setData] = useState<OverviewData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const [datasets, workflows, jobs] = await Promise.all([
        api.request<Dataset[]>(`/projects/${project.id}/datasets`),
        api.request<Workflow[]>(`/workflows?project_id=${encodeURIComponent(project.id)}`),
        api.request<Job[]>(`/jobs?project_id=${encodeURIComponent(project.id)}`),
      ]);
      setData({ datasets, workflows, jobs });
    } catch (cause) { setError(cause instanceof Error ? cause.message : '项目数据读取失败'); }
    finally { setLoading(false); }
  }, [api, project.id]);
  useEffect(() => { void load(); }, [load]);

  return <>
    <PageHeading eyebrow="PROJECT / OVERVIEW" title="项目总览" detail={`当前工作区：${project.name}`} actions={<Button className="quiet" onClick={() => void load()} disabled={loading}>刷新数据</Button>} />
    {loading && !data ? <LoadingState label="正在读取项目资产…" /> : error && !data ? <ErrorState message={error} onRetry={() => void load()} /> : data && <>
      <section className="stats" aria-label="项目统计">
        <Stat icon={<Database aria-hidden="true" />} label="数据集" value={data.datasets.length} detail="当前项目可访问" />
        <Stat icon={<GitBranch aria-hidden="true" />} label="工作流" value={data.workflows.length} detail="已保存流程" />
        <Stat icon={<ListChecks aria-hidden="true" />} label="任务" value={data.jobs.length} detail="项目任务记录" />
        <Stat icon={<Activity aria-hidden="true" />} label="异常任务" value={data.jobs.filter((job) => ['failed', 'error'].includes(job.status.toLowerCase())).length} detail="需要关注" />
      </section>
      {error && <ErrorState message={error} onRetry={() => void load()} />}
      <div className="split">
        <section className="panel"><div className="panel-header"><h2>最近项目资产</h2><span className="muted">来自当前项目 API</span></div><div className="panel-body">
          {data.datasets.length === 0 && data.workflows.length === 0 && data.jobs.length === 0 ? <EmptyState title="暂无项目资产" detail="上传数据集或保存一个工作流后，资产会出现在这里。" /> : <div className="stack">
            {data.datasets.slice(0, 5).map((item) => <AssetRow key={`dataset-${item.id}`} kind="数据集" title={item.name} detail={new Date(item.created_at).toLocaleString()} />)}
            {data.workflows.slice(0, 5).map((item) => <AssetRow key={`workflow-${item.id}`} kind="工作流" title={item.name} detail={`版本 ${item.version}`} />)}
            {data.jobs.slice(0, 5).map((item) => <AssetRow key={`job-${item.id}`} kind="任务" title={item.kind} detail={item.status} tag={item.status} />)}
          </div>}
        </div></section>
        <section className="panel"><div className="panel-header"><h2>项目状态</h2><span className="muted">权限与执行</span></div><div className="panel-body stack"><div className="metric"><span>当前权限</span><span className="tag success">{project.access === 'owner' ? '所有者' : project.access === 'edit' ? '可编辑' : '只读'}</span></div><div className="metric"><span>失败任务</span><span>{data.jobs.filter((job) => ['failed', 'error'].includes(job.status.toLowerCase())).length}</span><div className="metric-bar"><span style={{ width: `${Math.min(100, data.jobs.length ? data.jobs.filter((job) => ['failed', 'error'].includes(job.status.toLowerCase())).length / data.jobs.length * 100 : 0)}%` }} /></div></div><p className="muted small">统计范围是当前项目服务端返回的授权资源。空项目不会填充演示数字。</p></div></section>
      </div>
    </>}
  </>;
}

function Stat({ icon, label, value, detail }: { icon: ReactNode; label: string; value: number; detail: string }) { return <div className="stat"><div className="stat-label"><span>{label}</span>{icon}</div><div className="stat-value">{value}</div><div className="stat-foot">{detail}</div></div>; }
function AssetRow({ kind, title, detail, tag }: { kind: string; title: string; detail: string; tag?: string }) { return <div className="toolbar" style={{ justifyContent: 'space-between', borderBottom: '1px solid #1a2b39', paddingBottom: 10 }}><div><strong style={{ fontSize: 11 }}>{title}</strong><div className="muted small">{kind} · {detail}</div></div>{tag && <span className="tag">{tag}</span>}</div>; }
