"use client";

import { useEffect } from "react";
import WorkspaceIcon from "@/components/WorkspaceIcon";

export default function AdminToast({
  message,
  tone,
  onDismiss,
}: {
  message: string;
  tone: "success" | "error";
  onDismiss: () => void;
}) {
  useEffect(() => {
    const timeout = window.setTimeout(onDismiss, tone === "error" ? 7000 : 5000);
    return () => window.clearTimeout(timeout);
  }, [message, onDismiss, tone]);

  const isError = tone === "error";

  return (
    <div className="fixed right-4 top-20 z-[60] w-[calc(100%-2rem)] max-w-md rounded-2xl border border-slate-200/90 bg-white p-4 shadow-xl shadow-slate-950/10 transition duration-200 sm:right-6">
      <div className="flex items-start gap-3">
        <span className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${isError ? "bg-rose-50 text-rose-700" : "bg-emerald-50 text-emerald-700"}`}>
          <WorkspaceIcon name={isError ? "info" : "check"} className="h-4 w-4" />
        </span>
        <p role={isError ? "alert" : "status"} className="flex-1 pt-1 text-sm leading-5 text-slate-700">{message}</p>
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Fermer la notification"
          className="rounded-md p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
        >
          <WorkspaceIcon name="close" className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
