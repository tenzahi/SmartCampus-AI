"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { Ban, CalendarPlus, Check, MapPin, Pencil, RefreshCw, X } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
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
      <section className="mb-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex items-center gap-2"><CalendarPlus className="h-5 w-5 text-blue-600" /><h2 className="text-base font-semibold text-slate-900">{editingSlotId === null ? "Créer un créneau" : "Modifier le créneau"}</h2></div>
        <form onSubmit={handleSaveSlot} className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <label className="text-xs font-medium text-slate-700">Début<input type="datetime-local" required value={startsAt} onChange={(event) => setStartsAt(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" /></label>
          <label className="text-xs font-medium text-slate-700">Fin<input type="datetime-local" required value={endsAt} onChange={(event) => setEndsAt(event.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" /></label>
          <label className="text-xs font-medium text-slate-700">Lieu<input value={location} onChange={(event) => setLocation(event.target.value)} placeholder="Salle ou visio" className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" /></label>
          <div className="sm:col-span-3"><button type="submit" disabled={submitting} className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">{submitting ? "Enregistrement..." : editingSlotId === null ? "Ajouter le créneau" : "Enregistrer"}</button>{editingSlotId !== null && <button type="button" onClick={() => { setEditingSlotId(null); setStartsAt(""); setEndsAt(""); setLocation(""); }} className="ml-2 rounded-lg border border-slate-300 px-4 py-2 text-sm">Annuler</button>}</div>
        </form>
      </section>
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex items-center justify-between"><h2 className="text-base font-semibold text-slate-900">Mes créneaux ({slots.length})</h2><button type="button" onClick={() => void loadData()} disabled={loading} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium"><RefreshCw className="h-3.5 w-3.5" />Actualiser</button></div>
        {loading ? <p className="text-sm text-slate-500">Chargement...</p> : slots.length === 0 ? <p className="text-sm text-slate-500">Aucun créneau.</p> : <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b text-xs uppercase text-slate-500"><th className="py-2 pr-4">Début</th><th className="py-2 pr-4">Fin</th><th className="py-2 pr-4">Lieu</th><th className="py-2 pr-4">Statut</th><th className="py-2">Actions</th></tr></thead><tbody className="divide-y divide-slate-100">{slots.map((slot) => <tr key={slot.id}><td className="py-3 pr-4">{new Date(slot.starts_at).toLocaleString("fr-FR")}</td><td className="py-3 pr-4">{new Date(slot.ends_at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}</td><td className="py-3 pr-4"><span className="inline-flex items-center gap-1"><MapPin className="h-3.5 w-3.5" />{slot.location || "À préciser"}</span></td><td className="py-3 pr-4">{slot.is_available ? "Disponible" : "Réservé / désactivé"}</td><td className="py-3"><button type="button" disabled={!slot.is_available} onClick={() => editSlot(slot)} className="mr-2 inline-flex items-center gap-1 text-xs text-blue-700 disabled:text-slate-400"><Pencil className="h-3.5 w-3.5" />Modifier</button>{slot.is_available && <button type="button" onClick={() => void disableSlot(slot)} className="inline-flex items-center gap-1 text-xs text-rose-700"><Ban className="h-3.5 w-3.5" />Désactiver</button>}</td></tr>)}</tbody></table></div>}
      </section>
      <section className="mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3"><div><h2 className="text-base font-semibold text-slate-900">Rendez-vous ({appointments.length})</h2><p className="mt-1 text-sm text-slate-500">Uniquement les rendez-vous de vos créneaux.</p></div><div className="flex flex-wrap gap-2"><select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value as ResponsableAppointment["status"] | "")} className="rounded-lg border border-slate-300 px-2 py-2 text-sm"><option value="">Tous les statuts</option><option value="pending">En attente</option><option value="confirmed">Confirmé</option><option value="cancelled">Annulé</option></select><input type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} aria-label="Date de début" className="rounded-lg border border-slate-300 px-2 py-2 text-sm" /><input type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} aria-label="Date de fin" className="rounded-lg border border-slate-300 px-2 py-2 text-sm" /></div></div>
        {appointments.length === 0 ? <p className="text-sm text-slate-500">Aucun rendez-vous pour ces critères.</p> : <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b text-xs uppercase text-slate-500"><th className="py-2 pr-4">Candidat</th><th className="py-2 pr-4">Date</th><th className="py-2 pr-4">Lieu</th><th className="py-2 pr-4">Statut</th><th className="py-2">Actions</th></tr></thead><tbody className="divide-y divide-slate-100">{appointments.map((appointment) => <tr key={appointment.id}><td className="py-3 pr-4"><div className="font-medium">{appointment.candidate_name}</div><div className="text-xs text-slate-500">{appointment.candidate_email}</div></td><td className="py-3 pr-4">{new Date(appointment.starts_at).toLocaleString("fr-FR")}</td><td className="py-3 pr-4">{appointment.location || "À préciser"}</td><td className="py-3 pr-4">{appointment.status}</td><td className="py-3">{appointment.status === "pending" && <button type="button" onClick={() => void updateAppointment(appointment, "confirm")} className="mr-2 inline-flex items-center gap-1 text-xs text-emerald-700"><Check className="h-3.5 w-3.5" />Confirmer</button>}{appointment.status !== "cancelled" && <button type="button" onClick={() => void updateAppointment(appointment, "cancel")} className="inline-flex items-center gap-1 text-xs text-rose-700"><X className="h-3.5 w-3.5" />Annuler</button>}</td></tr>)}</tbody></table></div>}
      </section>
    </ResponsablePage>
  );
}
