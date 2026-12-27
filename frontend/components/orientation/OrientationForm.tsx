"use client";

import type { FormEvent } from "react";
import type { OrientationPayload } from "@/lib/api";

export const EMPTY_PROFILE: Required<{ [K in keyof OrientationPayload]: string }> = {
  diplome: "",
  specialite: "",
  niveau_etudes: "",
  etablissement_origine: "",
  competences: "",
  objectifs_academiques: "",
  objectifs_professionnels: "",
  domaine_souhaite: "",
};

export type ProfileValues = typeof EMPTY_PROFILE;

const LEVELS = ["Baccalauréat", "Bac+1", "Bac+2", "Licence (Bac+3)", "Master (Bac+5)", "Autre"];

const inputClass =
  "w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200 disabled:opacity-60";

function Field({ id, label, hint, children }: { id: string; label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-semibold text-slate-700">{label}</label>
      {children}
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function hasProfileSignal(values: ProfileValues): boolean {
  return Boolean(
    values.diplome.trim() || values.specialite.trim() || values.niveau_etudes.trim() || values.competences.trim() ||
      values.objectifs_academiques.trim() || values.objectifs_professionnels.trim() || values.domaine_souhaite.trim(),
  );
}

export default function OrientationForm({
  values,
  onChange,
  onSubmit,
  submitting,
  prefillNotice,
  allowEmpty = false,
  submitLabel = "Obtenir mes recommandations",
}: {
  values: ProfileValues;
  onChange: (next: ProfileValues) => void;
  onSubmit: () => void;
  submitting: boolean;
  prefillNotice?: string | null;
  allowEmpty?: boolean;
  submitLabel?: string;
}) {
  const set = (key: keyof ProfileValues) => (event: { target: { value: string } }) =>
    onChange({ ...values, [key]: event.target.value });
  const canSubmit = (allowEmpty || hasProfileSignal(values)) && !submitting;

  const handle = (event: FormEvent) => {
    event.preventDefault();
    if (canSubmit) onSubmit();
  };

  return (
    <form onSubmit={handle} className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6" aria-label="Formulaire d'orientation">
      {prefillNotice && (
        <p role="status" className="rounded-xl bg-indigo-50 px-3 py-2 text-xs font-medium text-indigo-800">{prefillNotice}</p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="or-diplome" label="Diplôme obtenu ou préparé">
          <input id="or-diplome" className={inputClass} value={values.diplome} onChange={set("diplome")} maxLength={300} placeholder="Ex. Baccalauréat Mathématiques" />
        </Field>
        <Field id="or-specialite" label="Spécialité">
          <input id="or-specialite" className={inputClass} value={values.specialite} onChange={set("specialite")} maxLength={300} placeholder="Ex. Informatique, Sciences expérimentales" />
        </Field>
        <Field id="or-niveau" label="Niveau d'études">
          <select id="or-niveau" className={inputClass} value={values.niveau_etudes} onChange={set("niveau_etudes")}>
            <option value="">Sélectionner</option>
            {LEVELS.map((level) => <option key={level} value={level}>{level}</option>)}
          </select>
        </Field>
        <Field id="or-etab" label="Établissement d'origine">
          <input id="or-etab" className={inputClass} value={values.etablissement_origine} onChange={set("etablissement_origine")} maxLength={300} />
        </Field>
      </div>
      <Field id="or-domaine" label="Formation ou domaine souhaité">
        <input id="or-domaine" className={inputClass} value={values.domaine_souhaite} onChange={set("domaine_souhaite")} maxLength={300} placeholder="Ex. Intelligence artificielle, gestion, réseaux" />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="or-obj-ac" label="Objectifs académiques">
          <textarea id="or-obj-ac" rows={3} className={inputClass} value={values.objectifs_academiques} onChange={set("objectifs_academiques")} maxLength={1000} />
        </Field>
        <Field id="or-obj-pro" label="Objectifs professionnels">
          <textarea id="or-obj-pro" rows={3} className={inputClass} value={values.objectifs_professionnels} onChange={set("objectifs_professionnels")} maxLength={1000} />
        </Field>
      </div>
      <Field id="or-comp" label="Compétences ou expériences pertinentes" hint="Facultatif.">
        <textarea id="or-comp" rows={2} className={inputClass} value={values.competences} onChange={set("competences")} maxLength={1000} />
      </Field>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={!canSubmit}
          className="rounded-full bg-indigo-600 px-6 py-2.5 text-sm font-bold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600">
          {submitting ? "Enregistrement…" : submitLabel}
        </button>
        {!allowEmpty && !hasProfileSignal(values) && (
          <p className="text-xs text-slate-500">Renseignez au moins un champ (diplôme, niveau, objectifs ou domaine).</p>
        )}
      </div>
    </form>
  );
}
