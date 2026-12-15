import { useEffect, useState } from 'react';
import type { PageProps } from '../app/types';

interface Member { id: string; user_id: string; username: string; access: 'view' | 'edit' }
interface ProjectDetail { id: string; name: string; owner_id: string; access: 'owner' | 'edit' | 'view'; members: Member[] }

export function Members({ api, project, session, onRefresh }: PageProps) {
  const [detail, setDetail] = useState<ProjectDetail | null>(null);
  const [username, setUsername] = useState('');
  const [access, setAccess] = useState<'view' | 'edit'>('view');
  const [name, setName] = useState(project.name);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const canManage = project.access === 'owner' || session.is_admin;
  const canRename = project.access !== 'view';

  useEffect(() => {
    let live = true;
    api.request<ProjectDetail>(`/projects/${project.id}`).then((data) => { if (!live) return; setDetail(data); setName(data.name); }).catch((cause) => live && setError(cause instanceof Error ? cause.message : '无法加载项目成员')).finally(() => live && setLoading(false));
    return () => { live = false; };
  }, [api, project.id]);

  async function add(event: React.FormEvent) {
    event.preventDefault(); if (!canManage || !username.trim()) return;
    setBusy(true); setError('');
    try { const member = await api.request<Member>(`/projects/${project.id}/members`, { method: 'POST', body: JSON.stringify({ username: username.trim(), access }) }); setDetail((current) => current ? { ...current, members: [...current.members.filter((item) => item.user_id !== member.user_id), member] } : current); setUsername(''); }
    catch (cause) { setError(cause instanceof Error ? cause.message : '无法添加成员'); }
    finally { setBusy(false); }
  }

  async function update(member: Member, nextAccess: 'view' | 'edit') {
    if (!canManage || nextAccess === member.access) return;
    setBusy(true); setError('');
    try { const updated = await api.request<Member>(`/projects/${project.id}/members/${member.user_id}`, { method: 'PUT', body: JSON.stringify({ access: nextAccess }) }); setDetail((current) => current ? { ...current, members: current.members.map((item) => item.user_id === updated.user_id ? updated : item) } : current); }
    catch (cause) { setError(cause instanceof Error ? cause.message : '无法更新成员权限'); }
    finally { setBusy(false); }
  }

  async function rename(event: React.FormEvent) {
    event.preventDefault(); if (!canRename || !name.trim()) return;
    setBusy(true); setError('');
    try { const updated = await api.request<ProjectDetail>(`/projects/${project.id}`, { method: 'PATCH', body: JSON.stringify({ name: name.trim() }) }); setDetail((current) => current ? { ...current, name: updated.name } : current); onRefresh(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : '无法重命名项目'); }
    finally { setBusy(false); }
  }

  return <div className="stack">
    <div className="page-heading"><div><span className="eyebrow">项目访问权限</span><h1>项目成员</h1></div><span className="muted">成员通过已有 Hub 用户名授权。</span></div>
    {error && <div className="error" role="alert">{error}</div>}
    {loading ? <div className="empty-state">正在读取项目成员…</div> : <>
      {canRename && <form className="panel" onSubmit={rename}><div className="panel-header"><h2>项目名称</h2></div><div className="panel-body toolbar"><label className="field">名称<input value={name} onChange={(event) => setName(event.target.value)} /></label><button className="button" type="submit" disabled={busy || name.trim() === detail?.name}>重命名</button></div></form>}
      <section className="panel"><div className="panel-header"><h2>成员列表</h2><span className="tag">Owner ID: {detail?.owner_id}</span></div><div className="panel-body">{!detail || detail.members.length === 0 ? <div className="empty-state">还没有额外成员。</div> : <div className="table-wrap"><table className="data-table"><thead><tr><th>用户名</th><th>权限</th></tr></thead><tbody>{detail.members.map((member) => <tr key={member.user_id}><td>{member.username}</td><td><label className="field"><span className="muted">Access for {member.username}</span><select aria-label={`access for ${member.username}`} value={member.access} onChange={(event) => void update(member, event.target.value as 'view' | 'edit')} disabled={!canManage || busy}><option value="view">只读</option><option value="edit">编辑</option></select></label></td></tr>)}</tbody></table></div>}</div></section>
      {canManage ? <form className="panel" onSubmit={add}><div className="panel-header"><h2>添加成员</h2><span className="muted">仅已存在的 Hub 用户可添加</span></div><div className="panel-body form-grid"><label className="field">用户名<input aria-label="用户名" autoComplete="off" value={username} onChange={(event) => setUsername(event.target.value)} required /></label><label className="field">权限<select value={access} onChange={(event) => setAccess(event.target.value as 'view' | 'edit')}><option value="view">只读</option><option value="edit">编辑</option></select></label><button className="button primary" type="submit" disabled={busy || !username.trim()}>{busy ? '正在保存…' : '添加成员'}</button></div></form> : <p className="muted">只有项目所有者或平台管理员可以管理成员。</p>}
    </>}
  </div>;
}
