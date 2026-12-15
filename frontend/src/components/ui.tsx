import type { ButtonHTMLAttributes, ReactNode } from 'react';

export function Button({ className = '', children, ...props }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button className={`button ${className}`.trim()} {...props}>{children}</button>;
}

export function PageHeading({ eyebrow, title, detail, actions }: { eyebrow: string; title: string; detail?: string; actions?: ReactNode }) {
  return <header className="page-heading"><div><p className="eyebrow">{eyebrow}</p><h1>{title}</h1>{detail && <p className="muted heading-detail">{detail}</p>}</div>{actions && <div className="heading-actions">{actions}</div>}</header>;
}
