import type { ChatSource } from "@/lib/api";

export type UiMessage = {
  role: string;
  content: string;
  /** Défini uniquement pour les réponses venant du backend (undefined = message local, ex. accueil). */
  sources?: ChatSource[];
  clarificationQuestions?: string[];
  degraded?: boolean;
};

export type FailedSend = { text: string; reason: string };

export type Demarche = { key: string; label: string; description: string };

/** Démarches personnelles : elles exigent un compte (connexion progressive). */
export const DEMARCHES: Demarche[] = [
  { key: "preinscription", label: "Préinscription", description: "compléter et soumettre votre dossier" },
  { key: "rendez-vous", label: "Rendez-vous", description: "réserver un créneau avec l'établissement" },
  { key: "entretien", label: "Entretien", description: "passer votre entretien et consulter votre rapport" },
];
