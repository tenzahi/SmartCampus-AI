"use client";

import PageHeader from "@/components/PageHeader";
import RoleGuard from "@/components/RoleGuard";
import WorkspaceLayout from "@/components/WorkspaceLayout";
import { useAuth } from "@/lib/AuthContext";

export default function EvaluatorPage({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  const { role } = useAuth();
  const workspaceRole = role === "admin" ? "admin" : "responsable_nau";

  return (
    <RoleGuard allowedRoles={["responsable_nau", "admin"]}>
      <WorkspaceLayout role={workspaceRole}>
        <div className="mx-auto w-full max-w-[1280px]">
          <PageHeader title={title} description={description} />
          {children}
        </div>
      </WorkspaceLayout>
    </RoleGuard>
  );
}
