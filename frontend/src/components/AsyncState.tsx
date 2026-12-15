import { AlertCircle, LoaderCircle } from 'lucide-react';
import type { ReactNode } from 'react';

export function LoadingState({ label = '正在读取数据…' }: { label?: string }) {
  return <div className="async-state" role="status"><LoaderCircle aria-hidden="true" className="spin" />{label}</div>;
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div className="error async-error" role="alert"><AlertCircle aria-hidden="true" /><span>{message}</span>{onRetry && <button className="button" onClick={onRetry}>重试</button>}</div>;
}

export function EmptyState({ title, detail, action }: { title: string; detail?: string; action?: ReactNode }) {
  return <div className="empty-state"><span className="empty-mark" aria-hidden="true">∅</span><strong>{title}</strong>{detail && <p>{detail}</p>}{action}</div>;
}
