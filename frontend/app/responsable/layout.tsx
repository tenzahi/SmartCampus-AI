"use client";

import RoleGuard from "@/components/RoleGuard";
import WorkspaceLayout from "@/components/WorkspaceLayout";

export default function ResponsableLayout({ children }: { children: React.ReactNode }) {
  return (
    <RoleGuard allowedRoles={["responsable_nau"]}>
      <WorkspaceLayout role="responsable_nau">{children}</WorkspaceLayout>
    </RoleGuard>
  );
}
