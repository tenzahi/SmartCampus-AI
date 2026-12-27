"use client";

import { useCallback, useEffect, useState } from "react";
import CandidatePage from "@/components/CandidatePage";
import OrientationForm, { EMPTY_PROFILE, type ProfileValues } from "@/components/orientation/OrientationForm";
import { describeError, ErrorBlock, LoadingBlock } from "@/components/catalogue/CatalogueStates";
import { getCandidateOrientationProfile, saveCandidateOrientationProfile } from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";

export default function CandidateProfilePage() {
  const { user, token } = useAuth();
  const [values, setValues] = useState<ProfileValues>(EMPTY_PROFILE);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const profile = await getCandidateOrientationProfile(token);
      setValues(Object.fromEntries(Object.entries(profile).map(([key, value]) => [key, value || ""])) as ProfileValues);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const save = async () => {
    if (!token) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const saved = await saveCandidateOrientationProfile(
        Object.fromEntries(Object.entries(values).map(([key, value]) => [key, value.trim() || null])),
        token,
      );
      setValues(Object.fromEntries(Object.entries(saved).map(([key, value]) => [key, value || ""])) as ProfileValues);
      setNotice("Votre profil d’orientation a été enregistré.");
    } catch (err) {
      setError(describeError(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <CandidatePage title="Mon profil" description="Gérez les informations utilisées pour personnaliser votre orientation.">
      <div className="space-y-6">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
          <h2 className="text-base font-semibold text-slate-900">Informations personnelles</h2>
          <dl className="mt-5 grid gap-5 sm:grid-cols-2">
            <div><dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Nom complet</dt><dd className="mt-1 break-words text-sm text-slate-900">{user?.full_name || "Non renseigné"}</dd></div>
            <div><dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">Adresse courriel</dt><dd className="mt-1 break-all text-sm text-slate-900">{user?.email || "Non renseignée"}</dd></div>
          </dl>
        </section>
        <section className="space-y-4" aria-labelledby="orientation-profile-title">
          <div><h2 id="orientation-profile-title" className="text-lg font-bold text-slate-900">Profil d’orientation</h2><p className="mt-1 text-sm text-slate-600">Ces données sont privées à votre compte et réutilisées pour vos recommandations.</p></div>
          {error && <ErrorBlock message={error} onRetry={() => void load()} />}
          {loading ? <LoadingBlock label="Chargement de votre profil…" /> : (
            <>
              {notice && <p role="status" className="rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</p>}
              <OrientationForm values={values} onChange={(next) => { setValues(next); setNotice(null); }} onSubmit={() => void save()} submitting={saving} allowEmpty submitLabel="Enregistrer mon profil" />
            </>
          )}
        </section>
      </div>
    </CandidatePage>
  );
}
