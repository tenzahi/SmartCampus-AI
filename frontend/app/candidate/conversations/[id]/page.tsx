import CandidateConversationDetail from "./ConversationDetail";

export const instant = false;

export default async function CandidateConversationDetailRoute({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <CandidateConversationDetail id={id} />;
}
