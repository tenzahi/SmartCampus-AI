import EquivalenceRequestPanel from "@/components/equivalence/EquivalenceRequestPanel";

export const instant = false;

export default async function CandidateEquivalencePage({
  searchParams,
}: {
  searchParams?: Promise<{ request_id?: string }>;
}) {
  const query = await searchParams;
  return <EquivalenceRequestPanel initialRequestId={query?.request_id} />;
}
