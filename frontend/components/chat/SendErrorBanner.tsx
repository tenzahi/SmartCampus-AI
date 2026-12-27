"use client";

/** Erreur d'envoi : le message est conservé et peut être renvoyé. */
export default function SendErrorBanner({
  reason,
  onRetry,
  onDismiss,
  disabled,
}: {
  reason: string;
  onRetry: () => void;
  onDismiss: () => void;
  disabled?: boolean;
}) {
  return (
    <div role="alert" className="mx-auto mb-3 flex max-w-3xl flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
      <span>{reason}</span>
      <span className="flex gap-2">
        <button type="button" onClick={onRetry} disabled={disabled}
          className="rounded-full bg-rose-600 px-4 py-1.5 text-xs font-bold text-white transition hover:bg-rose-700 disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-600">
          Réessayer
        </button>
        <button type="button" onClick={onDismiss}
          className="rounded-full border border-rose-300 px-3 py-1.5 text-xs font-semibold text-rose-700 transition hover:bg-rose-100">
          Ignorer
        </button>
      </span>
    </div>
  );
}
