import { BadgeCheck, CalendarClock, ClipboardList, FileWarning, Info } from "lucide-react";
import type { CandidateNotificationType, NotificationPriority } from "@/lib/api";

export const PRIORITY_STYLES: Record<
  NotificationPriority,
  { label: string; badge: string; strip: string; dot: string }
> = {
  haute: {
    label: "Priorité haute",
    badge: "bg-rose-50 text-rose-700 ring-rose-200",
    strip: "bg-rose-500",
    dot: "bg-rose-500",
  },
  moyenne: {
    label: "Priorité moyenne",
    badge: "bg-amber-50 text-amber-800 ring-amber-200",
    strip: "bg-amber-400",
    dot: "bg-amber-400",
  },
  basse: {
    label: "Priorité basse",
    badge: "bg-slate-100 text-slate-600 ring-slate-200",
    strip: "bg-slate-300",
    dot: "bg-slate-400",
  },
};

const TYPE_ICONS = {
  dossier_incomplet: { Icon: ClipboardList, tone: "bg-indigo-50 text-indigo-600" },
  document_manquant: { Icon: FileWarning, tone: "bg-rose-50 text-rose-600" },
  rappel: { Icon: CalendarClock, tone: "bg-sky-50 text-sky-600" },
  decision: { Icon: BadgeCheck, tone: "bg-emerald-50 text-emerald-600" },
  information: { Icon: Info, tone: "bg-violet-50 text-violet-600" },
} satisfies Record<CandidateNotificationType, unknown>;

export function NotificationTypeIcon({
  type,
  size = "md",
}: {
  type: CandidateNotificationType;
  size?: "sm" | "md";
}) {
  const { Icon, tone } = TYPE_ICONS[type] ?? TYPE_ICONS.information;
  const box = size === "sm" ? "h-8 w-8 rounded-lg" : "h-10 w-10 rounded-xl";
  const icon = size === "sm" ? "h-4 w-4" : "h-[18px] w-[18px]";
  return (
    <span aria-hidden="true" className={`flex shrink-0 items-center justify-center ${box} ${tone}`}>
      <Icon className={icon} />
    </span>
  );
}
