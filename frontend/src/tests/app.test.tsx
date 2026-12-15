import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { App, buildLoginUrl } from '../app/App';
import type { Project, Session } from '../api/types';
import type { ApiClient } from '../api/client';

const session: Session = { id: 'u1', username: 'alice', is_admin: false, notebook_url: '/hub/user-redirect/lab' };
const project: Project = { id: 'p1', name: '销售分析', owner_id: 'u1', access: 'owner' };

function apiWith(responses: Record<string, unknown>) {
  return {
    request: vi.fn(async (path: string, _options?: RequestInit) => {
      const value = responses[path];
      if (value instanceof Error) throw value;
      return value;
    }),
    download: vi.fn(),
    text: vi.fn(),
  };
}

describe('App workspace', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.location.hash = '';
  });

  it('uses the same-origin OAuth login endpoint with a workbench return path', () => {
    expect(buildLoginUrl()).toBe('/services/dm-platform-api/oauth_login?next=%2Fservices%2Fdm-platform-api%2Fworkbench%2F');
  });

  it('shows an OAuth login action when the session request returns 401', async () => {
    const api = apiWith({ '/session': Object.assign(new Error('unauthorized'), { status: 401 }) });

    render(<App api={api as unknown as ApiClient} />);

    expect(await screen.findByRole('link', { name: '通过 JupyterHub 登录' })).toHaveAttribute('href', buildLoginUrl());
  });

  it('creates a project from the empty state and loads real zero-count overview data', async () => {
    const user = userEvent.setup();
    const api = apiWith({
      '/session': session,
      '/projects': [project],
      '/projects/p1/datasets': [],
      '/workflows?project_id=p1': [],
      '/jobs?project_id=p1': [],
    });
    api.request.mockImplementation(async (path: string, options?: RequestInit) => {
      if (path === '/session') return session;
      if (path === '/projects' && options?.method === 'POST') return project;
      if (path === '/projects') return [];
      if (path === '/projects/p1/datasets' || path === '/workflows?project_id=p1' || path === '/jobs?project_id=p1') return [];
      throw new Error(`Unexpected request: ${path}`);
    });

    render(<App api={api as unknown as ApiClient} />);
    await user.type(await screen.findByLabelText('项目名称'), '销售分析');
    await user.click(screen.getByRole('button', { name: '创建项目' }));

    expect(await screen.findByRole('heading', { name: '项目总览' })).toBeInTheDocument();
    expect(await screen.findByText('数据集')).toBeInTheDocument();
    expect(screen.getAllByText('0', { selector: '.stat-value' })).toHaveLength(4);
    expect(screen.getByText('暂无项目资产')).toBeInTheDocument();
  });

  it('shows project overview API failures with a retry action instead of fabricated counts', async () => {
    const user = userEvent.setup();
    let attempts = 0;
    const api = apiWith({});
    api.request.mockImplementation(async (path: string) => {
      if (path === '/session') return session;
      if (path === '/projects') return [project];
      if (path === '/projects/p1/datasets') {
        attempts += 1;
        if (attempts === 1) throw new Error('数据服务暂不可用');
        return [];
      }
      if (path === '/workflows?project_id=p1' || path === '/jobs?project_id=p1') return [];
      throw new Error(`Unexpected request: ${path}`);
    });

    render(<App api={api as unknown as ApiClient} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('数据服务暂不可用');
    await user.click(screen.getByRole('button', { name: '重试' }));
    expect(await screen.findByText('暂无项目资产')).toBeInTheDocument();
  });

  it('switches the keyed project workspace and loads that project data', async () => {
    const user = userEvent.setup();
    const second: Project = { id: 'p2', name: '增长分析', owner_id: 'u1', access: 'edit' };
    const api = apiWith({});
    api.request.mockImplementation(async (path: string) => {
      if (path === '/session') return session;
      if (path === '/projects') return [project, second];
      if (path === '/projects/p1/datasets' || path === '/workflows?project_id=p1' || path === '/jobs?project_id=p1') return [];
      if (path === '/projects/p2/datasets' || path === '/workflows?project_id=p2' || path === '/jobs?project_id=p2') return [];
      throw new Error(`Unexpected request: ${path}`);
    });

    render(<App api={api as unknown as ApiClient} />);
    await screen.findByRole('heading', { name: '项目总览' });
    await user.selectOptions(screen.getByRole('combobox', { name: '切换项目' }), 'p2');

    await waitFor(() => expect(api.request).toHaveBeenCalledWith('/projects/p2/datasets'));
    expect(screen.getByText('当前工作区：增长分析')).toBeInTheDocument();
  });

  async function openDirtySql() {
    window.history.replaceState(null, '', '#/sql');
    const api = apiWith({
      '/session': session, '/projects': [project], '/connections': [],
      '/projects/p1/datasets': [], '/workflows?project_id=p1': [], '/jobs?project_id=p1': [],
    });
    const user = userEvent.setup();
    render(<App api={api as unknown as ApiClient} />);
    await user.type(await screen.findByRole('textbox', { name: /^sql$/i }), 'select 1');
    return { api, user };
  }

  it('keeps unsaved protection after a rejected hash navigation restores the route', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
    const { user } = await openDirtySql();
    await act(async () => { window.location.hash = '/data'; });
    await waitFor(() => expect(window.location.hash).toBe('#/sql'));
    // Flush the browser event for the restored hash, which must not clear dirty state.
    act(() => { window.dispatchEvent(new HashChangeEvent('hashchange')); });
    await user.click(screen.getByRole('link', { name: '项目总览' }));
    expect(confirm).toHaveBeenCalledTimes(2);
    expect(screen.getByRole('textbox', { name: /^sql$/i })).toHaveValue('select 1');
  });

  it('confirms before creating a project that would discard unsaved page changes', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
    const { api, user } = await openDirtySql();
    await user.click(screen.getByRole('button', { name: '新建项目' }));
    await user.type(screen.getByLabelText('项目名称'), '另一个项目');
    await user.click(screen.getByRole('button', { name: '创建项目' }));
    expect(confirm).toHaveBeenCalledTimes(1);
    expect(api.request.mock.calls.some(([path, options]) => path === '/projects' && options?.method === 'POST')).toBe(false);
    expect(screen.getByRole('textbox', { name: /^sql$/i })).toHaveValue('select 1');
  });
});
