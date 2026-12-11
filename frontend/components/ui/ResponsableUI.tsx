import type { ReactNode } from "react";

export function StatCard({
  label,
  value,
  icon,
  accent = "indigo",
}: {
  label: string;
  value: string | number;
  icon: ReactNode;
  accent?: "indigo" | "amber" | "emerald" | "slate";
}) {
  const accentClasses: Record<string, string> = {
    indigo: "bg-indigo-50 text-indigo-600",
    amber: "bg-amber-50 text-amber-600",
    emerald: "bg-emerald-50 text-emerald-600",
    slate: "bg-slate-100 text-slate-600",
  };

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm transition-shadow hover:shadow-md sm:p-5">
      <div className="flex items-center justify-between gap-3">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          {label}
        </span>
        <div
          aria-hidden="true"
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${accentClasses[accent]}`}
        >
          {icon}
        </div>
      </div>
      <p className="mt-3 text-2xl font-bold tracking-tight text-[#172033]">
        {value}
      </p>
    </div>
  );
}

export function SectionCard({
  title,
  subtitle,
  action,
  children,
}: {
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
      {(title || action) && (
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            {title && (
              <h2 className="text-base font-semibold text-[#172033]">
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>
            )}
          </div>
          <div className="max-w-full">{action}</div>
        </div>
      )}
      {children}
    </section>
  );
}

export function StatusBadge({
  variant = "neutral",
  children,
}: {
  variant?: "success" | "warning" | "danger" | "info" | "neutral";
  children: ReactNode;
}) {
  const styles: Record<string, string> = {
    success: "bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-600/15",
    warning: "bg-amber-50 text-amber-700 ring-1 ring-inset ring-amber-600/15",
    danger: "bg-red-50 text-red-700 ring-1 ring-inset ring-red-600/15",
    info: "bg-indigo-50 text-indigo-700 ring-1 ring-inset ring-indigo-600/15",
    neutral: "bg-slate-100 text-slate-600 ring-1 ring-inset ring-slate-500/15",
  };

  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${styles[variant]}`}
    >
      {children}
    </span>
  );
}
