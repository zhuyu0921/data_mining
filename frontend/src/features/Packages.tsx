import { useEffect, useState } from 'react';
import type { PageProps } from '../app/types';

interface PackageSummary { id: string; package_id: string; version: string; display_name: string; entry_point: string; wheel_sha256: string; published_at: string }

const emptyManifest = JSON.stringify({ id: '', version: '', display_name: '', entry_point: '', wheel_sha256: '' }, null, 2);

export function Packages({ api, session }: PageProps) {
  const [packages, setPackages] = useState<PackageSummary[]>([]);
  const [manifest, setManifest] = useState(emptyManifest);
  const [wheel, setWheel] = useState<File | null>(null);
  const [loading, setLoading] = useState(true);
  const [publishing, setPublishing] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  useEffect(() => {
    let live = true;
    api.request<PackageSummary[]>('/packages').then((items) => live && setPackages(items)).catch((cause) => live && setError(cause instanceof Error ? cause.message : '无法加载算法包')).finally(() => live && setLoading(false));
    return () => { live = false; };
  }, [api]);

  async function publish(event: React.FormEvent) {
    event.preventDefault();
    if (!session.is_admin || !wheel) return;
    setPublishing(true); setError(''); setMessage('');
    try {
      if (!wheel.name.toLowerCase().endsWith('.whl')) throw new Error('请选择 Python wheel（.whl）文件。');
      const parsed = JSON.parse(manifest) as Record<string, unknown>;
      const bytes = await new Promise<ArrayBuffer>((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(reader.result as ArrayBuffer); reader.onerror = () => reject(reader.error ?? new Error('无法读取 wheel 文件')); reader.readAsArrayBuffer(wheel); });
      const digestApi = globalThis.crypto?.subtle;
      if (!digestApi) throw new Error('计算 wheel SHA-256 需要 HTTPS 或 localhost 等安全上下文，请在受支持的地址中重新打开工作台。');
      const digest = await digestApi.digest('SHA-256', bytes);
      parsed.wheel_sha256 = Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('');
      const form = new FormData(); form.append('manifest', JSON.stringify(parsed)); form.append('wheel', wheel);
      const published = await api.request<PackageSummary>('/packages', { method: 'POST', body: form });
      setPackages((items) => [published, ...items.filter((item) => item.id !== published.id)]); setMessage(`${published.display_name} ${published.version} 已发布`); setWheel(null);
      const input = document.getElementById('package-wheel') as HTMLInputElement | null; if (input) input.value = '';
    } catch (cause) { setError(cause instanceof Error ? cause.message : '算法包发布失败'); }
    finally { setPublishing(false); }
  }

  return <div className="stack">
    <div className="page-heading"><div><span className="eyebrow">算法注册表</span><h1>算法包</h1></div><span className="muted">登记的版本由后端校验并持久化。</span></div>
    {error && <div className="error" role="alert">{error}</div>}{message && <div className="tag success" role="status">{message}</div>}
    {loading ? <div className="empty-state">正在读取算法包…</div> : <section className="panel"><div className="panel-header"><h2>已发布版本</h2></div><div className="panel-body">{packages.length === 0 ? <div className="empty-state">尚未登记算法包。</div> : <div className="table-wrap"><table className="data-table"><thead><tr><th>算法</th><th>版本</th><th>入口</th><th>Wheel SHA-256</th><th>发布时间</th></tr></thead><tbody>{packages.map((item) => <tr key={item.id}><td>{item.display_name} <span className="muted">({item.package_id})</span></td><td>{item.version}</td><td><code>{item.entry_point}</code></td><td><code>{item.wheel_sha256}</code></td><td>{new Date(item.published_at).toLocaleString()}</td></tr>)}</tbody></table></div>}</div></section>}
    {session.is_admin ? <form className="panel" onSubmit={publish}><div className="panel-header"><h2>发布算法包</h2></div><div className="panel-body stack"><label className="field">清单（JSON）<textarea aria-label="清单（JSON）" className="code-editor" rows={9} value={manifest} onChange={(event) => setManifest(event.target.value)} /></label><label className="field">Wheel 文件<input aria-label="Wheel 文件" id="package-wheel" type="file" accept=".whl" onChange={(event) => setWheel(event.target.files?.[0] ?? null)} /></label><button className="button primary" type="submit" disabled={publishing || !wheel}>{publishing ? '正在发布…' : '发布算法包'}</button></div></form> : <p className="muted">只有平台管理员可以发布算法包。</p>}
  </div>;
}
