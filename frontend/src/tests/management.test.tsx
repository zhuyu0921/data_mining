import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiClient } from '../api/client';
import type { Project, Session } from '../api/types';
import { Jobs } from '../features/Jobs';
import { Members } from '../features/Members';
import { Packages } from '../features/Packages';

const project: Project = { id: 'p-1', name: 'Lab', owner_id: 'u-1', access: 'owner' };
const session: Session = { id: 'u-1', username: 'alice', is_admin: true, notebook_url: '/hub/user-redirect/lab' };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

describe('management pages', () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

  it('lists jobs, shows errors, and only offers cancellation for non-terminal jobs', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/jobs?project_id=p-1')) return json([
        { id: 'j-1', workflow_id: 'wf-1', project_id: 'p-1', kind: 'workflow', status: 'failed', airflow_run_id: null, yarn_application_id: null, error: 'boom', created_at: '2026-12-14T10:00:00Z' },
        { id: 'j-2', workflow_id: 'wf-2', project_id: 'p-1', kind: 'workflow', status: 'running', airflow_run_id: 'run-2', yarn_application_id: null, error: null, created_at: '2026-12-14T10:01:00Z' },
      ]);
      if (url.endsWith('/workflows?project_id=p-1')) return json([]);
      if (url.endsWith('/jobs/j-2/cancel')) return json({ id: 'j-2', status: 'cancelled' });
      if (url.endsWith('/schedules?project_id=p-1')) return json([]);
      throw new Error(`Unexpected request: ${init?.method} ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<Jobs api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);
    expect(await screen.findByText('boom')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '取消任务 j-2' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: '取消任务 j-1' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '取消任务 j-2' }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringMatching(/jobs\/j-2\/cancel$/), expect.objectContaining({ method: 'POST' })));
  });

  it('creates a schedule from an existing workflow and toggles an existing schedule', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/jobs?project_id=p-1')) return json([]);
      if (url.endsWith('/schedules?project_id=p-1')) return json([{ id: 's-1', workflow_id: 'wf-1', project_id: 'p-1', cron: '0 * * * *', airflow_dag_id: 'dag', enabled: true, created_at: '2026-12-14T10:00:00Z' }]);
      if (url.endsWith('/workflows?project_id=p-1')) return json([{ id: 'wf-1', project_id: 'p-1', name: 'Daily import', version: '1', spec: { id: 'wf-1', version: '1', nodes: [], edges: [] }, created_at: '2026-12-14T10:00:00Z' }]);
      if (url.endsWith('/workflows/wf-1/schedule')) return json({ id: 's-2', workflow_id: 'wf-1', project_id: 'p-1', cron: '*/5 * * * *', airflow_dag_id: 'dag-2', enabled: true, created_at: '2026-12-14T10:00:00Z' }, 201);
      if (url.endsWith('/schedules/s-1')) return json({ id: 's-1', enabled: false });
      throw new Error(`Unexpected request: ${init?.method} ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<Jobs api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);
    expect(await screen.findByText(/Cron 按 UTC 解释/i)).toBeInTheDocument();
    expect(await screen.findByRole('option', { name: 'Daily import' })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('工作流'), { target: { value: 'wf-1' } });
    fireEvent.change(screen.getByLabelText(/^cron$/i), { target: { value: '*/5 * * * *' } });
    fireEvent.click(screen.getByRole('button', { name: '创建调度' }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringMatching(/workflows\/wf-1\/schedule$/), expect.objectContaining({ method: 'POST' })));
    fireEvent.click(screen.getByRole('button', { name: '停用调度 s-1' }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringMatching(/schedules\/s-1$/), expect.objectContaining({ method: 'PATCH' })));
  });

  it('publishes a manifest and wheel only through the package API', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/packages') && init?.method === 'GET') return json([]);
      if (url.endsWith('/packages') && init?.method === 'POST') return json({ id: 'pkg-1', package_id: 'demo', version: '1.0.0', display_name: 'Demo', entry_point: 'demo:run', wheel_sha256: 'a'.repeat(64), published_at: '2026-12-14T10:00:00Z' }, 201);
      throw new Error(`Unexpected request: ${init?.method} ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<Packages api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);
    await screen.findByText(/尚未登记算法包/);
    fireEvent.change(screen.getByLabelText(/清单/), { target: { value: JSON.stringify({ id: 'demo', version: '1.0.0', display_name: 'Demo', entry_point: 'demo:run', wheel_sha256: 'a'.repeat(64) }) } });
    fireEvent.change(screen.getByLabelText(/wheel 文件/i), { target: { files: [new File(['wheel'], 'demo.whl', { type: 'application/octet-stream' })] } });
    fireEvent.click(screen.getByRole('button', { name: /发布算法包/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringMatching(/packages$/), expect.objectContaining({ method: 'POST', body: expect.any(FormData) })));
  });

  it('explains when secure-context crypto is unavailable instead of throwing an opaque error', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/packages') && init?.method === 'GET') return json([]);
      if (url.endsWith('/packages') && init?.method === 'POST') return json({ id: 'pkg-1', package_id: 'demo', version: '1.0.0', display_name: 'Demo', entry_point: 'demo:run', wheel_sha256: 'a'.repeat(64) }, 201);
      throw new Error(`Unexpected request ${url}`);
    });
    const originalCrypto = globalThis.crypto;
    Object.defineProperty(globalThis, 'crypto', { configurable: true, value: {} });
    vi.stubGlobal('fetch', fetchMock);
    render(<Packages api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);
    await screen.findByText(/尚未登记算法包/);
    fireEvent.change(screen.getByLabelText(/wheel 文件/i), { target: { files: [new File(['wheel'], 'demo.whl')] } });
    fireEvent.click(screen.getByRole('button', { name: /发布算法包/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/HTTPS|安全上下文/);
    expect(fetchMock).not.toHaveBeenCalledWith(expect.stringMatching(/packages$/), expect.objectContaining({ method: 'POST' }));
    Object.defineProperty(globalThis, 'crypto', { configurable: true, value: originalCrypto });
  });

  it('lets an owner add a member by username and change access', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/projects/p-1')) return json({ ...project, members: [{ id: 'm-1', user_id: 'u-2', username: 'bob', access: 'view' }] });
      if (url.endsWith('/projects/p-1/members')) return json({ id: 'm-2', user_id: 'u-3', username: 'carol', access: 'edit' }, 201);
      if (url.endsWith('/projects/p-1/members/u-2')) return json({ id: 'm-1', user_id: 'u-2', username: 'bob', access: 'edit' });
      throw new Error(`Unexpected request: ${init?.method} ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<Members api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);
    expect(await screen.findByText('bob')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/用户名/i), { target: { value: 'carol' } });
    fireEvent.click(screen.getByRole('button', { name: /添加成员/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringMatching(/projects\/p-1\/members$/), expect.objectContaining({ method: 'POST' })));
    fireEvent.change(screen.getByLabelText(/access for bob/i), { target: { value: 'edit' } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringMatching(/members\/u-2$/), expect.objectContaining({ method: 'PUT' })));
  });

  it('loads job details and actual workflow run node results', async () => {
    const job = { id: 'j-1', workflow_id: 'wf-1', project_id: 'p-1', kind: 'workflow', status: 'success', created_at: '2026-12-14T10:00:00Z', error: null };
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/jobs?project_id=p-1')) return json([job]);
      if (url.endsWith('/workflows?project_id=p-1')) return json([{ id: 'wf-1', name: 'Daily import' }]);
      if (url.endsWith('/schedules?project_id=p-1')) return json([]);
      if (url.endsWith('/jobs/j-1')) return json(job);
      if (url.endsWith('/workflows/wf-1/runs')) return json([{ id: 'wr-1', workflow_id: 'wf-1', project_id: 'p-1', status: 'success', node_results: { source: { row_count: 17 } }, error: null, created_at: '2026-12-14T10:00:00Z' }]);
      throw new Error(`Unexpected request ${url}`);
    }));
    render(<Jobs api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);
    fireEvent.click(await screen.findByRole('button', { name: '查看任务 j-1' }));
    expect(await screen.findByText(/"row_count": 17/)).toBeInTheDocument();
    expect(screen.getByText('wr-1')).toBeInTheDocument();
  });

  it('keeps the most recently selected job when earlier details arrive late', async () => {
    const first = { id: 'j-1', workflow_id: null, project_id: 'p-1', kind: 'workflow', status: 'success', created_at: '2026-12-14T10:00:00Z', error: null };
    const second = { ...first, id: 'j-2' };
    let resolveFirst!: (response: Response) => void;
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/jobs?project_id=p-1')) return json([first, second]);
      if (url.endsWith('/schedules?project_id=p-1') || url.endsWith('/workflows?project_id=p-1')) return json([]);
      if (url.endsWith('/jobs/j-1')) return new Promise<Response>((resolve) => { resolveFirst = resolve; });
      if (url.endsWith('/jobs/j-2')) return json(second);
      throw new Error(`Unexpected request ${url}`);
    }));
    render(<Jobs api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);
    fireEvent.click(await screen.findByRole('button', { name: '查看任务 j-1' }));
    fireEvent.click(screen.getByRole('button', { name: '查看任务 j-2' }));
    expect(await screen.findByRole('heading', { name: '任务详情 · j-2' })).toBeInTheDocument();
    await act(async () => { resolveFirst(json(first)); });
    expect(screen.getByRole('heading', { name: '任务详情 · j-2' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: '任务详情 · j-1' })).not.toBeInTheDocument();
  });

  it('disables schedule changes for viewers and hides publishing/member forms for ordinary users', async () => {
    const readonly = { ...project, access: 'view' as const };
    const ordinary = { ...session, is_admin: false, id: 'u-2' };
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/projects/p-1')) return json({ ...readonly, members: [] });
      return json([]);
    }));
    const { unmount } = render(<Jobs api={new ApiClient('/api')} project={readonly} session={ordinary} onRefresh={() => {}} />);
    expect(await screen.findByRole('button', { name: '创建调度' })).toBeDisabled();
    unmount();
    const packages = render(<Packages api={new ApiClient('/api')} project={readonly} session={ordinary} onRefresh={() => {}} />);
    expect(screen.queryByRole('button', { name: /发布算法包/i })).not.toBeInTheDocument();
    packages.unmount();
    render(<Members api={new ApiClient('/api')} project={readonly} session={ordinary} onRefresh={() => {}} />);
    await screen.findByText(/还没有额外成员/);
    expect(screen.queryByRole('button', { name: /添加成员/i })).not.toBeInTheDocument();
  });
});
