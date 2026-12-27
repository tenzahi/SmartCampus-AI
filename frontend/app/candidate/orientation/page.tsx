"use client";

import { useEffect, useRef, useState } from "react";
import CandidatePage from "@/components/CandidatePage";
import { describeError, ErrorBlock } from "@/components/catalogue/CatalogueStates";
import OrientationForm, { EMPTY_PROFILE, type ProfileValues } from "@/components/orientation/OrientationForm";
import RecommendationResults from "@/components/orientation/RecommendationResults";
import { getOrientationChatProfile, requestOrientation, type OrientationPayload, type OrientationResult } from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";

export default function CandidateOrientationPage() {
  const { token } = useAuth();
  const [values, setValues] = useState<ProfileValues>(EMPTY_PROFILE);
  const [prefillNotice, setPrefillNotice] = useState<string | null>(null);
  const [result, setResult] = useState<OrientationResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const touched = useRef(false);

  // Préremplissage avec ce que l'assistant a déjà compris (données réelles du chat).
  useEffect(() => {
    if (!token) return;
    let active = true;
    getOrientationChatProfile(token)
      .then((profile) => {
        if (!active || !profile.available || touched.current) return;
        setValues((current) => ({
          ...current,
          diplome: current.diplome || profile.diplome || "",
          domaine_souhaite: current.domaine_souhaite || profile.domaine_souhaite || "",
        }));
        setPrefillNotice("Champs préremplis d'après votre conversation avec l'assistant. Vérifiez-les avant de continuer.");
      })
      .catch(() => {
        /* le préremplissage est facultatif */
      });
    return () => {
      active = false;
    };
  }, [token]);

  const submit = async () => {
    if (!token) return;
    setSubmitting(true);
    setError(null);
    const payload: OrientationPayload = Object.fromEntries(
      Object.entries(values).map(([key, value]) => [key, value.trim() || null]),
    );
    try {
      setResult(await requestOrientation(payload, token));
    } catch (err) {
      setError(describeError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <CandidatePage
      title="Orientation personnalisée"
      description="Indiquez votre diplôme, votre niveau et vos objectifs pour découvrir les formations qui vous correspondent."
    >
      <div className="space-y-8">
        <OrientationForm
          values={values}
          onChange={(next) => {
            touched.current = true;
            setValues(next);
          }}
          onSubmit={() => void submit()}
          submitting={submitting}
          prefillNotice={prefillNotice}
        />
        {error && <ErrorBlock message={error} onRetry={() => void submit()} />}
        {result && !error && <RecommendationResults result={result} />}
      </div>
    </CandidatePage>
  );
}
