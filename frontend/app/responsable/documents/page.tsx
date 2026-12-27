"use client";

import { ChangeEvent, FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Database,
  FileText,
  FileUp,
  RefreshCw,
  Trash2,
  RotateCcw,
  LoaderCircle,
  UploadCloud,
} from "lucide-react";

import ResponsablePage from "@/components/ResponsablePage";
import { SectionCard, StatCard } from "@/components/ui/ResponsableUI";
import { useAuth } from "@/lib/AuthContext";

import {
  DocumentResponse,
  Formation,
  IndexationSuivi,
  ProgrammePedagogique,
  getIndexationSuivi,
  listDocuments,
  listFormations,
  listProgrammesPedagogiques,
  uploadDocument,
  uploadDocumentVersion,
  reindexDocument,
  deleteDocument,
} from "@/lib/api";

const MAX_FILE_SIZE_MB = 20;
const ACCEPTED_EXTENSIONS = [".pdf", ".docx", ".txt"];

function formatFileSize(bytes: number) {
  if (bytes < 1024) return `${bytes} octets`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} Ko`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} Mo`;
}

function formatDate(date: string) {
  return new Date(date).toLocaleDateString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
}

function formatDateTime(date: string) {
  return new Date(date).toLocaleString("fr-FR", {
    dateStyle: "short",
    timeStyle: "short",
  });
}

function getDocumentStatus(document: DocumentResponse) {
  // Un échec est signalé en premier : une ancienne version peut rester indexée.
  if (document.status === "failed" || document.indexing_error) {
    return {
      label: "Échec",
      className: "bg-red-50 text-red-700 border-red-200",
    };
  }

  if (document.status === "processing") {
    return {
      label: "En cours",
      className: "bg-blue-50 text-blue-700 border-blue-200",
    };
  }

  if (document.indexed_version === document.current_version) {
    return {
      label: "Indexé",
      className: "bg-emerald-50 text-emerald-700 border-emerald-200",
    };
  }

  return {
    label: "En attente",
    className: "bg-amber-50 text-amber-700 border-amber-200",
  };
}

export default function ResponsableDocumentsPage() {
  const { token } = useAuth();

  const [documents, setDocuments] = useState<DocumentResponse[]>([]);
  const [formations, setFormations] = useState<Formation[]>([]);
  const [programmes, setProgrammes] = useState<ProgrammePedagogique[]>([]);
  const [suivi, setSuivi] = useState<IndexationSuivi | null>(null);

  const [etablissement, setEtablissement] = useState("IIT");
  const [programmeId, setProgrammeId] = useState("");
  const [programmePedagogiqueId, setProgrammePedagogiqueId] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);

  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const filteredFormations = useMemo(
    () => formations.filter((item) => item.etablissement === etablissement),
    [formations, etablissement],
  );

  const filteredProgrammes = useMemo(
    () => programmes.filter(
      (item) => item.programme_id === Number(programmeId),
    ),
    [programmes, programmeId],
  );

  const formationsById = useMemo(
    () => new Map(formations.map((item) => [item.id, item])),
    [formations],
  );

  const indexationById = useMemo(
    () => new Map(suivi?.documents.map((item) => [item.document_id, item])),
    [suivi],
  );

  const load = useCallback(async () => {
    if (!token) return;

    setLoading(true);
    setError("");

    try {
      const [documentData, formationData, programmeData, suiviData] = await Promise.all([
        listDocuments(token),
        listFormations(token),
        listProgrammesPedagogiques(token),
        getIndexationSuivi(token),
      ]);

      setDocuments(documentData);
      setFormations(formationData);
      setProgrammes(programmeData);
      setSuivi(suiviData);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de charger les données.",
      );
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  // Le backend enregistre le document même si son indexation échoue :
  // il faut donc lire le statut renvoyé avant d'annoncer un succès.
  function reportResult(result: DocumentResponse, successMessage: string) {
    if (result.status === "failed") {
      setError(
        `Le document « ${result.original_filename} » est enregistré, mais son indexation a échoué. Vous pouvez la relancer avec « Réindexer ».`,
      );
    } else {
      setSuccess(successMessage);
    }
  }

  function validateFile(file: File): string | null {
    const extension = file.name
      .slice(file.name.lastIndexOf("."))
      .toLowerCase();

    if (!ACCEPTED_EXTENSIONS.includes(extension)) {
      return "Format non autorisé. Choisissez un fichier PDF, DOCX ou TXT.";
    }

    if (file.size === 0) {
      return "Le fichier est vide.";
    }

    if (file.size > MAX_FILE_SIZE_MB * 1024 * 1024) {
      return `La taille maximale autorisée dans cette interface est de ${MAX_FILE_SIZE_MB} Mo.`;
    }

    return null;
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;

    setError("");
    setSuccess("");
    setSelectedFile(null);

    if (!file) return;

    const validationError = validateFile(file);

    if (validationError) {
      setError(validationError);
      event.target.value = "";
      return;
    }

    setSelectedFile(file);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!token || !selectedFile || !programmeId) {
      setError("Veuillez sélectionner un fichier et une formation.");
      return;
    }

    setSaving(true);
    setError("");
    setSuccess("");

    try {
      const result = await uploadDocument(
        selectedFile,
        etablissement,
        Number(programmeId),
        token,
        programmePedagogiqueId
          ? Number(programmePedagogiqueId)
          : undefined,
      );

      setSelectedFile(null);
      setProgrammePedagogiqueId("");
      setProgrammeId("");

      const input = document.getElementById("document-file") as HTMLInputElement | null;
      if (input) input.value = "";

      await load();
      reportResult(result, "Le document a été enregistré et indexé.");
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de déposer le document.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleNewVersion(
    documentItem: DocumentResponse,
    event: ChangeEvent<HTMLInputElement>,
  ) {
    const file = event.target.files?.[0];

    if (!file || !token) return;

    const validationError = validateFile(file);

    if (validationError) {
      setError(validationError);
      event.target.value = "";
      return;
    }

    setBusyId(documentItem.id);
    setError("");
    setSuccess("");

    try {
      const result = await uploadDocumentVersion(documentItem.id, file, token);
      await load();
      reportResult(
        result,
        `La version ${result.current_version} du document « ${result.original_filename} » a été enregistrée et indexée.`,
      );
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible d'envoyer la nouvelle version.",
      );
    } finally {
      setBusyId(null);
      event.target.value = "";
    }
  }

  async function handleReindex(documentItem: DocumentResponse) {
    if (!token) return;

    setBusyId(documentItem.id);
    setError("");
    setSuccess("");

    try {
      const result = await reindexDocument(documentItem.id, token);
      await load();
      reportResult(result, "Le document a été réindexé.");
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de relancer l'indexation.",
      );
    } finally {
      setBusyId(null);
    }
  }

  async function handleDelete(documentItem: DocumentResponse) {
    if (!token) return;

    const confirmed = window.confirm(
      `Voulez-vous vraiment supprimer le document « ${documentItem.original_filename} » ?`,
    );

    if (!confirmed) return;

    setBusyId(documentItem.id);
    setError("");
    setSuccess("");

    try {
      await deleteDocument(documentItem.id, token);
      setSuccess("Le document a été supprimé.");
      await load();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de supprimer le document.",
      );
    } finally {
      setBusyId(null);
    }
  }

  return (
    <ResponsablePage
      title="Gestion documentaire"
      subtitle="Déposez les documents officiels et suivez leur indexation dans la base de connaissances."
    >
      {error && (
        <div role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {success && (
        <div role="status" className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          {success}
        </div>
      )}

      <section aria-label="Suivi de la base vectorielle" className="mb-6">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard label="Documents à jour" value={suivi?.a_jour ?? "—"} icon={<CheckCircle2 className="h-6 w-6" />} accent="emerald" />
          <StatCard label="En attente d'indexation" value={suivi?.en_attente ?? "—"} icon={<Clock className="h-6 w-6" />} accent="amber" />
          <StatCard label="En échec" value={suivi?.en_echec ?? "—"} icon={<AlertTriangle className="h-6 w-6" />} accent="slate" />
          <StatCard label="Extraits dans la base vectorielle" value={suivi?.chunks_actifs ?? "—"} icon={<Database className="h-6 w-6" />} accent="indigo" />
        </div>
        <p className="mt-3 text-xs text-slate-500">
          Dernière mise à jour de la base vectorielle :{" "}
          {suivi?.derniere_indexation ? formatDateTime(suivi.derniere_indexation) : "aucune"}
        </p>
      </section>

      <div className="mb-6">
        <SectionCard title="Déposer un document officiel">
          <form onSubmit={submit} className="grid gap-4 md:grid-cols-2">
            <label className="text-xs font-medium text-slate-700">
              Établissement
              <select
                value={etablissement}
                onChange={(event) => {
                  setEtablissement(event.target.value);
                  setProgrammeId("");
                  setProgrammePedagogiqueId("");
                }}
                className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-[#172033]"
              >
                <option value="IIT">IIT</option>
                <option value="ISB">ISB</option>
              </select>
            </label>

            <label className="text-xs font-medium text-slate-700">
              Formation
              <select
                required
                value={programmeId}
                onChange={(event) => {
                  setProgrammeId(event.target.value);
                  setProgrammePedagogiqueId("");
                }}
                className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-[#172033]"
              >
                <option value="">Sélectionner une formation</option>
                {filteredFormations.map((formation) => (
                  <option key={formation.id} value={formation.id}>
                    {formation.nom}
                  </option>
                ))}
              </select>
            </label>

            <label className="text-xs font-medium text-slate-700 md:col-span-2">
              Programme pédagogique (facultatif)
              <select
                value={programmePedagogiqueId}
                onChange={(event) => setProgrammePedagogiqueId(event.target.value)}
                disabled={!programmeId}
                className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-[#172033] disabled:bg-slate-100"
              >
                <option value="">Tous les programmes / aucun programme spécifique</option>
                {filteredProgrammes.map((programme) => (
                  <option key={programme.id} value={programme.id}>
                    {programme.nom} — {programme.annee_academique}
                  </option>
                ))}
              </select>
            </label>

            <div className="md:col-span-2">
              <label htmlFor="document-file" className="mb-2 block text-xs font-medium text-slate-700">
                Fichier à déposer
              </label>

              <div className="rounded-xl border-2 border-dashed border-indigo-200 bg-indigo-50/40 p-6 text-center">
                <FileUp className="mx-auto mb-2 h-9 w-9 text-indigo-600" />

                <input
                  id="document-file"
                  type="file"
                  accept=".pdf,.docx,.txt"
                  onChange={handleFileChange}
                  className="mx-auto block max-w-full text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-600 file:px-4 file:py-2 file:text-sm file:font-medium file:text-white hover:file:bg-indigo-700"
                />

                <p className="mt-3 text-xs text-slate-500">
                  Formats acceptés : PDF, DOCX et TXT.
                </p>

                {selectedFile && (
                  <p className="mt-3 text-sm font-medium text-indigo-700">
                    {selectedFile.name} — {formatFileSize(selectedFile.size)}
                  </p>
                )}
              </div>
            </div>

            <div className="flex items-center gap-3 md:col-span-2">
              <button
                type="submit"
                disabled={saving || !selectedFile || !programmeId}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {saving ? (
                  <LoaderCircle className="h-4 w-4 animate-spin" />
                ) : (
                  <UploadCloud className="h-4 w-4" />
                )}
                {saving ? "Envoi en cours..." : "Déposer le document"}
              </button>
            </div>
          </form>
        </SectionCard>
      </div>

      <SectionCard title={`Documents enregistrés (${documents.length})`}>
        <div className="mb-4 flex justify-end">
          <button
            type="button"
            onClick={() => void load()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Actualiser
          </button>
        </div>

        {loading ? (
          <div className="flex items-center justify-center gap-2 py-10 text-sm text-slate-500">
            <LoaderCircle className="h-5 w-5 animate-spin" />
            Chargement des documents...
          </div>
        ) : documents.length === 0 ? (
          <div className="py-10 text-center">
            <FileText className="mx-auto mb-3 h-10 w-10 text-slate-300" />
            <p className="text-sm font-medium text-slate-700">
              Aucun document disponible
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Déposez votre premier document officiel.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[850px] text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  <th className="py-3 pr-4">Document</th>
                  <th className="py-3 pr-4">Formation</th>
                  <th className="py-3 pr-4">Taille</th>
                  <th className="py-3 pr-4">Version</th>
                  <th className="py-3 pr-4">Indexation</th>
                  <th className="py-3 pr-4">Date</th>
                  <th className="py-3">Actions</th>
                </tr>
              </thead>

              <tbody className="divide-y divide-slate-100">
                {documents.map((item) => {
                  const status = getDocumentStatus(item);
                  const busy = busyId === item.id;
                  const formation = formationsById.get(item.programme_id);
                  const indexation = indexationById.get(item.id);

                  return (
                    <tr key={item.id} className="hover:bg-slate-50/70">
                      <td className="py-4 pr-4">
                        <div className="flex items-center gap-2 font-medium text-[#172033]">
                          <FileText className="h-4 w-4 shrink-0 text-indigo-600" />
                          <span>{item.original_filename}</span>
                        </div>
                        {item.indexing_error && (
                          <p className="mt-1 max-w-xs text-xs text-red-600">
                            {item.indexing_error}
                          </p>
                        )}
                      </td>

                      <td className="py-4 pr-4 text-slate-600">
                        {formation?.nom ?? "Formation inconnue"}
                        {formation && (
                          <p className="text-xs text-slate-400">
                            {formation.etablissement}
                          </p>
                        )}
                      </td>

                      <td className="py-4 pr-4 text-slate-600">
                        {formatFileSize(item.file_size)}
                      </td>

                      <td className="py-4 pr-4 text-slate-600">
                        V{item.current_version}
                        {item.indexed_version !== null && (
                          <p className="text-xs text-slate-400">
                            Indexée : V{item.indexed_version}
                          </p>
                        )}
                      </td>

                      <td className="py-4 pr-4">
                        <span className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-medium ${status.className}`}>
                          {status.label}
                        </span>
                        {indexation?.derniere_indexation && (
                          <p className="mt-1 text-xs text-slate-400">
                            {indexation.chunks_actifs} extrait(s) · {formatDateTime(indexation.derniere_indexation)}
                          </p>
                        )}
                      </td>

                      <td className="py-4 pr-4 text-xs text-slate-500">
                        {formatDate(item.created_at)}
                      </td>

                      <td className="py-4">
                        <div className="flex flex-wrap items-center gap-3">
                          <label className="inline-flex cursor-pointer items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-800">
                            <RotateCcw className="h-3.5 w-3.5" />
                            Version
                            <input
                              type="file"
                              accept=".pdf,.docx,.txt"
                              className="hidden"
                              disabled={busy}
                              onChange={(event) => void handleNewVersion(item, event)}
                            />
                          </label>

                          <button
                            type="button"
                            onClick={() => void handleReindex(item)}
                            disabled={busy}
                            title="Relancer l'indexation"
                            className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-indigo-700 disabled:opacity-50"
                          >
                            <RefreshCw className={`h-3.5 w-3.5 ${busy ? "animate-spin" : ""}`} />
                            Réindexer
                          </button>

                          <button
                            type="button"
                            onClick={() => void handleDelete(item)}
                            disabled={busy}
                            title="Supprimer le document"
                            className="inline-flex items-center gap-1 text-xs font-medium text-red-600 hover:text-red-800 disabled:opacity-50"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            Supprimer
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>
    </ResponsablePage>
  );
}
