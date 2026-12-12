import { redirect } from "next/navigation";

// Le QCM et l'entretien (SA-78 à SA-80) sont servis par les pages
// /candidate/interview, branchées sur l'API /api/interview.
export default function CandidateQcmPage() {
  redirect("/candidate/interview");
}
