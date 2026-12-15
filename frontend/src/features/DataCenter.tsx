import { Download, FileUp, Search, TableProperties } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { PageProps } from '../app/types';
import type { Dataset, DatasetPreview } from '../api/types';
import { EmptyState, ErrorState, LoadingState } from '../components/AsyncState';
import { PageHeading } from '../components/ui';
import { Connections } from './Connections';

export function DataCenter(props: PageProps) {
  const { api, project, onRefresh } = props;
  const [tab, setTab] = useState<'datasets' | 'connections'>('datasets');
  const [connectionDirty, setConnectionDirty] = useState(false);
  const reportConnectionDirty = useCallback((dirty: boolean) => {
    setConnectionDirty(dirty); props.onDirtyChange?.(dirty);
  }, [props.onDirtyChange]);
  const changeTab = (next: 'datasets' | 'connections') => {
    if (next === tab) return;
    if (connectionDirty && !window.confirm('连接配置尚未保存，确定离开当前标签页吗？')) return;
    reportConnectionDirty(false); setTab(next);
  };
  const [items, setItems] = useState<Dataset[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [preview, setPreview] = useState<DatasetPreview | null>(null);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const previewController = useRef<AbortController | null>(null);
  const previewGeneration = useRef(0);
  const listGeneration = useRef(0);
  const mounted = useRef(false);
  const projectIdRef = useRef(project.id);
  projectIdRef.current = project.id;
  const canWrite = project.access !== 'view';
  const selected = items.find((item) => item.id === selectedId) ?? null;
  const filtered = useMemo(() => items.filter((item) => item.name.toLocaleLowerCase().includes(search.toLocaleLowerCase())), [items, search]);

  const load = useCallback(async (signal?: AbortSignal) => {
    const generation = ++listGeneration.current;
    setLoading(true); setError(null);
    try {
      const rows = await api.request<Dataset[]>(`/projects/${project.id}/datasets`, { signal });
      if (signal?.aborted || generation !== listGeneration.current || !mounted.current || projectIdRef.current !== project.id) return;
      setItems(rows);
      setSelectedId((current) => rows.some((item) => item.id === current) ? current : '');
    } catch (cause) {
      if (!signal?.aborted && generation === listGeneration.current && mounted.current && projectIdRef.current === project.id) setError(cause instanceof Error ? cause.message : '数据集列表读取失败');
    } finally {
      if (!signal?.aborted && generation === listGeneration.current && mounted.current && projectIdRef.current === project.id) setLoading(false);
    }
  }, [api, project.id]);
  useEffect(() => {
    mounted.current = true;
    setUploading(false);
    const controller = new AbortController();
    void load(controller.signal);
    return () => {
      mounted.current = false;
      controller.abort();
      listGeneration.current += 1;
      previewGeneration.current += 1;
      previewController.current?.abort();
      previewController.current = null;
    };
  }, [load]);

  const loadPreview = async (dataset: Dataset, projectId = project.id) => {
    previewController.current?.abort();
    const controller = new AbortController(); previewController.current = controller;
    const generation = ++previewGeneration.current;
    setSelectedId(dataset.id); setPreview(null); setPreviewError(null); setPreviewLoading(true);
    const isCurrent = () => mounted.current && !controller.signal.aborted && generation === previewGeneration.current && projectIdRef.current === projectId;
    try { const data = await api.request<DatasetPreview>(`/datasets/${dataset.id}/preview`, { signal: controller.signal }); if (isCurrent()) setPreview(data); }
    catch (cause) { if (isCurrent()) setPreviewError(cause instanceof Error ? cause.message : '无法预览此数据集'); }
    finally { if (isCurrent()) setPreviewLoading(false); }
  };
  const chooseDataset = (dataset: Dataset) => loadPreview(dataset);
  const upload = async (file: File | undefined) => {
    if (!file || !canWrite) return;
    const uploadProjectId = project.id;
    const body = new FormData(); body.append('file', file);
    setUploading(true); setError(null);
    try {
      const created = await api.request<Dataset>(`/projects/${uploadProjectId}/datasets`, { method: 'POST', body });
      if (!mounted.current || projectIdRef.current !== uploadProjectId) return;
      await load();
      if (!mounted.current || projectIdRef.current !== uploadProjectId) return;
      await loadPreview(created, uploadProjectId);
      if (mounted.current && projectIdRef.current === uploadProjectId) onRefresh();
    } catch (cause) {
      if (mounted.current && projectIdRef.current === uploadProjectId) setError(cause instanceof Error ? cause.message : '上传失败');
    } finally {
      if (mounted.current && projectIdRef.current === uploadProjectId) setUploading(false);
    }
  };
  const download = async () => {
    if (!selected) return;
    try {
      const blob = await api.download(`/datasets/${selected.id}/content`);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a'); anchor.href = url; anchor.download = selected.name; anchor.click();
      URL.revokeObjectURL(url);
    } catch (cause) { setPreviewError(cause instanceof Error ? cause.message : '下载失败'); }
  };

  return <>
    <PageHeading eyebrow="DATA / CATALOG" title="数据中心" detail="项目数据集与数据库连接" actions={<button className="button quiet" onClick={() => void load()} disabled={loading}>刷新列表</button>} />
    <div className="tabs" role="tablist" aria-label="数据中心内容"><button id="datasets-tab" role="tab" aria-selected={tab === 'datasets'} aria-controls="datasets-panel" onClick={() => changeTab('datasets')}>项目数据集</button><button id="connections-tab" role="tab" aria-selected={tab === 'connections'} aria-controls="connections-panel" onClick={() => changeTab('connections')}>数据源连接</button></div>
    {tab === 'connections' ? <section id="connections-panel" role="tabpanel" aria-labelledby="connections-tab"><Connections {...props} onDirtyChange={reportConnectionDirty} /></section> : <section id="datasets-panel" role="tabpanel" aria-labelledby="datasets-tab" className="stack">
      {error && <ErrorState message={error} onRetry={() => void load()} />}
      <div className="split">
        <section className="panel"><div className="panel-header"><h2>项目数据集</h2><span className="muted">{items.length} 项</span></div>
          <div className="panel-body stack"><label className="field">搜索数据集<span className="toolbar"><Search size={14} aria-hidden="true" /><input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="按文件名筛选" /></span></label>
            {canWrite && <label className="field">上传数据集<input aria-label="上传数据集" type="file" disabled={uploading} onChange={(event) => { void upload(event.target.files?.[0]); event.currentTarget.value = ''; }} /><span className="muted small">{uploading ? '正在上传…' : '上传将存入当前项目'}</span></label>}
            {loading ? <LoadingState label="正在读取数据集…" /> : filtered.length === 0 ? <EmptyState title={items.length ? '没有匹配的数据集' : '当前项目还没有数据'} detail={items.length ? '尝试其他文件名。' : '上传 CSV、TSV 或其他项目文件，文件列表会从服务端更新。'} /> : <div className="dataset-list" aria-label="数据集列表">{filtered.map((item) => <button className="dataset-item" key={item.id} aria-pressed={selectedId === item.id} onClick={() => void chooseDataset(item)}><TableProperties size={16} aria-hidden="true" /><span className="dataset-item-copy"><strong>{item.name}</strong><small>{formatBytes(item.size_bytes)} · {new Date(item.created_at).toLocaleString()}</small></span><span className="tag">数据集</span></button>)}</div>}
          </div>
        </section>
        <section className="panel"><div className="panel-header"><h2>字段预览</h2><div className="toolbar">{selected && <button className="button" onClick={() => void download()}><Download size={14} />下载</button>}</div></div>
          {!selected ? <EmptyState title="选择一个数据集" detail="支持的 CSV 和 TSV 文件会显示有界样本与字段质量信息。其他格式仍可下载。" /> : <>
            <div className="panel-body stack"><div className="toolbar" style={{ justifyContent: 'space-between' }}><strong>{selected.name}</strong><span className="tag">{formatBytes(selected.size_bytes)}</span></div>
              {previewLoading ? <LoadingState label="正在读取有界样本…" /> : previewError ? <ErrorState message={previewError} /> : preview && <>
                <p className="muted small">抽样 {preview.sampled_rows} 行{preview.truncated ? ' · 样本已截断' : ''} · 仅描述预览样本，不代表全量数据质量</p>
                <div className="table-wrap"><table className="data-table" aria-label="数据预览"><thead><tr>{preview.columns.map((column) => <th key={column}>{column}</th>)}</tr></thead><tbody>{preview.rows.map((row, rowIndex) => <tr key={rowIndex}>{preview.columns.map((column, index) => <td key={`${rowIndex}-${column}`}>{row[index] || <span className="muted">∅</span>}</td>)}</tr>)}</tbody></table></div>
              </>}
            </div>
            {preview && <div className="panel-body" style={{ borderTop: '1px solid var(--border)' }}><div className="toolbar" style={{ justifyContent: 'space-between', marginBottom: 11 }}><strong style={{ fontSize: 11 }}>字段样本质量</strong><span className="tag warning">采样统计</span></div><div className="stack">{preview.fields.map((field) => <div className="metric" key={field.name}><span className="metric-name">{field.name} <span className="muted">· {field.type}</span></span><span>{Math.round(field.missing_ratio * 100)}%</span><div className="metric-bar"><span style={{ width: `${Math.min(100, Math.max(0, field.missing_ratio * 100))}%`, background: field.missing_ratio > 0 ? 'var(--warning)' : 'var(--success)' }} /></div><span className="muted small">{field.missing_count} 个空值 / {preview.sampled_rows} 个样本</span></div>)}</div></div>}
          </>}
        </section>
      </div>
      <div className="muted small"><FileUp size={13} aria-hidden="true" style={{ verticalAlign: 'middle', marginRight: 5 }} />{canWrite ? '上传权限由项目角色控制。' : '当前项目为只读访问，不能上传或修改数据。'} 数据访问由服务端项目权限校验。</div>
    </section>}
  </>;
}

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
