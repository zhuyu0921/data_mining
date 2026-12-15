import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Background, Controls, MiniMap, ReactFlow, addEdge, useEdgesState, useNodesState, type Connection, type NodeTypes } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import './workflows/workflows.css';
import type { Operator, Workflow, WorkflowRun } from '../api/types';
import type { PageProps } from '../app/types';
import { EmptyState, ErrorState, LoadingState } from '../components/AsyncState';
import { fromWorkflowSpec, hydrateOperators, toWorkflowSpec, type WorkflowFlowEdge, type WorkflowFlowNode } from './workflows/graph';
import { OperatorNode } from './workflows/OperatorNode';
import { ParameterEditor } from './workflows/ParameterEditor';

const nodeTypes: NodeTypes = { operator: OperatorNode };
const newId = () => `workflow-${globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`}`;
type ValidationResult = { valid: boolean; issues: { code: string; message: string; node_id?: string | null }[]; execution_order: string[] };

export function WorkflowEditor({ api, project, onRefresh, onDirtyChange }: PageProps) {
  const canWrite = project.access !== 'view';
  const [operators, setOperators] = useState<Operator[]>([]);
  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [selectedWorkflowId, setSelectedWorkflowId] = useState('');
  const [name, setName] = useState('');
  const [specId, setSpecId] = useState(newId);
  const [specVersion, setSpecVersion] = useState('1.0.0');
  const [nodes, setNodes, onNodesChange] = useNodesState<WorkflowFlowNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<WorkflowFlowEdge>([]);
  const [selectedNodeId, setSelectedNodeId] = useState('');
  const [runs, setRuns] = useState<WorkflowRun[]>([]);
  const [validation, setValidation] = useState<ValidationResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [selectionPrompt, setSelectionPrompt] = useState('');
  const [dirty, setDirty] = useState(false);
  const [invalidParameterDrafts, setInvalidParameterDrafts] = useState<Record<string, true>>({});
  const [savedName, setSavedName] = useState('');
  const requestGeneration = useRef(0);
  const mounted = useRef(true);

  const reportDirty = useCallback((next: boolean) => { setDirty(next); onDirtyChange?.(next); }, [onDirtyChange]);
  const refresh = useCallback(async () => {
    const generation = ++requestGeneration.current;
    setLoading(true); setError('');
    try {
      const [catalog, items] = await Promise.all([
        api.request<{ operators: Operator[] }>('/operators'),
        api.request<Workflow[]>(`/workflows?project_id=${encodeURIComponent(project.id)}`),
      ]);
      if (generation !== requestGeneration.current) return;
      setOperators(catalog.operators);
      setWorkflows(items);
      setError('');
    } catch (cause) {
      if (generation === requestGeneration.current) setError(cause instanceof Error ? cause.message : '无法读取工作流');
    } finally { if (generation === requestGeneration.current) setLoading(false); }
  }, [api, project.id]);

  useEffect(() => { void refresh(); return () => { requestGeneration.current += 1; }; }, [refresh]);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => {
    const handler = (event: BeforeUnloadEvent) => { if (dirty) { event.preventDefault(); event.returnValue = ''; } };
    window.addEventListener('beforeunload', handler);
    return () => window.removeEventListener('beforeunload', handler);
  }, [dirty]);

  const selectedNode = nodes.find((node) => node.id === selectedNodeId);
  const hasInvalidParameterDrafts = Object.keys(invalidParameterDrafts).length > 0;
  const spec = useMemo(() => toWorkflowSpec(nodes, edges, specId, specVersion), [nodes, edges, specId, specVersion]);

  const loadWorkflow = useCallback(async (workflowId: string) => {
    if (!workflowId) {
      setSelectedWorkflowId(''); setName(''); setSavedName(''); setSpecId(newId()); setSpecVersion('1.0.0');
      setNodes([]); setEdges([]); setRuns([]); setValidation(null); setInvalidParameterDrafts({}); reportDirty(false); return;
    }
    const generation = ++requestGeneration.current;
    setBusy('open'); setError('');
    try {
      const workflow = await api.request<Workflow>(`/workflows/${encodeURIComponent(workflowId)}`);
      if (generation !== requestGeneration.current) return;
      const graph = fromWorkflowSpec(workflow.spec);
      setNodes(hydrateOperators(graph.nodes, operators).map((node) => ({ ...node, data: { ...node.data, onParametersChange: undefined } })));
      setEdges(graph.edges); setSpecId(workflow.spec.id); setSpecVersion(workflow.spec.version); setSelectedWorkflowId(workflow.id); setName(workflow.name); setSavedName(workflow.name); setSelectedNodeId(''); setValidation(null); setInvalidParameterDrafts({}); reportDirty(false);
      const history = await api.request<WorkflowRun[]>(`/workflows/${encodeURIComponent(workflow.id)}/runs`);
      if (generation === requestGeneration.current) setRuns(history);
    } catch (cause) { if (generation === requestGeneration.current) setError(cause instanceof Error ? cause.message : '无法打开工作流'); }
    finally { if (generation === requestGeneration.current) setBusy(''); }
  }, [api, operators, reportDirty, setEdges, setNodes]);

  const addOperator = (operator: Operator) => {
    if (!canWrite) return;
    const id = `${operator.id.replace(/[^a-zA-Z0-9_-]/g, '-')}-${newId().slice(-8)}`;
    setNodes((current) => [...current, { id, type: 'operator', position: { x: 100 + (current.length % 3) * 260, y: 100 + Math.floor(current.length / 3) * 180 }, data: { definition: operator, parameters: {} } }]);
    setSelectedNodeId(id); setValidation(null); reportDirty(true);
  };

  const validConnection = useCallback((connection: Connection | WorkflowFlowEdge) => {
    if (!connection.source || !connection.target || connection.source === connection.target) return false;
    const source = nodes.find((node) => node.id === connection.source);
    const target = nodes.find((node) => node.id === connection.target);
    const sourcePort = source?.data.definition.outputs.find((port) => `out:${port.name}` === connection.sourceHandle);
    const targetPort = target?.data.definition.inputs.find((port) => `in:${port.name}` === connection.targetHandle);
    return Boolean(sourcePort && targetPort && (sourcePort.data_type === targetPort.data_type || sourcePort.data_type === 'any' || targetPort.data_type === 'any'));
  }, [nodes]);

  const connect = useCallback((connection: Connection) => {
    if (!canWrite || !validConnection(connection)) return;
    setEdges((current) => addEdge({ ...connection, id: `${connection.source}:${connection.sourceHandle}->${connection.target}:${connection.targetHandle}`, type: 'smoothstep' }, current));
    setValidation(null); reportDirty(true);
  }, [canWrite, reportDirty, setEdges, validConnection]);

  const changeParameters = (parameters: Record<string, unknown>) => {
    if (!canWrite || !selectedNodeId) return;
    setNodes((current) => current.map((node) => node.id === selectedNodeId ? { ...node, data: { ...node.data, parameters } } : node));
    setValidation(null); reportDirty(true);
  };

  const removeSelected = () => {
    if (!canWrite || !selectedNodeId) return;
    const removedNodeId = selectedNodeId;
    setNodes((current) => current.filter((node) => node.id !== selectedNodeId));
    setEdges((current) => current.filter((edge) => edge.source !== selectedNodeId && edge.target !== selectedNodeId));
    setInvalidParameterDrafts((current) => Object.fromEntries(Object.entries(current).filter(([key]) => !key.startsWith(`${removedNodeId}:`))));
    setSelectedNodeId(''); reportDirty(true); setValidation(null);
  };

  const validate = async () => {
    if (busy !== '' || loading || hasInvalidParameterDrafts) return false;
    setBusy('validate'); setError(''); setValidation(null);
    try {
      const result = await api.request<ValidationResult>('/workflows/validate', { method: 'POST', body: JSON.stringify({ project_id: project.id, spec }) });
      if (!mounted.current) return false;
      setValidation(result);
      return result.valid;
    } catch (cause) { if (mounted.current) setError(cause instanceof Error ? cause.message : '工作流验证失败'); return false; }
    finally { if (mounted.current) setBusy(''); }
  };

  const save = async () => {
    if (!canWrite || busy !== '' || loading || hasInvalidParameterDrafts || !name.trim()) return;
    setBusy('save'); setError('');
    try {
      const checked = await api.request<ValidationResult>('/workflows/validate', { method: 'POST', body: JSON.stringify({ project_id: project.id, spec }) });
      if (!mounted.current) return;
      setValidation(checked);
      if (!checked.valid) return;
      const path = selectedWorkflowId ? `/workflows/${encodeURIComponent(selectedWorkflowId)}` : '/workflows';
      const body = selectedWorkflowId ? { name: name.trim(), spec } : { project_id: project.id, name: name.trim(), spec };
      const saved = await api.request<Workflow>(path, { method: selectedWorkflowId ? 'PUT' : 'POST', body: JSON.stringify(body) });
      if (!mounted.current) return;
      setSelectedWorkflowId(saved.id); setSpecId(saved.spec.id); setSpecVersion(saved.spec.version); setSavedName(saved.name); setName(saved.name); reportDirty(false); onRefresh(); await refresh();
      setSelectedWorkflowId(saved.id);
    } catch (cause) { if (mounted.current) setError(cause instanceof Error ? cause.message : '保存工作流失败'); }
    finally { if (mounted.current) setBusy(''); }
  };

  const run = async () => {
    if (!canWrite || busy !== '' || loading || hasInvalidParameterDrafts || !selectedWorkflowId) return;
    setBusy('run'); setError('');
    try {
      const result = await api.request<WorkflowRun>(`/workflows/${encodeURIComponent(selectedWorkflowId)}/runs`, { method: 'POST' });
      if (!mounted.current) return;
      setRuns((current) => [result, ...current.filter((item) => item.id !== result.id)]);
    } catch (cause) { if (mounted.current) setError(cause instanceof Error ? cause.message : '运行工作流失败'); }
    finally { if (mounted.current) setBusy(''); }
  };

  const handleNodesChange = useCallback((changes: Parameters<typeof onNodesChange>[0]) => {
    if (!canWrite || busy !== '') return;
    const removed = new Set(changes.filter((change) => change.type === 'remove').map((change) => change.id));
    onNodesChange(changes);
    if (removed.size) {
      setEdges((current) => current.filter((edge) => !removed.has(edge.source) && !removed.has(edge.target)));
      setSelectedNodeId((current) => removed.has(current) ? '' : current);
    }
    if (changes.some((change) => change.type === 'remove' || (change.type === 'position' && change.dragging === false))) {
      setValidation(null); reportDirty(true);
    }
  }, [busy, canWrite, onNodesChange, reportDirty, setEdges]);

  const handleEdgesChange = useCallback((changes: Parameters<typeof onEdgesChange>[0]) => {
    if (!canWrite || busy !== '') return;
    onEdgesChange(changes);
    if (changes.some((change) => change.type === 'remove')) { setValidation(null); reportDirty(true); }
  }, [busy, canWrite, onEdgesChange, reportDirty]);

  const hasUncommittedChanges = dirty || name !== savedName;
  useEffect(() => { reportDirty(hasUncommittedChanges); }, [hasUncommittedChanges, reportDirty]);

  return <div className="stack workflow-editor">
    <div className="page-heading"><div><span className="eyebrow">ORCHESTRATION / CANVAS</span><h1>可视化工作流</h1><p className="muted heading-detail">添加算子、连接类型端口并运行项目流程。</p></div><div className="heading-actions"><button className="button" onClick={() => void refresh()} disabled={loading || busy !== ''}>刷新</button><button className="button" onClick={() => void validate()} disabled={loading || busy !== '' || hasInvalidParameterDrafts}>验证工作流</button>{canWrite && <><button className="button primary" onClick={() => void save()} disabled={loading || busy !== '' || hasInvalidParameterDrafts || !name.trim() || !hasUncommittedChanges}>保存工作流</button><button className="button" onClick={() => void run()} disabled={loading || busy !== '' || hasInvalidParameterDrafts || !selectedWorkflowId || hasUncommittedChanges}>运行工作流</button></>}</div></div>
    {error && <ErrorState message={error} />}
    {loading ? <LoadingState label="正在读取算子和工作流…" /> : <>
      {!canWrite && <p className="tag warning">只读成员：可以查看流程及运行历史。</p>}
        <section className="panel"><div className="panel-header"><h2>流程信息</h2><span className="muted">{hasUncommittedChanges ? '有未保存的更改' : '已保存'}</span></div><div className="panel-body form-grid"><label className="field">打开工作流<select aria-label="打开工作流" value={selectedWorkflowId} disabled={busy !== ''} onChange={(event) => { if (hasUncommittedChanges && !window.confirm('当前更改尚未保存，确定切换工作流吗？')) { event.currentTarget.value = selectedWorkflowId; return; } void loadWorkflow(event.target.value); }}><option value="">新建工作流</option>{workflows.map((workflow) => <option key={workflow.id} value={workflow.id}>{workflow.name}</option>)}</select></label><label className="field">工作流名称<input aria-label="工作流名称" value={name} disabled={!canWrite || busy !== ''} onChange={(event) => setName(event.target.value)} placeholder="例如：销售数据汇总" /></label></div></section>
      {operators.length === 0 ? <EmptyState title="没有可用算子" detail="算子目录为空，请先在平台注册可用算子。" /> : <div className="workflow-layout">
        <aside className="panel workflow-palette"><div className="panel-header"><h2>算子目录</h2><span className="tag">{operators.length}</span></div><div className="panel-body stack">{operators.map((operator) => <article className="workflow-operator" key={`${operator.id}@${operator.version}`}><div><strong>{operator.display_name}</strong><small>{operator.id} · v{operator.version}</small><p>{operator.description}</p></div><button className="button" aria-label={`添加 ${operator.display_name}`} disabled={!canWrite || busy !== ''} onClick={() => addOperator(operator)}>添加</button></article>)}</div></aside>
        <section className="panel workflow-canvas-panel" aria-label="工作流画布"><div className="panel-header"><h2>画布</h2><span className="muted">拖动节点移动 · 从输出端口拖向兼容输入端口</span></div>{selectionPrompt && <p className="error" role="alert">{selectionPrompt}</p>}<div className="workflow-canvas"><ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} onNodesChange={handleNodesChange} onEdgesChange={handleEdgesChange} onConnect={connect} isValidConnection={validConnection} onNodeClick={(_, node) => { if (hasInvalidParameterDrafts && node.id !== selectedNodeId) { setSelectionPrompt('请先修正无效 JSON，或删除对应节点，再切换节点。'); return; } setSelectionPrompt(''); setSelectedNodeId(node.id); }} onPaneClick={() => { if (hasInvalidParameterDrafts) { setSelectionPrompt('请先修正无效 JSON，或删除对应节点，再切换节点。'); return; } setSelectionPrompt(''); setSelectedNodeId(''); }} nodesDraggable={canWrite && busy === ''} nodesConnectable={canWrite && busy === ''} deleteKeyCode={canWrite && busy === '' ? ['Backspace', 'Delete'] : null} elementsSelectable fitView><MiniMap pannable zoomable /><Controls showInteractive={canWrite && busy === ''} /><Background gap={20} size={1} /></ReactFlow></div></section>
      </div>}
      {selectedNode && <section className="panel"><div className="panel-header"><h2>节点参数 · {selectedNode.data.definition.display_name}</h2>{canWrite && <button className="button danger" disabled={busy !== ''} onClick={removeSelected}>删除节点</button>}</div><div className="panel-body"><ParameterEditor key={selectedNode.id} operator={selectedNode.data.definition} parameters={selectedNode.data.parameters} onChange={changeParameters} onDraftChange={() => reportDirty(true)} onValidityChange={(key, valid) => setInvalidParameterDrafts((current) => { const draftKey = `${selectedNode.id}:${key}`; if (valid) { const { [draftKey]: _removed, ...rest } = current; return rest; } return { ...current, [draftKey]: true }; })} disabled={!canWrite || busy !== ''} /></div></section>}
      {validation && <section className="panel" aria-live="polite"><div className="panel-header"><h2>验证结果</h2><span className={`tag ${validation.valid ? 'success' : 'warning'}`}>{validation.valid ? '通过' : '发现问题'}</span></div><div className="panel-body stack">{validation.valid ? <p>执行顺序：{validation.execution_order.join(' → ') || '无节点'}</p> : validation.issues.map((issue, index) => <p className="error" key={`${issue.node_id}-${issue.code}-${index}`}>{issue.node_id ? `${issue.node_id} · ` : ''}{issue.message}</p>)}</div></section>}
      <section className="panel"><div className="panel-header"><h2>运行历史</h2><span className="muted">{runs.length} 次运行</span></div><div className="panel-body">{runs.length === 0 ? <EmptyState title="暂无运行记录" detail="保存工作流后可以运行并在此查看节点结果。" /> : <div className="stack">{runs.map((item) => { const successful = ['success', 'succeeded'].includes(item.status.toLowerCase()); return <article className="panel workflow-run" key={item.id}><div className="panel-header"><strong>{item.id}</strong><span className={`tag ${successful ? 'success' : 'warning'}`}>{item.status}</span><time className="muted">{new Date(item.created_at).toLocaleString()}</time></div><div className="panel-body">{item.error && <p className="error">{item.error}</p>}<pre>{JSON.stringify(item.node_results, null, 2)}</pre></div></article>; })}</div>}</div></section>
    </>}
  </div>;
}
