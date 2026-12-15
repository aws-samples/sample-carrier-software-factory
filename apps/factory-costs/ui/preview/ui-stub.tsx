// Preview stand-ins for the @kirocrew/app-sdk/ui components the app imports.
// They copy the host's markup and classes closely enough for a screenshot; the
// host's real components render inside Kiro Crew.
import type { ReactNode } from 'react'

type Kids = { children?: ReactNode; className?: string }

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2 px-4 md:px-6 pt-2 pb-3" data-testid="page-header"
      style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'flex-end', justifyContent: 'space-between', gap: '8px 16px', padding: '8px 24px 12px' }}>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: 24, fontWeight: 700, letterSpacing: '-0.025em', color: 'var(--text-strong)' }}>{title}</div>
        {subtitle && <div style={{ color: 'var(--muted)', fontSize: 14, marginTop: 4 }}>{subtitle}</div>}
      </div>
      {actions && <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>{actions}</div>}
    </div>
  )
}

export function Card({ children, className = '' }: Kids) {
  return <div className={className} style={{ border: '1px solid var(--border)', background: 'var(--card)', borderRadius: 12,
    padding: '20px', marginBottom: 16, boxShadow: 'var(--shadow-sm)' }}>{children}</div>
}

export function CardTitle({ children }: Kids) {
  return <h3 style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-strong)', margin: '0 0 14px' }}>{children}</h3>
}

export function StatCard({ label, value, accent }: { label: ReactNode; value: ReactNode; accent?: boolean }) {
  return (
    <div style={{ background: 'var(--card)', border: '1px solid var(--border)', borderRadius: 8, padding: '14px 16px' }}>
      <div style={{ color: 'var(--muted)', fontSize: 13, fontWeight: 500, textTransform: 'uppercase', letterSpacing: '.04em' }}>{label}</div>
      <div style={{ fontSize: 24, fontWeight: 700, marginTop: 4, color: accent ? 'var(--accent)' : 'var(--text-strong)' }}>{value}</div>
    </div>
  )
}
