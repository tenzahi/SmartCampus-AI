import type { ReactNode } from "react";
import WorkspaceIcon, { type WorkspaceIconName } from "@/components/WorkspaceIcon";

type AdminTone = "indigo" | "emerald" | "amber" | "rose" | "slate";

const toneStyles: Record<AdminTone, { icon: string; badge: string; notice: string }> = {
  indigo: {
    icon: "bg-indigo-50 text-indigo-700",
    badge: "border-indigo-200 bg-indigo-50 text-indigo-700",
    notice: "border-indigo-200 bg-indigo-50 text-indigo-900",
  },
  emerald: {
    icon: "bg-emerald-50 text-emerald-700",
    badge: "border-emerald-200 bg-emerald-50 text-emerald-800",
    notice: "border-emerald-200 bg-emerald-50 text-emerald-900",
  },
  amber: {
    icon: "bg-amber-50 text-amber-700",
    badge: "border-amber-200 bg-amber-50 text-amber-800",
    notice: "border-amber-200 bg-amber-50 text-amber-900",
  },
  rose: {
    icon: "bg-rose-50 text-rose-700",
    badge: "border-rose-200 bg-rose-50 text-rose-800",
    notice: "border-rose-200 bg-rose-50 text-rose-900",
  },
  slate: {
    icon: "bg-slate-100 text-slate-600",
    badge: "border-slate-200 bg-slate-100 text-slate-700",
    notice: "border-slate-200 bg-slate-50 text-slate-700",
  },
};

export function AdminPageHeader({
  title,
  description,
  icon = "overview",
  action,
}: {
  title: string;
  description: string;
  icon?: WorkspaceIconName;
  action?: ReactNode;
}) {
  return (
    <div className="mb-8 flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
      <div className="flex min-w-0 items-start gap-4">
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border border-indigo-100 bg-white text-indigo-700 shadow-sm">
          <WorkspaceIcon name={icon} className="h-5 w-5" />
        </span>
        <div className="min-w-0">
          <p className="mb-1 text-xs font-semibold uppercase tracking-[0.16em] text-indigo-700">Administration</p>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-950 sm:text-3xl">{title}</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">{description}</p>
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}

export function AdminPanel({
  title,
  description,
  action,
  children,
  className = "",
}: {
  title?: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-2xl border border-slate-200/80 bg-white shadow-[0_1px_3px_rgba(15,23,42,0.04)] ${className}`}>
      {(title || description || action) && (
        <div className="flex flex-col gap-3 border-b border-slate-100 px-5 py-5 sm:flex-row sm:items-start sm:justify-between sm:px-6">
          <div>
            {title && <h2 className="font-semibold tracking-tight text-slate-900">{title}</h2>}
            {description && <p className="mt-1 text-sm leading-5 text-slate-500">{description}</p>}
          </div>
          {action}
        </div>
      )}
      <div className="p-5 sm:p-6">{children}</div>
    </section>
  );
}

export function AdminStatCard({
  label,
  value,
  detail,
  icon,
  tone = "indigo",
}: {
  label: string;
  value: number | string;
  detail: string;
  icon: WorkspaceIconName;
  tone?: AdminTone;
}) {
  return (
    <article className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.04)] transition duration-200 hover:-translate-y-0.5 hover:border-indigo-200 hover:shadow-md hover:shadow-slate-950/[0.06]">
      <div className="flex items-start justify-between gap-3">
        <p className="text-xs font-medium leading-5 text-slate-600 sm:text-sm">{label}</p>
        <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${toneStyles[tone].icon}`}>
          <WorkspaceIcon name={icon} className="h-4 w-4" />
        </span>
      </div>
      <p className="mt-3 text-2xl font-semibold tracking-tight tabular-nums text-slate-950">{value}</p>
      <p className="mt-0.5 text-[11px] leading-4 text-slate-500 sm:text-xs">{detail}</p>
    </article>
  );
}

export function AdminBadge({
  children,
  tone = "slate",
}: {
  children: ReactNode;
  tone?: AdminTone;
}) {
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-1 text-xs font-semibold ${toneStyles[tone].badge}`}>
      {children}
    </span>
  );
}

export function AdminNotice({
  children,
  tone = "info",
}: {
  children: ReactNode;
  tone?: "info" | "success" | "warning" | "error";
}) {
  const resolvedTone: AdminTone = tone === "info" ? "indigo" : tone === "success" ? "emerald" : tone === "warning" ? "amber" : "rose";
  const role = tone === "error" ? "alert" : "status";

  return (
    <div role={role} className={`rounded-xl border px-4 py-3 text-sm leading-6 ${toneStyles[resolvedTone].notice}`}>
      {children}
    </div>
  );
}

export function AdminEmptyState({
  title,
  description,
  icon = "info",
}: {
  title: string;
  description: string;
  icon?: WorkspaceIconName;
}) {
  return (
    <div className="flex flex-col items-center px-5 py-12 text-center">
      <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-slate-500">
        <WorkspaceIcon name={icon} className="h-5 w-5" />
      </span>
      <h3 className="mt-4 font-semibold text-slate-900">{title}</h3>
      <p className="mt-1 max-w-lg text-sm leading-6 text-slate-500">{description}</p>
    </div>
  );
}

export function AdminSkeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={`animate-pulse rounded-lg bg-slate-100 ${className}`} />;
}
