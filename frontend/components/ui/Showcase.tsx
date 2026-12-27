import type { ReactNode } from "react";
import { CalendarDays, GraduationCap, IdCard, MessageCircle } from "lucide-react";

/* -------------------------------------------------------------------------
   Bandeau d'accueil en dégradé violet (tableaux de bord)
   ------------------------------------------------------------------------- */
export function HeroBanner({
  eyebrow,
  title,
  highlight,
  description,
  actions,
  illustration = "assistant",
}: {
  eyebrow?: string;
  title: string;
  highlight?: string;
  description?: string;
  actions?: ReactNode;
  illustration?: "assistant" | "none";
}) {
  return (
    <section className="sc-hero mb-6 px-6 py-8 sm:px-10 sm:py-10">
      {/* Photo du campus, très discrète, à droite */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-y-0 right-0 hidden w-1/2 bg-cover bg-center opacity-25 mix-blend-luminosity [mask-image:linear-gradient(to_left,black_40%,transparent)] md:block"
        style={{ backgroundImage: "url('/campus.webp')" }}
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-16 -top-24 h-64 w-64 rounded-full bg-violet-400/30 blur-3xl"
      />

      <div className="relative grid items-center gap-8 md:grid-cols-[minmax(0,1fr)_minmax(0,0.8fr)]">
        <div className="min-w-0">
          {eyebrow && (
            <span className="sc-glass inline-flex items-center gap-2 rounded-full px-3 py-1 text-[11px] font-semibold tracking-wide text-white">
              {eyebrow}
              <span aria-hidden="true">✦</span>
            </span>
          )}
          <h1 className="mt-4 text-3xl font-bold leading-tight tracking-tight sm:text-4xl">
            {title}
            {highlight && (
              <>
                {" "}
                <span className="bg-gradient-to-r from-violet-200 to-fuchsia-200 bg-clip-text text-transparent">
                  {highlight}
                </span>
              </>
            )}
          </h1>
          {description && (
            <p className="mt-3 max-w-xl text-sm leading-6 text-violet-100/90 sm:text-[15px]">
              {description}
            </p>
          )}
          {actions && <div className="mt-6 flex flex-wrap gap-3">{actions}</div>}
        </div>

        {illustration === "assistant" && <AssistantIllustration />}
      </div>
    </section>
  );
}

/* Illustration originale : petit assistant avec une toque, et des tuiles en verre. */
export function AssistantIllustration() {
  return (
    <div aria-hidden="true" className="relative mx-auto hidden h-56 w-full max-w-sm md:block">
      <span className="sc-glass sc-float absolute left-2 top-4 flex h-12 w-12 items-center justify-center rounded-2xl text-white">
        <CalendarDays className="h-6 w-6" />
      </span>
      <span className="sc-glass sc-float-delayed absolute left-0 top-28 flex h-12 w-12 items-center justify-center rounded-2xl text-white">
        <GraduationCap className="h-6 w-6" />
      </span>
      <span className="sc-glass sc-float-delayed absolute right-2 top-2 flex h-11 w-11 items-center justify-center rounded-2xl text-white">
        <MessageCircle className="h-5 w-5" />
      </span>
      <span className="sc-glass sc-float absolute bottom-2 left-16 flex h-11 w-11 items-center justify-center rounded-2xl text-white">
        <IdCard className="h-5 w-5" />
      </span>

      <svg viewBox="0 0 220 220" className="sc-float absolute right-6 top-4 h-52 w-52 drop-shadow-[0_20px_30px_rgba(20,10,80,0.45)]">
        <defs>
          <linearGradient id="sc-bot-body" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#ffffff" />
            <stop offset="1" stopColor="#dcd6ff" />
          </linearGradient>
          <linearGradient id="sc-bot-visor" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#2a1d6e" />
            <stop offset="1" stopColor="#4f31d6" />
          </linearGradient>
        </defs>
        {/* toque */}
        <polygon points="110,18 178,42 110,66 42,42" fill="#1f1554" />
        <rect x="84" y="46" width="52" height="16" rx="4" fill="#1f1554" />
        <line x1="170" y1="44" x2="174" y2="78" stroke="#fbbf24" strokeWidth="3" strokeLinecap="round" />
        <circle cx="174" cy="82" r="5" fill="#fbbf24" />
        {/* tête */}
        <rect x="52" y="58" width="116" height="92" rx="40" fill="url(#sc-bot-body)" />
        <rect x="66" y="78" width="88" height="50" rx="24" fill="url(#sc-bot-visor)" />
        <path d="M88 104 q8 -10 16 0" stroke="#7dd3fc" strokeWidth="5" fill="none" strokeLinecap="round" />
        <path d="M116 104 q8 -10 16 0" stroke="#7dd3fc" strokeWidth="5" fill="none" strokeLinecap="round" />
        <circle cx="48" cy="104" r="8" fill="#c4b5fd" />
        <circle cx="172" cy="104" r="8" fill="#c4b5fd" />
        {/* corps */}
        <rect x="74" y="152" width="72" height="48" rx="22" fill="url(#sc-bot-body)" />
        <circle cx="110" cy="176" r="11" fill="#6d4cff" />
        <path d="M104 176 l4 4 l8 -8" stroke="#fff" strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        {/* bras qui salue */}
        <rect x="146" y="150" width="16" height="36" rx="8" fill="#ece8ff" transform="rotate(-35 154 168)" />
      </svg>
    </div>
  );
}

/* -------------------------------------------------------------------------
   Carte de statistique (chiffre + icône colorée + vague douce)
   ------------------------------------------------------------------------- */
const tones = {
  violet: { tile: "bg-violet-100 text-violet-700", wave: "from-violet-200/70" },
  blue: { tile: "bg-sky-100 text-sky-700", wave: "from-sky-200/70" },
  green: { tile: "bg-emerald-100 text-emerald-700", wave: "from-emerald-200/70" },
  orange: { tile: "bg-orange-100 text-orange-600", wave: "from-orange-200/70" },
  pink: { tile: "bg-fuchsia-100 text-fuchsia-700", wave: "from-fuchsia-200/70" },
} as const;

export type StatTone = keyof typeof tones;

export function StatTile({
  icon,
  value,
  label,
  tone = "violet",
}: {
  icon: ReactNode;
  value: ReactNode;
  label: string;
  tone?: StatTone;
}) {
  const t = tones[tone];
  return (
    <div className="sc-card relative overflow-hidden p-5 transition duration-300 hover:-translate-y-0.5">
      <div
        aria-hidden="true"
        className={`pointer-events-none absolute -bottom-10 -right-6 h-24 w-40 rounded-full bg-gradient-to-l ${t.wave} to-transparent blur-2xl`}
      />
      <div className="relative flex items-center gap-4">
        <span
          aria-hidden="true"
          className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${t.tile}`}
        >
          {icon}
        </span>
        <div className="min-w-0">
          <p className="text-2xl font-bold tracking-tight text-[#1c1838]">{value}</p>
          <p className="truncate text-sm text-slate-500">{label}</p>
        </div>
      </div>
    </div>
  );
}
