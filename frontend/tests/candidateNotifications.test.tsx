import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { CandidateNotifications } from "@/lib/api";

const apiMocks = vi.hoisted(() => ({
  getCandidateNotifications: vi.fn(),
}));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  ...apiMocks,
}));

import CandidateNotificationsCard from "@/components/notifications/CandidateNotificationsCard";
import NotificationBell from "@/components/notifications/NotificationBell";
import { ADVICE_RETRY_DELAY_MS } from "@/components/notifications/useCandidateNotifications";

function reponse(overrides: Partial<CandidateNotifications> = {}): CandidateNotifications {
  return {
    notifications: [
      {
        id: "preinscription-incomplete-4",
        type: "dossier_incomplet",
        priorite: "haute",
        titre: "Dossier de préinscription incomplet",
        message: "Votre dossier pour « Master Data Science » est incomplet : il manque téléphone.",
        action: { libelle: "Compléter mon dossier", lien: "/candidate/pre-registration?formation=7" },
      },
      {
        id: "rendez-vous-2",
        type: "rappel",
        priorite: "moyenne",
        titre: "Rappel de rendez-vous",
        message: "Votre rendez-vous est prévu le 12/01/2027 à 10h00 (Bureau NAU).",
        action: { libelle: "Voir le rendez-vous", lien: "/candidate/appointments" },
      },
      {
        id: "profil-orientation-vide",
        type: "information",
        priorite: "basse",
        titre: "Complétez votre profil d'orientation",
        message: "Indiquez votre diplôme pour recevoir des recommandations.",
        action: null,
      },
    ],
    compteur: { haute: 1, moyenne: 1, basse: 1, total: 3 },
    conseil: { message: "Complétez d'abord votre téléphone.", source: "ia" },
    ...overrides,
  };
}

beforeEach(() => {
  apiMocks.getCandidateNotifications.mockReset();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("Carte des notifications du candidat", () => {
  it("affiche le conseil IA, les priorités et les actions recommandées", async () => {
    apiMocks.getCandidateNotifications.mockResolvedValue(reponse());
    render(<CandidateNotificationsCard token="jwt" />);

    expect(screen.getByRole("status")).toHaveTextContent("Analyse de votre dossier");
    expect(await screen.findByText("Complétez d'abord votre téléphone.")).toBeInTheDocument();
    expect(screen.getByText("Rédigé par l’IA")).toBeInTheDocument();
    expect(apiMocks.getCandidateNotifications).toHaveBeenCalledWith("jwt");

    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(within(items[0]).getByText("Priorité haute")).toBeInTheDocument();
    expect(within(items[1]).getByText("Priorité moyenne")).toBeInTheDocument();
    expect(within(items[2]).getByText("Priorité basse")).toBeInTheDocument();
    expect(within(items[0]).getByRole("link", { name: "Compléter mon dossier" })).toHaveAttribute(
      "href",
      "/candidate/pre-registration?formation=7",
    );
    expect(within(items[2]).queryByRole("link")).not.toBeInTheDocument();
    expect(screen.getByText(/3 à suivre/)).toHaveTextContent("1 urgente");
  });

  it("relit les notifications jusqu’à ce que le conseil de l’IA soit prêt", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    apiMocks.getCandidateNotifications
      .mockResolvedValueOnce(
        reponse({ conseil: { message: "Priorité du moment : dossier incomplet.", source: "regles" } }),
      )
      .mockResolvedValueOnce(reponse());
    render(<CandidateNotificationsCard token="jwt" />);

    expect(await screen.findByText("Conseil automatique")).toBeInTheDocument();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(ADVICE_RETRY_DELAY_MS);
    });
    expect(await screen.findByText("Rédigé par l’IA")).toBeInTheDocument();
    expect(apiMocks.getCandidateNotifications).toHaveBeenCalledTimes(2);
  });

  it("indique un dossier à jour", async () => {
    apiMocks.getCandidateNotifications.mockResolvedValue(
      reponse({
        notifications: [],
        compteur: { haute: 0, moyenne: 0, basse: 0, total: 0 },
        conseil: { message: "Votre dossier est à jour.", source: "regles" },
      }),
    );
    render(<CandidateNotificationsCard token="jwt" />);
    expect(await screen.findByText(/votre dossier est à jour\.$/i, { selector: "p.text-emerald-900" }))
      .toBeInTheDocument();
    expect(apiMocks.getCandidateNotifications).toHaveBeenCalledTimes(1);
  });

  it("affiche une erreur claire si le serveur ne répond pas", async () => {
    apiMocks.getCandidateNotifications.mockRejectedValue(new Error("réseau"));
    render(<CandidateNotificationsCard token="jwt" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Impossible de charger vos notifications");
  });
});

describe("Cloche de notifications", () => {
  it("affiche le nombre de notifications et ouvre l’aperçu", async () => {
    const user = userEvent.setup();
    apiMocks.getCandidateNotifications.mockResolvedValue(reponse());
    render(<NotificationBell token="jwt" />);

    const bell = await screen.findByRole("button", { name: /3 à suivre, dont 1 urgente/ });
    expect(bell).toHaveTextContent("3");
    expect(bell).toHaveAttribute("aria-expanded", "false");

    await user.click(bell);
    const panel = screen.getByRole("region", { name: "Aperçu des notifications" });
    expect(within(panel).getByText("Dossier de préinscription incomplet")).toBeInTheDocument();
    expect(within(panel).getByRole("link", { name: "Voir toutes les notifications et le conseil" }))
      .toHaveAttribute("href", "/candidate/dashboard#notifications");

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("region", { name: "Aperçu des notifications" })).not.toBeInTheDocument();
    expect(bell).toHaveFocus();
  });

  it("disparaît si les notifications sont indisponibles", async () => {
    apiMocks.getCandidateNotifications.mockRejectedValue(new Error("réseau"));
    const { container } = render(<NotificationBell token="jwt" />);
    await waitFor(() => expect(apiMocks.getCandidateNotifications).toHaveBeenCalled());
    await waitFor(() => expect(container).toBeEmptyDOMElement());
  });

  it("ne demande rien sans connexion", () => {
    const { container } = render(<NotificationBell token={null} />);
    expect(container).toBeEmptyDOMElement();
    expect(apiMocks.getCandidateNotifications).not.toHaveBeenCalled();
  });
});
