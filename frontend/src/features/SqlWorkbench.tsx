import { useEffect, useRef, useState } from 'react';
import type { PageProps } from '../app/types';
import type { Connection, Dataset, SqlResult } from '../api/types';
import { loadHistory, saveHistory, type QueryHistoryEntry } from './sql/history';
import { PAGE_SIZE, numericColumns, resultToCsv } from './sql/results';
import './sql/workbench.css';

export function SqlWorkbench({ api, project, onDirtyChange }: PageProps) {
  const [connections, setConnections] = useState<Connection[]>([]);
  const [connectionId, setConnectionId] = useState('');
  const [statement, setStatement] = useState('');
  const [savedStatement, setSavedStatement] = useState('');
  const [result, setResult] = useState<SqlResult | null>(null);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [history, setHistory] = useState<QueryHistoryEntry[]>(() => loadHistory(project.id));
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const activeRequest = useRef<AbortController | null>(null);
  const [activeController, setActiveController] = useState<AbortController | null>(null);
  const statementRef = useRef(statement);
  const savedStatementRef = useRef(savedStatement);
  const openSequence = useRef(0);
  statementRef.current = statement;
  savedStatementRef.current = savedStatement;
  const canWrite = project.access !== 'view';

  useEffect(() => {
    let live = true;
    setLoading(true);
    Promise.all([api.request<Connection[]>('/connections'), api.request<Dataset[]>(`/projects/${project.id}/datasets`)]).then(([items, files]) => {
      if (!live) return;
      setConnections(items); setConnectionId(items[0]?.id ?? ''); setDatasets(files.filter((file) => file.name.toLowerCase().endsWith('.sql'))); setError('');
    }).catch((cause) => live && setError(cause instanceof Error ? cause.message : '无法加载 SQL 工作台')).finally(() => live && setLoading(false));
    return () => { live = false; };
  }, [api, project.id]);

  useEffect(() => { onDirtyChange?.(statement !== savedStatement); }, [onDirtyChange, statement, savedStatement]);
  useEffect(() => {
    activeRequest.current?.abort();
    return () => { activeRequest.current?.abort(); };
  }, [project.id]);

  async function run() {
    if (!canWrite || !connectionId || !statement.trim()) return;
    const next = new AbortController(); activeRequest.current = next; setActiveController(next); setRunning(true); setError(''); setMessage(''); setPage(0);
    try {
      const data = await api.request<SqlResult>('/sql/execute', { method: 'POST', signal: next.signal, body: JSON.stringify({ project_id: project.id, connection_id: connectionId, statement: statement.trim() }) });
      if (activeRequest.current !== next || next.signal.aborted) return;
      setResult(data); setHistory(saveHistory(project.id, statement.trim()));
    } catch (cause) {
      if (activeRequest.current === next && (cause as Error).name !== 'AbortError') setError(cause instanceof Error ? cause.message : 'SQL 执行失败');
    } finally {
      if (activeRequest.current === next) { activeRequest.current = null; setRunning(false); setActiveController(null); }
    }
  }

  async function saveSql() {
    if (!canWrite || !statement.trim()) return;
    const form = new FormData(); form.append('file', new File([statement], `query-${new Date().toISOString().replace(/[:.]/g, '-')}.sql`, { type: 'text/plain' }));
    try { const saved = await api.request<Dataset>(`/projects/${project.id}/datasets`, { method: 'POST', body: form }); setDatasets((items) => [saved, ...items.filter((item) => item.id !== saved.id)]); setSavedStatement(statement); setError(''); } catch (cause) { setError(cause instanceof Error ? cause.message : '无法保存 SQL'); }
  }

  function canReplaceStatement() {
    return statement === savedStatement || window.confirm('当前 SQL 尚未保存。确定要用打开的语句替换吗？');
  }

  async function openSql(dataset: Dataset) {
    if (!canReplaceStatement()) return;
    const sequence = ++openSequence.current;
    const startingStatement = statementRef.current;
    const startingSavedStatement = savedStatementRef.current;
    try {
      const sql = await api.text(`/datasets/${dataset.id}/content`);
      if (openSequence.current !== sequence || statementRef.current !== startingStatement || savedStatementRef.current !== startingSavedStatement) return;
      setStatement(sql); setSavedStatement(sql); setError('');
    } catch (cause) { if (openSequence.current === sequence) setError(cause instanceof Error ? cause.message : '无法打开 SQL'); }
  }

  const pageRows = result?.rows.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE) ?? [];
  const numbers = result ? numericColumns(result) : [];
  const chartValues = result && numbers.length > 0 ? result.rows.slice(0, 12).map((row) => Number(row[numbers[0]]) || 0) : [];
  const chartMax = Math.max(1, ...chartValues.map(Math.abs));
  const maxPages = result ? Math.max(1, Math.ceil(result.rows.length / PAGE_SIZE)) : 1;

  return <div className="stack">
    <div className="page-heading"><div><span className="eyebrow">查询控制台</span><h1>SQL 工作台</h1></div><span className="muted">浏览器停止只结束等待，数据库执行可能继续。</span></div>
    {error && <div className="error" role="alert">{error}</div>}
    {message && <div className="tag warning" role="status">{message}</div>}
    {loading ? <div className="empty-state">正在加载连接与已保存 SQL…</div> : <>
      <section className="panel"><div className="panel-header"><h2>执行查询</h2><div className="toolbar"><label className="field">连接<select aria-label="连接" value={connectionId} onChange={(event) => setConnectionId(event.target.value)}>{connections.map((item) => <option key={item.id} value={item.id}>{item.name} · {item.engine}</option>)}</select></label><button className="button primary" onClick={run} disabled={!canWrite || running || !connectionId || !statement.trim()}>{running ? '执行中…' : '运行查询'}</button>{running && <button className="button danger" onClick={() => { activeController?.abort(); setMessage('已停止浏览器等待，数据库执行可能继续。'); }}>停止等待</button>}<button className="button" onClick={saveSql} disabled={!canWrite || !statement.trim()}>保存 SQL</button></div></div><div className="panel-body"><label className="field"><span>SQL</span><textarea className="code-editor" aria-label="sql" rows={8} value={statement} onChange={(event) => setStatement(event.target.value)} placeholder="SELECT …" /></label>{!canWrite && <p className="muted">当前项目为只读成员，不能执行或保存 SQL。</p>}</div></section>
      <div className="split"><section className="panel"><div className="panel-header"><h2>结果</h2>{result && <button className="button" onClick={() => { const blob = new Blob([resultToCsv(result)], { type: 'text/csv;charset=utf-8' }); const url = URL.createObjectURL(blob); const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'query-result.csv'; anchor.click(); URL.revokeObjectURL(url); }}>导出 CSV</button>}</div><div className="panel-body">{!result ? <div className="empty-state">执行查询后显示结果。</div> : <><div className="table-wrap"><table className="data-table"><thead><tr>{result.columns.map((column) => <th key={column}>{column}</th>)}</tr></thead><tbody>{pageRows.map((row, rowIndex) => <tr key={`${page}-${rowIndex}`}>{row.map((cell, index) => <td key={index}>{String(cell ?? '')}</td>)}</tr>)}</tbody></table></div><div className="toolbar"><button className="button" aria-label="上一页" onClick={() => setPage((current) => Math.max(0, current - 1))} disabled={page === 0}>上一页</button><span className="muted">第 {page + 1} / {maxPages} 页 · {result.row_count} 行{result.truncated ? '（结果已截断）' : ''}</span><button className="button" aria-label="下一页" onClick={() => setPage((current) => Math.min(maxPages - 1, current + 1))} disabled={page >= maxPages - 1}>下一页</button></div>{chartValues.length > 0 && <figure className="sql-chart" role="img" aria-label={`数值图表：${result.columns[numbers[0]]}`}><figcaption>{result.columns[numbers[0]]} · 前 {chartValues.length} 行</figcaption>{chartValues.map((value, index) => { const width = `${Math.abs(value) / chartMax * 50}%`; return <div className="sql-chart-row" key={index}><span>第 {index + 1} 行</span><div className="sql-chart-track"><span className={`sql-chart-bar ${value < 0 ? 'negative' : 'positive'}`} style={{ width, ...(value < 0 ? { right: '50%' } : { left: '50%' }) }} /></div><strong>{value}</strong></div>; })}</figure>}</>}</div></section>
        <aside className="stack"><section className="panel"><div className="panel-header"><h2>已保存 SQL</h2></div><div className="panel-body">{datasets.length === 0 ? <div className="empty-state">暂无已保存 SQL。</div> : datasets.map((item) => <button className="button" key={item.id} aria-label={`打开 ${item.name}`} onClick={() => void openSql(item)}>{item.name}</button>)}</div></section><section className="panel"><div className="panel-header"><h2>会话历史</h2></div><div className="panel-body">{history.length === 0 ? <div className="empty-state">本会话暂无历史。</div> : history.map((item) => <button className="button" key={item.createdAt} onClick={() => { if (canReplaceStatement()) setStatement(item.statement); }}>{item.statement.slice(0, 80)}</button>)}</div></section></aside>
      </div>
    </>}
  </div>;
}
