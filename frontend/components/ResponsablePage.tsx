"use client";

import PageHeader from "@/components/PageHeader";
import RoleGuard from "@/components/RoleGuard";
import WorkspaceLayout from "@/components/WorkspaceLayout";

export default function ResponsablePage({
  title,
  subtitle,
  children,
  showHeader = true,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  showHeader?: boolean;
}) {
  return (
    <RoleGuard allowedRoles={["responsable_nau"]}>
      <WorkspaceLayout role="responsable_nau">
        <div className="mx-auto w-full max-w-[1280px]">
          {showHeader && <PageHeader title={title} description={subtitle} />}
          {children}
        </div>
      </WorkspaceLayout>
    </RoleGuard>
  );
}
