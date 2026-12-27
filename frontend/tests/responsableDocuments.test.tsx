import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const apiMocks = vi.hoisted(() => ({
  getIndexationSuivi: vi.fn(),
  listDocuments: vi.fn(),
  listFormations: vi.fn(),
  listProgrammesPedagogiques: vi.fn(),
  uploadDocument: vi.fn(),
  uploadDocumentVersion: vi.fn(),
  reindexDocument: vi.fn(),
  deleteDocument: vi.fn(),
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

import ResponsableDocumentsPage from "@/app/responsable/documents/page";

const documentItem = {
  id: 7,
  filename: "abc.pdf",
  original_filename: "brochure.pdf",
  content_type: "application/pdf",
  file_size: 2048,
  programme_id: 3,
  programme_pedagogique_id: null,
  current_version: 1,
  indexed_version: 1,
  status: "indexed",
  indexing_error: null,
  uploaded_by: 1,
  created_at: "2026-12-20T10:00:00Z",
  updated_at: "2026-12-20T10:00:00Z",
};
const failed = { ...documentItem, status: "failed", indexed_version: null, indexing_error: "Ollama indisponible" };
const pdf = () => new File(["%PDF-1.4"], "brochure.pdf", { type: "application/pdf" });

async function fillAndSubmit(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByRole("option", { name: "Génie logiciel" });
  await user.selectOptions(screen.getByLabelText("Formation"), "3");
  await user.upload(screen.getByLabelText("Fichier à déposer"), pdf());
  await user.click(screen.getByRole("button", { name: "Déposer le document" }));
}

describe("gestion documentaire du responsable", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authMocks.useAuth.mockReturnValue({ token: "jeton", role: "responsable_nau" });
    apiMocks.listDocuments.mockResolvedValue([documentItem]);
    apiMocks.getIndexationSuivi.mockResolvedValue({
      total_documents: 1,
      a_jour: 1,
      en_attente: 0,
      en_echec: 0,
      chunks_actifs: 24,
      derniere_indexation: "2026-12-20T10:00:00Z",
      documents: [{ document_id: 7, chunks_actifs: 24, derniere_indexation: "2026-12-20T10:00:00Z" }],
    });
    apiMocks.listFormations.mockResolvedValue([
      { id: 3, nom: "Génie logiciel", etablissement: "IIT", niveau: "Ingénieur", description: null },
      { id: 4, nom: "Marketing", etablissement: "ISB", niveau: "Licence", description: null },
    ]);
    apiMocks.listProgrammesPedagogiques.mockResolvedValue([]);
  });

  it("affiche le document, sa formation et son statut", async () => {
    render(<ResponsableDocumentsPage />);
    expect(await screen.findByText("brochure.pdf")).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: /Génie logiciel/ })).toBeInTheDocument();
    expect(screen.getByText("Indexé")).toBeInTheDocument();
  });

  it("affiche le suivi de la base vectorielle", async () => {
    render(<ResponsableDocumentsPage />);
    expect(await screen.findByText(/24 extrait\(s\)/)).toBeInTheDocument();
    expect(screen.getByText("Extraits dans la base vectorielle").parentElement).toHaveTextContent("24");
    expect(screen.getByText("Documents à jour").parentElement).toHaveTextContent("1");
  });

  it("ne propose que les formations de l'établissement choisi", async () => {
    const user = userEvent.setup();
    render(<ResponsableDocumentsPage />);
    await screen.findByRole("option", { name: "Génie logiciel" });
    await user.selectOptions(screen.getByLabelText("Établissement"), "ISB");
    expect(screen.getByRole("option", { name: "Marketing" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Génie logiciel" })).not.toBeInTheDocument();
  });

  it("dépose un document rattaché à une formation", async () => {
    const user = userEvent.setup();
    apiMocks.uploadDocument.mockResolvedValue(documentItem);
    render(<ResponsableDocumentsPage />);
    await fillAndSubmit(user);
    expect(await screen.findByRole("status")).toHaveTextContent("enregistré et indexé");
    expect(apiMocks.uploadDocument).toHaveBeenCalledWith(expect.any(File), "IIT", 3, "jeton", undefined);
  });

  it("signale l'échec d'indexation au lieu d'un succès", async () => {
    const user = userEvent.setup();
    apiMocks.uploadDocument.mockResolvedValue(failed);
    apiMocks.listDocuments.mockResolvedValue([failed]);
    render(<ResponsableDocumentsPage />);
    await fillAndSubmit(user);
    expect(await screen.findByRole("alert")).toHaveTextContent("indexation a échoué");
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.getByText("Échec")).toBeInTheDocument();
  });

  it("refuse un format non autorisé", async () => {
    const user = userEvent.setup({ applyAccept: false });
    render(<ResponsableDocumentsPage />);
    await screen.findByText("brochure.pdf");
    await user.upload(screen.getByLabelText("Fichier à déposer"), new File(["x"], "virus.exe"));
    expect(screen.getByRole("alert")).toHaveTextContent("Format non autorisé");
    expect(screen.getByRole("button", { name: "Déposer le document" })).toBeDisabled();
  });

  it("envoie une nouvelle version et réindexe", async () => {
    const user = userEvent.setup();
    apiMocks.uploadDocumentVersion.mockResolvedValue({ ...documentItem, current_version: 2, indexed_version: 2 });
    apiMocks.reindexDocument.mockResolvedValue(documentItem);
    render(<ResponsableDocumentsPage />);
    await user.upload(await screen.findByLabelText("Version"), pdf());
    expect(await screen.findByRole("status")).toHaveTextContent("La version 2");
    expect(apiMocks.uploadDocumentVersion).toHaveBeenCalledWith(7, expect.any(File), "jeton");
    await user.click(await screen.findByRole("button", { name: "Réindexer" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("a été réindexé"));
  });

  it("supprime uniquement après confirmation", async () => {
    const user = userEvent.setup();
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    apiMocks.deleteDocument.mockResolvedValue(null);
    render(<ResponsableDocumentsPage />);
    await user.click(await screen.findByRole("button", { name: "Supprimer" }));
    expect(apiMocks.deleteDocument).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Supprimer" }));
    await waitFor(() => expect(apiMocks.deleteDocument).toHaveBeenCalledWith(7, "jeton"));
    confirm.mockRestore();
  });
});
