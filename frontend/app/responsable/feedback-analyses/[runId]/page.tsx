"use client";

import RoleGuard from "@/components/RoleGuard";
import WorkspaceLayout from "@/components/WorkspaceLayout";
import FeedbackAnalysisRunDetail from "@/components/admin/FeedbackAnalysisRunDetail";

type FeedbackAnalysisRunResponsablePageProps = {
  params: Promise<{ runId: string }>;
};

export default function FeedbackAnalysisRunResponsablePage({
  params,
}: FeedbackAnalysisRunResponsablePageProps) {
  return (
    <RoleGuard allowedRoles={["admin", "responsable_nau"]}>
      <WorkspaceLayout role="responsable_nau">
        <FeedbackAnalysisRunDetail params={params} />
      </WorkspaceLayout>
    </RoleGuard>
  );
}
