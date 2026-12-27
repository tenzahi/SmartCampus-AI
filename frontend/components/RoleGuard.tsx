"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { buildLoginHref } from "@/lib/nextRedirect";
import { useAuth } from "@/lib/AuthContext";

type RoleGuardProps = {
  allowedRoles: string[];
  children: React.ReactNode;
};

export default function RoleGuard({ allowedRoles, children }: RoleGuardProps) {
  const { token, role, isLoading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (isLoading) return;
    if (!token) {
      // Connexion progressive : on mémorise la démarche pour y revenir après login.
      router.replace(buildLoginHref(`${window.location.pathname}${window.location.search}`));
      return;
    }
    if (!role || !allowedRoles.includes(role)) {
      const destination =
        role === "candidate" ? "/candidate/dashboard" :
        role === "responsable_nau" ? "/responsable/dashboard" :
        role === "admin" ? "/admin/dashboard" : "/login";
      router.replace(destination);
    }
  }, [isLoading, token, role, allowedRoles, router]);

  const isAuthorized = Boolean(token && role && allowedRoles.includes(role));
  const isBlocked = isLoading || !isAuthorized;

  return (
    <>
      {isBlocked && (
        <div role="status" className="fixed inset-0 z-[100] flex min-h-screen items-center justify-center bg-slate-50">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-sky-500" />
          <span className="sr-only">
            {isLoading ? "Vérification de l’authentification…" : "Redirection vers votre espace…"}
          </span>
        </div>
      )}
      <div aria-hidden={isBlocked} inert={isBlocked}>
        {children}
      </div>
    </>
  );
}
