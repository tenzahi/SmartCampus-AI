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
  const accentClasses: Record<string, { tile: string; wave: string }> = {
    indigo: { tile: "bg-violet-100 text-violet-700", wave: "from-violet-200/70" },
    amber: { tile: "bg-orange-100 text-orange-600", wave: "from-orange-200/70" },
    emerald: { tile: "bg-emerald-100 text-emerald-700", wave: "from-emerald-200/70" },
    slate: { tile: "bg-sky-100 text-sky-700", wave: "from-sky-200/70" },
  };
  const tone = accentClasses[accent];

  return (
    <div className="sc-card relative overflow-hidden p-5 transition duration-300 hover:-translate-y-0.5">
      <div
        aria-hidden="true"
        className={`pointer-events-none absolute -bottom-10 -right-6 h-24 w-40 rounded-full bg-gradient-to-l ${tone.wave} to-transparent blur-2xl`}
      />
      <div className="relative flex items-center gap-4">
        <div
          aria-hidden="true"
          className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${tone.tile}`}
        >
          {icon}
        </div>
        <div className="min-w-0">
          <p className="text-2xl font-bold tracking-tight text-[#1c1838]">{value}</p>
          <span className="block truncate text-sm text-slate-500">{label}</span>
        </div>
      </div>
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
    <section className="sc-card min-w-0 p-5 sm:p-6">
      {(title || action) && (
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            {title && (
              <h2 className="text-base font-semibold text-[#1c1838]">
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
