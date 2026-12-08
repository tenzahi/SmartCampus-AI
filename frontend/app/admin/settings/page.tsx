import WorkspaceIcon from "@/components/WorkspaceIcon";
import {
  AdminBadge,
  AdminNotice,
  AdminPageHeader,
  AdminPanel,
} from "@/components/admin/AdminUI";

const settingsSections = [
  {
    title: "Général",
    description: "Informations sur l’application et votre espace.",
    entries: [
      { label: "Application", value: "SmartCampus AI" },
      { label: "Espace", value: "Administration" },
      { label: "Gestion des comptes", value: "Disponible dans Utilisateurs" },
    ],
  },
  {
    title: "Sécurité",
    description: "Informations sur la protection de votre espace.",
    entries: [
      { label: "Accès à l’administration", value: "Réservé aux comptes administrateurs" },
      { label: "Rôles", value: "Consultez les rôles dans Rôles et responsabilités" },
    ],
  },
  {
    title: "Session",
    description: "Informations utiles sur votre session.",
    entries: [
      { label: "Fermer la session", value: "Utilisez Déconnexion dans l’en-tête" },
      { label: "Durée de session", value: "Gérée automatiquement par la plateforme" },
    ],
  },
];

export default function AdminSettingsPage() {
  return (
    <div className="space-y-7">
      <AdminPageHeader
        title="Paramètres"
        description="Consultez les informations générales et les options disponibles."
        icon="settings"
      />

      <AdminNotice tone="info">
        Les informations ci-dessous sont consultables uniquement. Aucun réglage modifiable n’est proposé dans cet espace.
      </AdminNotice>

      <div className="grid gap-5 xl:grid-cols-2">
        {settingsSections.map((section) => (
          <AdminPanel key={section.title} title={section.title} description={section.description}>
            <div className="space-y-4">
              {section.entries.map((entry) => (
                <div key={entry.label} className="flex items-start justify-between gap-4 border-b border-slate-100 pb-4 last:border-0 last:pb-0">
                  <span className="text-sm font-medium text-slate-600">{entry.label}</span>
                  <span className="max-w-[60%] text-right text-sm text-slate-800">{entry.value}</span>
                </div>
              ))}
            </div>
          </AdminPanel>
        ))}

        <AdminPanel title="Préférences d’affichage" description="Options d’interface disponibles pendant votre visite.">
          <div className="flex items-start gap-4 rounded-xl border border-slate-100 bg-slate-50/70 p-4">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
              <WorkspaceIcon name="overview" className="h-5 w-5" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold text-slate-900">Navigation réduite</p>
              <p className="mt-1 text-sm leading-5 text-slate-500">
                Réduisez ou développez la barre latérale avec son bouton. Ce choix n’est pas conservé après votre visite.
              </p>
            </div>
            <AdminBadge tone="slate">Temporaire</AdminBadge>
          </div>
        </AdminPanel>
      </div>
    </div>
  );
}
