"use client";

import RoleGuard from "@/components/RoleGuard";
import WorkspaceLayout from "@/components/WorkspaceLayout";

export default function ResponsablePage({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  return (
    <RoleGuard allowedRoles={["responsable_nau"]}>
      <WorkspaceLayout role="responsable_nau">
        <div className="mb-6 min-w-0">
          <h1 className="text-2xl font-bold leading-tight text-[#172033] sm:text-3xl">{title}</h1>
          {subtitle && (
            <p className="mt-1 text-sm text-slate-500">{subtitle}</p>
          )}
        </div>
        {children}
      </WorkspaceLayout>
    </RoleGuard>
  );
}
