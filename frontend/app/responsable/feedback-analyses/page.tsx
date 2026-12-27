"use client";

import RoleGuard from "@/components/RoleGuard";
import WorkspaceLayout from "@/components/WorkspaceLayout";
import FeedbackAnalysesList from "@/components/admin/FeedbackAnalysesList";

export default function FeedbackAnalysesResponsablePage() {
  return (
    <RoleGuard allowedRoles={["admin", "responsable_nau"]}>
      <WorkspaceLayout role="responsable_nau">
        <FeedbackAnalysesList />
      </WorkspaceLayout>
    </RoleGuard>
  );
}
