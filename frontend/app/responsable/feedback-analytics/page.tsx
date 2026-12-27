"use client";

import RoleGuard from "@/components/RoleGuard";
import WorkspaceLayout from "@/components/WorkspaceLayout";
import FeedbackAnalyticsDashboard from "@/components/admin/FeedbackAnalyticsDashboard";

export default function FeedbackAnalyticsResponsablePage() {
  return (
    <RoleGuard allowedRoles={["admin", "responsable_nau"]}>
      <WorkspaceLayout role="responsable_nau">
        <FeedbackAnalyticsDashboard />
      </WorkspaceLayout>
    </RoleGuard>
  );
}
