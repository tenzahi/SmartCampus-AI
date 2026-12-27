import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const apiMocks = vi.hoisted(() => ({
  createTarif: vi.fn(),
  deleteTarif: vi.fn(),
  listAllTarifs: vi.fn(),
  listFormations: vi.fn(),
  listProgrammesPedagogiques: vi.fn(),
  updateTarif: vi.fn(),
}));
const authMocks = vi.hoisted(() => ({ useAuth: vi.fn() }));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  ...apiMocks,
}));
vi.mock("@/lib/AuthContext", () => authMocks);
vi.mock("@/components/ResponsablePage", () => ({
  default: ({ children }: { children: ReactNode }) => <main>{children}</main>,
}));

import ResponsableTarifsPage from "@/app/responsable/tarifs/page";

const tarif = {
  id: 9,
  programme_id: 3,
  programme_pedagogique_id: null,
  montant: 6500,
  devise: "TND",
  type_frais: "scolarite",
  description: null,
  annee_academique: "2026-2027",
  modalite_paiement: null,
  statut_publication: "brouillon",
  date_debut_validite: null,
  date_fin_validite: null,
};

describe("gestion des tarifs du responsable", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authMocks.useAuth.mockReturnValue({ token: "jeton", role: "responsable_nau" });
    apiMocks.listAllTarifs.mockResolvedValue([tarif]);
    apiMocks.listFormations.mockResolvedValue([
      { id: 3, nom: "Génie logiciel", etablissement: "IIT", niveau: "Ingénieur", description: null },
    ]);
    apiMocks.listProgrammesPedagogiques.mockResolvedValue([
      { id: 5, programme_id: 3, nom: "Programme 2026" },
    ]);
  });

  it("affiche aussi les brouillons avec leur formation", async () => {
    render(<ResponsableTarifsPage />);
    expect(await screen.findByRole("cell", { name: "Brouillon" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Génie logiciel (IIT)" })).toBeInTheDocument();
  });

  it("crée un tarif", async () => {
    const user = userEvent.setup();
    apiMocks.createTarif.mockResolvedValue(tarif);
    render(<ResponsableTarifsPage />);
    await screen.findByRole("option", { name: "Génie logiciel (IIT)" });
    await user.selectOptions(screen.getByLabelText("Formation"), "3");
    await user.type(screen.getByLabelText("Type de frais"), "inscription");
    await user.type(screen.getByLabelText("Année académique"), "2026-2027");
    await user.type(screen.getByLabelText("Montant"), "250.5");
    await user.click(screen.getByRole("button", { name: "Ajouter" }));
    expect(await screen.findByRole("status")).toHaveTextContent("enregistré");
    expect(apiMocks.createTarif).toHaveBeenCalledWith(
      expect.objectContaining({ programme_id: 3, type_frais: "inscription", montant: 250.5, devise: "TND", date_fin_validite: null }),
      "jeton",
    );
  });

  it("modifie un tarif", async () => {
    const user = userEvent.setup();
    apiMocks.updateTarif.mockResolvedValue(tarif);
    render(<ResponsableTarifsPage />);
    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    await user.selectOptions(screen.getByLabelText("Publication"), "publie");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() =>
      expect(apiMocks.updateTarif).toHaveBeenCalledWith(9, expect.objectContaining({ programme_id: 3, statut_publication: "publie" }), "jeton"),
    );
  });

  it("conserve le rattachement à un programme pédagogique", async () => {
    const user = userEvent.setup();
    apiMocks.listAllTarifs.mockResolvedValue([{ ...tarif, programme_id: null, programme_pedagogique_id: 5 }]);
    apiMocks.updateTarif.mockResolvedValue(tarif);
    render(<ResponsableTarifsPage />);
    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    expect(screen.getByLabelText("Formation")).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(apiMocks.updateTarif).toHaveBeenCalled());
    expect(apiMocks.updateTarif.mock.calls[0][1]).not.toHaveProperty("programme_id");
  });

  it("affiche l'erreur de l'API à la suppression", async () => {
    const user = userEvent.setup();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    apiMocks.deleteTarif.mockRejectedValue(new Error("Tarif ID 9 introuvable."));
    render(<ResponsableTarifsPage />);
    await user.click(await screen.findByRole("button", { name: "Supprimer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("introuvable");
    confirm.mockRestore();
  });
});
