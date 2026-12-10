"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { Ban, CalendarPlus, Check, MapPin, Pencil, RefreshCw, X } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { SectionCard, StatusBadge } from "@/components/ui/ResponsableUI";
import { useAuth } from "@/lib/AuthContext";
import {
  AppointmentSlot,
  ResponsableAppointment,
  cancelResponsableAppointment,
  confirmResponsableAppointment,
  createAppointmentSlot,
  getResponsableAppointmentSlots,
  getResponsableAppointments,
  updateResponsableAppointmentSlot,
} from "@/lib/api";

function confirmAction(message: string) {
  try {
    return window.confirm(message) !== false;
  } catch {
    return true;
  }
}

export default function ResponsableAppointmentsPage() {
  const { token } = useAuth();
  const [slots, setSlots] = useState<AppointmentSlot[]>([]);
  const [appointments, setAppointments] = useState<ResponsableAppointment[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [startsAt, setStartsAt] = useState("");
  const [endsAt, setEndsAt] = useState("");
  const [location, setLocation] = useState("");
  const [editingSlotId, setEditingSlotId] = useState<number | null>(null);
  const [statusFilter, setStatusFilter] = useState<ResponsableAppointment["status"] | "">("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const loadData = useCallback(async () => {
    if (!token) return;
    setLoading(true); setError("");
    try {
      const [slotData, appointmentData] = await Promise.all([
        getResponsableAppointmentSlots(token),
        getResponsableAppointments(token, {
          status: statusFilter || undefined,
          date_from: dateFrom ? new Date(`${dateFrom}T00:00:00`).toISOString() : undefined,
          date_to: dateTo ? new Date(`${dateTo}T23:59:59`).toISOString() : undefined,
        }),
      ]);
      setSlots(slotData); setAppointments(appointmentData);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Impossible de charger les rendez-vous.");
    } finally { setLoading(false); }
  }, [dateFrom, dateTo, statusFilter, token]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadData(), 0);
    return () => window.clearTimeout(timer);
  }, [loadData]);

  async function handleSaveSlot(event: FormEvent) {
    event.preventDefault();
    if (!token || !startsAt || !endsAt) return;
    setSubmitting(true); setError(""); setSuccess("");
    try {
      const payload = { starts_at: new Date(startsAt).toISOString(), ends_at: new Date(endsAt).toISOString(), location: location.trim() || null };
      if (editingSlotId === null) await createAppointmentSlot(payload, token);
      else await updateResponsableAppointmentSlot(editingSlotId, payload, token);
      setSuccess(editingSlotId === null ? "Créneau créé avec succès." : "Créneau modifié avec succès.");
      setEditingSlotId(null); setStartsAt(""); setEndsAt(""); setLocation("");
      await loadData();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Impossible d'enregistrer le créneau.");
    } finally { setSubmitting(false); }
  }

  function editSlot(slot: AppointmentSlot) {
    setEditingSlotId(slot.id);
    setStartsAt(new Date(slot.starts_at).toISOString().slice(0, 16));
    setEndsAt(new Date(slot.ends_at).toISOString().slice(0, 16));
    setLocation(slot.location || "");
  }

  async function disableSlot(slot: AppointmentSlot) {
    if (!token || !slot.is_available || !confirmAction("Désactiver ce créneau ?")) return;
    try { await updateResponsableAppointmentSlot(slot.id, { is_available: false }, token); setSuccess("Créneau désactivé."); await loadData(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Impossible de désactiver le créneau."); }
  }

  async function updateAppointment(appointment: ResponsableAppointment, action: "confirm" | "cancel") {
    if (!token || !confirmAction(action === "confirm" ? "Confirmer ce rendez-vous ?" : "Annuler ce rendez-vous ?")) return;
    try {
      if (action === "confirm") await confirmResponsableAppointment(appointment.id, token);
      else await cancelResponsableAppointment(appointment.id, token);
      setSuccess(action === "confirm" ? "Rendez-vous confirmé." : "Rendez-vous annulé.");
      await loadData();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Impossible de mettre à jour le rendez-vous."); }
  }

  return (
    <ResponsablePage title="Gestion des rendez-vous et créneaux" subtitle="Créez vos disponibilités et suivez les rendez-vous de votre périmètre">
      {error && <div role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
      {success && <div role="status" className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{success}</div>}
      <div className="mb-6">
        <SectionCard
          title={editingSlotId === null ? "Créer un créneau" : "Modifier le créneau"}
          subtitle="Définissez vos plages de disponibilité"
          action={<CalendarPlus className="h-5 w-5 text-indigo-600" />}
        >
          <form onSubmit={handleSaveSlot} className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <label className="text-xs font-medium text-slate-700">
              Début
              <input type="datetime-local" required value={startsAt} onChange={(event) => setStartsAt(event.target.value)} className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20" />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Fin
              <input type="datetime-local" required value={endsAt} onChange={(event) => setEndsAt(event.target.value)} className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20" />
            </label>
            <label className="text-xs font-medium text-slate-700">
              Lieu
              <input value={location} onChange={(event) => setLocation(event.target.value)} placeholder="Salle ou visio" className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20" />
            </label>
            <div className="sm:col-span-3">
              <button type="submit" disabled={submitting} className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700 disabled:opacity-50">
                {submitting ? "Enregistrement..." : editingSlotId === null ? "Ajouter le créneau" : "Enregistrer"}
              </button>
              {editingSlotId !== null && (
                <button type="button" onClick={() => { setEditingSlotId(null); setStartsAt(""); setEndsAt(""); setLocation(""); }} className="ml-2 rounded-xl border border-slate-200 px-4 py-2 text-sm text-slate-700 transition hover:bg-slate-50">
                  Annuler
                </button>
              )}
            </div>
          </form>
        </SectionCard>
      </div>
      <SectionCard
        title={`Mes créneaux (${slots.length})`}
        action={
          <button type="button" onClick={() => void loadData()} disabled={loading} className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50">
            <RefreshCw className="h-3.5 w-3.5" />
            Actualiser
          </button>
        }
      >
        {loading ? <p className="text-sm text-slate-500">Chargement...</p> : slots.length === 0 ? <p className="text-sm text-slate-500">Aucun créneau.</p> : <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500"><th className="py-3 pr-4">Début</th><th className="py-3 pr-4">Fin</th><th className="py-3 pr-4">Lieu</th><th className="py-3 pr-4">Statut</th><th className="py-3">Actions</th></tr></thead><tbody className="divide-y divide-slate-100">{slots.map((slot) => <tr key={slot.id} className="transition-colors hover:bg-slate-50/70"><td className="py-3.5 pr-4 font-medium text-[#172033]">{new Date(slot.starts_at).toLocaleString("fr-FR")}</td><td className="py-3.5 pr-4 text-slate-700">{new Date(slot.ends_at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}</td><td className="py-3.5 pr-4 text-slate-600"><span className="inline-flex items-center gap-1"><MapPin className="h-3.5 w-3.5 text-slate-400" />{slot.location || "À préciser"}</span></td><td className="py-3.5 pr-4"><StatusBadge variant={slot.is_available ? "success" : "warning"}>{slot.is_available ? "Disponible" : "Réservé / désactivé"}</StatusBadge></td><td className="py-3.5"><button type="button" disabled={!slot.is_available} onClick={() => editSlot(slot)} className="mr-3 inline-flex items-center gap-1 text-xs font-medium text-indigo-700 hover:text-indigo-900 disabled:text-slate-400"><Pencil className="h-3.5 w-3.5" />Modifier</button>{slot.is_available && <button type="button" onClick={() => void disableSlot(slot)} className="inline-flex items-center gap-1 text-xs font-medium text-red-600 hover:text-red-800"><Ban className="h-3.5 w-3.5" />Désactiver</button>}</td></tr>)}</tbody></table></div>}
      </SectionCard>
      <div className="mt-6">
        <SectionCard
          title={`Rendez-vous (${appointments.length})`}
          subtitle="Uniquement les rendez-vous de vos créneaux."
          action={
            <div className="flex flex-wrap gap-2">
              <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value as ResponsableAppointment["status"] | "")} className="rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none">
                <option value="">Tous les statuts</option>
                <option value="pending">En attente</option>
                <option value="confirmed">Confirmé</option>
                <option value="cancelled">Annulé</option>
              </select>
              <input type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} aria-label="Date de début" className="rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none" />
              <input type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} aria-label="Date de fin" className="rounded-xl border border-slate-200 px-3 py-2 text-sm text-[#172033] focus:border-indigo-500 focus:outline-none" />
            </div>
          }
        >
          {appointments.length === 0 ? <p className="text-sm text-slate-500">Aucun rendez-vous pour ces critères.</p> : <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wider text-slate-500"><th className="py-3 pr-4">Candidat</th><th className="py-3 pr-4">Date</th><th className="py-3 pr-4">Lieu</th><th className="py-3 pr-4">Statut</th><th className="py-3">Actions</th></tr></thead><tbody className="divide-y divide-slate-100">{appointments.map((appointment) => <tr key={appointment.id} className="transition-colors hover:bg-slate-50/70"><td className="py-3.5 pr-4"><div className="font-medium text-[#172033]">{appointment.candidate_name}</div><div className="text-xs text-slate-500">{appointment.candidate_email}</div></td><td className="py-3.5 pr-4 text-slate-700">{new Date(appointment.starts_at).toLocaleString("fr-FR")}</td><td className="py-3.5 pr-4 text-slate-600">{appointment.location || "À préciser"}</td><td className="py-3.5 pr-4"><StatusBadge variant={appointment.status === "confirmed" ? "success" : appointment.status === "cancelled" ? "danger" : "warning"}>{appointment.status === "confirmed" ? "Confirmé" : appointment.status === "cancelled" ? "Annulé" : "En attente"}</StatusBadge></td><td className="py-3.5">{appointment.status === "pending" && <button type="button" onClick={() => void updateAppointment(appointment, "confirm")} className="mr-3 inline-flex items-center gap-1 text-xs font-medium text-emerald-700 hover:text-emerald-900"><Check className="h-3.5 w-3.5" />Confirmer</button>}{appointment.status !== "cancelled" && <button type="button" onClick={() => void updateAppointment(appointment, "cancel")} className="inline-flex items-center gap-1 text-xs font-medium text-red-600 hover:text-red-800"><X className="h-3.5 w-3.5" />Annuler</button>}</td></tr>)}</tbody></table></div>}
        </SectionCard>
      </div>
    </ResponsablePage>
  );
}
