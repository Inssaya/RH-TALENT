import Link from "next/link";

/** Shared page building blocks (no hooks, usable from server and client pages). Every page starts with a
 *  PageHeader so titles, descriptions and primary actions always sit in the same place. */
export function PageHeader({ title, subtitle, actions, back, eyebrow }: {
  title: React.ReactNode; subtitle?: React.ReactNode; actions?: React.ReactNode;
  back?: { href: string; label: string }; eyebrow?: React.ReactNode;
}) {
  return (
    <header className="mb-6 space-y-2">
      {back && <Link href={back.href} className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-900">← {back.label}</Link>}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0 space-y-1">
          {eyebrow && <p className="eyebrow">{eyebrow}</p>}
          <h1 className="h1">{title}</h1>
          {subtitle && <p className="max-w-2xl text-sm text-slate-600">{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
    </header>
  );
}

export function Section({ title, description, actions, children, className = "" }: {
  title?: React.ReactNode; description?: React.ReactNode; actions?: React.ReactNode; children: React.ReactNode; className?: string;
}) {
  return (
    <section className={`space-y-3 ${className}`}>
      {(title || actions) && (
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>{title && <h2 className="h2">{title}</h2>}{description && <p className="muted mt-0.5">{description}</p>}</div>
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

export function EmptyState({ title, body, action }: { title: React.ReactNode; body?: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-10 text-center">
      <p className="font-medium text-ink">{title}</p>
      {body && <p className="mx-auto mt-1 max-w-md text-sm text-slate-500">{body}</p>}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}

export function Stat({ label, value, hint }: { label: React.ReactNode; value: React.ReactNode; hint?: React.ReactNode }) {
  return (
    <div className="card">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums text-ink">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function Logo({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="flex items-center gap-2 text-[1.05rem] font-bold tracking-tight text-ink">
      <span aria-hidden className="grid h-7 w-7 place-items-center rounded-lg bg-brand-600 text-xs font-bold text-white">TM</span>
      Talent<span className="-ms-2 text-brand-600">Match</span>
    </Link>
  );
}
