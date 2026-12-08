"use client";

import RoleGuard from "@/components/RoleGuard";
import WorkspaceLayout from "@/components/WorkspaceLayout";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <RoleGuard allowedRoles={["admin"]}>
      <WorkspaceLayout role="admin">{children}</WorkspaceLayout>
    </RoleGuard>
  );
}
