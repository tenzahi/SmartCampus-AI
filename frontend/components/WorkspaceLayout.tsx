"use client";

import Link from "next/link";
import { Suspense, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { CornerDownLeft, Search } from "lucide-react";
import { useAuth } from "@/lib/AuthContext";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import type { WorkspaceIconName } from "@/components/WorkspaceIcon";
import NotificationBell from "@/components/notifications/NotificationBell";

type WorkspaceRole = "candidate" | "responsable_nau" | "admin";

type NavigationItem = {
  label: string;
  href: string;
  icon: WorkspaceIconName;
  /** Mots-clés en plus pour la recherche (Ctrl + K). */
  keywords?: string;
};

type WorkspaceConfig = {
  label: string;
  tagline: string;
  navigationLabel: string;
  dashboardHref: string;
  items: NavigationItem[];
};

const workspaces: Record<WorkspaceRole, WorkspaceConfig> = {
  candidate: {
    label: "Espace candidat",
    tagline: "Assistant intelligent du campus",
    navigationLabel: "Navigation candidat",
    dashboardHref: "/candidate/dashboard",
    items: [
      { label: "Vue d’ensemble", href: "/candidate/dashboard", icon: "overview", keywords: "accueil tableau de bord" },
      { label: "Assistant IA", href: "/candidate/chat", icon: "assistant", keywords: "chat question orientation" },
      { label: "Conversations", href: "/candidate/conversations", icon: "conversations", keywords: "historique messages" },
      { label: "Formations", href: "/candidate/formations", icon: "book", keywords: "catalogue programmes prerequis admission" },
      { label: "Tarifs", href: "/candidate/tarifs", icon: "tag", keywords: "frais scolarite paiement prix" },
      { label: "Orientation", href: "/candidate/orientation", icon: "school", keywords: "recommandation diplome objectifs profil" },
      { label: "Pré-inscription", href: "/candidate/pre-registration", icon: "clipboard", keywords: "inscription dossier" },
      { label: "QCM et entretien", href: "/candidate/interview", icon: "quiz", keywords: "qcm entretien test evaluation" },
      { label: "Rapport d’entretien", href: "/candidate/interview/reports", icon: "check", keywords: "rapport resultat evaluation entretien" },
      { label: "Rendez-vous", href: "/candidate/appointments", icon: "calendar", keywords: "creneau rdv" },
      { label: "Équivalence", href: "/candidate/equivalence", icon: "school", keywords: "equivalence diplome releve" },
      { label: "Profil", href: "/candidate/profile", icon: "profile", keywords: "compte informations" },
    ],
  },

  responsable_nau: {
    label: "Espace Responsable NAU",
    tagline: "Pilotage des admissions",
    navigationLabel: "Navigation Responsable NAU",
    dashboardHref: "/responsable/dashboard",
    items: [
      { label: "Vue d’ensemble", href: "/responsable/dashboard", icon: "overview", keywords: "accueil tableau de bord" },
      { label: "Candidats", href: "/responsable/candidates", icon: "users", keywords: "preinscriptions dossiers" },
      { label: "Équivalences", href: "/responsable/equivalence", icon: "school", keywords: "equivalence rapport" },
      { label: "Rendez-vous", href: "/responsable/appointments", icon: "calendar", keywords: "creneaux" },
      { label: "Entretiens", href: "/responsable/interviews", icon: "video", keywords: "questions criteres" },
      { label: "Évaluations", href: "/responsable/evaluations", icon: "check", keywords: "evaluation entretien rapport" },
      { label: "Résultats", href: "/responsable/results", icon: "chart", keywords: "statistiques" },
      { label: "Formations", href: "/responsable/formations", icon: "book", keywords: "catalogue" },
      { label: "Documents", href: "/responsable/documents", icon: "file", keywords: "documents officiels fichiers indexation" },
      { label: "Spécialités", href: "/responsable/specialites", icon: "layers", keywords: "catalogue" },
      { label: "Programmes", href: "/responsable/programmes", icon: "clipboard", keywords: "catalogue matieres" },
      { label: "Tarifs", href: "/responsable/tarifs", icon: "tag", keywords: "frais prix" },
      { label: "Conditions", href: "/responsable/conditions", icon: "file", keywords: "admission" },
      { label: "Statistiques feedbacks", href: "/responsable/feedback-analytics", icon: "chart", keywords: "statistiques feedbacks notes motifs" },
      { label: "Analyses feedbacks", href: "/responsable/feedback-analyses", icon: "layers", keywords: "analyses feedbacks gemma runs" },
    ],
  },

  admin: {
    label: "Administration",
    tagline: "Configuration de la plateforme",
    navigationLabel: "Navigation administrateur",
    dashboardHref: "/admin/dashboard",
    items: [
      { label: "Vue d’ensemble", href: "/admin/dashboard", icon: "overview", keywords: "accueil tableau de bord" },
      { label: "Utilisateurs", href: "/admin/users", icon: "users", keywords: "comptes" },
      { label: "Rôles", href: "/admin/roles", icon: "shield", keywords: "droits acces" },
      { label: "Outils de l’agent", href: "/admin/agent-tools", icon: "assistant", keywords: "agent ia chatbot assistant outils journal" },
      { label: "Paramètres", href: "/admin/settings", icon: "settings", keywords: "configuration" },
      { label: "Journal d’activité", href: "/admin/activity", icon: "activity", keywords: "audit logs" },
      { label: "Statistiques feedbacks", href: "/admin/feedback-analytics", icon: "chart", keywords: "statistiques feedbacks notes motifs" },
      { label: "Analyses feedbacks", href: "/admin/feedback-analyses", icon: "layers", keywords: "analyses feedbacks gemma runs" },
    ],
  },
};

function isCurrentPath(pathname: string, href: string) {
  return pathname === href || pathname.startsWith(`${href}/`);
}

function normalize(value: string) {
  return value
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase();
}

/* -------------------------------------------------------------------------
   Barre flottante : liens + pastille lumineuse qui glisse vers la page active.
   La pastille se souvient de la page précédente (sessionStorage) pour glisser
   aussi quand la page entière est recréée.
   ------------------------------------------------------------------------- */
function RailNavigation({
  role,
  items,
  pathname,
  onNavigate,
}: {
  role: WorkspaceRole;
  items: NavigationItem[];
  pathname: string;
  onNavigate?: () => void;
}) {
  const pillRef = useRef<HTMLSpanElement>(null);
  const activeIndex = items.findIndex((item) => isCurrentPath(pathname, item.href));

  useLayoutEffect(() => {
    const pill = pillRef.current;
    if (!pill || activeIndex < 0) return;

    const key = `sc-rail-${role}`;
    let previous = -1;
    try {
      previous = Number(window.sessionStorage.getItem(key) ?? -1);
      window.sessionStorage.setItem(key, String(activeIndex));
    } catch {
      // stockage indisponible : la pastille apparaît simplement à sa place
    }

    if (previous >= 0 && previous < items.length && previous !== activeIndex) {
      pill.style.transition = "none";
      pill.style.setProperty("--i", String(previous));
      void pill.getBoundingClientRect();
      pill.style.transition = "";
      pill.style.setProperty("--i", String(activeIndex));
    }
  }, [activeIndex, items.length, role]);

  return (
    <nav aria-label="Navigation de l’espace">
      <div className="relative">
        <span
          ref={pillRef}
          aria-hidden="true"
          className="sc-rail-pill"
          style={{ "--i": Math.max(activeIndex, 0), opacity: activeIndex < 0 ? 0 : 1 } as React.CSSProperties}
        />
        <ul className="space-y-1.5">
          {items.map((item) => {
            const active = isCurrentPath(pathname, item.href);
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  onClick={onNavigate}
                  className="sc-rail-link"
                >
                  <span className="flex w-12 shrink-0 justify-center">
                    <WorkspaceIcon name={item.icon} className="h-[19px] w-[19px]" />
                  </span>
                  <span className="sc-rail-label truncate pr-3 text-sm font-medium">{item.label}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </div>
    </nav>
  );
}

function Rail({
  role,
  pathname,
  mobile = false,
  onClose,
}: {
  role: WorkspaceRole;
  pathname: string;
  mobile?: boolean;
  onClose?: () => void;
}) {
  const workspace = workspaces[role];

  return (
    <div className="flex max-h-full min-h-0 w-full flex-col py-2">
      <div className="flex items-center justify-between gap-2 px-[14px] pb-4">
        <Link
          href={workspace.dashboardHref}
          onClick={onClose}
          className="flex min-w-0 items-center rounded-2xl focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-300"
        >
          <span className="sc-rail-logo flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl text-white">
            <WorkspaceIcon name="school" className="h-[22px] w-[22px]" />
          </span>
          <span className="sc-rail-label min-w-0 pl-3">
            <span className="block truncate text-[15px] font-semibold tracking-tight text-white">SmartCampus AI</span>
            <span className="mt-0.5 block truncate text-[11px] text-violet-200/70">{workspace.tagline}</span>
          </span>
        </Link>

        {mobile && (
          <button
            type="button"
            aria-label="Fermer la navigation"
            onClick={onClose}
            className="rounded-xl p-2 text-violet-100/80 hover:bg-white/10 hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-300"
          >
            <WorkspaceIcon name="close" />
          </button>
        )}
      </div>

      <div className="sc-rail-divider mx-[14px] mb-3" aria-hidden="true" />

      <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden px-[14px] pb-1 [scrollbar-width:none]">
        <RailNavigation role={role} items={workspace.items} pathname={pathname} onNavigate={onClose} />
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------
   Palette de recherche (Ctrl + K) : une fenêtre au centre de l'écran
   ------------------------------------------------------------------------- */
function CommandPalette({ items, onClose }: { items: NavigationItem[]; onClose: () => void }) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);

  const results = useMemo(() => {
    const q = normalize(query.trim());
    if (!q) return items;
    return items.filter((item) => normalize(`${item.label} ${item.keywords ?? ""}`).includes(q));
  }, [items, query]);

  const current = Math.min(active, Math.max(results.length - 1, 0));

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  function go(href: string) {
    onClose();
    router.push(href);
  }

  function move(step: number) {
    if (!results.length) return;
    setActive((current + step + results.length) % results.length);
  }

  return (
    <div className="fixed inset-0 z-[70] flex items-start justify-center px-4 pt-[12vh]">
      <button
        type="button"
        aria-label="Fermer la recherche"
        tabIndex={-1}
        onClick={onClose}
        className="sc-palette-backdrop absolute inset-0 h-full w-full"
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Recherche rapide"
        className="sc-palette relative w-full max-w-xl overflow-hidden rounded-[28px]"
      >
        <div className="flex items-center gap-3 border-b border-[#ece9fb] px-5">
          <Search aria-hidden="true" className="h-5 w-5 shrink-0 text-indigo-500" />
          <input
            ref={inputRef}
            type="search"
            role="combobox"
            aria-expanded="true"
            aria-controls="sc-palette-results"
            aria-activedescendant={results[current] ? `sc-palette-${current}` : undefined}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setActive(0);
            }}
            onKeyDown={(event) => {
              if (event.key === "ArrowDown") {
                event.preventDefault();
                move(1);
              }
              if (event.key === "ArrowUp") {
                event.preventDefault();
                move(-1);
              }
              if (event.key === "Enter" && results[current]) go(results[current].href);
              if (event.key === "Escape") onClose();
            }}
            aria-label="Rechercher une page"
            placeholder="Où voulez-vous aller ?"
            className="h-16 w-full bg-transparent text-base text-slate-800 outline-none placeholder:text-slate-400"
          />
          <kbd className="hidden shrink-0 rounded-lg border border-[#e3defb] bg-[#f8f7ff] px-2 py-1 text-[11px] font-medium text-slate-500 sm:block">
            Échap
          </kbd>
        </div>

        <ul id="sc-palette-results" role="listbox" aria-label="Pages" className="max-h-[52vh] overflow-y-auto p-2">
          {results.length === 0 ? (
            <li className="px-4 py-6 text-center text-sm text-slate-500">
              Aucune page ne correspond. Essayez « rendez-vous » ou « assistant ».
            </li>
          ) : (
            results.map((item, index) => {
              const selected = index === current;
              return (
                <li
                  key={item.href}
                  id={`sc-palette-${index}`}
                  role="option"
                  aria-selected={selected}
                  onMouseEnter={() => setActive(index)}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => go(item.href)}
                  className={`flex cursor-pointer items-center gap-3 rounded-2xl px-3 py-2.5 text-sm transition-colors ${
                    selected ? "bg-indigo-50 text-indigo-800" : "text-slate-700"
                  }`}
                >
                  <span
                    className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition-colors ${
                      selected ? "sc-rail-logo text-white" : "bg-[#f4f2ff] text-indigo-600"
                    }`}
                  >
                    <WorkspaceIcon name={item.icon} className="h-4 w-4" />
                  </span>
                  <span className="flex-1 font-medium">{item.label}</span>
                  {selected && <CornerDownLeft aria-hidden="true" className="h-4 w-4 text-indigo-400" />}
                </li>
              );
            })
          )}
        </ul>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------
   Mise en page de l'espace : barre flottante + île en haut + fond aurora
   ------------------------------------------------------------------------- */
function WorkspaceLayoutContent({
  role,
  children,
}: {
  role: WorkspaceRole;
  children: React.ReactNode;
}) {
  const { user, token, logout } = useAuth();
  const pathname = usePathname() ?? "";
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const searchButtonRef = useRef<HTMLButtonElement>(null);

  const workspace = workspaces[role];
  const currentItem = workspace.items.find((item) => isCurrentPath(pathname, item.href));

  const displayName = user?.full_name?.trim() || user?.email || workspace.label;
  const initials = displayName.slice(0, 2).toLocaleUpperCase();

  useEffect(() => {
    function onScroll() {
      setScrolled(window.scrollY > 24);
    }
    function onKeyDown(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen(true);
      }
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  function closePalette() {
    setPaletteOpen(false);
    searchButtonRef.current?.focus();
  }

  return (
    <div className="sc-shell relative isolate min-h-screen text-[#1c1838] lg:pl-[108px]">
      {/* Fond aurora (décor) */}
      <div className="sc-aurora" aria-hidden="true">
        <span className="sc-aurora-a" />
        <span className="sc-aurora-b" />
        <span className="sc-aurora-c" />
      </div>

      {/* Barre flottante (ordinateur) : icônes, s'élargit au survol */}
      <aside
        aria-label={workspace.navigationLabel}
        className="sc-rail fixed left-4 top-4 z-40 hidden max-h-[calc(100vh-2rem)] lg:flex"
      >
        <Rail role={role} pathname={pathname} />
      </aside>

      <div className="relative z-10 min-w-0 px-3 sm:px-5 lg:pl-0 lg:pr-8">
        {/* Voile doux en haut : le contenu s'efface sous l'île quand on fait défiler */}
        <div className="sc-topfade" data-visible={scrolled} aria-hidden="true" />

        {/* Île flottante en haut */}
        <header className="sticky top-3 z-30 lg:top-4">
          <div data-scrolled={scrolled} className="sc-island mx-auto flex items-center gap-2 px-2 sm:gap-3 sm:pl-3">
            <button
              type="button"
              aria-label="Ouvrir la navigation"
              aria-expanded={mobileOpen}
              aria-controls="workspace-mobile-navigation"
              onClick={() => setMobileOpen(true)}
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-slate-600 hover:bg-indigo-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600 lg:hidden"
            >
              <WorkspaceIcon name="menu" />
            </button>

            {/* Page actuelle */}
            <div className="flex min-w-0 flex-1 items-center gap-3">
              <span className="sc-rail-logo hidden h-10 w-10 shrink-0 items-center justify-center rounded-full text-white sm:flex">
                <WorkspaceIcon name={currentItem?.icon ?? "overview"} className="h-[18px] w-[18px]" />
              </span>
              <span className="min-w-0">
                <span className="block truncate text-[15px] font-semibold leading-tight text-[#1c1838]">
                  {currentItem?.label ?? "Mon espace"}
                </span>
                <span className="sc-island-sub block truncate text-xs text-slate-500">{workspace.label}</span>
              </span>
            </div>

            {/* Recherche */}
            <button
              ref={searchButtonRef}
              type="button"
              onClick={() => setPaletteOpen(true)}
              aria-label="Rechercher une page (Ctrl + K)"
              aria-haspopup="dialog"
              className="sc-search-trigger flex h-10 shrink-0 items-center gap-2.5 rounded-full px-3 text-sm text-slate-500 transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600 md:w-64 md:px-4"
            >
              <Search aria-hidden="true" className="h-4 w-4 text-indigo-500" />
              <span className="hidden flex-1 text-left md:inline">Rechercher…</span>
              <kbd className="hidden rounded-md bg-white px-1.5 py-0.5 text-[10px] font-semibold text-indigo-600 shadow-sm md:inline">
                Ctrl K
              </kbd>
            </button>

            {/* Innovation : notifications intelligentes (candidat seulement) */}
            {role === "candidate" && <NotificationBell token={token} />}

            {/* Profil et déconnexion */}
            <span
              title={displayName}
              className="sc-avatar hidden h-10 w-10 shrink-0 items-center justify-center rounded-full text-[12px] font-semibold text-white sm:flex"
            >
              {initials}
            </span>

            <button
              type="button"
              onClick={() => void logout()}
              aria-label="Déconnexion"
              title="Déconnexion"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-slate-500 transition hover:bg-rose-50 hover:text-rose-600 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600"
            >
              <WorkspaceIcon name="logout" className="h-[18px] w-[18px]" />
            </button>
          </div>
        </header>

        {/* Contenu de la page */}
        <main className="mx-auto w-full max-w-[1500px] py-6 sm:py-8 lg:py-9">{children}</main>
      </div>

      {/* Navigation mobile : la même barre, ouverte en grand */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button
            type="button"
            aria-label="Fermer le menu"
            onClick={() => setMobileOpen(false)}
            className="sc-palette-backdrop absolute inset-0 h-full w-full"
          />
          <aside
            id="workspace-mobile-navigation"
            aria-label={workspace.navigationLabel}
            aria-modal="true"
            role="dialog"
            data-expanded="true"
            className="sc-rail absolute bottom-3 left-3 top-3 flex"
          >
            <Rail role={role} pathname={pathname} mobile onClose={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}

      {paletteOpen && <CommandPalette items={workspace.items} onClose={closePalette} />}
    </div>
  );
}

export default function WorkspaceLayout({
  role,
  children,
}: {
  role: WorkspaceRole;
  children: React.ReactNode;
}) {
  return (
    <Suspense
      fallback={
        <div
          role="status"
          aria-label="Chargement de votre espace"
          className="sc-shell relative isolate min-h-screen text-[#1c1838] lg:pl-[108px]"
        >
          <span className="sr-only">Chargement de votre espace…</span>
          <div
            aria-hidden="true"
            className="mx-auto max-w-[1500px] px-3 py-6 sm:px-5 sm:py-8 lg:py-9"
          >
            <div className="h-12 rounded-2xl border border-white/70 bg-white/70 shadow-sm" />
            <div className="mt-6 h-64 rounded-3xl border border-white/70 bg-white/50" />
          </div>
        </div>
      }
    >
      <WorkspaceLayoutContent role={role}>{children}</WorkspaceLayoutContent>
    </Suspense>
  );
}
