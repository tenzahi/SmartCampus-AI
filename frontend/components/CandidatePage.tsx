import PageHeader from "@/components/PageHeader";
import RoleGuard from "@/components/RoleGuard";
import WorkspaceLayout from "@/components/WorkspaceLayout";

export default function CandidatePage({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <RoleGuard allowedRoles={["candidate"]}>
      <WorkspaceLayout role="candidate">
        <div className="mx-auto w-full max-w-[1280px]">
          <PageHeader title={title} description={description} variant="candidate" />
          {children}
        </div>
      </WorkspaceLayout>
    </RoleGuard>
  );
}
