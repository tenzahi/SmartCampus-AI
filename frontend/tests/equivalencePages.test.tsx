import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const apiMocks = vi.hoisted(() => ({
  compareEquivalenceRequest: vi.fn(),
  createEquivalenceReport: vi.fn(),
  createEquivalenceRequest: vi.fn(),
  getEquivalenceReport: vi.fn(),
  getEquivalenceRequest: vi.fn(),
  listEquivalenceReports: vi.fn(),
  listEquivalenceRequests: vi.fn(),
  listExtractedCourses: vi.fn(),
  listProgrammesPedagogiques: vi.fn(),
  updateExtractedCourse: vi.fn(),
  uploadEquivalenceDocument: vi.fn(),
}));
const authMocks = vi.hoisted(() => ({
  useAuth: vi.fn(),
}));
const routerMocks = vi.hoisted(() => ({
  push: vi.fn(),
}));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  ...apiMocks,
}));
vi.mock("@/lib/AuthContext", () => authMocks);
vi.mock("@/components/CandidatePage", () => ({
  default: ({ children }: { children: ReactNode }) => <main>{children}</main>,
}));
vi.mock("next/navigation", () => ({
  useRouter: () => routerMocks,
}));

import EquivalenceComparisonPanel from "@/components/equivalence/EquivalenceComparisonPanel";
import EquivalenceReportPanel from "@/components/equivalence/EquivalenceReportPanel";
import EquivalenceRequestPanel from "@/components/equivalence/EquivalenceRequestPanel";

const request = {
  id: 7,
  origin_institution: "Université Exemple",
  origin_country: "Tunisie",
  origin_degree: "Licence informatique",
  origin_level: "Licence",
  graduation_year: 2024,
  status: "draft" as const,
  created_at: "2026-02-01T10:00:00Z",
  updated_at: "2026-02-01T10:00:00Z",
};

const course = {
  id: 12,
  document_id: 3,
  course_name: "Algorithmique",
  course_code: "ALG101",
  credits: 5,
  hours: 45,
  grade: 15,
  description: "Algorithmes et structures de données.",
  competencies: ["Analyser un problème"],
  correction_status: "pending" as const,
  created_at: "2026-02-01T10:00:00Z",
  updated_at: "2026-02-01T10:00:00Z",
};

const comparison = {
  request_id: 7,
  programme_pedagogique_id: 21,
  programme_name: "Cycle ingénieur informatique",
  academic_year: "2026-2027",
  status: "compared" as const,
  overall_score: 87.5,
  candidate_course_count: 1,
  official_course_count: 1,
  matched_count: 1,
  partial_count: 0,
  missing_count: 0,
  comparisons: [
    {
      official_course_id: 91,
      official_course_code: "INF101",
      official_course_name: "Algorithmique",
      official_credits: 5,
      official_hours: 45,
      candidate_course_id: 12,
      candidate_course_code: "ALG101",
      candidate_course_name: "Algorithmique",
      candidate_credits: 5,
      candidate_hours: 45,
      closest_candidate_course_id: 12,
      status: "matched" as const,
      score: 87.5,
      closest_candidate_score: 87.5,
      closest_candidate_content_score: 87.5,
      criteria: [],
      explanation: "Les contenus sont proches.",
    },
  ],
  unmatched_candidate_courses: [],
  incomplete_candidate_courses: [],
  criterion_weights: {
    content: 0.5,
    competencies: 0.2,
    credits: 0.15,
    hours: 0.15,
  },
  methodology: "Méthode définie par le service.",
  warnings: [],
  decision_notice: "Résultat indicatif uniquement.",
};

const reportSummary = {
  id: 31,
  request_id: 7,
  programme_pedagogique_id: 21,
  programme_name: "Cycle ingénieur informatique",
  academic_year: "2026-2027",
  comparison_status: "compared" as const,
  overall_score: 87.5,
  status: "à examiner" as const,
  generated_at: "2026-02-02T10:00:00Z",
  decision_by_user_id: null,
  decision_at: null,
  decision_comment: null,
};

describe("candidate equivalence pages", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authMocks.useAuth.mockReturnValue({
      token: "candidate-token",
      user: {
        id: 14,
        email: "candidate@example.com",
        full_name: "Candidate Test",
        role: "candidate",
      },
    });
    routerMocks.push.mockReset();
    apiMocks.listEquivalenceRequests.mockResolvedValue([request]);
    apiMocks.listExtractedCourses.mockResolvedValue([course]);
    apiMocks.listProgrammesPedagogiques.mockResolvedValue([
      {
        id: 21,
        programme_id: 4,
        specialite_id: null,
        nom: "Cycle ingénieur informatique",
        annee_academique: "2026-2027",
        niveau_etude: "Ingénieur",
        description: null,
        actif: true,
        created_at: null,
        updated_at: null,
      },
    ]);
    apiMocks.listEquivalenceReports.mockResolvedValue([]);
    apiMocks.getEquivalenceRequest.mockResolvedValue(request);
    apiMocks.compareEquivalenceRequest.mockResolvedValue(comparison);
    apiMocks.updateExtractedCourse.mockResolvedValue(course);
    apiMocks.uploadEquivalenceDocument.mockResolvedValue({
      id: 3,
      request_id: 7,
      document_type: "transcript",
      original_filename: "releve.pdf",
      size_bytes: 32,
      mime_type: "application/pdf",
      sha256: "a".repeat(64),
      status: "extracted",
      created_at: "2026-02-01T10:00:00Z",
      updated_at: "2026-02-01T10:00:00Z",
    });
    apiMocks.createEquivalenceReport.mockResolvedValue({
      ...reportSummary,
      comparison,
      decision_history: [],
    });
    apiMocks.createEquivalenceRequest.mockResolvedValue({
      ...request,
      id: 8,
      graduation_year: null,
    });
  });

  it("creates a dossier using the real request fields", async () => {
    const user = userEvent.setup();
    apiMocks.listEquivalenceRequests.mockResolvedValue([]);
    apiMocks.listExtractedCourses.mockResolvedValue([]);
    render(<EquivalenceRequestPanel />);

    await user.type(
      screen.getByLabelText("Établissement d’origine"),
      "Université Exemple",
    );
    await user.type(screen.getByLabelText("Pays d’origine"), "Tunisie");
    await user.type(screen.getByLabelText("Diplôme obtenu"), "Licence");
    await user.type(screen.getByLabelText("Niveau d’études"), "Licence");
    await user.click(screen.getByRole("button", { name: "Créer le dossier" }));

    await waitFor(() => {
      expect(apiMocks.createEquivalenceRequest).toHaveBeenCalledWith(
        {
          origin_institution: "Université Exemple",
          origin_country: "Tunisie",
          origin_degree: "Licence",
          origin_level: "Licence",
          graduation_year: null,
        },
        "candidate-token",
      );
    });
    expect(await screen.findByText("Votre dossier d’équivalence a été créé.")).toBeInTheDocument();
  });

  it("saves extracted course corrections and launches comparison", async () => {
    const user = userEvent.setup();
    render(<EquivalenceRequestPanel initialRequestId="7" />);

    const courseName = await screen.findByLabelText("Nom de matière 12");
    await user.clear(courseName);
    await user.type(courseName, "Algorithmique avancée");
    await user.click(
      screen.getByRole("button", { name: "Enregistrer les corrections" }),
    );

    await waitFor(() => {
      expect(apiMocks.updateExtractedCourse).toHaveBeenCalledWith(
        7,
        12,
        { course_name: "Algorithmique avancée" },
        "candidate-token",
      );
    });
    await user.click(
      screen.getByRole("button", { name: /Continuer vers la comparaison/ }),
    );
    expect(routerMocks.push).toHaveBeenCalledWith(
      "/candidate/equivalence/7/comparison",
    );
  });

  it("uploads a supported document and shows the backend extraction status", async () => {
    const user = userEvent.setup();
    render(<EquivalenceRequestPanel initialRequestId="7" />);
    const file = new File(["pdf content"], "releve.pdf", {
      type: "application/pdf",
    });

    await screen.findByRole("button", { name: /Licence informatique/ });
    await user.upload(screen.getByLabelText("Choisir un fichier"), file);
    await user.click(screen.getByRole("button", { name: "Déposer" }));

    await waitFor(() => {
      expect(apiMocks.uploadEquivalenceDocument).toHaveBeenCalledWith(
        7,
        "transcript",
        file,
        "candidate-token",
      );
    });
    expect(await screen.findByText("releve.pdf")).toBeInTheDocument();
    expect(await screen.findByText("Extraction terminée")).toBeInTheDocument();
  });

  it("shows the backend score and creates a report from its result", async () => {
    const user = userEvent.setup();
    render(<EquivalenceComparisonPanel requestId="7" />);

    await user.click(
      await screen.findByRole("button", { name: "Lancer la comparaison" }),
    );
    expect(
      await screen.findByText("87,5%", { exact: true }),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("option", {
        name: /Cycle ingénieur informatique/,
      }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Générer le rapport" }));
    await waitFor(() => {
      expect(apiMocks.createEquivalenceReport).toHaveBeenCalledWith(
        7,
        21,
        "candidate-token",
      );
    });
    expect(routerMocks.push).toHaveBeenCalledWith(
      "/candidate/equivalence/7/report?report_id=31",
    );
  });

  it("shows report data and keeps the human decision read-only", async () => {
    apiMocks.listEquivalenceReports.mockResolvedValue([reportSummary]);
    apiMocks.getEquivalenceReport.mockResolvedValue({
      ...reportSummary,
      comparison,
      decision_history: [],
    });
    render(<EquivalenceReportPanel requestId="7" reportId="31" />);

    expect(await screen.findByText("Candidate Test")).toBeInTheDocument();
    expect(
      (await screen.findAllByText("À examiner par le responsable")).length,
    ).toBeGreaterThan(0);
    expect(await screen.findByText("Résultat indicatif uniquement.")).toBeInTheDocument();
    expect(
      screen.getByText(/Seul le responsable habilité peut modifier ce statut/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /valider|refuser/i })).not.toBeInTheDocument();
    expect(apiMocks.getEquivalenceReport).toHaveBeenCalledWith(
      7,
      31,
      "candidate-token",
    );
  });
});
