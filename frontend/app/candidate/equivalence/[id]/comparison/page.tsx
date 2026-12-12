import EquivalenceComparisonPanel from "@/components/equivalence/EquivalenceComparisonPanel";

export const instant = false;

export default async function CandidateEquivalenceComparisonPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <EquivalenceComparisonPanel requestId={id} />;
}
