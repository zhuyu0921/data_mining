import { useEffect, useState } from 'react';
import type { Operator } from '../../api/types';

type Schema = { type?: string; title?: string; description?: string; enum?: unknown[]; items?: unknown; default?: unknown };

export function ParameterEditor({ operator, parameters, onChange, disabled = false, onValidityChange, onDraftChange }: {
  operator: Operator;
  parameters: Record<string, unknown>;
  onChange: (value: Record<string, unknown>) => void;
  disabled?: boolean;
  onValidityChange?: (key: string, valid: boolean) => void;
  onDraftChange?: (key: string) => void;
}) {
  const [jsonDrafts, setJsonDrafts] = useState<Record<string, string>>({});
  const [invalidJson, setInvalidJson] = useState<Record<string, boolean>>({});
  useEffect(() => { setJsonDrafts({}); setInvalidJson({}); }, [operator.id, operator.version]);
  const schema = operator.parameters as { properties?: Record<string, Schema>; required?: string[] };
  const properties = schema?.properties ?? {};
  if (!Object.keys(properties).length) return <p className="muted">此算子没有可配置参数。</p>;
  function update(key: string, value: unknown) { onChange({ ...parameters, [key]: value }); }
  return <div className="form-grid workflow-parameters">{Object.entries(properties).map(([key, field]) => {
    const required = schema.required?.includes(key);
    const value = Object.prototype.hasOwnProperty.call(parameters, key) ? parameters[key] : field.default ?? (field.type === 'boolean' ? false : '');
    const label = <>{field.title ?? key}{required ? ' *' : ''}</>;
    if (field.enum) return <label className="field" key={key}>{label}<select aria-label={key} value={String(value)} disabled={disabled} required={required} onChange={(event) => { const next = event.target.value; update(key, field.type === 'number' || field.type === 'integer' ? Number(next) : field.type === 'boolean' ? next === 'true' : next); }}><option value="">请选择</option>{field.enum.map((option) => <option key={String(option)} value={String(option)}>{String(option)}</option>)}</select>{field.description && <small>{field.description}</small>}</label>;
    if (field.type === 'boolean') return <label className="field workflow-checkbox" key={key}><span>{label}</span><input aria-label={key} type="checkbox" checked={Boolean(value)} disabled={disabled} onChange={(event) => update(key, event.target.checked)} /></label>;
    if (!field.type || field.type === 'object' || field.type === 'array') return <label className="field full" key={key}>{label}<textarea aria-label={key} value={jsonDrafts[key] ?? JSON.stringify(value ?? null, null, 2)} disabled={disabled} required={required} aria-invalid={invalidJson[key] || undefined} onChange={(event) => {
      const text = event.target.value;
      setJsonDrafts((current) => ({ ...current, [key]: text }));
      onDraftChange?.(key);
      try {
        const parsed = JSON.parse(text) as unknown;
        setInvalidJson((current) => ({ ...current, [key]: false }));
        onValidityChange?.(key, true);
        update(key, parsed);
      } catch {
        setInvalidJson((current) => ({ ...current, [key]: true }));
        onValidityChange?.(key, false);
      }
    }} />{invalidJson[key] && <small className="error" role="alert">参数 {key} 的 JSON 无效，请修正后再验证或保存。</small>}<small>输入 JSON 值，可使用数字、布尔值、null、数组或对象。</small>{field.description && <small>{field.description}</small>}</label>;
    return <label className="field" key={key}>{label}<input aria-label={key} type={field.type === 'number' || field.type === 'integer' ? 'number' : 'text'} step={field.type === 'integer' ? 1 : 'any'} value={String(value)} disabled={disabled} required={required} onChange={(event) => update(key, field.type === 'number' || field.type === 'integer' ? (event.target.value === '' ? '' : Number(event.target.value)) : event.target.value)} />{field.description && <small>{field.description}</small>}</label>;
  })}</div>;
}
