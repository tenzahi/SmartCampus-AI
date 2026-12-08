"use client";

import { LogOut, UserCheck } from "lucide-react";
import ResponsablePage from "@/components/ResponsablePage";
import { useAuth } from "@/lib/AuthContext";

export default function ResponsableProfilePage() {
  const { user, logout } = useAuth();

  return (
    <ResponsablePage
      title="Mon profil"
      subtitle="Informations du compte Responsable NAU"
    >
      <div className="max-w-xl rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-blue-50 text-blue-600">
            <UserCheck className="h-5 w-5" />
          </div>
          <div>
            <p className="text-base font-semibold text-slate-900">
              {user?.full_name || "Responsable NAU"}
            </p>
            <p className="text-sm text-slate-500">{user?.email || "—"}</p>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
          <span className="text-slate-500">Rôle : </span>
          <span className="font-mono font-medium text-slate-900">
            {user?.role || "responsable_nau"}
          </span>
        </div>

        <button
          type="button"
          onClick={logout}
          className="inline-flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-100"
        >
          <LogOut className="h-4 w-4" />
          Se déconnecter
        </button>
      </div>
    </ResponsablePage>
  );
}
