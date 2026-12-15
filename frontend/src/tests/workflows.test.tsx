import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiClient } from '../api/client';
import type { Operator, Project, Session, WorkflowSpec } from '../api/types';
import { WorkflowEditor } from '../features/WorkflowEditor';
import { fromWorkflowSpec, toWorkflowSpec } from '../features/workflows/graph';
import { ParameterEditor } from '../features/workflows/ParameterEditor';

class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
Object.defineProperty(globalThis, 'ResizeObserver', { configurable: true, value: ResizeObserverStub });

const project: Project = { id: 'p-1', name: 'Lab', owner_id: 'u-1', access: 'edit' };
const session: Session = { id: 'u-1', username: 'alice', is_admin: true, notebook_url: '/hub/user-redirect/lab' };
const operators: Operator[] = [
  { id: 'sample.load', version: '1.0.0', display_name: '加载数据', description: '读取表格', inputs: [], outputs: [{ name: 'table', data_type: 'table', required: true }], parameters: { type: 'object', properties: { rows: { type: 'array', title: '数据行' } }, required: [] } },
  { id: 'sample.filter', version: '1.0.0', display_name: '筛选', description: '筛选行', inputs: [{ name: 'table', data_type: 'table', required: true }], outputs: [{ name: 'table', data_type: 'table', required: true }], parameters: { type: 'object', properties: { column: { type: 'string' }, op: { type: 'string', enum: ['eq', 'gt'] }, value: { type: 'string' } }, required: ['column', 'value'] } },
];
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

describe('workflow graph conversion', () => {
  it('round trips typed ports, parameters and saved positions, and lays out legacy nodes', () => {
    const spec: WorkflowSpec = { id: 'wf-1', version: '1.0.0', nodes: [
      { id: 'load', operator_id: 'sample.load', operator_version: '1.0.0', parameters: { rows: [{ x: 1 }] }, position: { x: 84, y: 112 } },
      { id: 'filter', operator_id: 'sample.filter', operator_version: '1.0.0', parameters: { column: 'x', value: '1' } },
    ], edges: [{ source_node: 'load', source_port: 'table', target_node: 'filter', target_port: 'table' }] };
    const graph = fromWorkflowSpec(spec);
    expect(graph.nodes.map((node) => node.position)).toEqual([{ x: 84, y: 112 }, { x: 560, y: 80 }]);
    expect(graph.edges[0]).toMatchObject({ source: 'load', sourceHandle: 'out:table', target: 'filter', targetHandle: 'in:table' });
    expect(toWorkflowSpec(graph.nodes, graph.edges, 'wf-1')).toEqual({ ...spec, nodes: spec.nodes.map((node, index) => ({ ...node, position: graph.nodes[index].position })) });
  });

  it('preserves saved workflow versions rather than rewriting them', () => {
    expect(toWorkflowSpec([], [], 'v2-flow', '2.4.0').version).toBe('2.4.0');
  });
});

describe('WorkflowEditor', () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

  it('loads actual operators and workflows, validates before saving, runs and shows node results', async () => {
    const existing: WorkflowSpec = { id: 'wf-1', version: '1.0.0', nodes: [
      { id: 'load', operator_id: 'sample.load', operator_version: '1.0.0', parameters: { rows: [{ x: 1 }] }, position: { x: 90, y: 120 } },
      { id: 'load-2', operator_id: 'sample.load', operator_version: '1.0.0', parameters: { rows: [] }, position: { x: 360, y: 120 } },
    ], edges: [] };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/operators')) return json({ operators });
      if (url.endsWith('/workflows?project_id=p-1')) return json([{ id: 'wf-1', project_id: 'p-1', name: '旧流程', version: '1.0.0', spec: existing, created_at: '2026-12-14T10:00:00Z' }]);
      if (url.endsWith('/workflows/wf-1') && (!init?.method || init.method === 'GET')) return json({ id: 'wf-1', project_id: 'p-1', name: '旧流程', version: '1.0.0', spec: existing, created_at: '2026-12-14T10:00:00Z' });
      if (url.endsWith('/workflows/wf-1/runs') && (!init?.method || init.method === 'GET')) return json([]);
      if (url.endsWith('/workflows/validate')) return json({ valid: true, issues: [], execution_order: ['load'] });
      if (url.endsWith('/workflows/wf-1') && init?.method === 'PUT') return json({ id: 'wf-1', name: '已更新', spec: existing });
      if (url.endsWith('/workflows/wf-1/runs') && init?.method === 'POST') return json({ id: 'run-1', workflow_id: 'wf-1', project_id: 'p-1', status: 'success', node_results: { load: { summary: { row_count: 1 } } }, error: null, created_at: '2026-12-14T10:00:00Z' }, 201);
      throw new Error(`Unexpected request: ${init?.method} ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<WorkflowEditor api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);
    expect(await screen.findByText('加载数据')).toBeInTheDocument();
    expect(await screen.findByText('旧流程')).toBeInTheDocument();
    fireEvent.change(screen.getByRole('combobox', { name: '打开工作流' }), { target: { value: 'wf-1' } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringMatching(/workflows\/wf-1\/runs$/), expect.anything()));
    fireEvent.change(screen.getByLabelText('工作流名称'), { target: { value: '已更新' } });
    fireEvent.click(screen.getByRole('button', { name: /验证工作流/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith('/api/workflows/validate', expect.objectContaining({ method: 'POST', body: expect.stringContaining('"position":{"x":90,"y":120}') })));
    fireEvent.click(screen.getByRole('button', { name: /保存工作流/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith('/api/workflows/wf-1', expect.objectContaining({ method: 'PUT', body: expect.stringContaining('"position":{"x":90,"y":120}') })));
    fireEvent.click(screen.getByRole('button', { name: /运行工作流/i }));
    expect(await screen.findByText(/row_count/)).toBeInTheDocument();
  });

  it('does not offer graph edits, save or run actions to view members', async () => {
    const existing: WorkflowSpec = { id: 'wf-1', version: '1.0.0', nodes: [], edges: [] };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/operators')) return json({ operators });
      if (url.endsWith('/workflows?project_id=p-1')) return json([{ id: 'wf-1', project_id: 'p-1', name: '只读流程', version: '1.0.0', spec: existing, created_at: '2026-12-14T10:00:00Z' }]);
      if (url.endsWith('/workflows/wf-1')) return json({ id: 'wf-1', project_id: 'p-1', name: '只读流程', version: '1.0.0', spec: existing, created_at: '2026-12-14T10:00:00Z' });
      if (url.endsWith('/workflows/wf-1/runs')) return json([]);
      if (url.endsWith('/workflows/validate') && init?.method === 'POST') return json({ valid: true, issues: [], execution_order: [] });
      throw new Error(`Unexpected request: ${init?.method} ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<WorkflowEditor api={new ApiClient('/api')} project={{ ...project, access: 'view' }} session={session} onRefresh={() => {}} />);
    expect(await screen.findByText('加载数据')).toBeInTheDocument();
    fireEvent.change(screen.getByRole('combobox', { name: '打开工作流' }), { target: { value: 'wf-1' } });
    await screen.findByText('只读流程');
    fireEvent.click(screen.getByRole('button', { name: /验证工作流/i }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith('/api/workflows/validate', expect.objectContaining({ method: 'POST' })));
    expect(await screen.findByText('通过')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /保存工作流/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /运行工作流/i })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /添加 加载数据/i })).toBeDisabled();
    expect(fetchMock).not.toHaveBeenCalledWith(expect.stringMatching(/workflows\/wf-1\/runs$/), expect.objectContaining({ method: 'POST' }));
  });

  it('uses typed numeric enum values from an operator schema', () => {
    const change = vi.fn();
    render(<ParameterEditor operator={{ ...operators[0], parameters: { properties: { mode: { type: 'number', enum: [1, 2] } } } }} parameters={{}} onChange={change} />);
    fireEvent.change(screen.getByLabelText('mode'), { target: { value: '2' } });
    expect(change).toHaveBeenCalledWith({ mode: 2 });
  });

  it('reports invalid JSON drafts without replacing the saved parameter value', () => {
    const change = vi.fn();
    const validity = vi.fn();
    render(<ParameterEditor operator={{ ...operators[0], parameters: { properties: { value: { type: 'object' } } } }} parameters={{ value: { keep: 1 } }} onChange={change} onValidityChange={validity} />);
    fireEvent.change(screen.getByLabelText('value'), { target: { value: '{' } });
    expect(validity).toHaveBeenLastCalledWith('value', false);
    expect(change).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText('value'), { target: { value: '{"next":2}' } });
    expect(validity).toHaveBeenLastCalledWith('value', true);
    expect(change).toHaveBeenLastCalledWith({ value: { next: 2 } });
  });

  it('keeps an invalid JSON draft when a sibling parameter changes', () => {
    const operator = { ...operators[0], parameters: { properties: { value: { type: 'object' }, label: { type: 'string' } } } };
    function Harness() {
      const [parameters, setParameters] = useState<Record<string, unknown>>({ value: { keep: 1 }, label: '' });
      return <ParameterEditor operator={operator} parameters={parameters} onChange={setParameters} />;
    }
    render(<Harness />);
    fireEvent.change(screen.getByLabelText('value'), { target: { value: '{' } });
    fireEvent.change(screen.getByLabelText('label'), { target: { value: 'edited' } });
    expect(screen.getByLabelText('value')).toHaveValue('{');
    expect(screen.getByText(/JSON 无效/i)).toBeInTheDocument();
  });

  it('blocks actions while an existing node has an invalid JSON draft', async () => {
    const existing: WorkflowSpec = { id: 'wf-1', version: '1.0.0', nodes: [
      { id: 'load', operator_id: 'sample.load', operator_version: '1.0.0', parameters: { rows: [{ x: 1 }] }, position: { x: 90, y: 120 } },
      { id: 'load-2', operator_id: 'sample.load', operator_version: '1.0.0', parameters: { rows: [] }, position: { x: 360, y: 120 } },
    ], edges: [] };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/operators')) return json({ operators });
      if (url.endsWith('/workflows?project_id=p-1')) return json([{ id: 'wf-1', project_id: 'p-1', name: '流程', version: '1.0.0', spec: existing, created_at: '2026-12-14T10:00:00Z' }]);
      if (url.endsWith('/workflows/wf-1') && (!init?.method || init.method === 'GET')) return json({ id: 'wf-1', project_id: 'p-1', name: '流程', version: '1.0.0', spec: existing, created_at: '2026-12-14T10:00:00Z' });
      if (url.endsWith('/workflows/wf-1/runs')) return json([]);
      throw new Error(`Unexpected request: ${init?.method} ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    const view = render(<WorkflowEditor api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);
    await screen.findByText('加载数据');
    fireEvent.change(screen.getByRole('combobox', { name: '打开工作流' }), { target: { value: 'wf-1' } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringMatching(/workflows\/wf-1\/runs$/), expect.anything()));
    const node = await waitFor(() => {
      const element = view.container.querySelector('.react-flow__node');
      expect(element).not.toBeNull();
      return element as HTMLElement;
    });
    fireEvent.click(node);
    await screen.findByLabelText('rows');
    fireEvent.change(screen.getByLabelText('rows'), { target: { value: '[' } });
    expect(screen.getByRole('button', { name: /验证工作流/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /保存工作流/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /运行工作流/i })).toBeDisabled();
    expect(screen.getByText(/参数 rows 的 JSON 无效/i)).toBeInTheDocument();
    const graphNodes = view.container.querySelectorAll('.react-flow__node');
    expect(graphNodes.length).toBe(2);
    fireEvent.click(graphNodes[1] as HTMLElement);
    expect(screen.getByLabelText('rows')).toHaveValue('[');
    expect(screen.getByText(/请先修正无效 JSON，或删除对应节点/i)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('rows'), { target: { value: '[{"x":2}]' } });
    expect(screen.getByRole('button', { name: /验证工作流/i })).not.toBeDisabled();
    expect(screen.getByRole('button', { name: /保存工作流/i })).not.toBeDisabled();
  });

  it.each([['numeric', 12.5], ['boolean', false], ['null', null]])('preserves a valid JSON %s value for an untyped parameter', (label, expected) => {
    const change = vi.fn();
    render(<ParameterEditor operator={{ ...operators[0], parameters: { properties: { value: {} } } }} parameters={{}} onChange={change} />);
    fireEvent.change(screen.getByLabelText('value'), { target: { value: JSON.stringify(expected) } });
    expect(change).toHaveBeenCalledWith({ value: expected });
    expect(screen.getByLabelText('value')).toHaveAttribute('aria-label', 'value');
    expect(label).toBeTruthy();
  });

  it('disables refresh while opening a workflow so it cannot invalidate the open request', async () => {
    let finishOpen!: (value: Response) => void;
    const openResponse = new Promise<Response>((resolve) => { finishOpen = resolve; });
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/operators')) return json({ operators });
      if (url.endsWith('/workflows?project_id=p-1')) return json([{ id: 'wf-1', project_id: 'p-1', name: '流程', version: '1.0.0', spec: { id: 'wf-1', version: '1.0.0', nodes: [], edges: [] }, created_at: '2026-12-14T10:00:00Z' }]);
      if (url.endsWith('/workflows/wf-1')) return openResponse;
      throw new Error(`Unexpected request ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<WorkflowEditor api={new ApiClient('/api')} project={project} session={session} onRefresh={() => {}} />);
    await screen.findByText('加载数据');
    fireEvent.change(screen.getByRole('combobox', { name: '打开工作流' }), { target: { value: 'wf-1' } });
    expect(screen.getByRole('button', { name: '刷新' })).toBeDisabled();
    expect(screen.getByRole('button', { name: /验证工作流/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /保存工作流/i })).toBeDisabled();
    finishOpen(json({ id: 'wf-1', project_id: 'p-1', name: '流程', version: '1.0.0', spec: { id: 'wf-1', version: '1.0.0', nodes: [], edges: [] }, created_at: '2026-12-14T10:00:00Z' }));
  });
});
