"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import {
  ApiError,
  AppointmentSlot,
  CompanionChatResponse,
  CompanionResumeResponse,
  CompanionState,
  getLatestCompanionConversation,
  ProgrammeCandidate,
  sendCompanionMessage,
} from "@/lib/api";

type PanelMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
};

const FIELD_LABELS: Record<string, string> = {
  programme_id: "Formation",
  specialite_id: "Spécialité (ID)",
  academic_year: "Année académique",
  first_name: "Prénom",
  last_name: "Nom",
  email: "Email",
  phone: "Téléphone",
  nationality: "Nationalité",
  education_level: "Niveau d'étude",
  origin_institution: "Établissement d'origine",
  motivation: "Motivation",
};

function formatCompanionError(err: unknown): string {
  if (err instanceof ApiError) {
    switch (err.status) {
      case 401:
        return "Votre session a expiré. Veuillez vous reconnecter.";
      case 403:
        return "Accès non autorisé pour cette action.";
      case 404:
        return "Conversation introuvable.";
      case 409:
        return (
          err.message ||
          "La confirmation n'est plus valide. Veuillez réactualiser le récapitulatif."
        );
      case 422:
        return "Certaines informations sont invalides ou manquantes.";
      case 503:
        return "Le service est temporairement indisponible. Veuillez réessayer.";
      default:
        return err.message || "Une erreur est survenue.";
    }
  }
  return "Impossible de contacter le service d'accompagnement.";
}

function restorePanelMessages(
  messages: CompanionResumeResponse["messages"],
): PanelMessage[] {
  const restored: PanelMessage[] = [];

  for (let index = 0; index < messages.length; index += 1) {
    const message = messages[index];
    if (message.role !== "user" && message.role !== "assistant") continue;

    const previous = messages[index - 1];
    // The old SA-76 writer inserted a user's message twice in one transaction.
    if (
      message.role === "user" &&
      previous?.role === "user" &&
      previous.id + 1 === message.id &&
      previous.content === message.content &&
      previous.created_at === message.created_at
    ) {
      continue;
    }

    restored.push({
      id: `stored-${message.id}`,
      role: message.role,
      content: message.content,
    });
  }

  return restored;
}

export default function CompanionPreinscriptionPanel({
  token,
}: {
  token: string | null;
}) {
  const [messages, setMessages] = useState<PanelMessage[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [agentState, setAgentState] = useState<CompanionState>("collecting");
  const [missingFields, setMissingFields] = useState<string[]>([]);
  const [summary, setSummary] = useState<Record<string, unknown> | null>(null);
  const [confirmationToken, setConfirmationToken] = useState<string | null>(
    null
  );
  const [preinscriptionId, setPreinscriptionId] = useState<number | null>(null);
  const [availableSlots, setAvailableSlots] = useState<AppointmentSlot[]>([]);
  const [selectedSlot, setSelectedSlot] = useState<AppointmentSlot | null>(null);
  const [appointmentId, setAppointmentId] = useState<number | null>(null);
  const [appointmentNotes, setAppointmentNotes] = useState("");
  const [collectedData, setCollectedData] = useState<Record<string, unknown>>({});
  const [programmeCandidates, setProgrammeCandidates] = useState<ProgrammeCandidate[]>([]);
  const [selectedProgrammeName, setSelectedProgrammeName] = useState<string | null>(null);

  const [input, setInput] = useState("");
  const [editing, setEditing] = useState(false);
  const [editDraft, setEditDraft] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [canRefreshSummary, setCanRefreshSummary] = useState(false);
  const skipResumeRef = useRef(false);
  const sendingMessageRef = useRef(false);
  const localMessageIdRef = useRef(0);

  function createLocalMessage(
    role: PanelMessage["role"],
    content: string,
  ): PanelMessage {
    localMessageIdRef.current += 1;
    return {
      id: `local-${localMessageIdRef.current}`,
      role,
      content,
    };
  }

  function applyResponse(res: CompanionChatResponse) {
    setConversationId(res.conversation_id);
    setAgentState(res.state);
    setMissingFields(res.missing_fields);
    setSummary(res.summary);
    setConfirmationToken(res.confirmation_token);
    setPreinscriptionId(res.preinscription_id);
    setAvailableSlots(res.available_slots ?? []);
    setSelectedSlot(res.selected_slot ?? null);
    setAppointmentId(res.appointment_id ?? null);
    setCollectedData(res.collected_data ?? {});
    setProgrammeCandidates(res.programme_candidates ?? []);
    setSelectedProgrammeName(res.programme_name ?? null);
    const assistantMessage = createLocalMessage("assistant", res.reply);
    setMessages((prev) => [...prev, assistantMessage]);
  }

  useEffect(() => {
    let active = true;
    skipResumeRef.current = false;
    // This reset is intentional: it prevents stale SA-76 state from rendering
    // while the authenticated conversation is being resumed.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setMessages([]);
    setConversationId(null);
    setAgentState("collecting");
    setMissingFields([]);
    setSummary(null);
    setConfirmationToken(null);
    setPreinscriptionId(null);
    setAvailableSlots([]);
    setSelectedSlot(null);
    setAppointmentId(null);
    setAppointmentNotes("");
    setCollectedData({});
    setProgrammeCandidates([]);
    setSelectedProgrammeName(null);
    setError("");

    if (!token) {
      setLoading(false);
      return () => {
        active = false;
      };
    }

    setLoading(true);
    getLatestCompanionConversation(token)
      .then((resume: CompanionResumeResponse | null) => {
        if (!active || skipResumeRef.current || !resume) return;
        setConversationId(resume.conversation_id);
        setAgentState(resume.state);
        setMissingFields(resume.missing_fields);
        setSummary(resume.summary);
        setConfirmationToken(resume.confirmation_token);
        setPreinscriptionId(resume.preinscription_id);
        setAvailableSlots(resume.available_slots ?? []);
        setSelectedSlot(resume.selected_slot ?? null);
        setAppointmentId(resume.appointment_id ?? null);
        setCollectedData(resume.collected_data ?? {});
        setProgrammeCandidates(resume.programme_candidates ?? []);
        setSelectedProgrammeName(resume.programme_name ?? null);
        setAppointmentNotes(
          typeof resume.summary?.notes === "string"
            ? resume.summary.notes
            : "",
        );
        setMessages(restorePanelMessages(resume.messages));
      })
      .catch((cause: unknown) => {
        if (active) setError(formatCompanionError(cause));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [token]);

  async function handleSendMessage(e: FormEvent) {
    e.preventDefault();
    const trimmed = input.trim();
    if (
      !trimmed ||
      loading ||
      sendingMessageRef.current ||
      agentState === "submitted"
    ) {
      return;
    }

    sendingMessageRef.current = true;
    setError("");
    setLoading(true);
    const userMessage = createLocalMessage("user", trimmed);
    setMessages((prev) => [...prev, userMessage]);
    setInput("");

    try {
      const res = await sendCompanionMessage(
        {
          conversation_id: conversationId,
          message: trimmed,
        },
        token
      );
      applyResponse(res);
    } catch (err) {
      setError(formatCompanionError(err));
    } finally {
      sendingMessageRef.current = false;
      setLoading(false);
    }
  }

  function startNewRequest() {
    if (loading) return;
    skipResumeRef.current = true;
    setMessages([]);
    setConversationId(null);
    setAgentState("collecting");
    setMissingFields([]);
    setSummary(null);
    setConfirmationToken(null);
    setPreinscriptionId(null);
    setAvailableSlots([]);
    setSelectedSlot(null);
    setAppointmentId(null);
    setAppointmentNotes("");
    setCollectedData({});
    setProgrammeCandidates([]);
    setSelectedProgrammeName(null);
    setInput("");
    setEditing(false);
    setEditDraft({});
    setError("");
    setCanRefreshSummary(false);
  }

  function startEditing() {
    const initial: Record<string, string> = {};
    if (summary) {
      for (const [k, v] of Object.entries(summary)) {
        if (v !== null && v !== undefined) {
          initial[k] = String(v);
        }
      }
    }
    setEditDraft(initial);
    setEditing(true);
  }

  async function handleSaveCorrections(e: FormEvent) {
    e.preventDefault();
    if (!conversationId || loading || agentState === "submitted") return;

    setError("");
    setLoading(true);
    const updates: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(editDraft)) {
      const trimmed = v.trim();
      if (!trimmed) continue;
      if (k === "programme_id" || k === "specialite_id") {
        const parsed = Number(trimmed);
        if (!Number.isNaN(parsed) && parsed > 0) {
          updates[k] = parsed;
        }
      } else {
        updates[k] = trimmed;
      }
    }

    try {
      const res = await sendCompanionMessage(
        {
          conversation_id: conversationId,
          updates,
        },
        token
      );
      setEditing(false);
      applyResponse(res);
    } catch (err) {
      setError(formatCompanionError(err));
    } finally {
      setLoading(false);
    }
  }

  async function handleSelectProgramme(prog: ProgrammeCandidate) {
    if (loading || agentState === "submitted") return;
    setError("");
    setLoading(true);
    setSelectedProgrammeName(prog.nom);
    try {
      const res = await sendCompanionMessage(
        {
          conversation_id: conversationId,
          programme_id: prog.id,
        },
        token
      );
      applyResponse(res);
    } catch (err) {
      setError(formatCompanionError(err));
    } finally {
      setLoading(false);
    }
  }

  async function handleConfirm() {
    if (
      !conversationId ||
      !confirmationToken ||
      loading ||
      (agentState !== "awaiting_confirmation" &&
        agentState !== "appointment_awaiting_confirmation")
    ) {
      return;
    }

    setError("");
    setCanRefreshSummary(false);
    setLoading(true);
    try {
      const res = await sendCompanionMessage(
        {
          conversation_id: conversationId,
          confirm: true,
          confirmation_token: confirmationToken,
        },
        token
      );
      applyResponse(res);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        if (err.message?.toLowerCase().includes("déjà été soumise")) {
          setAgentState("submitted");
        } else {
          setCanRefreshSummary(true);
        }
      }
      setError(formatCompanionError(err));
    } finally {
      setLoading(false);
    }
  }

  async function handleRefreshSummary() {
    if (!conversationId || loading) return;
    setError("");
    setCanRefreshSummary(false);
    setLoading(true);
    try {
      const res = await sendCompanionMessage(
        {
          conversation_id: conversationId,
        },
        token
      );
      applyResponse(res);
    } catch (err) {
      setError(formatCompanionError(err));
    } finally {
      setLoading(false);
    }
  }

  async function handleListSlots() {
    if (loading) return;
    setError("");
    setLoading(true);
    try {
      const res = await sendCompanionMessage(
        {
          conversation_id: conversationId,
          list_slots: true,
        },
        token
      );
      applyResponse(res);
    } catch (err) {
      setError(formatCompanionError(err));
    } finally {
      setLoading(false);
    }
  }

  async function handleSelectSlot(slotId: number) {
    if (loading) return;
    setError("");
    setLoading(true);
    try {
      const res = await sendCompanionMessage(
        {
          conversation_id: conversationId,
          selected_slot_id: slotId,
          appointment_notes: appointmentNotes.trim() || null,
        },
        token
      );
      applyResponse(res);
    } catch (err) {
      setError(formatCompanionError(err));
    } finally {
      setLoading(false);
    }
  }

  async function handleCancelAppointment() {
    if (!conversationId || loading) return;
    setError("");
    setLoading(true);
    try {
      const res = await sendCompanionMessage(
        {
          conversation_id: conversationId,
          cancel_appointment: true,
        },
        token
      );
      applyResponse(res);
    } catch (err) {
      setError(formatCompanionError(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      {conversationId && (
        <div className="flex justify-end">
          <button
            type="button"
            onClick={startNewRequest}
            disabled={loading}
            className="rounded-lg border border-blue-200 bg-white px-3 py-2 text-sm font-medium text-blue-700 hover:bg-blue-50 disabled:opacity-50"
          >
            Nouvelle demande
          </button>
        </div>
      )}
      <div
        className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
        role="log"
        aria-label="Conversation avec l’assistant SA-76"
        aria-live="polite"
      >
        {messages.length === 0 && (
          <p className="text-sm text-slate-500">
            Démarrez votre préinscription assistée en envoyant un message à
            l&apos;agent accompagnateur.
          </p>
        )}
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex w-full ${
              msg.role === "user" ? "justify-end" : "justify-start"
            }`}
          >
            <div className="max-w-[85%] space-y-1">
              <p
                className={`px-1 text-xs font-semibold ${
                  msg.role === "user"
                    ? "text-right text-blue-700"
                    : "text-indigo-700"
                }`}
              >
                {msg.role === "user" ? "Vous" : "Assistant SA-76"}
              </p>
              <div
                className={`whitespace-pre-wrap break-words rounded-2xl px-4 py-2.5 text-sm ${
                  msg.role === "user"
                    ? "rounded-tr-sm bg-blue-700 text-white"
                    : "rounded-tl-sm border border-indigo-100 bg-indigo-50 text-slate-900"
                }`}
              >
                {msg.content}
              </div>
            </div>
          </div>
        ))}
        {loading && (
          <p className="text-xs text-slate-500">
            L&apos;agent accompagnateur analyse votre demande...
          </p>
        )}
      </div>

      {agentState === "collecting" && Object.keys(collectedData).length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm text-slate-800">
          <p className="font-medium">Informations déjà collectées :</p>
          <p className="mt-1 text-xs text-slate-600">
            {Object.entries(collectedData)
              .filter(([, v]) => v !== null && v !== undefined && String(v).trim() !== "")
              .map(([k, v]) =>
                `${FIELD_LABELS[k] || k} : ${
                  k === "programme_id" && selectedProgrammeName
                    ? selectedProgrammeName
                    : String(v)
                }`
              )
              .join(" • ")}
          </p>
        </div>
      )}

      {agentState === "collecting" && programmeCandidates.length > 0 && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 p-3 text-sm text-slate-900 space-y-2">
          <p className="font-medium">Plusieurs formations correspondent, veuillez choisir :</p>
          <div className="flex flex-wrap gap-2">
            {programmeCandidates.map((prog) => (
              <button
                key={prog.id}
                type="button"
                onClick={() => handleSelectProgramme(prog)}
                disabled={loading}
                className="rounded-lg border border-blue-300 bg-white px-3 py-1.5 text-xs font-medium text-blue-700 hover:bg-blue-100 disabled:opacity-50"
              >
                {prog.nom} ({prog.niveau})
              </button>
            ))}
          </div>
        </div>
      )}

      {agentState === "collecting" && missingFields.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          <p className="font-medium">Informations manquantes :</p>
          <p className="mt-1">
            {missingFields.map((f) => FIELD_LABELS[f] || f).join(", ")}
          </p>
        </div>
      )}

      {agentState === "awaiting_confirmation" && summary && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 p-4 space-y-3">
          <h3 className="text-base font-semibold text-slate-900">
            Récapitulatif de votre préinscription
          </h3>

          {!editing ? (
            <>
              <dl className="grid grid-cols-1 gap-2 sm:grid-cols-2 text-sm">
                {Object.entries(summary)
                  .filter(([key]) => key !== "programme_name")
                  .map(([key, value]) => (
                  <div key={key} className="rounded-lg bg-white p-2.5 border border-slate-200">
                    <dt className="text-xs font-medium text-slate-500">
                      {FIELD_LABELS[key] || key}
                    </dt>
                    <dd className="mt-0.5 font-medium text-slate-900">
                      {key === "programme_id"
                        ? summary.programme_name
                          ? String(summary.programme_name)
                          : selectedProgrammeName || "Formation sélectionnée"
                        : value !== null && value !== undefined && String(value) !== ""
                          ? String(value)
                          : "—"}
                    </dd>
                  </div>
                ))}
              </dl>
              <div className="flex flex-wrap gap-3 pt-2">
                <button
                  type="button"
                  onClick={handleConfirm}
                  disabled={loading || !confirmationToken}
                  className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                >
                  Confirmer et soumettre
                </button>
                <button
                  type="button"
                  onClick={startEditing}
                  disabled={loading}
                  className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                >
                  Corriger mes informations
                </button>
              </div>
            </>
          ) : (
            <form onSubmit={handleSaveCorrections} className="space-y-3">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {Object.keys(FIELD_LABELS).map((field) => (
                  <label key={field} className="block text-xs font-medium text-slate-700">
                    {FIELD_LABELS[field]}
                    <input
                      type="text"
                      value={editDraft[field] ?? ""}
                      onChange={(e) =>
                        setEditDraft((prev) => ({
                          ...prev,
                          [field]: e.target.value,
                        }))
                      }
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900"
                    />
                  </label>
                ))}
              </div>
              <div className="flex gap-3">
                <button
                  type="submit"
                  disabled={loading}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  Enregistrer les corrections
                </button>
                <button
                  type="button"
                  onClick={() => setEditing(false)}
                  disabled={loading}
                  className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700"
                >
                  Annuler
                </button>
              </div>
            </form>
          )}
        </div>
      )}

      {agentState === "submitted" && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900 space-y-2">
          <p className="font-semibold">Préinscription soumise avec succès</p>
          {preinscriptionId !== null && (
            <p>
              Numéro de dossier : <span className="font-mono font-semibold">#{preinscriptionId}</span>
            </p>
          )}
          <button
            type="button"
            onClick={handleListSlots}
            disabled={loading}
            className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            Prendre un rendez-vous
          </button>
        </div>
      )}

      {(agentState === "appointment_selecting" ||
        agentState === "appointment_unavailable") && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-semibold text-slate-900">
              Créneaux de rendez-vous disponibles
            </h3>
            <button
              type="button"
              onClick={handleListSlots}
              disabled={loading}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Actualiser
            </button>
          </div>
          {availableSlots.length === 0 ? (
            <p className="text-sm text-slate-600">
              Aucun créneau disponible pour le moment.
            </p>
          ) : (
            <div className="space-y-2">
              <label className="block text-xs font-medium text-slate-700">
                Notes pour le rendez-vous (optionnel)
                <input
                  type="text"
                  value={appointmentNotes}
                  onChange={(e) => setAppointmentNotes(e.target.value)}
                  placeholder="Ex: Questions sur l'équivalence"
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900"
                />
              </label>
              <ul className="space-y-2">
                {availableSlots.map((slot) => (
                  <li
                    key={slot.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white p-3 text-sm"
                  >
                    <div>
                      <p className="font-medium text-slate-900">
                        {new Date(slot.starts_at).toLocaleString("fr-FR")} —{" "}
                        {new Date(slot.ends_at).toLocaleTimeString("fr-FR", {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </p>
                      <p className="text-xs text-slate-500">
                        Lieu : {slot.location || "À préciser"}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleSelectSlot(slot.id)}
                      disabled={loading}
                      className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                    >
                      Sélectionner
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <button
            type="button"
            onClick={handleCancelAppointment}
            disabled={loading}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Annuler
          </button>
        </div>
      )}

      {agentState === "appointment_awaiting_confirmation" && selectedSlot && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 p-4 space-y-3">
          <h3 className="text-base font-semibold text-slate-900">
            Récapitulatif du rendez-vous
          </h3>
          <dl className="grid grid-cols-1 gap-2 sm:grid-cols-2 text-sm">
            <div className="rounded-lg bg-white p-2.5 border border-slate-200">
              <dt className="text-xs font-medium text-slate-500">Début</dt>
              <dd className="mt-0.5 font-medium text-slate-900">
                {new Date(selectedSlot.starts_at).toLocaleString("fr-FR")}
              </dd>
            </div>
            <div className="rounded-lg bg-white p-2.5 border border-slate-200">
              <dt className="text-xs font-medium text-slate-500">Fin</dt>
              <dd className="mt-0.5 font-medium text-slate-900">
                {new Date(selectedSlot.ends_at).toLocaleTimeString("fr-FR", {
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              </dd>
            </div>
            <div className="rounded-lg bg-white p-2.5 border border-slate-200">
              <dt className="text-xs font-medium text-slate-500">Lieu</dt>
              <dd className="mt-0.5 font-medium text-slate-900">
                {selectedSlot.location || "À préciser"}
              </dd>
            </div>
            {appointmentNotes && (
              <div className="rounded-lg bg-white p-2.5 border border-slate-200">
                <dt className="text-xs font-medium text-slate-500">Notes</dt>
                <dd className="mt-0.5 font-medium text-slate-900">
                  {appointmentNotes}
                </dd>
              </div>
            )}
          </dl>
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={handleConfirm}
              disabled={loading || !confirmationToken}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              Confirmer le rendez-vous
            </button>
            <button
              type="button"
              onClick={handleCancelAppointment}
              disabled={loading}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              Annuler
            </button>
          </div>
        </div>
      )}

      {agentState === "appointment_booked" && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          <p className="font-semibold">Rendez-vous réservé avec succès</p>
          {appointmentId !== null && (
            <p className="mt-1">
              Numéro de rendez-vous :{" "}
              <span className="font-mono font-semibold">#{appointmentId}</span>
            </p>
          )}
        </div>
      )}

      {agentState === "appointment_cancelled" && (
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-700 flex items-center justify-between">
          <span>Prise de rendez-vous annulée.</span>
          <button
            type="button"
            onClick={handleListSlots}
            disabled={loading}
            className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            Consulter les créneaux
          </button>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 flex flex-wrap items-center justify-between gap-2"
        >
          <span>{error}</span>
          {canRefreshSummary && (
            <button
              type="button"
              onClick={handleRefreshSummary}
              disabled={loading}
              className="rounded-md border border-red-300 bg-white px-2.5 py-1 text-xs font-medium text-red-700 hover:bg-red-100 disabled:opacity-50"
            >
              Réactualiser le récapitulatif
            </button>
          )}
        </div>
      )}

      <form onSubmit={handleSendMessage} className="flex gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={loading || agentState === "submitted"}
          placeholder={
            agentState === "submitted"
              ? "Préinscription déjà soumise"
              : "Écrivez votre message..."
          }
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none disabled:bg-slate-100"
        />
        <button
          type="submit"
          disabled={loading || !input.trim() || agentState === "submitted"}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          Envoyer
        </button>
      </form>
    </div>
  );
}
