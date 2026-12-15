import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { Connections } from '../features/Connections';
import { DataCenter } from '../features/DataCenter';
import type { PageProps } from '../app/types';

const connection = { id: 'c1', name: '数据仓库', engine: 'postgres', host: 'private-db', port: 5432, database: 'warehouse', username: 'reader' };
function fixture() {
  const request = vi.fn(async (path: string, options?: RequestInit) => options?.method === 'POST' ? connection : path === '/connections' ? [connection] : []);
  const props = { api: { request }, project: { id: 'p1', name: '项目', owner_id: 'u1', access: 'owner' }, session: { id: 'u1', username: 'admin', is_admin: true, notebook_url: '/hub/user-redirect/lab' }, onRefresh: vi.fn(), onDirtyChange: vi.fn() } as unknown as PageProps;
  return { props, request };
}
afterEach(() => vi.restoreAllMocks());

it('reports dirty edits and protects them when switching or cancelling the connection form', async () => {
  const user = userEvent.setup(); const { props } = fixture();
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
  render(<Connections {...props} />);
  await user.type(await screen.findByLabelText('连接名称'), '未保存');
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(true);
  await user.click(await screen.findByRole('button', { name: '编辑' }));
  expect(confirm).toHaveBeenCalledOnce();
  expect(screen.getByLabelText('连接名称')).toHaveValue('未保存');
  confirm.mockReturnValue(true);
  await user.click(screen.getByRole('button', { name: '编辑' }));
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(false);
  await user.type(screen.getByLabelText('密码'), 'temporary-secret');
  await user.click(screen.getByRole('button', { name: '取消编辑' }));
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(false);
  expect(screen.getByLabelText('密码')).toHaveValue('');
});

it('locks the form during save and clears dirty state after success', async () => {
  const user = userEvent.setup(); const { props, request } = fixture();
  let finish!: (value: unknown) => void;
  const pending = new Promise<unknown>((resolve) => { finish = resolve; });
  request.mockImplementation(async (_path, options) => options?.method === 'POST' ? pending as never : []);
  render(<Connections {...props} />);
  await user.type(await screen.findByLabelText('连接名称'), '仓库');
  await user.type(screen.getByLabelText('数据库名称'), 'db');
  await user.click(screen.getByRole('button', { name: '创建连接' }));
  expect(screen.getByLabelText('密码')).toBeDisabled();
  expect(screen.getByLabelText('连接名称')).toBeDisabled();
  finish(connection);
  await waitFor(() => expect(props.onDirtyChange).toHaveBeenLastCalledWith(false));
  expect(screen.getByLabelText('连接名称')).toHaveValue('');
});

it('shows non-admin users only the connection name and engine', async () => {
  const { props } = fixture();
  render(<Connections {...props} session={{ ...props.session, is_admin: false }} />);
  expect(await screen.findByText('数据仓库')).toBeInTheDocument();
  expect(screen.queryByText('private-db:5432')).not.toBeInTheDocument();
  expect(screen.queryByText('warehouse')).not.toBeInTheDocument();
  expect(screen.queryByText('reader')).not.toBeInTheDocument();
});

it('guards internal data tabs without losing dirty protection after a rejected switch', async () => {
  const user = userEvent.setup(); const { props } = fixture();
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
  render(<DataCenter {...props} />);
  await user.click(screen.getByRole('tab', { name: '数据源连接' }));
  await user.type(await screen.findByLabelText('连接名称'), '未保存');
  await user.click(screen.getByRole('tab', { name: '项目数据集' }));
  expect(confirm).toHaveBeenCalledOnce();
  expect(screen.getByLabelText('连接名称')).toHaveValue('未保存');
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(true);
  confirm.mockReturnValue(true);
  await user.click(screen.getByRole('tab', { name: '项目数据集' }));
  expect(screen.queryByLabelText('连接名称')).not.toBeInTheDocument();
  expect(props.onDirtyChange).toHaveBeenLastCalledWith(false);
});
