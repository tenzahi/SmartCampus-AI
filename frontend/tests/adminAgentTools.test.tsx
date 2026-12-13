import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AgentTool } from "@/lib/api";

const apiMocks = vi.hoisted(() => ({
  listAgentTools: vi.fn(),
  updateAgentTool: vi.fn(),
  getAgentToolJournal: vi.fn(),
}));
const authMocks = vi.hoisted(() => ({
  useAuth: vi.fn(),
}));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  ...apiMocks,
}));
vi.mock("@/lib/AuthContext", () => authMocks);
vi.mock("@/components/WorkspaceIcon", () => ({
  default: () => null,
}));

import AdminAgentToolsPage from "@/app/admin/agent-tools/page";

function tool(name: string, overrides: Partial<AgentTool> = {}): AgentTool {
  return {
    name,
    description: "description pour le modèle",
    mutates: false,
    enabled: true,
    roles: ["visiteur", "candidate"],
    max_calls_per_hour: 30,
    customized: false,
    updated_at: null,
    updated_by_email: null,
    ...overrides,
  };
}

const journal = {
  items: [
    {
      id: 2,
      created_at: "2026-12-13T15:00:00Z",
      tool_name: "detail_formation",
      role: "candidate",
      decision: "limite_atteinte",
      duration_ms: 0,
      conversation_id: "c1",
      arguments: { nom: "Génie Informatique" },
    },
    {
      id: 1,
      created_at: "2026-12-13T14:59:00Z",
      tool_name: "rechercher_documents",
      role: "visiteur",
      decision: "execute",
      duration_ms: 812,
      conversation_id: "c1",
      arguments: { question: "frais" },
    },
  ],
  decisions: { execute: 1, limite_atteinte: 1 },
};

describe("page Outils de l’agent (SA-67)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authMocks.useAuth.mockReturnValue({ token: "admin-token" });
    apiMocks.listAgentTools.mockResolvedValue([
      tool("detail_formation"),
      tool("rechercher_documents", {
        enabled: false,
        roles: ["candidate"],
        max_calls_per_hour: 10,
        customized: true,
        updated_at: "2026-12-13T10:00:00Z",
        updated_by_email: "admin@example.com",
      }),
    ]);
    apiMocks.getAgentToolJournal.mockResolvedValue(journal);
  });

  it("affiche les outils avec des noms clairs et le journal", async () => {
    render(<AdminAgentToolsPage />);

    const fiche = await screen.findByRole("article", { name: "Fiche d’une formation" });
    expect(within(fiche).getByText("Réglage par défaut")).toBeInTheDocument();
    expect(within(fiche).getByRole("switch")).toHaveAttribute("aria-checked", "true");

    const recherche = screen.getByRole("article", { name: "Recherche dans les documents officiels" });
    expect(within(recherche).getByRole("switch")).toHaveAttribute("aria-checked", "false");
    expect(within(recherche).getByRole("checkbox", { name: /Visiteurs/ })).not.toBeChecked();
    expect(within(recherche).getByRole("checkbox", { name: /Candidats/ })).toBeChecked();
    expect(within(recherche).getByText(/par admin@example.com/)).toBeInTheDocument();

    const table = await screen.findByRole("table");
    expect(within(table).getByText("Génie Informatique", { exact: false })).toBeInTheDocument();
    expect(within(table).getByText("812 ms")).toBeInTheDocument();
    const decisions = screen.getByRole("list", { name: "Décisions enregistrées" });
    expect(within(decisions).getByText("Limite atteinte : 1")).toBeInTheDocument();
    expect(apiMocks.getAgentToolJournal).toHaveBeenCalledWith({ tool_name: undefined, limit: 50 }, "admin-token");
  });

  it("enregistre un réglage modifié", async () => {
    const user = userEvent.setup();
    apiMocks.updateAgentTool.mockImplementation(async (name: string, settings) =>
      tool(name, { ...settings, customized: true, updated_by_email: "admin@example.com", updated_at: "2026-12-13T16:00:00Z" }),
    );
    render(<AdminAgentToolsPage />);

    const fiche = await screen.findByRole("article", { name: "Fiche d’une formation" });
    expect(within(fiche).queryByRole("button", { name: "Enregistrer" })).not.toBeInTheDocument();

    await user.click(within(fiche).getByRole("switch"));
    await user.click(within(fiche).getByRole("checkbox", { name: /Visiteurs/ }));
    const appels = within(fiche).getByLabelText("Appels par heure, par conversation");
    await user.clear(appels);
    await user.type(appels, "5");
    await user.click(within(fiche).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() =>
      expect(apiMocks.updateAgentTool).toHaveBeenCalledWith(
        "detail_formation",
        { enabled: false, roles: ["candidate"], max_calls_per_hour: 5 },
        "admin-token",
      ),
    );
    expect(await screen.findByText("Réglage enregistré : Fiche d’une formation.")).toBeInTheDocument();
    expect(within(fiche).queryByRole("button", { name: "Enregistrer" })).not.toBeInTheDocument();
  });

  it("refuse une limite hors des bornes et prévient si aucun profil n’est coché", async () => {
    const user = userEvent.setup();
    render(<AdminAgentToolsPage />);
    const fiche = await screen.findByRole("article", { name: "Fiche d’une formation" });

    const appels = within(fiche).getByLabelText("Appels par heure, par conversation");
    await user.clear(appels);
    await user.type(appels, "0");
    expect(within(fiche).getByRole("button", { name: "Enregistrer" })).toBeDisabled();

    await user.click(within(fiche).getByRole("checkbox", { name: /Visiteurs/ }));
    await user.click(within(fiche).getByRole("checkbox", { name: /Candidats/ }));
    expect(within(fiche).getByText(/Aucun profil n’est coché/)).toBeInTheDocument();

    await user.click(within(fiche).getByRole("button", { name: "Annuler" }));
    expect(within(fiche).getByLabelText("Appels par heure, par conversation")).toHaveValue(30);
    expect(apiMocks.updateAgentTool).not.toHaveBeenCalled();
  });

  it("filtre le journal par outil et affiche les erreurs", async () => {
    const user = userEvent.setup();
    render(<AdminAgentToolsPage />);
    await screen.findByRole("table");

    apiMocks.getAgentToolJournal.mockRejectedValueOnce(new Error("Accès refusé."));
    await user.selectOptions(screen.getByRole("combobox", { name: "Outil" }), "detail_formation");
    await waitFor(() =>
      expect(apiMocks.getAgentToolJournal).toHaveBeenLastCalledWith(
        { tool_name: "detail_formation", limit: 50 },
        "admin-token",
      ),
    );
    expect(await screen.findByText("Accès refusé.")).toBeInTheDocument();
  });
});
