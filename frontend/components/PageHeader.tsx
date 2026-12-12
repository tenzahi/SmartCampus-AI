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

  return (
    <header
      data-variant={variant}
      className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between"
    >
      <div className="min-w-0">
        {eyebrow && (
          <p className="mb-2 inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-indigo-700">
            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-indigo-500" />
            {eyebrow}
          </p>
        )}
        <Heading
          id={titleId}
          className="text-2xl font-bold tracking-tight text-[#1c1838] sm:text-[2rem] sm:leading-tight"
        >
          {title}
        </Heading>
        <span
          aria-hidden="true"
          className="mt-3 block h-1 w-14 rounded-full bg-gradient-to-r from-indigo-600 via-violet-500 to-fuchsia-400"
        />
        {description && (
          <p className="mt-3 max-w-3xl text-sm leading-6 text-slate-500">{description}</p>
        )}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </header>
  );
}
