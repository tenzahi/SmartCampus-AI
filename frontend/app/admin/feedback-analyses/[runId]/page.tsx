"use client";

import FeedbackAnalysisRunDetail from "@/components/admin/FeedbackAnalysisRunDetail";

type FeedbackAnalysisRunAdminPageProps = {
  params: Promise<{ runId: string }>;
};

export default function FeedbackAnalysisRunAdminPage({
  params,
}: FeedbackAnalysisRunAdminPageProps) {
  return <FeedbackAnalysisRunDetail params={params} />;
}
