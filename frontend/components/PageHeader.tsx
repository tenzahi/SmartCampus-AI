import type { ReactNode } from "react";

export default function PageHeader({
  eyebrow,
  title,
  description,
  action,
  headingLevel = "h1",
  titleId,
  variant = "default",
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  action?: ReactNode;
  headingLevel?: "h1" | "h2";
  titleId?: string;
  variant?: "default" | "candidate";
}) {
  const Heading = headingLevel;
  const candidate = variant === "candidate";

  return (
    <header className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && (
          <p className={`mb-1.5 text-[11px] font-semibold uppercase tracking-[0.16em] ${candidate ? "text-blue-700" : "text-indigo-700"}`}>
            {eyebrow}
          </p>
        )}
        <Heading id={titleId} className={`text-2xl font-semibold tracking-tight sm:text-[2rem] sm:leading-tight ${candidate ? "text-blue-950" : "text-slate-950"}`}>
          {title}
        </Heading>
        {description && (
          <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">{description}</p>
        )}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </header>
  );
}
