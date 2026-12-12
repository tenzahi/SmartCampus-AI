"use client";

import Link from "next/link";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { Search } from "lucide-react";
import { useAuth } from "@/lib/AuthContext";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import type { WorkspaceIconName } from "@/components/WorkspaceIcon";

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
      { label: "Pré-inscription", href: "/candidate/pre-registration", icon: "clipboard", keywords: "inscription dossier" },
      { label: "QCM et entretien", href: "/candidate/interview", icon: "quiz", keywords: "qcm entretien test evaluation" },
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
      { label: "Spécialités", href: "/responsable/specialites", icon: "layers", keywords: "catalogue" },
      { label: "Programmes", href: "/responsable/programmes", icon: "clipboard", keywords: "catalogue matieres" },
      { label: "Tarifs", href: "/responsable/tarifs", icon: "tag", keywords: "frais prix" },
      { label: "Conditions", href: "/responsable/conditions", icon: "file", keywords: "admission" },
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
      { label: "Paramètres", href: "/admin/settings", icon: "settings", keywords: "configuration" },
      { label: "Journal d’activité", href: "/admin/activity", icon: "activity", keywords: "audit logs" },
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
   Liens de navigation (barre latérale foncée)
   ------------------------------------------------------------------------- */
function NavigationLinks({
  items,
  pathname,
  compact,
  onNavigate,
}: {
  items: NavigationItem[];
  pathname: string;
  compact: boolean;
  onNavigate?: () => void;
}) {
  return (
    <nav aria-label="Navigation de l’espace">
      <ul className="space-y-1">
        {items.map((item) => {
          const active = isCurrentPath(pathname, item.href);

          return (
            <li key={item.href}>
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                onClick={onNavigate}
                title={compact ? item.label : undefined}
                className={`group flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium transition-all duration-200 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-300 ${
                  active
                    ? "sc-nav-active"
                    : "text-violet-100/70 hover:bg-white/10 hover:text-white"
                } ${compact ? "justify-center" : ""}`}
              >
                <WorkspaceIcon name={item.icon} className="h-[18px] w-[18px] shrink-0" />
                <span className={compact ? "lg:sr-only" : "truncate"}>{item.label}</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function ActiveNavigation(props: {
  items: NavigationItem[];
  compact: boolean;
  onNavigate?: () => void;
}) {
  return <NavigationLinks {...props} pathname={usePathname()} />;
}

function CurrentPageTitle({ items }: { items: NavigationItem[] }) {
  const pathname = usePathname();
  return <>{items.find((item) => isCurrentPath(pathname, item.href))?.label ?? "Mon espace"}</>;
}

function WorkspaceSidebar({
  role,
  compact = false,
  mobile = false,
  onClose,
  onToggle,
  userName,
}: {
  role: WorkspaceRole;
  compact?: boolean;
  mobile?: boolean;
  onClose?: () => void;
  onToggle?: () => void;
  userName?: string;
}) {
  const workspace = workspaces[role];
  const labelsHidden = compact && !mobile;

  return (
    <div className="flex h-full min-h-0 flex-col px-3 py-5">
      {/* Logo */}
      <div
        className={`mb-8 flex items-center ${
          labelsHidden ? "flex-col justify-center gap-3" : "justify-between gap-3"
        } px-1`}
      >
        <Link
          href={workspace.dashboardHref}
          onClick={onClose}
          className={`flex min-w-0 items-center gap-3 rounded-xl focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-300 ${
            labelsHidden ? "justify-center" : ""
          }`}
        >
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-violet-400 via-indigo-500 to-indigo-700 text-white shadow-lg shadow-indigo-950/40">
            <WorkspaceIcon name="school" className="h-5 w-5" />
          </span>
          <span className={labelsHidden ? "lg:sr-only" : "min-w-0"}>
            <span className="block truncate text-[15px] font-semibold tracking-tight text-white">
              SmartCampus AI
            </span>
            <span className="mt-0.5 block truncate text-[11px] text-violet-200/70">
              {workspace.tagline}
            </span>
          </span>
        </Link>

        {mobile ? (
          <button
            type="button"
            aria-label="Fermer la navigation"
            onClick={onClose}
            className="rounded-lg p-2 text-violet-100/80 hover:bg-white/10 hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-300"
          >
            <WorkspaceIcon name="close" />
          </button>
        ) : (
          <button
            type="button"
            aria-label={compact ? "Développer la navigation" : "Réduire la navigation"}
            title={compact ? "Développer la navigation" : "Réduire la navigation"}
            onClick={onToggle}
            className="hidden rounded-lg p-2 text-violet-100/70 hover:bg-white/10 hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-300 lg:block"
          >
            <WorkspaceIcon name={compact ? "collapse-right" : "collapse-left"} className="h-4 w-4" />
          </button>
        )}
      </div>

      <p
        className={`mb-2 px-3 text-[10px] font-semibold uppercase tracking-[0.18em] text-violet-200/50 ${
          labelsHidden ? "lg:sr-only" : ""
        }`}
      >
        Menu
      </p>

      <div className="min-h-0 flex-1 overflow-y-auto pr-1">
        <Suspense
          fallback={
            <NavigationLinks items={workspace.items} pathname="" compact={labelsHidden} onNavigate={onClose} />
          }
        >
          <ActiveNavigation items={workspace.items} compact={labelsHidden} onNavigate={onClose} />
        </Suspense>
      </div>

      {/* Carte de l'espace connecté */}
      <div className="mt-4">
        <div
          className={`sc-glass flex items-center gap-3 rounded-2xl p-3 ${
            labelsHidden ? "justify-center px-2" : ""
          }`}
        >
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white/15 text-white">
            <WorkspaceIcon name="shield" className="h-4 w-4" />
          </span>
          <span className={labelsHidden ? "lg:sr-only" : "min-w-0"}>
            <span className="block truncate text-xs font-semibold text-white">
              {role === "admin" ? userName || "Administrateur" : "Espace connecté"}
            </span>
            <span className="mt-0.5 flex items-center gap-1.5 text-[11px] text-violet-100/70">
              <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              {role === "admin" ? "Administrateur" : "Accès selon votre rôle"}
            </span>
          </span>
        </div>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------
   Recherche rapide (Ctrl + K) : trouve une page du menu
   ------------------------------------------------------------------------- */
function WorkspaceSearch({ items }: { items: NavigationItem[] }) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);

  const results = useMemo(() => {
    const q = normalize(query.trim());
    if (!q) return items;
    return items.filter((item) => normalize(`${item.label} ${item.keywords ?? ""}`).includes(q));
  }, [items, query]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        inputRef.current?.focus();
        setOpen(true);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  function go(href: string) {
    setOpen(false);
    setQuery("");
    inputRef.current?.blur();
    router.push(href);
  }

  return (
    <div className="relative hidden w-full max-w-md md:block">
      <Search
        aria-hidden="true"
        className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
      />
      <input
        ref={inputRef}
        type="search"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && results[0]) go(results[0].href);
          if (event.key === "Escape") {
            setOpen(false);
            inputRef.current?.blur();
          }
        }}
        aria-label="Rechercher un service"
        placeholder="Rechercher un service…"
        className="h-10 w-full rounded-full border border-[#e7e3fb] bg-[#f8f7ff] pl-10 pr-16 text-sm text-slate-700 outline-none transition placeholder:text-slate-400 focus:border-indigo-300 focus:bg-white focus:ring-4 focus:ring-indigo-100"
      />
      <kbd className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 rounded-md border border-[#e3defb] bg-white px-1.5 py-0.5 text-[10px] font-semibold text-indigo-600">
        Ctrl + K
      </kbd>

      {open && (
        <ul
          role="listbox"
          aria-label="Services"
          className="absolute left-0 right-0 top-12 z-40 max-h-80 overflow-y-auto rounded-2xl border border-[#ebe8fa] bg-white p-1.5 shadow-xl shadow-indigo-950/10"
        >
          {results.length === 0 ? (
            <li className="px-3 py-2.5 text-sm text-slate-500">Aucun service trouvé.</li>
          ) : (
            results.map((item) => (
              <li key={item.href} role="option" aria-selected={false}>
                <button
                  type="button"
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => go(item.href)}
                  className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm text-slate-700 transition hover:bg-indigo-50 hover:text-indigo-700"
                >
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                    <WorkspaceIcon name={item.icon} className="h-4 w-4" />
                  </span>
                  {item.label}
                </button>
              </li>
            ))
          )}
        </ul>
      )}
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
  const { user, logout } = useAuth();
  const [compact, setCompact] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const workspace = workspaces[role];
  const isCandidate = role === "candidate";

  const displayName = user?.full_name?.trim() || user?.email || workspace.label;
  const initials = displayName.slice(0, 2).toLocaleUpperCase();

  return (
    <div
      className={`min-h-screen ${isCandidate ? "candidate-shell" : "workspace-shell"} text-[#1c1838] lg:grid ${
        compact ? "lg:grid-cols-[5.25rem_minmax(0,1fr)]" : "lg:grid-cols-[16.5rem_minmax(0,1fr)]"
      }`}
    >
      {/* Barre latérale (ordinateur) */}
      <aside
        aria-label={workspace.navigationLabel}
        className={`sc-sidebar sticky top-0 hidden h-screen lg:block ${compact ? "w-[5.25rem]" : "w-[16.5rem]"}`}
      >
        <WorkspaceSidebar
          role={role}
          compact={compact}
          userName={displayName}
          onToggle={() => setCompact((value) => !value)}
        />
      </aside>

      <div className="min-w-0">
        {/* Barre supérieure */}
        <header className="sticky top-0 z-30 flex h-[72px] items-center gap-4 border-b border-[#ece9fb] bg-white/80 px-4 backdrop-blur-xl sm:px-6 lg:px-8">
          <button
            type="button"
            aria-label="Ouvrir la navigation"
            aria-expanded={mobileOpen}
            aria-controls="workspace-mobile-navigation"
            onClick={() => setMobileOpen(true)}
            className="rounded-lg p-2 text-slate-600 hover:bg-indigo-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600 lg:hidden"
          >
            <WorkspaceIcon name="menu" />
          </button>

          <div className="min-w-0 shrink-0 md:w-48">
            <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-indigo-500/80">
              {workspace.label}
            </p>
            <p className="truncate text-sm font-semibold text-[#1c1838]">
              <Suspense fallback="Mon espace">
                <CurrentPageTitle items={workspace.items} />
              </Suspense>
            </p>
          </div>

          <div className="flex min-w-0 flex-1 justify-center">
            <WorkspaceSearch items={workspace.items} />
          </div>

          {/* Profil et déconnexion */}
          <div className="flex shrink-0 items-center gap-2 sm:gap-3">
            <div className="hidden min-w-0 items-center gap-2.5 rounded-full border border-[#ece9fb] bg-white py-1 pl-1 pr-3 sm:flex">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 via-violet-500 to-fuchsia-400 text-[11px] font-semibold text-white">
                {initials}
              </span>
              <span className="hidden min-w-0 md:block">
                <span className="block max-w-40 truncate text-xs font-semibold text-slate-800">{displayName}</span>
                <span className="block text-[10px] text-slate-500">{workspace.label}</span>
              </span>
            </div>

            <button
              type="button"
              onClick={() => void logout()}
              aria-label="Déconnexion"
              title="Déconnexion"
              className="inline-flex h-10 items-center justify-center gap-2 rounded-full border border-[#ece9fb] bg-white px-3 text-sm font-medium text-slate-600 transition hover:border-indigo-200 hover:bg-indigo-50 hover:text-indigo-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600"
            >
              <WorkspaceIcon name="logout" className="h-4 w-4" />
              <span className="hidden xl:inline">Déconnexion</span>
            </button>
          </div>
        </header>

        {/* Contenu de la page */}
        <main className="mx-auto w-full max-w-[1500px] px-4 py-6 sm:px-6 sm:py-8 lg:px-10 lg:py-9">{children}</main>
      </div>

      {/* Navigation mobile */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button
            type="button"
            aria-label="Fermer le menu"
            onClick={() => setMobileOpen(false)}
            className="absolute inset-0 h-full w-full bg-slate-950/40 backdrop-blur-[2px]"
          />
          <aside
            id="workspace-mobile-navigation"
            aria-label={workspace.navigationLabel}
            aria-modal="true"
            role="dialog"
            className="sc-sidebar absolute inset-y-0 left-0 w-72 max-w-[86vw] shadow-2xl shadow-slate-950/30"
          >
            <WorkspaceSidebar role={role} mobile userName={displayName} onClose={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}
    </div>
  );
}
