
"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import CandidatePage from "@/components/CandidatePage";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import { useAuth } from "@/lib/AuthContext";
import { CalendarDays, ClipboardList, GraduationCap, MessageCircle, MessagesSquare, Sparkles } from "lucide-react";
import { HeroBanner, StatTile } from "@/components/ui/Showcase";
import CandidateNotificationsCard from "@/components/notifications/CandidateNotificationsCard";
import {
  ApiError,
  CandidateConversation,
  getGuestSession,
  getMyConversations,
  listCandidateAppointments,
  listEquivalenceRequests,
  listMyPreinscriptions,
} from "@/lib/api";
import { claimGuestSessionForCandidate } from "@/lib/guestSession";

type ClaimState =
  | "checking"
  | "none"
  | "needs-consent"
  | "claiming"
  | "claimed"
  | "empty"
  | "expired"
  | "error";

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Date indisponible"
    : new Intl.DateTimeFormat("fr-FR", {
        dateStyle: "medium",
      }).format(date);
}

export default function CandidateDashboardPage() {
  const { token, user } = useAuth();

  const [conversations, setConversations] =
    useState<CandidateConversation[]>([]);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState("");
  const [listOwnerToken, setListOwnerToken] = useState<string | null>(null);
  const [claimState, setClaimState] = useState<ClaimState>("checking");
  const [claimError, setClaimError] = useState("");
  const [counters, setCounters] = useState<{
    appointments: number | null;
    preinscriptions: number | null;
    equivalences: number | null;
  }>({ appointments: null, preinscriptions: null, equivalences: null });

  useEffect(() => {
    if (!token) return;
    let active = true;
    const count = (result: PromiseSettledResult<unknown>) =>
      result.status === "fulfilled" && Array.isArray(result.value) ? result.value.length : null;
    Promise.allSettled([
      listCandidateAppointments(token),
      listMyPreinscriptions(token),
      listEquivalenceRequests(token),
    ]).then(([appointments, preinscriptions, equivalences]) => {
      if (!active) return;
      setCounters({
        appointments: count(appointments),
        preinscriptions: count(preinscriptions),
        equivalences: count(equivalences),
      });
    });
    return () => {
      active = false;
    };
  }, [token]);

  useEffect(() => {
    let active = true;

    const loadData = async () => {
      if (!token) return;

      try {
        const data = await getMyConversations(token);
        if (active) setConversations(data);
      } catch (error) {
        if (active) {
          setListError(
            error instanceof Error
              ? error.message
              : "Impossible de charger vos conversations."
          );
        }
      } finally {
        if (active) {
          setListOwnerToken(token);
          setLoading(false);
        }
      }

      try {
        const claimedKey =
          user?.id === undefined
            ? null
            : `candidate_claimed_session_${user.id}`;

        const claimed = JSON.parse(
          (claimedKey && localStorage.getItem(claimedKey)) || "null"
        ) as
          | { sessionId?: string; guestToken?: string; candidateId?: number }
          | null;

        if (
          claimed?.sessionId &&
          claimed.guestToken &&
          claimed.candidateId === user?.id
        ) {
          if (active) setClaimState("claimed");
          return;
        }
      } catch {
        if (user?.id !== undefined) {
          localStorage.removeItem(
            `candidate_claimed_session_${user.id}`
          );
        }
      }

      const sessionId = localStorage.getItem("guest_session_id");
      const guestToken = localStorage.getItem("guest_token");

      if (!sessionId || !guestToken) {
        if (active) setClaimState("none");
        return;
      }

      try {
        const session = await getGuestSession(sessionId, guestToken);
        if (active) {
          setClaimState(
            session.status === "claimed" ? "claimed" : "needs-consent"
          );
        }
      } catch (error) {
        if (active) {
          setClaimState(
            error instanceof ApiError && error.status === 401
              ? "expired"
              : "error"
          );
        }
      }
    };

    void loadData();

    return () => {
      active = false;
    };
  }, [token, user?.id]);

  const currentConversations =
    listOwnerToken === token ? conversations : [];

  const currentListLoading =
    loading || listOwnerToken !== token;

  const currentListError =
    listOwnerToken === token ? listError : "";

  const claimConversation = async () => {
    if (!token || user?.id === undefined) return;

    const sessionId = localStorage.getItem("guest_session_id");
    const guestToken = localStorage.getItem("guest_token");

    if (!sessionId || !guestToken) {
      setClaimState("none");
      return;
    }

    setClaimState("claiming");
    setClaimError("");

    try {
      const result = await claimGuestSessionForCandidate(
        sessionId,
        guestToken,
        token,
        user.id,
      );

      if (result.status === "empty") {
        setClaimState("empty");
        return;
      }

      setClaimState("claimed");
    } catch (error) {
      setClaimError(
        error instanceof Error
          ? error.message
          : "Impossible de rattacher cette conversation."
      );
      setClaimState("error");
    }
  };

  const declineConversation = () => {
    localStorage.removeItem("guest_session_id");
    localStorage.removeItem("guest_token");

    if (user?.id !== undefined) {
      localStorage.removeItem(
        `candidate_claimed_session_${user.id}`
      );
    }

    setClaimState("none");
  };

  return (
    <CandidatePage
      title="Espace candidat"
      description="Retrouvez vos conversations et accédez aux services disponibles."
      showHeader={false}
    >
      <div className="space-y-7">

        {/* Bandeau d'accueil */}
        <HeroBanner
          eyebrow="Bienvenue sur SmartCampus AI"
          title="Votre assistant intelligent"
          highlight="pour la vie universitaire"
          description="Informations, pré-inscription, équivalence, rendez-vous et entretien : tout est réuni dans une seule plateforme."
          actions={
            <>
              <Link href="/candidate/chat" className="sc-btn-light rounded-full px-5 py-2.5 text-sm font-semibold">
                <MessageCircle className="h-4 w-4" aria-hidden="true" />
                Discuter avec l’assistant IA
              </Link>
              <a href="#services" className="sc-glass inline-flex items-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-white/25">
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                Découvrir les services
              </a>
            </>
          }
        />

        {/* Chiffres clés */}
        <section aria-label="Votre activité" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatTile
            tone="violet"
            icon={<MessagesSquare className="h-6 w-6" />}
            value={currentListLoading || currentListError ? "—" : currentConversations.length}
            label="Conversations"
          />
          <StatTile
            tone="blue"
            icon={<CalendarDays className="h-6 w-6" />}
            value={counters.appointments ?? "—"}
            label="Rendez-vous"
          />
          <StatTile
            tone="green"
            icon={<ClipboardList className="h-6 w-6" />}
            value={counters.preinscriptions ?? "—"}
            label="Pré-inscriptions"
          />
          <StatTile
            tone="orange"
            icon={<GraduationCap className="h-6 w-6" />}
            value={counters.equivalences ?? "—"}
            label="Équivalences"
          />
        </section>

        {/* Innovation : notifications intelligentes du candidat */}
        <CandidateNotificationsCard token={token} />

        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
          {/* Conversations récentes */}
          <section className="sc-card overflow-hidden">
            <div className="flex items-center justify-between gap-3 px-6 pb-2 pt-5">
              <h2 className="flex items-center gap-2 text-base font-semibold text-[#1c1838]">
                <MessagesSquare className="h-5 w-5 text-indigo-600" aria-hidden="true" />
                Conversations récentes
              </h2>
              <Link
                href="/candidate/conversations"
                className="inline-flex items-center gap-1 text-sm font-semibold text-indigo-600 hover:text-indigo-800"
              >
                Tout afficher →
              </Link>
            </div>

            <div className="px-6 pb-4">
              {currentListLoading ? (
                <p className="py-6 text-sm text-slate-500" role="status">
                  Chargement de votre historique…
                </p>
              ) : currentListError ? (
                <p className="py-6 text-sm text-rose-700" role="alert">
                  {currentListError}
                </p>
              ) : currentConversations.length === 0 ? (
                <div className="py-8 text-center">
                  <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-500">
                    <WorkspaceIcon name="conversations" />
                  </div>
                  <h3 className="mt-4 text-sm font-semibold text-slate-800">
                    Aucune conversation pour le moment
                  </h3>
                  <p className="mt-2 text-sm text-slate-500">
                    Vos prochaines conversations apparaîtront ici.
                  </p>
                  <Link
                    href="/candidate/chat"
                    className="mt-4 inline-flex text-sm font-semibold text-indigo-600 hover:text-indigo-800"
                  >
                    Commencer une conversation →
                  </Link>
                </div>
              ) : (
                <ul className="divide-y divide-[#f0eefb]">
                  {currentConversations.slice(0, 4).map((conversation, index) => (
                    <li
                      key={conversation.id}
                      className="flex flex-col gap-2 py-3.5 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="flex min-w-0 items-center gap-3">
                        <div
                          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${
                            ["bg-violet-50 text-violet-600", "bg-fuchsia-50 text-fuchsia-600", "bg-orange-50 text-orange-500", "bg-sky-50 text-sky-600"][index % 4]
                          }`}
                        >
                          <WorkspaceIcon name="conversations" className="h-[18px] w-[18px]" />
                        </div>
                        <div className="min-w-0">
                          <Link
                            href={`/candidate/conversations/${encodeURIComponent(conversation.id)}`}
                            className="block truncate text-sm font-semibold text-slate-800 transition hover:text-indigo-700"
                          >
                            {conversation.title || "Conversation sans titre"}
                          </Link>
                          <p className="mt-0.5 text-xs text-slate-400">Conversation enregistrée</p>
                        </div>
                      </div>
                      <time dateTime={conversation.updated_at} className="shrink-0 text-xs text-slate-500 sm:text-right">
                        {formatDate(conversation.updated_at)}
                      </time>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          {/* Carte de l'assistant */}
          <section className="sc-card relative overflow-hidden bg-gradient-to-br from-white via-white to-indigo-50 p-6">
            <div aria-hidden="true" className="pointer-events-none absolute -bottom-16 -right-16 h-56 w-56 rounded-full bg-violet-200/50 blur-3xl" />
            <div className="relative">
              <h2 className="flex items-center gap-2 text-base font-semibold text-[#1c1838]">
                <Sparkles className="h-5 w-5 text-indigo-600" aria-hidden="true" />
                Assistant IA SmartCampus
              </h2>
              <p className="mt-3 max-w-sm text-sm leading-6 text-slate-500">
                Posez vos questions et obtenez des réponses instantanées, fiables et
                personnalisées, basées sur les documents officiels.
              </p>
              <Link href="/candidate/chat" className="sc-btn-primary mt-5 rounded-full px-5 py-2.5 text-sm font-semibold">
                Ouvrir l’assistant
                <span aria-hidden="true">→</span>
              </Link>
            </div>
          </section>
        </div>

        {/* Services */}
        <section id="services" aria-label="Services" className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[
            { href: "/candidate/pre-registration", title: "Pré-inscription", text: "Déposez votre dossier en quelques étapes.", icon: "clipboard" as const, tone: "bg-emerald-50 text-emerald-600" },
            { href: "/candidate/interview", title: "QCM et entretien", text: "Évaluez vos compétences avant l’entretien.", icon: "quiz" as const, tone: "bg-violet-50 text-violet-600" },
            { href: "/candidate/appointments", title: "Rendez-vous", text: "Réservez un créneau avec un responsable.", icon: "calendar" as const, tone: "bg-sky-50 text-sky-600" },
            { href: "/candidate/equivalence", title: "Équivalence", text: "Comparez votre parcours avec nos programmes.", icon: "school" as const, tone: "bg-orange-50 text-orange-500" },
          ].map((service) => (
            <Link
              key={service.href}
              href={service.href}
              className="sc-card group p-5 transition duration-300 hover:-translate-y-0.5 hover:border-indigo-200"
            >
              <span className={`flex h-11 w-11 items-center justify-center rounded-2xl ${service.tone}`}>
                <WorkspaceIcon name={service.icon} />
              </span>
              <h3 className="mt-4 text-sm font-semibold text-[#1c1838] group-hover:text-indigo-700">{service.title}</h3>
              <p className="mt-1 text-sm leading-6 text-slate-500">{service.text}</p>
            </Link>
          ))}
        </section>

        {/* Visitor session */}
        {claimState !== "checking" && claimState !== "none" && (
          <section className="sc-card overflow-hidden">
            {claimState === "needs-consent" && (
              <div className="flex flex-col gap-5 p-6 sm:flex-row sm:items-center sm:justify-between sm:p-7">
                <div className="flex items-start gap-4">
                  <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
                    <WorkspaceIcon name="lock" />
                  </div>

                  <div>
                    <h2 className="text-sm font-semibold text-slate-900">
                      Rattacher une conversation visiteur
                    </h2>
                    <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-500">
                      Une session visiteur est disponible dans ce navigateur.
                      Avec votre accord explicite, sa conversation sera ajoutée
                      à votre historique.
                    </p>
                  </div>
                </div>

                <div className="flex shrink-0 flex-wrap gap-2">
                  <button
                    onClick={claimConversation}
                    type="button"
                    className="candidate-primary-button rounded-xl px-4 py-2.5 text-sm font-semibold focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600"
                  >
                    Je consens et je rattache
                  </button>

                  <button
                    onClick={declineConversation}
                    type="button"
                    className="candidate-secondary-button rounded-xl px-4 py-2.5 text-sm font-semibold focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600"
                  >
                    Ne pas rattacher
                  </button>
                </div>
              </div>
            )}

            {claimState === "claiming" && (
              <p role="status" className="p-6 text-sm text-slate-600">
                Rattachement en cours…
              </p>
            )}

            {claimState === "claimed" && (
              <div className="flex items-start gap-3 bg-teal-50/70 p-5 sm:p-6">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white text-teal-700 shadow-sm">
                  ✓
                </span>
                <div>
                  <h2 className="text-sm font-semibold text-teal-900">
                    Session visiteur rattachée
                  </h2>
                  <p className="mt-1 text-sm leading-6 text-teal-800">
                    Vous pouvez continuer votre échange depuis l’assistant.
                  </p>
                </div>
              </div>
            )}

            {claimState === "empty" && (
              <div className="p-6">
                <h2 className="text-sm font-semibold text-slate-900">
                  Aucune conversation à rattacher
                </h2>
                <p className="mt-1 text-sm leading-6 text-slate-600">
                  Votre session visiteur est conservée. Envoyez un premier
                  message dans le chat, puis revenez ici pour demander son
                  rattachement.
                </p>
                <Link
                  href="/"
                  className="mt-3 inline-flex text-sm font-semibold text-blue-700 hover:text-indigo-700"
                >
                  Continuer dans le chat visiteur →
                </Link>
              </div>
            )}

            {claimState === "expired" && (
              <p className="p-6 text-sm text-slate-600">
                La session visiteur enregistrée n’est plus valide.
                Elle n’a pas été rattachée.
              </p>
            )}

            {claimState === "error" && (
              <p role="alert" className="p-6 text-sm text-rose-700">
                {claimError ||
                  "Impossible de vérifier ou rattacher cette session."}
              </p>
            )}
          </section>
        )}
      </div>
    </CandidatePage>
  );
}
