"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import AdminToast from "@/components/admin/AdminToast";
import {
  AdminBadge,
  AdminEmptyState,
  AdminNotice,
  AdminPageHeader,
  AdminPanel,
  AdminSkeleton,
} from "@/components/admin/AdminUI";
import {
  AgentTool,
  AgentToolJournal,
  AgentToolRole,
  AgentToolSettings,
  getAgentToolJournal,
  listAgentTools,
  updateAgentTool,
} from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";

type Tone = "indigo" | "emerald" | "amber" | "rose" | "slate";

const JOURNAL_SIZE = 50;
const MIN_CALLS = 1;
const MAX_CALLS = 500;

/** Nom et rôle de chaque outil, écrits pour l'équipe (la description de l'API est écrite pour le modèle). */
const toolInfo: Record<string, { label: string; summary: string }> = {
  lister_programmes: {
    label: "Liste des formations",
    summary: "Donne la liste des formations proposées par IIT et ISB.",
  },
  detail_formation: {
    label: "Fiche d’une formation",
    summary: "Donne les frais, les conditions d’admission et les spécialités d’une formation.",
  },
  rechercher_documents: {
    label: "Recherche dans les documents officiels",
    summary: "Cherche les passages utiles dans les documents publiés pour répondre avec une source.",
  },
  proposer_orientation: {
    label: "Proposition d’orientation",
    summary: "Propose des formations selon la section du bac et les centres d’intérêt du candidat.",
  },
};

const roleOptions: { value: AgentToolRole; label: string; hint: string }[] = [
  { value: "visiteur", label: "Visiteurs", hint: "Personnes sans compte" },
  { value: "candidate", label: "Candidats", hint: "Personnes connectées" },
];

const roleLabels: Record<string, string> = {
  visiteur: "Visiteur",
  candidate: "Candidat",
};

const decisionInfo: Record<string, { label: string; tone: Tone }> = {
  execute: { label: "Exécuté", tone: "emerald" },
  outil_desactive: { label: "Outil désactivé", tone: "slate" },
  role_refuse: { label: "Rôle non autorisé", tone: "rose" },
  limite_atteinte: { label: "Limite atteinte", tone: "amber" },
  confirmation_requise: { label: "Confirmation demandée", tone: "indigo" },
  confirmation_annulee: { label: "Confirmation annulée", tone: "slate" },
  erreur: { label: "Erreur de l’outil", tone: "rose" },
  outil_inconnu: { label: "Outil inconnu", tone: "rose" },
};

function toolLabel(name: string) {
  return toolInfo[name]?.label ?? name;
}

function decisionLabel(decision: string) {
  return decisionInfo[decision] ?? { label: decision, tone: "slate" as Tone };
}

function formatDate(value: string | null) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Africa/Tunis",
  }).format(date);
}

function formatArguments(args: Record<string, string> | null) {
  if (!args) return "";
  return Object.entries(args)
    .map(([key, value]) => `${key} : ${value}`)
    .join(" ; ");
}

function settingsOf(tool: AgentTool): AgentToolSettings {
  return { enabled: tool.enabled, roles: [...tool.roles], max_calls_per_hour: tool.max_calls_per_hour };
}

function sameSettings(a: AgentToolSettings, b: AgentToolSettings) {
  return (
    a.enabled === b.enabled &&
    a.max_calls_per_hour === b.max_calls_per_hour &&
    a.roles.length === b.roles.length &&
    a.roles.every((role) => b.roles.includes(role))
  );
}

function validCalls(value: number) {
  return Number.isInteger(value) && value >= MIN_CALLS && value <= MAX_CALLS;
}

function ToolCard({
  tool,
  draft,
  saving,
  onChange,
  onReset,
  onSave,
}: {
  tool: AgentTool;
  draft: AgentToolSettings;
  saving: boolean;
  onChange: (next: AgentToolSettings) => void;
  onReset: () => void;
  onSave: () => void;
}) {
  const info = toolInfo[tool.name];
  const changed = !sameSettings(draft, settingsOf(tool));
  const callsOk = validCalls(draft.max_calls_per_hour);
  const titleId = `outil-${tool.name}`;
  const callsId = `${titleId}-appels`;

  function toggleRole(role: AgentToolRole) {
    const roles = draft.roles.includes(role)
      ? draft.roles.filter((current) => current !== role)
      : [...draft.roles, role];
    onChange({ ...draft, roles });
  }

  return (
    <article aria-labelledby={titleId} className="rounded-2xl border border-slate-200 bg-white p-5">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 id={titleId} className="font-semibold text-slate-900">{toolLabel(tool.name)}</h3>
            <AdminBadge tone={tool.enabled ? "emerald" : "slate"}>{tool.enabled ? "Actif" : "Désactivé"}</AdminBadge>
            {tool.mutates && <AdminBadge tone="amber">Modifie des données</AdminBadge>}
          </div>
          <p className="mt-1 text-sm leading-6 text-slate-600">{info?.summary ?? tool.description}</p>
          <p className="mt-1 text-xs text-slate-500">
            <code className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-600">{tool.name}</code>
            {" "}
            {tool.customized
              ? `Modifié le ${formatDate(tool.updated_at)}${tool.updated_by_email ? ` par ${tool.updated_by_email}` : ""}`
              : "Réglage par défaut"}
          </p>
        </div>

        <button
          type="button"
          role="switch"
          aria-checked={draft.enabled}
          aria-label={`Outil actif : ${toolLabel(tool.name)}`}
          onClick={() => onChange({ ...draft, enabled: !draft.enabled })}
          className="inline-flex shrink-0 items-center gap-3 self-start rounded-xl px-1 py-1 text-sm font-medium text-slate-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"
        >
          <span
            aria-hidden="true"
            className={`relative h-6 w-11 rounded-full transition-colors ${draft.enabled ? "bg-indigo-600" : "bg-slate-300"}`}
          >
            <span
              className={`absolute left-0 top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform ${draft.enabled ? "translate-x-5" : "translate-x-0.5"}`}
            />
          </span>
          {draft.enabled ? "Activé" : "Désactivé"}
        </button>
      </div>

      <div className="mt-5 grid gap-5 border-t border-slate-100 pt-5 md:grid-cols-[1fr_auto]">
        <fieldset>
          <legend className="text-sm font-medium text-slate-700">Qui peut l’utiliser dans le chat</legend>
          <div className="mt-2 flex flex-wrap gap-3">
            {roleOptions.map((option) => (
              <label
                key={option.value}
                className="flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border border-slate-200 px-3 py-2 text-sm has-[:checked]:border-indigo-300 has-[:checked]:bg-indigo-50/60"
              >
                <input
                  type="checkbox"
                  checked={draft.roles.includes(option.value)}
                  onChange={() => toggleRole(option.value)}
                  className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                />
                <span>
                  <span className="font-medium text-slate-800">{option.label}</span>
                  <span className="block text-xs text-slate-500">{option.hint}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        <div>
          <label htmlFor={callsId} className="block text-sm font-medium text-slate-700">
            Appels par heure, par conversation
          </label>
          <input
            id={callsId}
            type="number"
            inputMode="numeric"
            min={MIN_CALLS}
            max={MAX_CALLS}
            value={Number.isNaN(draft.max_calls_per_hour) ? "" : draft.max_calls_per_hour}
            onChange={(event) => onChange({ ...draft, max_calls_per_hour: event.target.valueAsNumber })}
            aria-invalid={!callsOk}
            aria-describedby={`${callsId}-aide`}
            className="mt-2 min-h-11 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100 aria-[invalid=true]:border-rose-300 md:w-40"
          />
          <p id={`${callsId}-aide`} className={`mt-1 text-xs ${callsOk ? "text-slate-500" : "text-rose-700"}`}>
            Un nombre entier entre {MIN_CALLS} et {MAX_CALLS}.
          </p>
        </div>
      </div>

      {draft.enabled && draft.roles.length === 0 && (
        <div className="mt-4">
          <AdminNotice tone="warning">Aucun profil n’est coché : l’outil ne sera proposé à personne.</AdminNotice>
        </div>
      )}

      {changed && (
        <div className="mt-5 flex flex-wrap justify-end gap-3">
          <button
            type="button"
            onClick={onReset}
            disabled={saving}
            className="min-h-11 rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
          >
            Annuler
          </button>
          <button
            type="button"
            onClick={onSave}
            disabled={saving || !callsOk}
            className="min-h-11 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {saving ? "Enregistrement…" : "Enregistrer"}
          </button>
        </div>
      )}
    </article>
  );
}

export default function AdminAgentToolsPage() {
  const { token } = useAuth();
  const [tools, setTools] = useState<AgentTool[]>([]);
  const [drafts, setDrafts] = useState<Record<string, AgentToolSettings>>({});
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [savingName, setSavingName] = useState<string | null>(null);
  const [toast, setToast] = useState<{ message: string; tone: "success" | "error" } | null>(null);

  const [journal, setJournal] = useState<AgentToolJournal | null>(null);
  const [journalFilter, setJournalFilter] = useState("");
  const [journalLoading, setJournalLoading] = useState(true);
  const [journalError, setJournalError] = useState("");
  const journalRequest = useRef(0);
  const dismissToast = useCallback(() => setToast(null), []);

  const loadTools = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setLoadError("");
    try {
      const result = await listAgentTools(token);
      setTools(result);
      setDrafts(Object.fromEntries(result.map((tool) => [tool.name, settingsOf(tool)])));
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "Impossible de charger les outils de l’agent.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  const loadJournal = useCallback(async () => {
    if (!token) return;
    const requestId = ++journalRequest.current;
    setJournalLoading(true);
    setJournalError("");
    try {
      const result = await getAgentToolJournal({ tool_name: journalFilter || undefined, limit: JOURNAL_SIZE }, token);
      if (requestId === journalRequest.current) setJournal(result);
    } catch (error) {
      if (requestId === journalRequest.current) {
        setJournalError(error instanceof Error ? error.message : "Impossible de charger le journal de l’agent.");
      }
    } finally {
      if (requestId === journalRequest.current) setJournalLoading(false);
    }
  }, [journalFilter, token]);

  useEffect(() => {
    void Promise.resolve().then(loadTools);
  }, [loadTools]);

  useEffect(() => {
    void Promise.resolve().then(loadJournal);
  }, [loadJournal]);

  async function save(tool: AgentTool) {
    if (!token) return;
    const draft = drafts[tool.name];
    setSavingName(tool.name);
    try {
      const updated = await updateAgentTool(tool.name, draft, token);
      setTools((current) => current.map((item) => (item.name === updated.name ? updated : item)));
      setDrafts((current) => ({ ...current, [updated.name]: settingsOf(updated) }));
      setToast({ message: `Réglage enregistré : ${toolLabel(updated.name)}.`, tone: "success" });
    } catch (error) {
      setToast({
        message: error instanceof Error ? error.message : "Le réglage n’a pas été enregistré.",
        tone: "error",
      });
    } finally {
      setSavingName(null);
    }
  }

  const decisionCounts = Object.entries(journal?.decisions ?? {}).sort((a, b) => b[1] - a[1]);

  return (
    <div className="space-y-7">
      {toast && <AdminToast message={toast.message} tone={toast.tone} onDismiss={dismissToast} />}

      <AdminPageHeader
        title="Outils de l’agent"
        description="Choisissez les outils que l’assistant peut utiliser dans le chat, qui peut s’en servir, et combien de fois par heure."
        icon="assistant"
        action={
          <button
            type="button"
            onClick={() => {
              void loadTools();
              void loadJournal();
            }}
            className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
          >
            <WorkspaceIcon name="activity" className="h-4 w-4" />
            Actualiser
          </button>
        }
      />

      <AdminNotice tone="info">
        L’assistant ne lance jamais un outil lui-même : il le demande, et le serveur vérifie ces réglages avant de
        l’exécuter. Un changement s’applique dès le message suivant.
      </AdminNotice>

      <AdminPanel title="Outils" description="Un outil désactivé n’est plus proposé à l’assistant.">
        {loadError && <AdminNotice tone="error">{loadError}</AdminNotice>}
        {loading && tools.length === 0 ? (
          <div className="space-y-4">
            <AdminSkeleton className="h-40" />
            <AdminSkeleton className="h-40" />
          </div>
        ) : (
          <div className="space-y-4">
            {tools.map((tool) => (
              <ToolCard
                key={tool.name}
                tool={tool}
                draft={drafts[tool.name] ?? settingsOf(tool)}
                saving={savingName === tool.name}
                onChange={(next) => setDrafts((current) => ({ ...current, [tool.name]: next }))}
                onReset={() => setDrafts((current) => ({ ...current, [tool.name]: settingsOf(tool) }))}
                onSave={() => void save(tool)}
              />
            ))}
          </div>
        )}
      </AdminPanel>

      <AdminPanel
        title="Journal des demandes"
        description={`Les ${JOURNAL_SIZE} dernières demandes d’outils faites par l’assistant, avec la décision du serveur.`}
        action={
          <label className="flex w-full items-center gap-2 text-sm text-slate-600 sm:w-auto">
            <span>Outil</span>
            <select
              value={journalFilter}
              onChange={(event) => setJournalFilter(event.target.value)}
              className="min-h-11 min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
            >
              <option value="">Tous les outils</option>
              {tools.map((tool) => (
                <option key={tool.name} value={tool.name}>{toolLabel(tool.name)}</option>
              ))}
            </select>
          </label>
        }
      >
        {journalError && <AdminNotice tone="error">{journalError}</AdminNotice>}

        {decisionCounts.length > 0 && (
          <ul aria-label="Décisions enregistrées" className="mb-5 flex flex-wrap gap-2">
            {decisionCounts.map(([decision, count]) => (
              <li key={decision}>
                <AdminBadge tone={decisionLabel(decision).tone}>
                  {decisionLabel(decision).label} : {count}
                </AdminBadge>
              </li>
            ))}
          </ul>
        )}

        {journalLoading && !journal ? (
          <AdminSkeleton className="h-32" />
        ) : journal && journal.items.length > 0 ? (
          <div className="-mx-5 overflow-x-auto sm:-mx-6">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="border-b border-slate-100 text-xs font-semibold text-slate-500">
                <tr>
                  <th scope="col" className="px-5 py-3 sm:px-6">Date</th>
                  <th scope="col" className="px-3 py-3">Outil</th>
                  <th scope="col" className="px-3 py-3">Profil</th>
                  <th scope="col" className="px-3 py-3">Décision</th>
                  <th scope="col" className="px-3 py-3 text-right">Durée</th>
                  <th scope="col" className="px-5 py-3 sm:px-6">Paramètres</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {journal.items.map((call) => (
                  <tr key={call.id} className="align-top">
                    <td className="whitespace-nowrap px-5 py-3 text-slate-600 sm:px-6">{formatDate(call.created_at)}</td>
                    <td className="px-3 py-3 font-medium text-slate-800">{toolLabel(call.tool_name)}</td>
                    <td className="px-3 py-3 text-slate-600">{roleLabels[call.role] ?? call.role}</td>
                    <td className="px-3 py-3">
                      <AdminBadge tone={decisionLabel(call.decision).tone}>{decisionLabel(call.decision).label}</AdminBadge>
                    </td>
                    <td className="whitespace-nowrap px-3 py-3 text-right tabular-nums text-slate-600">{call.duration_ms} ms</td>
                    <td className="max-w-xs break-words px-5 py-3 text-slate-600 sm:px-6">{formatArguments(call.arguments) || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <AdminEmptyState
            title="Aucune demande pour l’instant"
            description="Les demandes d’outils apparaissent ici dès qu’un visiteur ou un candidat pose une question dans le chat."
            icon="assistant"
          />
        )}
      </AdminPanel>
    </div>
  );
}
