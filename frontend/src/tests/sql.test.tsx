import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiClient } from '../api/client';
import type { Connection, Dataset, Project, Session } from '../api/types';
import { SqlWorkbench } from '../features/SqlWorkbench';

const project: Project = { id: 'p-1', name: 'Lab', owner_id: 'u-1', access: 'owner' };
const session: Session = { id: 'u-1', username: 'alice', is_admin: false, notebook_url: '/hub/user-redirect/lab' };
const connection: Connection = {
  id: 'c-1', name: 'Warehouse', engine: 'postgres', host: 'db.internal', port: 5432,
  database: 'analytics', username: 'alice',
};
const dataset: Dataset = {
  id: 'd-1', project_id: 'p-1', name: 'saved-query.sql', size_bytes: 12,
  content_type: 'text/plain', created_by: 'u-1', created_at: '2026-12-14T10:00:00Z',
};

function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

describe('SqlWorkbench', () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

  it('executes against the selected project and connection, then paginates returned rows', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/connections')) return response([connection]);
      if (url.endsWith('/projects/p-1/datasets')) return response([]);
      if (url.endsWith('/sql/execute')) return response({
        columns: ['id', 'value'],
        rows: Array.from({ length: 30 }, (_, index) => [index + 1, index * 2]),
        row_count: 30,
        truncated: false,
      });
      throw new Error(`Unexpected request: ${init?.method} ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<SqlWorkbench api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);

    fireEvent.change(await screen.findByLabelText(/^sql$/i), { target: { value: 'select id, value from sample' } });
    fireEvent.click(screen.getByRole('button', { name: '运行查询' }));

    const firstCell = await screen.findByRole('cell', { name: '1' });
    expect(firstCell).toBeInTheDocument();
    const executeCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith('/sql/execute'));
    expect(JSON.parse(String(executeCall?.[1]?.body))).toMatchObject({
      project_id: 'p-1', connection_id: 'c-1', statement: 'select id, value from sample',
    });
    expect(screen.getByRole('cell', { name: '25' })).toBeInTheDocument();
    expect(screen.getAllByRole('row')).toHaveLength(26);
    fireEvent.click(screen.getByRole('button', { name: '下一页' }));
    expect(await screen.findByRole('cell', { name: '26' })).toBeInTheDocument();
  });

  it('saves and reopens SQL as a project dataset without persisting result rows', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/connections')) return response([connection]);
      if (url.endsWith('/projects/p-1/datasets') && init?.method !== 'POST') return response([]);
      if (url.endsWith('/projects/p-1/datasets') && init?.method === 'POST') return response(dataset, 201);
      if (url.endsWith('/projects/p-1/datasets')) return response([dataset]);
      if (url.endsWith('/datasets/d-1/content')) return new Response('select 7;', { status: 200 });
      throw new Error(`Unexpected request: ${init?.method} ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<SqlWorkbench api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);

    fireEvent.change(await screen.findByLabelText(/^sql$/i), { target: { value: 'select 7;' } });
    fireEvent.click(screen.getByRole('button', { name: '保存 SQL' }));
    expect(await screen.findByText(/saved-query\.sql/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '打开 saved-query.sql' }));
    await waitFor(() => expect((screen.getByLabelText(/^sql$/i) as HTMLTextAreaElement).value).toBe('select 7;'));

    const uploadCall = fetchMock.mock.calls.find(([url, options]) => String(url).endsWith('/projects/p-1/datasets') && options?.method === 'POST');
    expect(uploadCall?.[1]?.body).toBeInstanceOf(FormData);
  });

  it('states that stopping a request cancels browser waiting and disables execution for view access', async () => {
    const viewProject: Project = { ...project, access: 'view' };
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith('/connections')) return response([connection]);
      if (String(input).endsWith('/projects/p-1/datasets')) return response([]);
      throw new Error(`Unexpected request: ${String(input)}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<SqlWorkbench api={new ApiClient('/api')} project={viewProject} session={session} onRefresh={() => {}} />);

    expect(await screen.findByRole('button', { name: '运行查询' })).toBeDisabled();
    expect(screen.getByText(/浏览器停止只结束等待，数据库执行可能继续/i)).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalledWith(expect.stringMatching(/sql\/execute/), expect.anything());
  });

  it('aborts only browser waiting, reports it honestly, and records no successful history', async () => {
    sessionStorage.clear();
    let sqlSignal: AbortSignal | undefined;
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/connections')) return response([connection]);
      if (url.endsWith('/projects/p-1/datasets')) return response([]);
      if (url.endsWith('/sql/execute')) {
        sqlSignal = init?.signal as AbortSignal;
        return new Promise<Response>((_resolve, reject) => sqlSignal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError'))));
      }
      throw new Error(`Unexpected request ${url}`);
    }));
    render(<SqlWorkbench api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);
    fireEvent.change(await screen.findByLabelText(/^sql$/i), { target: { value: 'select 42' } });
    fireEvent.click(screen.getByRole('button', { name: '运行查询' }));
    fireEvent.click(await screen.findByRole('button', { name: '停止等待' }));
    expect(sqlSignal?.aborted).toBe(true);
    expect(await screen.findByRole('status')).toHaveTextContent(/数据库执行可能继续/);
    expect(sessionStorage.getItem('dm-workbench:sql-history:p-1')).toBeNull();
  });

  it('marks a saved statement clean and only exports the returned rows', async () => {
    const dirty = vi.fn();
    let exportBlob: Blob | undefined;
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/connections')) return response([connection]);
      if (url.endsWith('/projects/p-1/datasets') && init?.method === 'POST') return response(dataset, 201);
      if (url.endsWith('/projects/p-1/datasets')) return response([]);
      if (url.endsWith('/sql/execute')) return response({ columns: ['value'], rows: [['=SUM(A1:A2)'], ['a,b']], row_count: 2, truncated: false });
      throw new Error(`Unexpected request ${url}`);
    }));
    const createUrl = vi.fn((blob: Blob) => { exportBlob = blob; return 'blob:export'; });
    vi.stubGlobal('URL', { createObjectURL: createUrl, revokeObjectURL: vi.fn() });
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    render(<SqlWorkbench api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} onDirtyChange={dirty} />);
    fireEvent.change(await screen.findByLabelText(/^sql$/i), { target: { value: 'select value' } });
    expect(dirty).toHaveBeenLastCalledWith(true);
    fireEvent.click(screen.getByRole('button', { name: '保存 SQL' }));
    await screen.findByText('saved-query.sql');
    await waitFor(() => expect(dirty).toHaveBeenLastCalledWith(false));
    fireEvent.click(screen.getByRole('button', { name: '运行查询' }));
    fireEvent.click(await screen.findByRole('button', { name: /导出 CSV/i }));
    expect(exportBlob).toBeInstanceOf(Blob);
    expect((exportBlob as Blob).size).toBeGreaterThan(0);
    click.mockRestore();
  });

  it('uses Chinese labels for primary SQL actions', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/connections')) return response([connection]);
      if (url.endsWith('/projects/p-1/datasets')) return response([]);
      throw new Error(`Unexpected request ${url}`);
    }));
    render(<SqlWorkbench api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);

    expect(await screen.findByRole('button', { name: '运行查询' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '保存 SQL' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /run query/i })).not.toBeInTheDocument();
  });

  it('asks before replacing unsaved SQL and renders one signed, labeled chart', async () => {
    const confirm = vi.fn(() => false);
    vi.stubGlobal('confirm', confirm);
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/connections')) return response([connection]);
      if (url.endsWith('/projects/p-1/datasets')) return response([dataset]);
      if (url.endsWith('/datasets/d-1/content')) return new Response('select saved;', { status: 200 });
      if (url.endsWith('/sql/execute')) return response({ columns: ['amount'], rows: [[-4], [8], [-2]], row_count: 3, truncated: false });
      throw new Error(`Unexpected request ${url}`);
    }));
    render(<SqlWorkbench api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);

    const editor = await screen.findByLabelText(/^sql$/i) as HTMLTextAreaElement;
    fireEvent.change(editor, { target: { value: 'select unsaved;' } });
    fireEvent.click(screen.getByRole('button', { name: '打开 saved-query.sql' }));
    expect(confirm).toHaveBeenCalled();
    expect(editor.value).toBe('select unsaved;');

    fireEvent.click(screen.getByRole('button', { name: '运行查询' }));
    const charts = await screen.findAllByRole('img', { name: /数值图表/ });
    expect(charts).toHaveLength(1);
    expect(within(charts[0]).getByText('-4')).toBeInTheDocument();
    expect(within(charts[0]).getByText('8')).toBeInTheDocument();
  });

  it('ignores a successful response that arrives after stopping browser waiting', async () => {
    sessionStorage.clear();
    let resolveQuery!: (response: Response) => void;
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/connections')) return response([connection]);
      if (url.endsWith('/projects/p-1/datasets')) return response([]);
      if (url.endsWith('/sql/execute')) return new Promise<Response>((resolve) => { resolveQuery = resolve; });
      throw new Error(`Unexpected request ${url}`);
    }));
    render(<SqlWorkbench api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);
    fireEvent.change(await screen.findByLabelText(/^sql$/i), { target: { value: 'select slow;' } });
    fireEvent.click(screen.getByRole('button', { name: '运行查询' }));
    fireEvent.click(await screen.findByRole('button', { name: '停止等待' }));
    await act(async () => { resolveQuery(response({ columns: ['late'], rows: [[123]], row_count: 1, truncated: false })); });
    expect(screen.queryByRole('columnheader', { name: 'late' })).not.toBeInTheDocument();
    expect(sessionStorage.getItem('dm-workbench:sql-history:p-1')).toBeNull();
  });

  it('preserves edits made while a saved SQL file is loading and confirms history replacement', async () => {
    sessionStorage.setItem('dm-workbench:sql-history:p-1', JSON.stringify([{ statement: 'select history;', createdAt: '2026-12-14T10:00:00Z' }]));
    const confirm = vi.fn(() => false);
    vi.stubGlobal('confirm', confirm);
    let resolveFile!: (response: Response) => void;
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/connections')) return response([connection]);
      if (url.endsWith('/projects/p-1/datasets')) return response([dataset]);
      if (url.endsWith('/datasets/d-1/content')) return new Promise<Response>((resolve) => { resolveFile = resolve; });
      throw new Error(`Unexpected request ${url}`);
    }));
    render(<SqlWorkbench api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);
    const editor = await screen.findByLabelText(/^sql$/i) as HTMLTextAreaElement;
    fireEvent.click(screen.getByRole('button', { name: '打开 saved-query.sql' }));
    fireEvent.change(editor, { target: { value: 'select new edit;' } });
    await act(async () => { resolveFile(new Response('select saved;')); });
    expect(editor.value).toBe('select new edit;');
    fireEvent.click(screen.getByRole('button', { name: 'select history;' }));
    expect(confirm).toHaveBeenCalled();
    expect(editor.value).toBe('select new edit;');
  });
});
