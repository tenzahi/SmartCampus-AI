import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const apiMocks = vi.hoisted(() => ({
  decidePreinscription: vi.fn(),
  getPreinscriptionForReview: vi.fn(),
  listFormations: vi.fn(),
  listAllPreinscriptionsForReview: vi.fn(),
  listSpecialites: vi.fn(),
}));
const authMocks = vi.hoisted(() => ({ useAuth: vi.fn() }));
const routerMocks = vi.hoisted(() => ({ push: vi.fn() }));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  ...apiMocks,
}));
vi.mock("@/lib/AuthContext", () => authMocks);
vi.mock("@/components/ResponsablePage", () => ({
  default: ({ children }: { children: ReactNode }) => <main>{children}</main>,
}));
vi.mock("next/navigation", () => ({ useRouter: () => routerMocks }));
vi.mock("next/link", () => ({
  default: ({ children, href, ...props }: { children: ReactNode; href: string; [key: string]: unknown }) => <a href={href} {...props}>{children}</a>,
}));

import ResponsableCandidatesPage from "@/app/responsable/candidates/page";
import ResponsableCandidateDetailPage from "@/app/responsable/candidates/[id]/page";
import { ApiError } from "@/lib/api";

// Next.js 16 passe les params de page sous forme de Promise (lue avec use()) :
// on rend la page dans act() pour laisser React terminer la suspension.
async function renderDetail(id: string) {
  let view!: ReturnType<typeof render>;
  await act(async () => {
    view = render(<ResponsableCandidateDetailPage params={Promise.resolve({ id })} />);
  });
  return view;
}

const preinscription = {
  id: 12,
  user_id: 44,
  programme_id: 3,
  specialite_id: null,
  academic_year: "2026-2027",
  first_name: "Nadia",
  last_name: "Test",
  email: "nadia@example.com",
  phone: null,
  nationality: null,
  education_level: null,
  origin_institution: null,
  motivation: null,
  status: "submitted" as const,
  decision_comment: null,
  reviewed_by_user_id: null,
  submitted_at: null,
  reviewed_at: null,
  created_at: "2026-01-01T10:00:00Z",
  updated_at: "2026-01-01T10:00:00Z",
};

const detail = {
  ...preinscription,
  formation: { id: 3, nom: "Formation test", etablissement: "IIT", niveau: "Ingénieur" },
  specialite: null,
  documents_available: false,
  documents_unavailable_reason: "Les documents ne sont pas disponibles dans le parcours de préinscription.",
};

describe("responsable candidate dossier navigation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authMocks.useAuth.mockReturnValue({ token: "responsable-token", role: "responsable_nau" });
    apiMocks.listAllPreinscriptionsForReview.mockResolvedValue([preinscription]);
    apiMocks.listFormations.mockResolvedValue([{ id: 3, nom: "Formation test", etablissement: "IIT", niveau: "Ingénieur", description: null }]);
    apiMocks.listSpecialites.mockResolvedValue([]);
  });

  it("navigates from the candidate name and keeps decision actions available", async () => {
    const user = userEvent.setup();
    render(<ResponsableCandidatesPage />);

    const candidate = await screen.findByRole("link", { name: "Nadia Test" });
    expect(screen.getByRole("button", { name: "Accepter" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refuser" })).toBeInTheDocument();

    await user.click(candidate);
    expect(candidate).toHaveAttribute("href", "/responsable/candidates/12");
  });

  it("compte les dossiers par statut et filtre par statut, recherche et formation", async () => {
    const user = userEvent.setup();
    apiMocks.listFormations.mockResolvedValue([
      { id: 3, nom: "Formation test", etablissement: "IIT", niveau: "Ingénieur", description: null },
      { id: 4, nom: "Marketing", etablissement: "ISB", niveau: "Licence", description: null },
    ]);
    apiMocks.listAllPreinscriptionsForReview.mockResolvedValue([
      preinscription,
      { ...preinscription, id: 13, programme_id: 4, first_name: "Sami", email: "sami@example.com", status: "accepted" },
    ]);
    render(<ResponsableCandidatesPage />);

    // Par défaut, seuls les dossiers soumis sont affichés.
    expect(await screen.findByRole("link", { name: "Nadia Test" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Sami Test" })).not.toBeInTheDocument();
    expect(screen.getByText("Dossiers acceptés").parentElement).toHaveTextContent("1");

    await user.selectOptions(screen.getByLabelText("Statut"), "");
    expect(screen.getByRole("link", { name: "Sami Test" })).toBeInTheDocument();

    await user.type(screen.getByLabelText("Rechercher un candidat"), "SAMI");
    expect(screen.queryByRole("link", { name: "Nadia Test" })).not.toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Formation"), "3");
    expect(screen.getByText("Aucune demande ne correspond à ces critères.")).toBeInTheDocument();
  });

  it("navigates from the row without triggering a decision", async () => {
    const user = userEvent.setup();
    render(<ResponsableCandidatesPage />);
    const row = (await screen.findByRole("link", { name: "Nadia Test" })).closest("tr");
    expect(row).not.toBeNull();

    await user.click(row as HTMLTableRowElement);
    await waitFor(() => expect(routerMocks.push).toHaveBeenCalledWith("/responsable/candidates/12"));
    expect(apiMocks.decidePreinscription).not.toHaveBeenCalled();
  });

  it("shows the persisted dossier information and the controlled empty document state", async () => {
    apiMocks.getPreinscriptionForReview.mockResolvedValue(detail);
    await renderDetail("12");

    expect(await screen.findByRole("heading", { name: "Nadia Test" })).toBeInTheDocument();
    expect(screen.getByText("Formation test (3)")).toBeInTheDocument();
    expect(screen.getByText(detail.documents_unavailable_reason)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Retour aux candidats/ })).toHaveAttribute("href", "/responsable/candidates");
  });

  it("renders loading and authorization/not-found errors", async () => {
    apiMocks.getPreinscriptionForReview.mockImplementation(() => new Promise(() => undefined));
    await renderDetail("12");
    expect(screen.getByRole("status")).toHaveTextContent("Chargement du dossier");

    apiMocks.getPreinscriptionForReview.mockRejectedValueOnce(new ApiError("Accès refusé", 403));
    const { unmount } = await renderDetail("13");
    expect(await screen.findByText(/Accès refusé/)).toBeInTheDocument();
    unmount();

    apiMocks.getPreinscriptionForReview.mockRejectedValueOnce(new ApiError("Introuvable", 404));
    await renderDetail("14");
    expect(await screen.findByText("Dossier introuvable.")).toBeInTheDocument();
  });
});
