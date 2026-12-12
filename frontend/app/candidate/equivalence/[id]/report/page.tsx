import EquivalenceReportPanel from "@/components/equivalence/EquivalenceReportPanel";

export const instant = false;

export default async function CandidateEquivalenceReportPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams?: Promise<{ report_id?: string }>;
}) {
  const resolvedSearchParams: Promise<{ report_id?: string }> =
    searchParams ?? Promise.resolve({});
  const [{ id }, query] = await Promise.all([
    params,
    resolvedSearchParams,
  ]);
  return (
    <EquivalenceReportPanel requestId={id} reportId={query.report_id} />
  );
}
