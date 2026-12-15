import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { DataCenter } from '../features/DataCenter';
import type { PageProps } from '../app/types';
import type { Dataset, DatasetPreview, Project, Session } from '../api/types';

const project: Project = { id: 'p1', name: '销售分析', owner_id: 'u1', access: 'owner' };
const session: Session = { id: 'u1', username: 'alice', is_admin: false, notebook_url: '/hub/user-redirect/lab' };
const dataset: Dataset = {
  id: 'd1', project_id: 'p1', name: 'orders.csv', size_bytes: 38, content_type: 'text/csv', created_by: 'u1', created_at: '2026-12-14T12:00:00Z',
};
const preview: DatasetPreview = {
  columns: ['order_id', 'amount'],
  rows: [['1', '12.5'], ['2', '']],
  sampled_rows: 2,
  truncated: false,
  fields: [
    { name: 'order_id', type: 'number', missing_count: 0, missing_ratio: 0 },
    { name: 'amount', type: 'number', missing_count: 1, missing_ratio: 0.5 },
  ],
};

function props(access: Project['access'] = 'owner') {
  const api = {
    request: vi.fn(async (path: string) => {
      if (path === '/projects/p1/datasets') return [dataset];
      if (path === '/datasets/d1/preview') return preview;
      if (path === '/connections') return [];
      throw new Error(`Unexpected request: ${path}`);
    }),
    download: vi.fn(async () => new Blob(['order_id,amount\n1,12.5'])),
    text: vi.fn(),
  };
  return { api: api as { request: ReturnType<typeof vi.fn>; download: ReturnType<typeof vi.fn>; text: ReturnType<typeof vi.fn> }, value: { api, project: { ...project, access }, session, onRefresh: vi.fn() } as unknown as PageProps };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((resolvePromise, rejectPromise) => {
    resolve = resolvePromise;
    reject = rejectPromise;
  });
  return { promise, resolve, reject };
}

describe('DataCenter', () => {
  it('lists and previews a dataset, showing sample-only quality and download', async () => {
    const user = userEvent.setup();
    const { api, value } = props();
    render(<DataCenter {...value} />);

    await user.click(await screen.findByRole('button', { name: /orders\.csv/ }));
    expect(await screen.findByRole('table', { name: '数据预览' })).toBeInTheDocument();
    expect(screen.getByText(/抽样 2 行/)).toBeInTheDocument();
    expect(screen.getAllByText('amount')).toHaveLength(2);
    expect(screen.getByText('50%')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: '下载' }));
    expect(api.download).toHaveBeenCalledWith('/datasets/d1/content');
  });

  it('keeps the newest selected dataset preview when earlier requests resolve later', async () => {
    const user = userEvent.setup();
    const { api, value } = props();
    const first = { ...dataset, id: 'd1', name: 'first.csv' };
    const second = { ...dataset, id: 'd2', name: 'second.csv' };
    const firstPreview = deferred<DatasetPreview>();
    const secondPreview = deferred<DatasetPreview>();
    const previewFor = { ...preview, columns: ['newer_selection'] };
    api.request.mockImplementation(async (path: string) => {
      if (path === '/projects/p1/datasets') return [first, second];
      if (path === '/datasets/d1/preview') return firstPreview.promise;
      if (path === '/datasets/d2/preview') return secondPreview.promise;
      throw new Error(`Unexpected request: ${path}`);
    });
    render(<DataCenter {...value} />);

    await user.click(await screen.findByRole('button', { name: /first\.csv/ }));
    await user.click(screen.getByRole('button', { name: /second\.csv/ }));
    secondPreview.resolve(previewFor);
    expect(await screen.findByRole('columnheader', { name: 'newer_selection' })).toBeInTheDocument();
    firstPreview.resolve(preview);

    await waitFor(() => expect(screen.getByRole('columnheader', { name: 'newer_selection' })).toBeInTheDocument());
    expect(screen.queryByRole('columnheader', { name: 'order_id' })).not.toBeInTheDocument();
  });

  it('does not replace a newer selection with an upload preview that resolves later', async () => {
    const user = userEvent.setup();
    const { api, value } = props();
    const existing = { ...dataset, id: 'existing', name: 'existing.csv' };
    const created = { ...dataset, id: 'created', name: 'new-orders.csv' };
    const uploadedPreview = deferred<DatasetPreview>();
    const existingPreview = deferred<DatasetPreview>();
    const newerPreview = { ...preview, columns: ['selected_existing'] };
    api.request.mockImplementation(async (path: string, options?: RequestInit) => {
      if (path === '/projects/p1/datasets' && options?.method === 'POST') return created;
      if (path === '/projects/p1/datasets') return [existing, created];
      if (path === '/datasets/created/preview') return uploadedPreview.promise;
      if (path === '/datasets/existing/preview') return existingPreview.promise;
      throw new Error(`Unexpected request: ${path}`);
    });
    render(<DataCenter {...value} />);
    const file = new File(['x'], 'new-orders.csv', { type: 'text/csv' });
    await user.upload(await screen.findByLabelText('上传数据集'), file);

    await waitFor(() => expect(api.request.mock.calls.some(([path]) => path === '/datasets/created/preview')).toBe(true));
    await user.click(screen.getByRole('button', { name: /existing\.csv/ }));
    existingPreview.resolve(newerPreview);
    expect(await screen.findByRole('columnheader', { name: 'selected_existing' })).toBeInTheDocument();
    uploadedPreview.resolve(preview);

    await waitFor(() => expect(screen.getByRole('columnheader', { name: 'selected_existing' })).toBeInTheDocument());
    expect(screen.queryByRole('columnheader', { name: 'order_id' })).not.toBeInTheDocument();
  });

  it('does not refresh the prior project after an upload completes following navigation', async () => {
    const user = userEvent.setup();
    const { api, value } = props();
    const uploadResponse = deferred<Dataset>();
    const originalProjectRefresh = value.onRefresh;
    api.request.mockImplementation(async (path: string, options?: RequestInit) => {
      if (path === '/projects/p1/datasets' && options?.method === 'POST') return uploadResponse.promise;
      if (path === '/projects/p1/datasets') return [dataset];
      if (path === '/projects/p2/datasets') return [];
      throw new Error(`Unexpected request: ${path}`);
    });
    const view = render(<DataCenter {...value} />);
    const file = new File(['x'], 'new-orders.csv', { type: 'text/csv' });
    await user.upload(await screen.findByLabelText('上传数据集'), file);
    view.rerender(<DataCenter {...value} project={{ ...project, id: 'p2', name: '另一个项目' }} />);
    uploadResponse.resolve({ ...dataset, id: 'created', name: 'new-orders.csv' });

    await waitFor(() => expect(api.request.mock.calls.some(([path]) => path === '/projects/p2/datasets')).toBe(true));
    expect(originalProjectRefresh).not.toHaveBeenCalled();
  });

  it('uploads into the active project and refreshes the dataset list', async () => {
    const user = userEvent.setup();
    const { api, value } = props();
    render(<DataCenter {...value} />);
    const file = new File(['order_id,amount\n1,12.5'], 'new-orders.csv', { type: 'text/csv' });
    await user.upload(await screen.findByLabelText('上传数据集'), file);

    await waitFor(() => expect(api.request).toHaveBeenCalledWith('/projects/p1/datasets', expect.objectContaining({ method: 'POST', body: expect.any(FormData) })));
    expect(value.onRefresh).toHaveBeenCalled();
  });

  it('keeps uploads and connections write actions unavailable to view-only members', async () => {
    const user = userEvent.setup();
    const { value } = props('view');
    render(<DataCenter {...value} />);
    expect(await screen.findByRole('button', { name: /orders\.csv/ })).toBeInTheDocument();
    expect(screen.queryByLabelText('上传数据集')).not.toBeInTheDocument();
    await user.click(screen.getByRole('tab', { name: '数据源连接' }));
    expect(await screen.findByText('当前账户无权管理连接')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: '新增连接' })).not.toBeInTheDocument();
  });

  it('reports unsupported preview formats without hiding download access', async () => {
    const user = userEvent.setup();
    const { api, value } = props();
    api.request.mockImplementation(async (path: string) => {
      if (path === '/projects/p1/datasets') return [{ ...dataset, id: 'd2', name: 'archive.parquet' }];
      if (path === '/datasets/d2/preview') throw Object.assign(new Error('此格式暂不支持预览'), { status: 415 });
      return [];
    });
    render(<DataCenter {...value} />);
    await user.click(await screen.findByRole('button', { name: /archive\.parquet/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('此格式暂不支持预览');
    expect(screen.getByRole('button', { name: '下载' })).toBeInTheDocument();
  });

  it('lets administrators create a connection without putting a password into the list response', async () => {
    const user = userEvent.setup();
    const { api, value } = props();
    const adminValue = { ...value, session: { ...session, is_admin: true } };
    (api.request as ReturnType<typeof vi.fn>).mockImplementation(async (path: string, options?: RequestInit) => {
      if (path === '/projects/p1/datasets') return [];
      if (path === '/connections' && options?.method === 'POST') return { id: 'c1', name: '仓库', engine: 'postgres', host: 'db', port: 5432, database: 'dw', username: 'reader' };
      if (path === '/connections') return [];
      throw new Error(`Unexpected request: ${path}`);
    });
    render(<DataCenter {...adminValue} />);
    await user.click(screen.getByRole('tab', { name: '数据源连接' }));
    await user.type(screen.getByLabelText('连接名称'), '仓库');
    await user.type(screen.getByLabelText('数据库名称'), 'dw');
    await user.type(screen.getByLabelText('密码'), 'super-secret');
    await user.click(screen.getByRole('button', { name: '创建连接' }));
    await waitFor(() => expect(api.request).toHaveBeenCalledWith('/connections', expect.objectContaining({ method: 'POST' })));
    const call = (api.request as ReturnType<typeof vi.fn>).mock.calls.find((entry: unknown[]) => entry[0] === '/connections' && (entry[1] as RequestInit | undefined)?.method === 'POST')!;
    const options = call[1] as RequestInit;
    expect(JSON.parse((options as RequestInit).body as string)).toMatchObject({ name: '仓库', database: 'dw', password: 'super-secret' });
  });
});
