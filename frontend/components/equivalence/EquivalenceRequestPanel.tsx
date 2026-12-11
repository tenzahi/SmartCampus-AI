"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FileText,
  LoaderCircle,
  RefreshCw,
  Upload,
} from "lucide-react";
import CandidatePage from "@/components/CandidatePage";
import { useAuth } from "@/lib/AuthContext";
import {
  createEquivalenceRequest,
  EquivalenceDocument,
  EquivalenceRequest,
  ExtractedCourse,
  ExtractedCourseUpdate,
  listEquivalenceRequests,
  listExtractedCourses,
  updateExtractedCourse,
  uploadEquivalenceDocument,
} from "@/lib/api";

const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const ACCEPTED_EXTENSIONS = [".pdf", ".docx"];

type CourseDraft = {
  course_name: string;
  course_code: string;
  credits: string;
  hours: string;
  grade: string;
  description: string;
  competencies: string;
};

function parseId(value: string | null | undefined) {
  if (!value) return null;
  const parsed = Number(value);
  return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : null;
}

function requestStatusLabel(status: EquivalenceRequest["status"]) {
  const labels: Record<EquivalenceRequest["status"], string> = {
    draft: "Brouillon",
    processing: "Traitement en cours",
    review_required: "À examiner",
    submitted: "Soumise",
    cancelled: "Annulée",
    completed: "Terminée",
  };
  return labels[status];
}

function documentStatusLabel(status: EquivalenceDocument["status"]) {
  const labels: Record<EquivalenceDocument["status"], string> = {
    uploaded: "Déposé",
    processing: "Extraction en cours",
    extracted: "Extraction terminée",
    failed: "Échec de l’extraction",
    rejected: "Document refusé",
  };
  return labels[status];
}

function formatBytes(bytes: number) {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} Ko`
    : `${(bytes / (1024 * 1024)).toFixed(1)} Mo`;
}

function formatNullableNumber(value: number | null) {
  return value === null ? "" : String(value);
}

function toCourseDraft(course: ExtractedCourse): CourseDraft {
  return {
    course_name: course.course_name ?? "",
    course_code: course.course_code ?? "",
    credits: formatNullableNumber(course.credits),
    hours: formatNullableNumber(course.hours),
    grade: formatNullableNumber(course.grade),
    description: course.description ?? "",
    competencies: course.competencies.join(", "),
  };
}

function getCoursePatch(
  course: ExtractedCourse,
  draft: CourseDraft,
): ExtractedCourseUpdate {
  const patch: ExtractedCourseUpdate = {};
  const original = toCourseDraft(course);

  if (draft.course_name !== original.course_name) {
    patch.course_name = draft.course_name.trim();
  }
  if (draft.course_code !== original.course_code) {
    patch.course_code = draft.course_code.trim();
  }
  for (const field of ["credits", "hours", "grade"] as const) {
    if (draft[field] === original[field]) continue;
    if (!draft[field].trim()) {
      patch[field] = null;
      continue;
    }
    const value = Number(draft[field]);
    if (!Number.isFinite(value) || value < 0) {
      throw new Error("Les crédits, heures et notes doivent être des nombres positifs ou nuls.");
    }
    patch[field] = value;
  }
  if (draft.description !== original.description) {
    patch.description = draft.description.trim() || null;
  }
  if (draft.competencies !== original.competencies) {
    patch.competencies = draft.competencies
      .split(/[,\n]/)
      .map((item) => item.trim())
      .filter(Boolean);
  }

  if (patch.course_name === "") {
    throw new Error("Le nom d’une matière ne peut pas être vide.");
  }
  return patch;
}

function isCourseDirty(course: ExtractedCourse, draft: CourseDraft | undefined) {
  return draft !== undefined &&
    JSON.stringify(toCourseDraft(course)) !== JSON.stringify(draft);
}

export default function EquivalenceRequestPanel({
  initialRequestId,
}: {
  initialRequestId?: string;
}) {
  const { token } = useAuth();
  const router = useRouter();
  const [requests, setRequests] = useState<EquivalenceRequest[]>([]);
  const [selectedRequestId, setSelectedRequestId] = useState<number | null>(
    parseId(initialRequestId),
  );
  const [courses, setCourses] = useState<ExtractedCourse[]>([]);
  const [courseDrafts, setCourseDrafts] = useState<Record<number, CourseDraft>>(
    {},
  );
  const [uploadedDocuments, setUploadedDocuments] = useState<
    EquivalenceDocument[]
  >([]);
  const [loadingRequests, setLoadingRequests] = useState(true);
  const [loadingCourses, setLoadingCourses] = useState(false);
  const [savingCourses, setSavingCourses] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [creating, setCreating] = useState(false);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [documentType, setDocumentType] =
    useState<EquivalenceDocument["document_type"]>("transcript");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState({
    origin_institution: "",
    origin_country: "",
    origin_degree: "",
    origin_level: "",
    graduation_year: "",
  });

  const selectedRequest = useMemo(
    () => requests.find((request) => request.id === selectedRequestId) ?? null,
    [requests, selectedRequestId],
  );
  const hasUnsavedChanges = courses.some((course) =>
    isCourseDirty(course, courseDrafts[course.id]),
  );

  useEffect(() => {
    let active = true;
    async function loadRequests() {
      if (!token) {
        setLoadingRequests(false);
        return;
      }
      setLoadingRequests(true);
      setError("");
      try {
        const data = await listEquivalenceRequests(token);
        if (!active) return;
        setRequests(data);
        if (initialRequestId !== undefined) {
          const requestedId = parseId(initialRequestId);
          if (requestedId === null) {
            setSelectedRequestId(null);
            setError("L’identifiant du dossier demandé est invalide.");
            return;
          }
          if (!data.some((request) => request.id === requestedId)) {
            setSelectedRequestId(null);
            setError("Ce dossier est introuvable ou n’est pas accessible.");
            return;
          }
          setSelectedRequestId(requestedId);
          return;
        }
        setSelectedRequestId((current) =>
          data.some((request) => request.id === current)
            ? current
            : data[0]?.id ?? null,
        );
      } catch (cause) {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Impossible de charger vos dossiers d’équivalence.",
          );
        }
      } finally {
        if (active) setLoadingRequests(false);
      }
    }
    void loadRequests();
    return () => {
      active = false;
    };
  }, [initialRequestId, token]);

  useEffect(() => {
    let active = true;
    if (!token || selectedRequestId === null) {
      return () => {
        active = false;
      };
    }
    const accessToken = token;
    const requestId = selectedRequestId;

    async function loadCourses() {
      setLoadingCourses(true);
      try {
        const data = await listExtractedCourses(requestId, accessToken);
        if (!active) return;
        setCourses(data);
        setCourseDrafts(
          Object.fromEntries(data.map((course) => [course.id, toCourseDraft(course)])),
        );
      } catch (cause) {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Impossible de charger les matières extraites.",
          );
        }
      } finally {
        if (active) setLoadingCourses(false);
      }
    }
    void loadCourses();
    return () => {
      active = false;
    };
  }, [selectedRequestId, token]);

  async function refreshCourses(requestId: number) {
    if (!token) return;
    const data = await listExtractedCourses(requestId, token);
    setCourses(data);
    setCourseDrafts(
      Object.fromEntries(data.map((course) => [course.id, toCourseDraft(course)])),
    );
  }

  async function submitRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || creating) return;
    const year = form.graduation_year.trim()
      ? Number(form.graduation_year)
      : null;
    if (
      year !== null &&
      (!Number.isInteger(year) || year < 1900 || year > 32767)
    ) {
      setError("Saisissez une année de diplomation valide.");
      return;
    }

    setCreating(true);
    setError("");
    setNotice("");
    try {
      const request = await createEquivalenceRequest(
        {
          origin_institution: form.origin_institution.trim(),
          origin_country: form.origin_country.trim(),
          origin_degree: form.origin_degree.trim(),
          origin_level: form.origin_level.trim(),
          graduation_year: year,
        },
        token,
      );
      setRequests((current) => [request, ...current]);
      setUploadedDocuments([]);
      setCourses([]);
      setCourseDrafts({});
      setSelectedRequestId(request.id);
      setShowCreateForm(false);
      setForm({
        origin_institution: "",
        origin_country: "",
        origin_degree: "",
        origin_level: "",
        graduation_year: "",
      });
      setNotice("Votre dossier d’équivalence a été créé.");
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de créer le dossier d’équivalence.",
      );
    } finally {
      setCreating(false);
    }
  }

  function chooseFile(file: File | undefined) {
    if (!file) return;
    setError("");
    const extension = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
    if (!ACCEPTED_EXTENSIONS.includes(extension)) {
      setSelectedFile(null);
      setError("Seuls les fichiers PDF et DOCX sont acceptés.");
      return;
    }
    if (file.size === 0 || file.size > MAX_UPLOAD_BYTES) {
      setSelectedFile(null);
      setError(
        file.size === 0
          ? "Le fichier est vide."
          : "La taille maximale autorisée est de 10 Mo.",
      );
      return;
    }
    setSelectedFile(file);
  }

  async function submitDocument() {
    if (!token || !selectedRequestId || !selectedFile || uploading) return;
    setUploading(true);
    setError("");
    setNotice("");
    try {
      const document = await uploadEquivalenceDocument(
        selectedRequestId,
        documentType,
        selectedFile,
        token,
      );
      setUploadedDocuments((current) => [
        document,
        ...current.filter((item) => item.id !== document.id),
      ]);
      setSelectedFile(null);
      await refreshCourses(selectedRequestId);
      setNotice(
        document.status === "extracted"
          ? "Le document a été déposé et les données ont été extraites."
          : `Le document a été déposé. Statut du traitement : ${documentStatusLabel(document.status)}.`,
      );
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de déposer ou de traiter le document.",
      );
    } finally {
      setUploading(false);
    }
  }

  function updateDraft(courseId: number, field: keyof CourseDraft, value: string) {
    setCourseDrafts((current) => ({
      ...current,
      [courseId]: { ...current[courseId], [field]: value },
    }));
  }

  async function saveCorrections() {
    if (!token || !selectedRequestId || savingCourses) return;
    setSavingCourses(true);
    setError("");
    setNotice("");
    try {
      for (const course of courses) {
        const draft = courseDrafts[course.id];
        if (!isCourseDirty(course, draft)) continue;
        const patch = getCoursePatch(course, draft);
        if (Object.keys(patch).length > 0) {
          await updateExtractedCourse(
            selectedRequestId,
            course.id,
            patch,
            token,
          );
        }
      }
      await refreshCourses(selectedRequestId);
      setNotice("Les corrections ont été enregistrées.");
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible d’enregistrer les corrections.",
      );
      try {
        await refreshCourses(selectedRequestId);
      } catch (refreshCause) {
        setError(
          `${cause instanceof Error ? cause.message : "La sauvegarde a échoué."} ${refreshCause instanceof Error ? refreshCause.message : "Le rechargement des matières a également échoué."}`,
        );
      }
    } finally {
      setSavingCourses(false);
    }
  }

  async function continueToComparison() {
    if (!selectedRequestId) return;
    if (hasUnsavedChanges) {
      setError("Enregistrez vos corrections avant de lancer la comparaison.");
      return;
    }
    router.push(`/candidate/equivalence/${selectedRequestId}/comparison`);
  }

  return (
    <CandidatePage
      title="Demande d’équivalence académique"
      description="Créez un dossier, déposez vos documents et vérifiez les données extraites avant toute comparaison."
    >
      <div className="space-y-6">
        {error && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
        {notice && (
          <div
            role="status"
            className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
          >
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{notice}</span>
          </div>
        )}

        <section className="rounded-2xl border border-blue-100 bg-gradient-to-r from-blue-50 via-white to-violet-50 p-5 shadow-sm sm:p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.14em] text-blue-700">
                Parcours du dossier
              </p>
              <ol className="mt-3 flex flex-wrap items-center gap-2 text-sm text-slate-600">
                <li className="rounded-full bg-blue-100 px-3 py-1 font-medium text-blue-800">
                  1. Dossier
                </li>
                <li aria-hidden="true">→</li>
                <li className="rounded-full bg-white px-3 py-1">2. Documents et extraction</li>
                <li aria-hidden="true">→</li>
                <li className="rounded-full bg-white px-3 py-1">3. Comparaison et rapport</li>
              </ol>
              <p className="mt-3 text-sm text-slate-600">
                Les statuts affichés proviennent du dossier et du traitement réel des documents.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowCreateForm((open) => !open)}
              className="inline-flex min-h-10 items-center justify-center gap-2 rounded-xl bg-blue-700 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700"
            >
              Créer un dossier
            </button>
          </div>
        </section>

        {(showCreateForm || requests.length === 0) && (
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            <div className="mb-5">
              <h2 className="text-lg font-semibold text-slate-900">
                Nouveau dossier
              </h2>
              <p className="mt-1 text-sm text-slate-500">
                Renseignez les informations de votre formation d’origine.
              </p>
            </div>
            <form
              className="grid gap-4 sm:grid-cols-2"
              onSubmit={(event) => void submitRequest(event)}
            >
              <label className="text-sm font-medium text-slate-700">
                Établissement d’origine
                <input
                  required
                  maxLength={200}
                  value={form.origin_institution}
                  onChange={(event) =>
                    setForm({ ...form, origin_institution: event.target.value })
                  }
                  className="mt-1.5 min-h-11 w-full rounded-xl border border-slate-300 px-3 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                />
              </label>
              <label className="text-sm font-medium text-slate-700">
                Pays d’origine
                <input
                  required
                  maxLength={100}
                  value={form.origin_country}
                  onChange={(event) =>
                    setForm({ ...form, origin_country: event.target.value })
                  }
                  className="mt-1.5 min-h-11 w-full rounded-xl border border-slate-300 px-3 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                />
              </label>
              <label className="text-sm font-medium text-slate-700">
                Diplôme obtenu
                <input
                  required
                  maxLength={200}
                  value={form.origin_degree}
                  onChange={(event) =>
                    setForm({ ...form, origin_degree: event.target.value })
                  }
                  className="mt-1.5 min-h-11 w-full rounded-xl border border-slate-300 px-3 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                />
              </label>
              <label className="text-sm font-medium text-slate-700">
                Niveau d’études
                <input
                  required
                  maxLength={100}
                  value={form.origin_level}
                  onChange={(event) =>
                    setForm({ ...form, origin_level: event.target.value })
                  }
                  className="mt-1.5 min-h-11 w-full rounded-xl border border-slate-300 px-3 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                />
              </label>
              <label className="text-sm font-medium text-slate-700 sm:max-w-xs">
                Année de diplomation (facultative)
                <input
                  type="number"
                  min={1900}
                  max={32767}
                  value={form.graduation_year}
                  onChange={(event) =>
                    setForm({ ...form, graduation_year: event.target.value })
                  }
                  className="mt-1.5 min-h-11 w-full rounded-xl border border-slate-300 px-3 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                />
              </label>
              <div className="flex items-end gap-3 sm:col-span-2">
                <button
                  type="submit"
                  disabled={creating}
                  className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-blue-700 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:cursor-wait disabled:opacity-60"
                >
                  {creating && <LoaderCircle className="h-4 w-4 animate-spin" />}
                  {creating ? "Création…" : "Créer le dossier"}
                </button>
                {requests.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setShowCreateForm(false)}
                    className="min-h-11 rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Annuler
                  </button>
                )}
              </div>
            </form>
          </section>
        )}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">Mes dossiers</h2>
              <p className="mt-1 text-sm text-slate-500">
                Les dossiers restent associés à votre compte candidat.
              </p>
            </div>
            <button
              type="button"
              disabled={loadingRequests}
              onClick={() => {
                if (!token) return;
                setLoadingRequests(true);
                setError("");
                void listEquivalenceRequests(token)
                  .then((data) => {
                    setRequests(data);
                    setSelectedRequestId((current) =>
                      data.some((request) => request.id === current)
                        ? current
                        : data[0]?.id ?? null,
                    );
                  })
                  .catch((cause: unknown) =>
                    setError(
                      cause instanceof Error
                        ? cause.message
                        : "Impossible d’actualiser les dossiers.",
                    ),
                  )
                  .finally(() => setLoadingRequests(false));
              }}
              className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw className="h-4 w-4" />
              Actualiser
            </button>
          </div>
          {loadingRequests ? (
            <p role="status" className="py-5 text-sm text-slate-500">
              Chargement des dossiers…
            </p>
          ) : requests.length === 0 ? (
            <p className="rounded-xl bg-slate-50 px-4 py-5 text-sm text-slate-600">
              Aucun dossier. Créez-en un pour commencer votre demande.
            </p>
          ) : (
            <ul className="grid gap-3 md:grid-cols-2">
              {requests.map((request) => {
                const active = request.id === selectedRequestId;
                return (
                  <li key={request.id}>
                    <button
                      type="button"
                      aria-pressed={active}
                      onClick={() => {
                        setNotice("");
                        setError("");
                        setUploadedDocuments([]);
                        setCourses([]);
                        setCourseDrafts({});
                        setSelectedRequestId(request.id);
                      }}
                      className={`w-full rounded-xl border p-4 text-left transition ${
                        active
                          ? "border-blue-300 bg-blue-50/70 ring-2 ring-blue-100"
                          : "border-slate-200 hover:border-blue-200 hover:bg-slate-50"
                      }`}
                    >
                      <span className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-slate-900">
                          {request.origin_degree}
                        </span>
                        <span className="rounded-full bg-white px-2.5 py-1 text-xs font-medium text-slate-600">
                          {requestStatusLabel(request.status)}
                        </span>
                      </span>
                      <span className="mt-2 block text-sm text-slate-600">
                        {request.origin_institution} · {request.origin_country}
                      </span>
                      <span className="mt-1 block text-xs text-slate-500">
                        Niveau : {request.origin_level}
                        {request.graduation_year
                          ? ` · Diplômé(e) en ${request.graduation_year}`
                          : ""}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        {selectedRequest && (
          <>
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
              <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <h2 className="text-lg font-semibold text-slate-900">
                    Dépôt et extraction
                  </h2>
                  <p className="mt-1 text-sm text-slate-500">
                    Formats acceptés : PDF et DOCX · taille maximale : 10 Mo par fichier.
                  </p>
                </div>
                <span className="inline-flex w-fit items-center gap-2 rounded-full bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-800">
                  <FileText className="h-3.5 w-3.5" />
                  {requestStatusLabel(selectedRequest.status)}
                </span>
              </div>

              <div
                onDragOver={(event) => event.preventDefault()}
                onDrop={(event) => {
                  event.preventDefault();
                  chooseFile(event.dataTransfer.files[0]);
                }}
                className="rounded-2xl border-2 border-dashed border-blue-200 bg-blue-50/40 p-5 text-center sm:p-7"
              >
                <Upload className="mx-auto h-7 w-7 text-blue-700" />
                <p className="mt-3 font-medium text-slate-900">
                  Déposez un relevé de notes ou un descriptif de matières
                </p>
                <p className="mt-1 text-sm text-slate-500">
                  ou choisissez un fichier sur votre appareil
                </p>
                <label className="mt-4 inline-flex min-h-10 cursor-pointer items-center justify-center rounded-lg border border-blue-200 bg-white px-4 py-2 text-sm font-semibold text-blue-800 hover:bg-blue-50">
                  Choisir un fichier
                  <input
                    type="file"
                    aria-label="Choisir un fichier"
                    accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    className="sr-only"
                    onChange={(event) => chooseFile(event.target.files?.[0])}
                  />
                </label>
                {selectedFile && (
                  <div className="mx-auto mt-4 flex max-w-2xl flex-col gap-3 rounded-xl border border-slate-200 bg-white p-3 text-left sm:flex-row sm:items-center">
                    <FileText className="h-5 w-5 shrink-0 text-blue-700" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-slate-800">
                        {selectedFile.name}
                      </p>
                      <p className="text-xs text-slate-500">
                        {formatBytes(selectedFile.size)}
                      </p>
                    </div>
                    <select
                      aria-label="Type de document"
                      value={documentType}
                      onChange={(event) =>
                        setDocumentType(
                          event.target.value as EquivalenceDocument["document_type"],
                        )
                      }
                      className="min-h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-700"
                    >
                      <option value="transcript">Relevé de notes</option>
                      <option value="course_description">Descriptif de matières</option>
                    </select>
                    <button
                      type="button"
                      disabled={uploading}
                      onClick={() => void submitDocument()}
                      className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:cursor-wait disabled:opacity-60"
                    >
                      {uploading && <LoaderCircle className="h-4 w-4 animate-spin" />}
                      {uploading ? "Traitement…" : "Déposer"}
                    </button>
                  </div>
                )}
              </div>

              {uploadedDocuments.length > 0 ? (
                <ul className="mt-4 divide-y divide-slate-100 rounded-xl border border-slate-200">
                  {uploadedDocuments.map((document) => (
                    <li
                      key={document.id}
                      className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
                    >
                      <span className="min-w-0">
                        <span className="block truncate text-sm font-medium text-slate-800">
                          {document.original_filename}
                        </span>
                        <span className="text-xs text-slate-500">
                          {document.document_type === "transcript"
                            ? "Relevé de notes"
                            : "Descriptif de matières"}{" "}
                          · {formatBytes(document.size_bytes)}
                        </span>
                      </span>
                      <span
                        className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                          document.status === "extracted"
                            ? "bg-emerald-50 text-emerald-700"
                            : document.status === "failed" ||
                                document.status === "rejected"
                              ? "bg-rose-50 text-rose-700"
                              : "bg-amber-50 text-amber-800"
                        }`}
                      >
                        {documentStatusLabel(document.status)}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-4 rounded-xl border border-amber-100 bg-amber-50 px-4 py-3 text-sm leading-6 text-amber-900">
                  L’API ne permet pas de relister les documents après rechargement. Les dépôts effectués ici sont affichés pendant cette visite ; les matières déjà extraites restent consultables ci-dessous.
                </p>
              )}
              <p className="mt-3 text-xs leading-5 text-slate-500">
                Le traitement est synchrone côté API : aucun pourcentage de progression n’est fourni. La suppression ou le remplacement d’un document n’est pas disponible dans les routes actuelles.
              </p>
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
              <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold text-slate-900">
                    Matières extraites et corrections
                  </h2>
                  <p className="mt-1 text-sm text-slate-500">
                    Vérifiez les données issues de vos documents. Les modifications sont enregistrées dans votre dossier.
                  </p>
                </div>
                <span className="rounded-full bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-700">
                  {courses.length} matière{courses.length === 1 ? "" : "s"}
                </span>
              </div>

              {loadingCourses ? (
                <p role="status" className="py-6 text-sm text-slate-500">
                  Chargement des matières…
                </p>
              ) : courses.length === 0 ? (
                <div className="rounded-xl bg-slate-50 px-4 py-6 text-center">
                  <AlertCircle className="mx-auto h-5 w-5 text-slate-400" />
                  <p className="mt-2 text-sm font-medium text-slate-700">
                    Aucune matière extraite pour ce dossier.
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Déposez un document compatible pour lancer l’extraction.
                  </p>
                </div>
              ) : (
                <div className="overflow-x-auto rounded-xl border border-slate-200">
                  <table className="min-w-[1050px] w-full border-collapse text-left text-sm">
                    <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                      <tr>
                        <th className="px-3 py-3">Matière / code</th>
                        <th className="px-3 py-3">Note</th>
                        <th className="px-3 py-3">Crédits</th>
                        <th className="px-3 py-3">Heures</th>
                        <th className="px-3 py-3">Description / compétences</th>
                        <th className="px-3 py-3">Extraction</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {courses.map((course) => {
                        const draft = courseDrafts[course.id] ?? toCourseDraft(course);
                        return (
                          <tr key={course.id} className="align-top">
                            <td className="min-w-52 space-y-2 px-3 py-3">
                              <input
                                aria-label={`Nom de matière ${course.id}`}
                                value={draft.course_name}
                                onChange={(event) =>
                                  updateDraft(course.id, "course_name", event.target.value)
                                }
                                placeholder="Nom de la matière"
                                className="min-h-9 w-full rounded-lg border border-slate-200 px-2.5 text-sm focus:border-blue-500 focus:outline-none"
                              />
                              <input
                                aria-label={`Code de matière ${course.id}`}
                                value={draft.course_code}
                                onChange={(event) =>
                                  updateDraft(course.id, "course_code", event.target.value)
                                }
                                placeholder="Code (facultatif)"
                                className="min-h-9 w-full rounded-lg border border-slate-200 px-2.5 text-xs focus:border-blue-500 focus:outline-none"
                              />
                            </td>
                            <td className="w-28 px-3 py-3">
                              <input
                                aria-label={`Note ${course.id}`}
                                type="number"
                                min="0"
                                step="0.01"
                                value={draft.grade}
                                onChange={(event) =>
                                  updateDraft(course.id, "grade", event.target.value)
                                }
                                className="min-h-9 w-full rounded-lg border border-slate-200 px-2.5 text-sm focus:border-blue-500 focus:outline-none"
                              />
                            </td>
                            <td className="w-28 px-3 py-3">
                              <input
                                aria-label={`Crédits ${course.id}`}
                                type="number"
                                min="0"
                                step="0.01"
                                value={draft.credits}
                                onChange={(event) =>
                                  updateDraft(course.id, "credits", event.target.value)
                                }
                                className="min-h-9 w-full rounded-lg border border-slate-200 px-2.5 text-sm focus:border-blue-500 focus:outline-none"
                              />
                            </td>
                            <td className="w-28 px-3 py-3">
                              <input
                                aria-label={`Volume horaire ${course.id}`}
                                type="number"
                                min="0"
                                step="0.01"
                                value={draft.hours}
                                onChange={(event) =>
                                  updateDraft(course.id, "hours", event.target.value)
                                }
                                className="min-h-9 w-full rounded-lg border border-slate-200 px-2.5 text-sm focus:border-blue-500 focus:outline-none"
                              />
                            </td>
                            <td className="min-w-72 space-y-2 px-3 py-3">
                              <textarea
                                aria-label={`Description ${course.id}`}
                                rows={2}
                                value={draft.description}
                                onChange={(event) =>
                                  updateDraft(course.id, "description", event.target.value)
                                }
                                placeholder="Description"
                                className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-sm focus:border-blue-500 focus:outline-none"
                              />
                              <textarea
                                aria-label={`Compétences ${course.id}`}
                                rows={2}
                                value={draft.competencies}
                                onChange={(event) =>
                                  updateDraft(course.id, "competencies", event.target.value)
                                }
                                placeholder="Compétences séparées par des virgules"
                                className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs focus:border-blue-500 focus:outline-none"
                              />
                            </td>
                            <td className="px-3 py-3">
                              <span className="inline-flex rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800">
                                {course.correction_status === "pending"
                                  ? "À vérifier"
                                  : course.correction_status === "corrected"
                                    ? "Corrigée"
                                    : "Confirmée"}
                              </span>
                              <p className="mt-1 text-xs text-slate-500">
                                Doc. #{course.document_id}
                              </p>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:justify-end">
                <button
                  type="button"
                  disabled={!hasUnsavedChanges || savingCourses || loadingCourses}
                  onClick={() => void saveCorrections()}
                  className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-blue-200 bg-white px-4 py-2 text-sm font-semibold text-blue-800 hover:bg-blue-50 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {savingCourses && <LoaderCircle className="h-4 w-4 animate-spin" />}
                  {savingCourses ? "Enregistrement…" : "Enregistrer les corrections"}
                </button>
                <button
                  type="button"
                  disabled={!selectedRequestId || loadingCourses || savingCourses}
                  onClick={() => void continueToComparison()}
                  className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Continuer vers la comparaison
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
              {hasUnsavedChanges && (
                <p className="mt-3 text-right text-xs text-amber-800">
                  Enregistrez les modifications avant de poursuivre.
                </p>
              )}
            </section>

          </>
        )}
      </div>
    </CandidatePage>
  );
}
