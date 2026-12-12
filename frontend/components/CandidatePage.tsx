import PageHeader from "@/components/PageHeader";
import RoleGuard from "@/components/RoleGuard";
import WorkspaceLayout from "@/components/WorkspaceLayout";

export default function CandidatePage({
  title,
  description,
  children,
  showHeader = true,
}: {
  title: string;
  description: string;
  children: React.ReactNode;
  /** false : la page affiche son propre bandeau (ex. tableau de bord). */
  showHeader?: boolean;
}) {
  return (
    <RoleGuard allowedRoles={["candidate"]}>
      <WorkspaceLayout role="candidate">
        <div className="mx-auto w-full max-w-[1280px]">
          {showHeader && <PageHeader title={title} description={description} variant="candidate" />}
          {children}
        </div>
      </WorkspaceLayout>
    </RoleGuard>
  );
}
