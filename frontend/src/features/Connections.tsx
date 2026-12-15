import { Save, X } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import type { PageProps } from '../app/types';
import type { Connection } from '../api/types';
import { EmptyState, ErrorState, LoadingState } from '../components/AsyncState';
import { PageHeading } from '../components/ui';

type ConnectionForm = { name: string; engine: string; host: string; port: string; database: string; username: string; password: string };
const emptyForm: ConnectionForm = { name: '', engine: 'postgres', host: '', port: '', database: '', username: '', password: '' };
const engines = ['sqlite', 'mysql', 'oracle', 'postgres', 'gaussdb'];

export function Connections(props: PageProps) {
  const { api, session, onDirtyChange } = props;
  const [items, setItems] = useState<Connection[]>([]);
  const [form, setForm] = useState<ConnectionForm>(emptyForm);
  const [baseline, setBaseline] = useState<ConnectionForm>(emptyForm);
  const [editing, setEditing] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mounted = useRef(false);
  const dirty = session.is_admin && JSON.stringify(form) !== JSON.stringify(baseline);
  useEffect(() => { onDirtyChange?.(dirty); }, [dirty, onDirtyChange]);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try { const rows = await api.request<Connection[]>('/connections'); if (mounted.current) setItems(rows); }
    catch (cause) { if (mounted.current) setError(cause instanceof Error ? cause.message : '连接列表读取失败'); }
    finally { if (mounted.current) setLoading(false); }
  }, [api]);
  useEffect(() => { mounted.current = true; void load(); return () => { mounted.current = false; }; }, [load]);

  const canDiscard = () => !dirty || window.confirm('连接配置尚未保存，确定放弃这些修改吗？');
  const resetForm = () => { setForm(emptyForm); setBaseline(emptyForm); setEditing(null); };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault(); if (!session.is_admin || saving) return; setSaving(true); setError(null);
    const payload = {
      name: form.name.trim(), engine: form.engine, host: form.host.trim() || null,
      port: form.port ? Number(form.port) : null, database: form.database.trim(), username: form.username.trim() || null,
      ...(form.password ? { password: form.password } : {}),
    };
    try {
      const saved = await api.request<Connection>(editing ? `/connections/${editing}` : '/connections', { method: editing ? 'PATCH' : 'POST', body: JSON.stringify(payload) });
      if (!mounted.current) return;
      setItems((current) => editing ? current.map((item) => item.id === saved.id ? saved : item) : [saved, ...current]);
      resetForm();
    } catch (cause) { if (mounted.current) setError(cause instanceof Error ? cause.message : '连接保存失败'); }
    finally { if (mounted.current) setSaving(false); }
  };
  const edit = (connection: Connection) => {
    if (saving || !canDiscard()) return;
    setEditing(connection.id);
    const next = { name: connection.name, engine: connection.engine, host: connection.host ?? '', port: connection.port?.toString() ?? '', database: connection.database, username: connection.username ?? '', password: '' };
    setForm(next); setBaseline(next);
  };

  return <>
    <PageHeading eyebrow="DATA / CONNECTIONS" title="数据源连接" detail="浏览可用数据源；仅管理员可以创建或修改连接配置。" actions={<button className="button quiet" onClick={() => void load()} disabled={loading}>刷新</button>} />
    {!session.is_admin && <div className="panel panel-body"><p className="muted small">当前账户无权管理连接</p></div>}
    {error && <ErrorState message={error} onRetry={() => void load()} />}
    <section className="panel"><div className="panel-header"><h2>已配置连接</h2><span className="muted">密码不会返回或展示</span></div>
      {loading ? <div className="panel-body"><LoadingState label="正在读取连接…" /></div> : items.length === 0 ? <EmptyState title="尚未配置数据源" detail="连接由管理员维护，已保存的连接可供授权项目查询使用。" /> : <div className="table-wrap"><table className="data-table"><caption className="visually-hidden">已配置数据源连接</caption><thead><tr><th>名称</th><th>引擎</th>{session.is_admin && <><th>主机</th><th>数据库</th><th>用户</th><th>操作</th></>}</tr></thead><tbody>{items.map((item) => <tr key={item.id}><td>{item.name}</td><td><span className="tag">{item.engine}</span></td>{session.is_admin && <><td>{item.host ? `${item.host}${item.port ? `:${item.port}` : ''}` : '—'}</td><td>{item.database}</td><td>{item.username ?? '—'}</td><td><button className="button" disabled={saving} onClick={() => edit(item)}>编辑</button></td></>}</tr>)}</tbody></table></div>}
    </section>
    {session.is_admin && <section className="panel"><div className="panel-header"><h2>{editing ? '编辑连接' : '新增连接'}</h2><span className="muted">不会自动读取或回填已保存密码</span></div><form className="panel-body stack" onSubmit={submit}>
      <fieldset className="form-grid" disabled={saving} style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}>
        <label className="field">连接名称<input required maxLength={255} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label>
        <label className="field">数据库引擎<select value={form.engine} onChange={(event) => setForm({ ...form, engine: event.target.value })}>{engines.map((engine) => <option key={engine} value={engine}>{engine}</option>)}</select></label>
        <label className="field">主机<input value={form.host} onChange={(event) => setForm({ ...form, host: event.target.value })} autoComplete="off" /></label>
        <label className="field">端口<input type="number" min="1" max="65535" value={form.port} onChange={(event) => setForm({ ...form, port: event.target.value })} /></label>
        <label className="field">数据库名称<input required value={form.database} onChange={(event) => setForm({ ...form, database: event.target.value })} autoComplete="off" /></label>
        <label className="field">用户名<input value={form.username} onChange={(event) => setForm({ ...form, username: event.target.value })} autoComplete="off" /></label>
        <label className="field full">密码<input type="password" value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} autoComplete="new-password" placeholder={editing ? '留空以保留现有密码' : '可选'} /></label>
      </fieldset>
      <div className="toolbar"><button className="button primary" type="submit" disabled={saving}><Save size={14} />{saving ? '正在保存…' : editing ? '保存修改' : '创建连接'}</button>{(editing || dirty) && <button className="button" type="button" disabled={saving} onClick={() => { if (canDiscard()) resetForm(); }}><X size={14} />取消编辑</button>}</div>
    </form></section>}
  </>;
}
