import { Component, lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { ErrorInfo, ReactNode } from 'react';
import { Activity, Boxes, Cable, Database, GitBranch, LayoutDashboard, ListChecks, Orbit, UsersRound } from 'lucide-react';
import { ApiClient } from '../api/client';
import type { Project, Session } from '../api/types';
import { EmptyState, ErrorState, LoadingState } from '../components/AsyncState';
import type { PageProps } from './types';

const Overview = lazy(() => import('../features/Overview').then((m) => ({ default: m.Overview })));
const DataCenter = lazy(() => import('../features/DataCenter').then((m) => ({ default: m.DataCenter })));
const Connections = lazy(() => import('../features/Connections').then((m) => ({ default: m.Connections })));
const SqlWorkbench = lazy(() => import('../features/SqlWorkbench').then((m) => ({ default: m.SqlWorkbench })));
const WorkflowEditor = lazy(() => import('../features/WorkflowEditor').then((m) => ({ default: m.WorkflowEditor })));
const Jobs = lazy(() => import('../features/Jobs').then((m) => ({ default: m.Jobs })));
const Packages = lazy(() => import('../features/Packages').then((m) => ({ default: m.Packages })));
const Members = lazy(() => import('../features/Members').then((m) => ({ default: m.Members })));

type Route = 'overview' | 'data' | 'connections' | 'sql' | 'workflows' | 'jobs' | 'packages' | 'members';
const routes: { id: Route; label: string; icon: typeof LayoutDashboard }[] = [
  { id: 'overview', label: '项目总览', icon: LayoutDashboard },
  { id: 'data', label: '数据中心', icon: Database },
  { id: 'sql', label: 'SQL 工作台', icon: Activity },
  { id: 'workflows', label: '可视化工作流', icon: GitBranch },
  { id: 'jobs', label: '任务与调度', icon: ListChecks },
  { id: 'packages', label: '算法中心', icon: Boxes },
  { id: 'members', label: '项目成员', icon: UsersRound },
];
const routeComponents: Record<Route, React.LazyExoticComponent<React.ComponentType<PageProps>>> = {
  overview: Overview, data: DataCenter, connections: Connections, sql: SqlWorkbench, workflows: WorkflowEditor, jobs: Jobs, packages: Packages, members: Members,
};
const routeLabels: Record<Route, string> = { overview: '项目总览', data: '数据中心', connections: '数据源连接', sql: 'SQL 工作台', workflows: '可视化工作流', jobs: '任务与调度', packages: '算法中心', members: '项目成员' };
const routeIds = new Set<Route>(['overview', 'data', 'connections', 'sql', 'workflows', 'jobs', 'packages', 'members']);
const workbenchPath = '/services/dm-platform-api/workbench/';
export function buildLoginUrl() { return `/services/dm-platform-api/oauth_login?next=${encodeURIComponent(workbenchPath)}`; }
const defaultApi = new ApiClient();

export function App({ api = defaultApi }: { api?: ApiClient }) {
  const [session, setSession] = useState<Session | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState('');
  const [route, setRoute] = useState<Route>(routeFromHash());
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [projectName, setProjectName] = useState('');
  const [dirty, setDirty] = useState(false);
  const [needsLogin, setNeedsLogin] = useState(false);
  const [showCreate, setShowCreate] = useState(false);
  const skipNextHashGuard = useRef(false);
  const project = useMemo(() => projects.find((item) => item.id === projectId) ?? null, [projects, projectId]);

  const loadWorkspace = useCallback(async (background = false) => {
    if (!background) setLoading(true);
    setError(null); setNeedsLogin(false);
    try {
      const user = await api.request<Session>('/session');
      const accessibleProjects = await api.request<Project[]>('/projects');
      setSession(user); setProjects(accessibleProjects);
      setProjectId((current) => accessibleProjects.some((item) => item.id === current) ? current : accessibleProjects[0]?.id ?? '');
    } catch (cause) {
      const status = (cause as { status?: number })?.status;
      if (status === 401) {
        setNeedsLogin(true);
      } else setError(cause instanceof Error ? cause.message : '无法载入工作台');
    } finally { setLoading(false); }
  }, [api]);
  useEffect(() => { void loadWorkspace(); }, [loadWorkspace]);

  useEffect(() => {
    const onHash = () => {
      const next = routeFromHash();
      if (skipNextHashGuard.current) {
        skipNextHashGuard.current = false;
        setDirty(false); setRoute(next);
        return;
      }
      // Restoring the hash after a cancelled navigation is not a page change.
      if (next === route) return;
      if (dirty && next !== route && !window.confirm('当前页面有未保存的修改，确定离开吗？')) {
        window.location.hash = `/${route}`;
        return;
      }
      setDirty(false); setRoute(next);
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, [dirty, route]);
  useEffect(() => {
    const beforeUnload = (event: BeforeUnloadEvent) => { if (dirty) { event.preventDefault(); event.returnValue = ''; } };
    window.addEventListener('beforeunload', beforeUnload);
    return () => window.removeEventListener('beforeunload', beforeUnload);
  }, [dirty]);

  const navigate = (next: Route) => {
    if (next === route) return;
    if (dirty && !window.confirm('当前页面有未保存的修改，确定离开吗？')) return;
    setDirty(false); skipNextHashGuard.current = true; window.location.hash = `/${next}`;
  };
  const switchProject = (nextId: string) => {
    if (nextId === projectId) return;
    if (dirty && !window.confirm('当前页面有未保存的修改，切换项目会离开当前页面。继续吗？')) return;
    setDirty(false); setProjectId(nextId);
  };
  const createProject = async (event: React.FormEvent) => {
    event.preventDefault();
    const name = projectName.trim(); if (!name) return;
    if (dirty && !window.confirm('当前页面有未保存的修改，创建项目会离开当前页面。继续吗？')) return;
    setCreating(true); setError(null);
    try {
      const created = await api.request<Project>('/projects', { method: 'POST', body: JSON.stringify({ name }) });
      setProjects((existing) => [created, ...existing.filter((item) => item.id !== created.id)]);
      setDirty(false); setProjectId(created.id); setProjectName(''); setShowCreate(false);
    } catch (cause) { setError(cause instanceof Error ? cause.message : '创建项目失败'); }
    finally { setCreating(false); }
  };
  const refresh = () => { void loadWorkspace(true); };

  if (loading) return <main className="content"><LoadingState label="正在验证会话并读取项目…" /></main>;
  if (needsLogin) return <main className="content"><section className="panel panel-body stack"><h1>登录数据工作台</h1><p className="muted">会话已过期或尚未登录。通过 JupyterHub 登录以继续。</p><a className="button primary" href={buildLoginUrl()}>通过 JupyterHub 登录</a></section></main>;
  if (error && !session) return <main className="content"><ErrorState message={error} onRetry={() => void loadWorkspace()} /></main>;
  if (!session) return null;

  return <div className="app-shell">
    <aside className="sidebar" aria-label="主导航">
      <a className="brand" href="#/overview" onClick={(event) => { event.preventDefault(); navigate('overview'); }}><span className="brand-mark"><Orbit size={19} aria-hidden="true" /></span><span className="brand-copy">数据工作台<small>ORBITAL / MINING</small></span></a>
      <div className="nav-group"><p className="nav-label">工作区导航</p><nav className="nav" aria-label="工作区">
        {routes.map(({ id, label, icon: Icon }) => <a key={id} href={`#/${id}`} aria-current={route === id ? 'page' : undefined} onClick={(event) => { event.preventDefault(); navigate(id); }}><Icon size={15} aria-hidden="true" />{label}</a>)}
        <a href="#/connections" aria-current={route === 'connections' ? 'page' : undefined} onClick={(event) => { event.preventDefault(); navigate('connections'); }}><Cable size={15} aria-hidden="true" />数据源连接</a>
      </nav></div>
      <div className="sidebar-bottom"><div className="identity"><span className="avatar" aria-hidden="true">{session.username.slice(0, 2).toUpperCase()}</span><span className="identity-copy"><strong>{session.username}</strong><small>{session.is_admin ? '系统管理员' : '已认证用户'}</small></span></div><a href={session.notebook_url} className="button"><Orbit size={13} />打开 Notebook</a></div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><div className="topbar-left"><span className="crumb">WORKSPACE / {route.toUpperCase()}</span>{projects.length > 0 && <label className="visually-hidden" htmlFor="project-picker">切换项目</label>}{projects.length > 0 && <select id="project-picker" className="project-picker" value={projectId} onChange={(event) => switchProject(event.target.value)} aria-label="切换项目">{projects.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>}</div><div className="topbar-right">{project && <button className="button quiet" onClick={() => setShowCreate((current) => !current)}>新建项目</button>}<span className="tag success">会话已认证</span></div></header>
      <main className="content" key={projectId || 'empty'}>
        {error && session && <ErrorState message={error} onRetry={() => void loadWorkspace()} />}
        {showCreate && project && <form className="panel panel-body toolbar" onSubmit={createProject}><label className="field" style={{ flex: 1 }}>项目名称<input aria-label="项目名称" value={projectName} onChange={(event) => setProjectName(event.target.value)} required maxLength={255} /></label><button className="button primary" type="submit" disabled={creating || !projectName.trim()}>{creating ? '正在创建…' : '创建项目'}</button><button className="button" type="button" onClick={() => setShowCreate(false)}>取消</button></form>}
        {!project ? <>
          <section className="panel"><div className="panel-header"><h2>开始一个项目</h2><span className="muted">没有可访问的工作区</span></div><div className="panel-body"><EmptyState title="还没有项目" detail="创建项目后即可上传数据、编写 SQL 并搭建工作流。" /></div></section>
          <form className="panel panel-body toolbar" onSubmit={createProject}><label className="field" style={{ flex: 1 }}>项目名称<input aria-label="项目名称" value={projectName} onChange={(event) => setProjectName(event.target.value)} placeholder="例如：销售数据分析" required maxLength={255} /></label><button className="button primary" type="submit" disabled={creating || !projectName.trim()}>{creating ? '正在创建…' : '创建项目'}</button></form>
        </> : <PageErrorBoundary key={`${project.id}-${route}`}><Suspense fallback={<LoadingState label={`正在载入${routeLabels[route]}…`} />}><ActivePage route={route} api={api} project={project} session={session} onRefresh={refresh} onDirtyChange={setDirty} /></Suspense></PageErrorBoundary>}
      </main>
    </div>
  </div>;
}

function ActivePage({ route, ...props }: PageProps & { route: Route }) {
  const Component = routeComponents[route];
  return <Component {...props} />;
}

class PageErrorBoundary extends Component<{ children: ReactNode }, { error: string | null }> {
  state = { error: null as string | null };
  static getDerivedStateFromError(error: Error) { return { error: error.message }; }
  componentDidCatch(_error: Error, _info: ErrorInfo) { /* Keep failures visible without exposing state in logs. */ }
  render() { return this.state.error ? <ErrorState message={this.state.error} onRetry={() => window.location.reload()} /> : this.props.children; }
}

function routeFromHash(): Route {
  const candidate = window.location.hash.replace(/^#\/?/, '') as Route;
  return routeIds.has(candidate) ? candidate : 'overview';
}
