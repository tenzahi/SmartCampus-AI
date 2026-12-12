"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  createPreinscription,
  Formation,
  listFormations,
  listMyPreinscriptions,
  listSpecialites,
  Preinscription,
  PreinscriptionPayload,
  Specialite,
  submitPreinscription,
  updatePreinscription,
} from "@/lib/api";

type FormState = Omit<PreinscriptionPayload, "programme_id"> & {
  programme_id: number | "";
};

const emptyForm: FormState = {
  programme_id: "",
  specialite_id: null,
  academic_year: "2026-2027",
  first_name: "",
  last_name: "",
  email: "",
  phone: "",
  nationality: "",
  education_level: "",
  origin_institution: "",
  motivation: "",
};

const requiredFields: Array<[keyof FormState, string]> = [
  ["first_name", "le prénom"],
  ["last_name", "le nom"],
  ["email", "l’adresse e-mail"],
  ["phone", "le téléphone"],
  ["nationality", "la nationalité"],
  ["education_level", "le niveau d’étude"],
  ["origin_institution", "l’établissement d’origine"],
];

function fromPreinscription(preinscription: Preinscription): FormState {
  return {
    programme_id: preinscription.programme_id,
    specialite_id: preinscription.specialite_id,
    academic_year: preinscription.academic_year,
    first_name: preinscription.first_name ?? "",
    last_name: preinscription.last_name ?? "",
    email: preinscription.email ?? "",
    phone: preinscription.phone ?? "",
    nationality: preinscription.nationality ?? "",
    education_level: preinscription.education_level ?? "",
    origin_institution: preinscription.origin_institution ?? "",
    motivation: preinscription.motivation ?? "",
  };
}

function apiErrorMessage(cause: unknown, fallback: string) {
  if (cause instanceof ApiError && cause.message) return cause.message;
  return cause instanceof Error ? cause.message : fallback;
}

function statusLabel(status: Preinscription["status"]) {
  return {
    draft: "Brouillon",
    submitted: "Soumise",
    under_review: "En cours d’examen",
    accepted: "Acceptée",
    rejected: "Refusée",
  }[status];
}

export default function PreinscriptionForm({ token }: { token: string | null }) {
  const [formations, setFormations] = useState<Formation[]>([]);
  const [specialites, setSpecialites] = useState<Specialite[]>([]);
  const [preinscriptions, setPreinscriptions] = useState<Preinscription[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [form, setForm] = useState<FormState>(emptyForm);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [showSummary, setShowSummary] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const selectedPreinscription = useMemo(
    () => preinscriptions.find((item) => item.id === selectedId) ?? null,
    [preinscriptions, selectedId],
  );
  const selectedFormation = formations.find(
    (formation) => formation.id === form.programme_id,
  );
  const selectedSpecialite = specialites.find(
    (specialite) => specialite.id === form.specialite_id,
  );

  useEffect(() => {
    if (!token) return;
    let active = true;
    Promise.all([listFormations(token), listMyPreinscriptions(token)])
      .then(([formationData, preinscriptionData]) => {
        if (!active) return;
        setFormations(formationData);
        setPreinscriptions(preinscriptionData);
        const current = preinscriptionData.find((item) => item.status === "draft") ?? preinscriptionData[0];
        if (current) {
          setSelectedId(current.id);
          setForm(fromPreinscription(current));
        }
      })
      .catch((cause) => {
        if (active) setError(apiErrorMessage(cause, "Impossible de charger le formulaire."));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token]);

  useEffect(() => {
    if (!token || typeof form.programme_id !== "number") {
      return;
    }
    let active = true;
    listSpecialites(form.programme_id, token)
      .then((data) => {
        if (active) setSpecialites(data);
      })
      .catch(() => {
        if (active) setSpecialites([]);
      });
    return () => {
      active = false;
    };
  }, [form.programme_id, token]);

  function updateField<K extends keyof FormState>(field: K, value: FormState[K]) {
    if (field === "programme_id") setSpecialites([]);
    setForm((current) => ({ ...current, [field]: value }));
    setNotice("");
    setError("");
  }

  function selectDraft(id: number) {
    const draft = preinscriptions.find((item) => item.id === id);
    if (!draft || draft.status !== "draft") return;
    setSelectedId(draft.id);
    setForm(fromPreinscription(draft));
    setShowSummary(false);
    setNotice("");
  }

  function payload(): PreinscriptionPayload {
    return {
      programme_id: Number(form.programme_id),
      specialite_id: form.specialite_id || null,
      academic_year: form.academic_year,
      first_name: form.first_name || null,
      last_name: form.last_name || null,
      email: form.email || null,
      phone: form.phone || null,
      nationality: form.nationality || null,
      education_level: form.education_level || null,
      origin_institution: form.origin_institution || null,
      motivation: form.motivation || null,
    };
  }

  function missingRequiredFields() {
    return requiredFields
      .filter(([field]) => !String(form[field] ?? "").trim())
      .map(([, label]) => label);
  }

  async function saveDraft() {
    if (!token || typeof form.programme_id !== "number") {
      setError("Sélectionnez une formation avant d’enregistrer le brouillon.");
      return null;
    }
    setSaving(true);
    setError("");
    try {
      const saved = selectedId
        ? await updatePreinscription(selectedId, payload(), token)
        : await createPreinscription(payload(), token);
      setSelectedId(saved.id);
      setPreinscriptions((current) => {
        const exists = current.some((item) => item.id === saved.id);
        return exists ? current.map((item) => (item.id === saved.id ? saved : item)) : [saved, ...current];
      });
      setForm(fromPreinscription(saved));
      setNotice("Brouillon enregistré. Vous pourrez le reprendre plus tard.");
      return saved;
    } catch (cause) {
      setError(apiErrorMessage(cause, "Impossible d’enregistrer le brouillon."));
      return null;
    } finally {
      setSaving(false);
    }
  }

  function prepareSubmit(event: FormEvent) {
    event.preventDefault();
    const missing = missingRequiredFields();
    if (typeof form.programme_id !== "number") {
      setError("Sélectionnez une formation avant la soumission.");
      return;
    }
    if (!form.academic_year.trim()) {
      setError("L’année académique est obligatoire.");
      return;
    }
    if (missing.length > 0) {
      setError(`Informations obligatoires manquantes : ${missing.join(", ")}.`);
      return;
    }
    setError("");
    setShowSummary(true);
  }

  async function confirmSubmit() {
    if (!token) return;
    const draft = await saveDraft();
    if (!draft) return;
    setSaving(true);
    try {
      const submitted = await submitPreinscription(draft.id, token);
      setPreinscriptions((current) => current.map((item) => (item.id === submitted.id ? submitted : item)));
      setForm(fromPreinscription(submitted));
      setShowSummary(false);
      setNotice("Votre demande a été soumise. Vous pouvez suivre son statut ici.");
    } catch (cause) {
      setError(apiErrorMessage(cause, "Impossible de soumettre la demande."));
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <p className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500">Chargement de votre préinscription…</p>;

  const locked = selectedPreinscription?.status !== undefined && selectedPreinscription.status !== "draft";

  return (
    <div className="space-y-5">
      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
      {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{notice}</div>}

      {preinscriptions.length > 0 && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <label className="block text-sm font-medium text-slate-800" htmlFor="preinscription-select">Mes demandes</label>
          <select id="preinscription-select" value={selectedId ?? ""} onChange={(event) => selectDraft(Number(event.target.value))} className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm md:max-w-xl">
            {preinscriptions.map((item) => <option key={item.id} value={item.id}>Dossier #{item.id} · {statusLabel(item.status)} · {item.academic_year}</option>)}
          </select>
          {locked && <p className="mt-2 text-xs text-slate-500">Cette demande n’est plus modifiable après sa soumission.</p>}
        </section>
      )}

      <form onSubmit={prepareSubmit} className="space-y-5">
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold text-slate-900">Formation souhaitée</h2>
          <p className="mt-1 text-sm text-slate-500">Les champs marqués d’un astérisque sont nécessaires pour identifier le dossier.</p>
          <div className="mt-4 grid gap-4 md:grid-cols-3">
            <label className="text-sm font-medium text-slate-700">Formation *<select required disabled={locked} value={form.programme_id} onChange={(event) => updateField("programme_id", event.target.value ? Number(event.target.value) : "")} className="mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 font-normal"><option value="">Sélectionner</option>{formations.map((formation) => <option key={formation.id} value={formation.id}>{formation.nom} · {formation.niveau}</option>)}</select></label>
            <label className="text-sm font-medium text-slate-700">Spécialité<select disabled={locked || typeof form.programme_id !== "number"} value={form.specialite_id ?? ""} onChange={(event) => updateField("specialite_id", event.target.value ? Number(event.target.value) : null)} className="mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 font-normal"><option value="">Aucune spécialité</option>{specialites.map((specialite) => <option key={specialite.id} value={specialite.id}>{specialite.nom} ({specialite.code})</option>)}</select></label>
            <label className="text-sm font-medium text-slate-700">Année académique *<input required disabled={locked} value={form.academic_year} onChange={(event) => updateField("academic_year", event.target.value)} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal" /></label>
          </div>
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold text-slate-900">Informations personnelles</h2>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {(["first_name", "last_name", "email", "phone", "nationality", "education_level", "origin_institution"] as const).map((field) => <label key={field} className="text-sm font-medium text-slate-700">{{ first_name: "Prénom", last_name: "Nom", email: "Adresse e-mail", phone: "Téléphone", nationality: "Nationalité", education_level: "Niveau d’étude", origin_institution: "Établissement d’origine" }[field]}<input type={field === "email" ? "email" : "text"} disabled={locked} value={String(form[field] ?? "")} onChange={(event) => updateField(field, event.target.value)} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal" /></label>)}
          </div>
          <label className="mt-4 block text-sm font-medium text-slate-700">Motivation<textarea disabled={locked} value={form.motivation ?? ""} onChange={(event) => updateField("motivation", event.target.value)} rows={5} className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal" /></label>
        </section>

        {!locked && <div className="flex flex-wrap justify-end gap-3"><button type="button" disabled={saving} onClick={() => void saveDraft()} className="rounded-xl border border-slate-300 bg-white px-5 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50">{saving ? "Enregistrement…" : "Enregistrer le brouillon"}</button><button type="submit" disabled={saving} className="rounded-xl bg-blue-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50">Vérifier avant soumission</button></div>}
      </form>

      {showSummary && !locked && <section className="rounded-2xl border border-blue-200 bg-blue-50 p-5 shadow-sm"><h2 className="text-lg font-semibold text-slate-900">Récapitulatif avant soumission</h2><dl className="mt-4 grid gap-3 text-sm md:grid-cols-2"><div><dt className="text-slate-500">Formation</dt><dd className="font-medium text-slate-900">{selectedFormation?.nom ?? "—"}</dd></div><div><dt className="text-slate-500">Spécialité</dt><dd className="font-medium text-slate-900">{selectedSpecialite?.nom ?? "Aucune"}</dd></div><div><dt className="text-slate-500">Candidat</dt><dd className="font-medium text-slate-900">{form.first_name} {form.last_name}</dd></div><div><dt className="text-slate-500">Contact</dt><dd className="font-medium text-slate-900">{form.email} · {form.phone}</dd></div></dl><div className="mt-4 flex justify-end gap-3"><button type="button" onClick={() => setShowSummary(false)} className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700">Modifier</button><button type="button" disabled={saving} onClick={() => void confirmSubmit()} className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">{saving ? "Soumission…" : "Confirmer la soumission"}</button></div></section>}
    </div>
  );
}
