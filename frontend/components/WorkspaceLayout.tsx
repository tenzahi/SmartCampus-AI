
"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/AuthContext";
import WorkspaceIcon from "@/components/WorkspaceIcon";
import type { WorkspaceIconName } from "@/components/WorkspaceIcon";

type WorkspaceRole = "candidate" | "responsable_nau" | "admin";

type NavigationTheme =
  | "blue"
  | "sky"
  | "coral"
  | "violet"
  | "amber"
  | "purple"
  | "teal";

type NavigationItem = {
  label: string;
  href: string;
  icon: WorkspaceIconName;
  theme?: NavigationTheme;
};

type WorkspaceConfig = {
  label: string;
  navigationLabel: string;
  dashboardHref: string;
  items: NavigationItem[];
};

const workspaces: Record<WorkspaceRole, WorkspaceConfig> = {
  
candidate: {
  label: "Espace candidat",
  navigationLabel: "Navigation candidat",
  dashboardHref: "/candidate/dashboard",
  items: [
    {
      label: "Vue d’ensemble",
      href: "/candidate/dashboard",
      icon: "overview",
      theme: "blue",
    },
    {
      label: "Assistant",
      href: "/candidate/chat",
      icon: "assistant",
      theme: "sky",
    },
    {
      label: "Conversations",
      href: "/candidate/conversations",
      icon: "conversations",
      theme: "coral",
    },
    {
      label: "Profil",
      href: "/candidate/profile",
      icon: "profile",
      theme: "teal",
    },
    {
      label: "Pré-inscription",
      href: "/candidate/pre-registration",
      icon: "clipboard",
      theme: "amber",
    },
    {
      label: "QCM",
      href: "/candidate/qcm",
      icon: "quiz",
      theme: "purple",
    },
    {
      label: "Rendez-vous",
      href: "/candidate/appointments",
      icon: "calendar",
      theme: "coral",
    },
    {
      label: "Équivalence académique",
      href: "/candidate/equivalence",
      icon: "school",
      theme: "violet",
    },
  ],
},


  responsable_nau: {
    label: "Espace Responsable NAU",
    navigationLabel: "Navigation Responsable NAU",
    dashboardHref: "/responsable/dashboard",
    items: [
      { label: "Vue d’ensemble", href: "/responsable/dashboard", icon: "overview" },
      { label: "Équivalences", href: "/responsable/equivalence", icon: "school" },
      { label: "Rendez-vous", href: "/responsable/appointments", icon: "clipboard" },
      { label: "Candidats", href: "/responsable/candidates", icon: "users" },
      { label: "Spécialités", href: "/responsable/specialites", icon: "layers" },
      { label: "Formations", href: "/responsable/formations", icon: "book" },
      { label: "Programmes", href: "/responsable/programmes", icon: "clipboard" },
      { label: "Tarifs", href: "/responsable/tarifs", icon: "tag" },
      { label: "Conditions", href: "/responsable/conditions", icon: "file" },
      { label: "Entretiens", href: "/responsable/interviews", icon: "video" },
      { label: "Résultats", href: "/responsable/results", icon: "chart" },
    ],
  },

  admin: {
    label: "Administration",
    navigationLabel: "Navigation administrateur",
    dashboardHref: "/admin/dashboard",
    items: [
      { label: "Vue d’ensemble", href: "/admin/dashboard", icon: "overview" },
      { label: "Utilisateurs", href: "/admin/users", icon: "users" },
      { label: "Rôles", href: "/admin/roles", icon: "shield" },
      { label: "Paramètres", href: "/admin/settings", icon: "settings" },
      { label: "Journal d’activité", href: "/admin/activity", icon: "activity" },
    ],
  },
};

// Couleurs de navigation

const navigationThemes: Record<
  NavigationTheme,
  { active: string; indicator: string; focus: string }
> = {
  blue: {
    active: "bg-blue-50 text-blue-700 hover:bg-blue-100/80",
    indicator: "bg-blue-600",
    focus: "focus-visible:outline-blue-600",
  },

  sky: {
    active: "bg-sky-50 text-sky-700 hover:bg-sky-100/80",
    indicator: "bg-sky-500",
    focus: "focus-visible:outline-sky-600",
  },

  coral: {
    active: "bg-orange-50 text-orange-800 hover:bg-orange-100/80",
    indicator: "bg-orange-500",
    focus: "focus-visible:outline-orange-600",
  },

  violet: {
    active: "bg-violet-50 text-violet-700 hover:bg-violet-100/80",
    indicator: "bg-violet-600",
    focus: "focus-visible:outline-violet-600",
  },

  amber: {
    active: "bg-amber-50 text-amber-800 hover:bg-amber-100/80",
    indicator: "bg-amber-500",
    focus: "focus-visible:outline-amber-600",
  },

  purple: {
    active: "bg-purple-50 text-purple-700 hover:bg-purple-100/80",
    indicator: "bg-purple-600",
    focus: "focus-visible:outline-purple-600",
  },

  teal: {
    active: "bg-emerald-50 text-emerald-700 hover:bg-emerald-100/80",
    indicator: "bg-emerald-500",
    focus: "focus-visible:outline-emerald-600",
  },
};


function isCurrentPath(pathname: string, href: string) {
  return pathname === href || pathname.startsWith(`${href}/`);
}

function NavigationLinks({
  items,
  pathname,
  compact,
  candidate,
  onNavigate,
}: {
  items: NavigationItem[];
  pathname: string;
  compact: boolean;
  candidate: boolean;
  onNavigate?: () => void;
}) {
  return (
    <nav aria-label="Navigation de l’espace">
      <ul className="space-y-1">
        {items.map((item) => {
          const active = isCurrentPath(pathname, item.href);
          const theme = candidate
            ? navigationThemes[item.theme ?? "blue"]
            : {
                active: "bg-indigo-50 text-indigo-700 hover:bg-indigo-100/80",
                indicator: "bg-indigo-600",
                focus: "focus-visible:outline-indigo-600",
              };

          return (
            <li key={item.href}>
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                onClick={onNavigate}
                title={compact ? item.label : undefined}
                className={`group relative flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium transition-all duration-200 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 ${
                  theme.focus
                } ${
                  active
                    ? theme.active
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-950"
                } ${compact ? "justify-center" : ""}`}
              >
                {active && (
                  <span
                    aria-hidden="true"
                    className={`absolute inset-y-2 left-0 w-[3px] rounded-full ${theme.indicator}`}
                  />
                )}

                <WorkspaceIcon
                  name={item.icon}
                  className="h-[18px] w-[18px] shrink-0"
                />

                <span className={compact ? "lg:sr-only" : ""}>
                  {item.label}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function ActiveNavigation({
  items,
  compact,
  candidate,
  onNavigate,
}: {
  items: NavigationItem[];
  compact: boolean;
  candidate: boolean;
  onNavigate?: () => void;
}) {
  return (
    <NavigationLinks
      items={items}
      pathname={usePathname()}
      compact={compact}
      candidate={candidate}
      onNavigate={onNavigate}
    />
  );
}

function CurrentPageTitle({ items }: { items: NavigationItem[] }) {
  const pathname = usePathname();

  return (
    <>
      {items.find((item) => isCurrentPath(pathname, item.href))?.label ??
        "Mon espace"}
    </>
  );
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
  const candidate = role === "candidate";
  const labelsHidden = compact && !mobile;

  return (
    <div className="flex h-full min-h-0 flex-col px-3 py-4">
      {/* Logo */}
      <div
        className={`mb-7 flex items-center ${
          labelsHidden
            ? "flex-col justify-center gap-2"
            : "justify-between gap-3"
        } px-1`}
      >
        <Link
          href={workspace.dashboardHref}
          onClick={onClose}
          className={`flex min-w-0 items-center gap-3 rounded-xl focus-visible:outline focus-visible:outline-2 ${
            candidate
              ? "focus-visible:outline-blue-600"
              : "focus-visible:outline-indigo-600"
          } ${labelsHidden ? "justify-center" : ""}`}
        >
          <span
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-white shadow-sm ${
              candidate
                ? "bg-gradient-to-br from-blue-800 via-blue-600 to-violet-500 shadow-blue-200"
                : "bg-indigo-600 shadow-indigo-200"
            }`}
          >
            <WorkspaceIcon name="school" className="h-5 w-5" />
          </span>

          <span className={labelsHidden ? "lg:sr-only" : "min-w-0"}>
            <span className="block truncate text-sm font-semibold tracking-tight text-slate-950">
              SmartCampus AI
            </span>
            <span className="mt-0.5 block truncate text-[11px] text-slate-500">
              {workspace.label}
            </span>
          </span>
        </Link>

        {mobile ? (
          <button
            type="button"
            aria-label="Fermer la navigation"
            onClick={onClose}
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600"
          >
            <WorkspaceIcon name="close" />
          </button>
        ) : (
          <button
            type="button"
            aria-label={
              compact ? "Développer la navigation" : "Réduire la navigation"
            }
            title={
              compact ? "Développer la navigation" : "Réduire la navigation"
            }
            onClick={onToggle}
            className="hidden rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600 lg:block"
          >
            <WorkspaceIcon
              name={compact ? "collapse-right" : "collapse-left"}
              className="h-4 w-4"
            />
          </button>
        )}
      </div>

      <p
        className={`mb-2 px-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400 ${
          labelsHidden ? "lg:sr-only" : ""
        }`}
      >
        Menu
      </p>

      <div className="min-h-0 flex-1 overflow-y-auto">
        <Suspense
          fallback={
            <NavigationLinks
              items={workspace.items}
              pathname=""
              compact={labelsHidden}
              candidate={candidate}
              onNavigate={onClose}
            />
          }
        >
          <ActiveNavigation
            items={workspace.items}
            compact={labelsHidden}
            candidate={candidate}
            onNavigate={onClose}
          />
        </Suspense>
      </div>

      {/* Statut de l'espace */}
      <div
        className={`mt-4 border-t border-slate-100 pt-4 ${
          labelsHidden ? "px-0" : "px-1"
        }`}
      >
        {role === "admin" ? (
          <div
            className={`flex items-center gap-3 rounded-xl bg-slate-50 p-3 ${
              labelsHidden ? "justify-center px-2" : ""
            }`}
          >
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-xs font-semibold text-indigo-700">
              {(userName || "Admin").slice(0, 2).toLocaleUpperCase()}
            </span>

            <span className={labelsHidden ? "lg:sr-only" : "min-w-0"}>
              <span className="block truncate text-xs font-semibold text-slate-800">
                {userName || "Administrateur"}
              </span>
              <span className="mt-0.5 block text-[11px] text-slate-500">
                Administrateur
              </span>
            </span>
          </div>
        ) : (
          <div
            className={`flex items-center gap-3 rounded-xl border p-3 ${
              role === "responsable_nau"
                ? "border-indigo-100 bg-indigo-50/50"
                : candidate
                  ? "border-blue-100 bg-blue-50/70"
                  : "border-slate-200/70 bg-slate-50"
            } ${labelsHidden ? "justify-center px-2" : ""}`}
          >
            <span
              className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border bg-white ${
                role === "responsable_nau"
                  ? "border-indigo-100 text-indigo-600"
                  : candidate
                    ? "border-blue-100 text-blue-600"
                    : "border-slate-200 text-slate-500"
              }`}
            >
              <WorkspaceIcon name="shield" className="h-4 w-4" />
            </span>

            <span className={labelsHidden ? "lg:sr-only" : ""}>
              <span className="block text-xs font-semibold text-slate-700">
                Espace connecté
              </span>

              <span className="mt-0.5 flex items-center gap-1.5 text-[11px] text-slate-500">
                {candidate && (
                  <span
                    aria-hidden="true"
                    className="h-1.5 w-1.5 rounded-full bg-teal-500"
                  />
                )}

                {role === "responsable_nau" && (
                  <span
                    aria-hidden="true"
                    className="h-1.5 w-1.5 rounded-full bg-emerald-500"
                  />
                )}

                Accès selon votre rôle
              </span>
            </span>
          </div>
        )}
      </div>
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
  const isAdmin = role === "admin";
  const isCandidate = role === "candidate";

  const displayName =
    user?.full_name?.trim() || user?.email || workspace.label;

  const initials = displayName.slice(0, 2).toLocaleUpperCase();

  return (
    <div
      className={`min-h-screen ${
        isCandidate
          ? "candidate-shell text-blue-950"
          : "bg-slate-50 text-slate-900"
      } lg:grid ${
        compact
          ? "lg:grid-cols-[5rem_minmax(0,1fr)]"
          : "lg:grid-cols-[16rem_minmax(0,1fr)]"
      }`}
    >
      {/* Sidebar desktop */}
      <aside
        aria-label={workspace.navigationLabel}
        className={`sticky top-0 hidden h-screen border-r ${
          isCandidate ? "border-blue-100/80" : "border-slate-200/80"
        } bg-white lg:block ${compact ? "w-20" : "w-64"}`}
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
        <header
          className={`sticky top-0 z-30 flex h-[68px] items-center gap-3 border-b ${
            isCandidate ? "border-blue-100/80" : "border-slate-200/80"
          } bg-white/95 px-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)] backdrop-blur-xl sm:px-6 lg:px-8`}
        >
          <button
            type="button"
            aria-label="Ouvrir la navigation"
            aria-expanded={mobileOpen}
            aria-controls="workspace-mobile-navigation"
            onClick={() => setMobileOpen(true)}
            className={`rounded-lg p-2 text-slate-600 hover:bg-slate-100 focus-visible:outline focus-visible:outline-2 ${
              isCandidate
                ? "focus-visible:outline-blue-600"
                : "focus-visible:outline-indigo-600"
            } lg:hidden`}
          >
            <WorkspaceIcon name="menu" />
          </button>

          <div className="min-w-0 flex-1">
            {isAdmin ? (
              <nav aria-label="Fil d’Ariane" className="min-w-0">
                <ol className="flex min-w-0 items-center gap-2 text-sm">
                  <li className="shrink-0 text-slate-500">
                    Administration
                  </li>

                  <li
                    aria-current="page"
                    className="flex min-w-0 items-center gap-2 font-semibold text-slate-900"
                  >
                    <span aria-hidden="true" className="text-slate-300">
                      /
                    </span>
                    <Suspense fallback="Espace">
                      <CurrentPageTitle items={workspace.items} />
                    </Suspense>
                  </li>
                </ol>
              </nav>
            ) : (
              <>
                <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-slate-400">
                  {workspace.label}
                </p>

                <h1 className="truncate text-sm font-semibold text-slate-900">
                  <Suspense fallback="Mon espace">
                    <CurrentPageTitle items={workspace.items} />
                  </Suspense>
                </h1>
              </>
            )}
          </div>

          {/* Profil et déconnexion */}
          <div className="flex shrink-0 items-center gap-2 sm:gap-3">
            <div className="hidden min-w-0 items-center gap-2.5 sm:flex">
              <span
                className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${
                  isCandidate
                    ? "bg-gradient-to-br from-blue-700 via-indigo-600 to-violet-500 text-white shadow-sm shadow-blue-200"
                    : "bg-indigo-50 text-indigo-700"
                }`}
              >
                {initials}
              </span>

              <span className="hidden min-w-0 md:block">
                <span className="block max-w-48 truncate text-xs font-semibold text-slate-800">
                  {displayName}
                </span>

                <span className="mt-0.5 block text-[11px] text-slate-500">
                  {workspace.label}
                </span>
              </span>
            </div>

            <button
              type="button"
              onClick={() => void logout()}
              aria-label="Déconnexion"
              className={`inline-flex h-9 items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 text-sm font-medium text-slate-600 transition hover:border-slate-300 hover:bg-slate-50 hover:text-slate-950 focus-visible:outline focus-visible:outline-2 ${
                isCandidate
                  ? "focus-visible:outline-blue-600"
                  : "focus-visible:outline-indigo-600"
              } sm:px-3`}
            >
              <WorkspaceIcon name="logout" className="h-4 w-4" />
              <span className="hidden sm:inline">Déconnexion</span>
            </button>
          </div>
        </header>

        {/* Contenu de la page */}
        <main className="mx-auto w-full max-w-[1600px] px-4 py-6 sm:px-6 sm:py-8 lg:px-8 lg:py-9">
          {children}
        </main>
      </div>

      {/* Navigation mobile */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button
            type="button"
            aria-label="Fermer le menu"
            onClick={() => setMobileOpen(false)}
            className="absolute inset-0 h-full w-full bg-slate-950/35 backdrop-blur-[2px]"
          />

          <aside
            id="workspace-mobile-navigation"
            aria-label={workspace.navigationLabel}
            aria-modal="true"
            role="dialog"
            className={`absolute inset-y-0 left-0 w-72 max-w-[86vw] border-r bg-white shadow-2xl shadow-slate-950/15 ${
              isCandidate ? "border-blue-100" : "border-slate-200"
            }`}
          >
            <WorkspaceSidebar
              role={role}
              mobile
              userName={displayName}
              onClose={() => setMobileOpen(false)}
            />
          </aside>
        </div>
      )}
    </div>
  );
}
