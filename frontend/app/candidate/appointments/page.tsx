"use client";

import { useCallback, useEffect, useState } from "react";
import { CalendarDays, MapPin, RefreshCw } from "lucide-react";
import CandidatePage from "@/components/CandidatePage";
import {
  AppointmentSlot,
  CandidateAppointment,
  bookCandidateAppointment,
  cancelCandidateAppointment,
  listAvailableAppointmentSlots,
  listCandidateAppointments,
} from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";

function formatDateTime(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Date indisponible"
    : new Intl.DateTimeFormat("fr-FR", {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: "Europe/Paris",
      }).format(date);
}

function appointmentStatus(status: CandidateAppointment["status"]) {
  switch (status) {
    case "pending":
      return "En attente de confirmation";
    case "confirmed":
      return "Confirmé";
    case "cancelled":
      return "Annulé";
  }
}

function confirmAction(message: string) {
  try {
    return window.confirm(message) !== false;
  } catch {
    return true;
  }
}

export default function CandidateAppointmentsPage() {
  const { token } = useAuth();
  const [appointments, setAppointments] = useState<CandidateAppointment[]>([]);
  const [slots, setSlots] = useState<AppointmentSlot[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionId, setActionId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [notes, setNotes] = useState("");

  const loadAppointments = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const [candidateAppointments, availableSlots] = await Promise.all([
        listCandidateAppointments(token),
        listAvailableAppointmentSlots(token),
      ]);
      setAppointments(candidateAppointments);
      setSlots(availableSlots);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de charger vos rendez-vous.",
      );
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadAppointments(), 0);
    return () => window.clearTimeout(timer);
  }, [loadAppointments]);

  async function bookSlot(slot: AppointmentSlot) {
    if (!token || actionId !== null) return;
    if (!confirmAction("Confirmer la réservation de ce créneau ?")) return;
    setActionId(slot.id);
    setError("");
    setNotice("");
    try {
      await bookCandidateAppointment(
        { slot_id: slot.id, notes: notes.trim() || null },
        token,
      );
      setNotes("");
      setNotice("Votre demande de rendez-vous a été envoyée.");
      await loadAppointments();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de réserver ce créneau.",
      );
    } finally {
      setActionId(null);
    }
  }

  async function cancelAppointment(appointment: CandidateAppointment) {
    if (!token || actionId !== null || appointment.status === "cancelled") return;
    if (!confirmAction("Voulez-vous vraiment annuler ce rendez-vous ?")) return;

    setActionId(appointment.id);
    setError("");
    setNotice("");
    try {
      await cancelCandidateAppointment(appointment.id, token);
      setNotice("Votre rendez-vous a été annulé.");
      await loadAppointments();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible d’annuler ce rendez-vous.",
      );
    } finally {
      setActionId(null);
    }
  }

  return (
    <CandidatePage
      title="Mes rendez-vous"
      description="Consultez vos rendez-vous et réservez un créneau disponible."
    >
      <div className="space-y-6">
        {error && (
          <div
            role="alert"
            className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            {error}
          </div>
        )}
        {notice && (
          <div
            role="status"
            className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
          >
            {notice}
          </div>
        )}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="mb-4 flex items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Mes rendez-vous
              </h2>
              <p className="mt-1 text-sm text-slate-500">
                Les réservations restent associées à votre compte candidat.
              </p>
            </div>
            <button
              type="button"
              onClick={() => void loadAppointments()}
              disabled={loading}
              className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw className="h-4 w-4" />
              Actualiser
            </button>
          </div>

          {loading ? (
            <p role="status" className="py-6 text-sm text-slate-500">
              Chargement de vos rendez-vous…
            </p>
          ) : appointments.length === 0 ? (
            <p className="py-6 text-sm text-slate-500">
              Vous n’avez pas encore de rendez-vous.
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {appointments.map((appointment) => (
                <li
                  key={appointment.id}
                  className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0">
                    <p className="font-medium text-slate-900">
                      {formatDateTime(appointment.starts_at)}
                    </p>
                    <p className="mt-1 text-sm text-slate-600">
                      Fin : {formatDateTime(appointment.ends_at)}
                    </p>
                    <p className="mt-1 flex items-center gap-1 text-sm text-slate-500">
                      <MapPin className="h-3.5 w-3.5" />
                      {appointment.location || "Lieu à préciser"}
                    </p>
                    <p className="mt-2 text-xs font-medium text-slate-600">
                      {appointmentStatus(appointment.status)}
                    </p>
                  </div>
                  {appointment.status !== "cancelled" && (
                    <button
                      type="button"
                      disabled={actionId !== null}
                      onClick={() => void cancelAppointment(appointment)}
                      className="min-h-10 rounded-lg border border-rose-200 px-3 py-2 text-sm font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-50"
                    >
                      {actionId === appointment.id
                        ? "Annulation…"
                        : "Annuler le rendez-vous"}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="mb-4 flex items-center gap-2">
            <CalendarDays className="h-5 w-5 text-indigo-600" />
            <h2 className="text-base font-semibold text-slate-900">
              Créneaux disponibles
            </h2>
          </div>
          <label className="mb-4 block max-w-xl text-sm font-medium text-slate-700">
            Note pour le responsable (facultative)
            <textarea
              value={notes}
              maxLength={2000}
              onChange={(event) => setNotes(event.target.value)}
              rows={2}
              className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100"
            />
          </label>

          {loading ? (
            <p role="status" className="py-4 text-sm text-slate-500">
              Chargement des créneaux…
            </p>
          ) : slots.length === 0 ? (
            <p className="py-4 text-sm text-slate-500">
              Aucun créneau n’est disponible pour le moment.
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {slots.map((slot) => (
                <li
                  key={slot.id}
                  className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div>
                    <p className="font-medium text-slate-900">
                      {formatDateTime(slot.starts_at)} —{" "}
                      {new Intl.DateTimeFormat("fr-FR", {
                        hour: "2-digit",
                        minute: "2-digit",
                        timeZone: "Europe/Paris",
                      }).format(new Date(slot.ends_at))}
                    </p>
                    <p className="mt-1 flex items-center gap-1 text-sm text-slate-500">
                      <MapPin className="h-3.5 w-3.5" />
                      {slot.location || "Lieu à préciser"}
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={actionId !== null}
                    onClick={() => void bookSlot(slot)}
                    className="min-h-10 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    {actionId === slot.id
                      ? "Réservation…"
                      : "Réserver ce créneau"}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </CandidatePage>
  );
}
