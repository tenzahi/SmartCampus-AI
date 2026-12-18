"use client";

import RoleGuard from "@/components/RoleGuard";
import WorkspaceLayout from "@/components/WorkspaceLayout";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <RoleGuard allowedRoles={["admin", "responsable_nau"]}>
      <WorkspaceLayout role="admin">{children}</WorkspaceLayout>
    </RoleGuard>
  );
}
