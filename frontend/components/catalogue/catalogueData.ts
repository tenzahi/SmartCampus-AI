import {
  getFormation,
  listPublicConditions,
  listPublicMatieres,
  listPublicProgrammesPedagogiques,
  listPublicSpecialites,
  listPublicTarifs,
  type ConditionAdmission,
  type Formation,
  type Matiere,
  type ProgrammePedagogique,
  type Specialite,
  type Tarif,
} from "@/lib/api";

export const NOT_PROVIDED = "Non renseigné";

export function formatMontant(montant: number | string, devise: string): string {
  const value = Number(montant);
  if (!Number.isFinite(value)) return NOT_PROVIDED;
  try {
    return new Intl.NumberFormat("fr-FR", { style: "currency", currency: devise || "TND" }).format(value);
  } catch {
    return `${value.toLocaleString("fr-FR")} ${devise ?? ""}`.trim();
  }
}

export function formatDate(value: string | null | undefined): string | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? null
    : new Intl.DateTimeFormat("fr-FR", { dateStyle: "long" }).format(date);
}

/** Période de validité affichable, ou null si aucune borne n'est renseignée. */
export function validityLabel(start: string | null, end: string | null): string | null {
  const from = formatDate(start);
  const to = formatDate(end);
  if (from && to) return `Valable du ${from} au ${to}`;
  if (from) return `Valable à partir du ${from}`;
  if (to) return `Valable jusqu'au ${to}`;
  return null;
}

/** Les prérequis sont repérés par le libellé libre `type_condition` (aucun champ dédié côté API). */
export function isPrerequisite(condition: Pick<ConditionAdmission, "type_condition">): boolean {
  return /pr[ée]\s?-?requis/i.test(condition.type_condition);
}

export type ProgrammeWithMatieres = ProgrammePedagogique & { matieres: Matiere[] };

export type FormationDetail = {
  formation: Formation;
  specialites: Specialite[];
  programmes: ProgrammeWithMatieres[];
  prerequisites: ConditionAdmission[];
  admissionConditions: ConditionAdmission[];
  tarifs: Tarif[];
};

export async function loadFormationDetail(id: number | string, token?: string | null): Promise<FormationDetail> {
  const formation = await getFormation(id, token);
  const [specialites, programmesRaw, conditions, tarifs] = await Promise.all([
    listPublicSpecialites(formation.id, token),
    listPublicProgrammesPedagogiques(formation.id, token),
    listPublicConditions(undefined, token),
    listPublicTarifs(token),
  ]);
  const programmes: ProgrammeWithMatieres[] = await Promise.all(
    programmesRaw.map(async (programme) => ({
      ...programme,
      matieres: await listPublicMatieres(programme.id, token),
    })),
  );
  const programmeIds = new Set(programmes.map((programme) => programme.id));
  const relevantConditions = conditions.filter(
    (condition) =>
      condition.programme_id === formation.id ||
      (condition.programme_pedagogique_id !== null && programmeIds.has(condition.programme_pedagogique_id)),
  );
  const relevantTarifs = tarifs.filter(
    (tarif) =>
      tarif.programme_id === formation.id ||
      (tarif.programme_pedagogique_id !== null && programmeIds.has(tarif.programme_pedagogique_id)),
  );
  return {
    formation,
    specialites,
    programmes,
    prerequisites: relevantConditions.filter(isPrerequisite),
    admissionConditions: relevantConditions.filter((condition) => !isPrerequisite(condition)),
    tarifs: relevantTarifs,
  };
}

export function preRegistrationHref(formationId: number | string): string {
  return `/candidate/pre-registration?formation=${encodeURIComponent(String(formationId))}`;
}

export function groupBy<T, K extends string | number>(items: T[], key: (item: T) => K): Map<K, T[]> {
  const groups = new Map<K, T[]>();
  for (const item of items) {
    const k = key(item);
    groups.set(k, [...(groups.get(k) ?? []), item]);
  }
  return groups;
}
