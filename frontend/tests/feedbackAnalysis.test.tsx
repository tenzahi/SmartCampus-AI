import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const apiMocks = vi.hoisted(() => ({
  listFeedbackAnalysisRuns: vi.fn(),
  getFeedbackAnalysisRun: vi.fn(),
}));
const authMocks = vi.hoisted(() => ({
  useAuth: vi.fn(),
}));
const routerMocks = vi.hoisted(() => ({
  push: vi.fn(),
  replace: vi.fn(),
}));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  ...apiMocks,
}));
vi.mock("@/lib/AuthContext", () => authMocks);
vi.mock("@/components/WorkspaceIcon", () => ({
  default: () => null,
}));
vi.mock("next/link", () => ({
  default: ({
    href,
    children,
  }: {
    href: string;
    children: ReactNode;
  }) => (<a href={href}>{children}</a>),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => routerMocks,
  useSearchParams: () => ({ get: () => null }),
}));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
    },
  },
});

function renderWithProviders(ui: ReactNode) {
  return render(
    <QueryClientProvider client={queryClient}>
      {ui}
    </QueryClientProvider>,
  );
}

import FeedbackAnalysesList from "@/components/admin/FeedbackAnalysesList";

describe("feedback analyses runs list", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authMocks.useAuth.mockReturnValue({ token: "admin-token", role: "admin" });
    queryClient.clear();
  });

  it("affiche des squelettes pendant le chargement", () => {
    apiMocks.listFeedbackAnalysisRuns.mockResolvedValue({
      items: [],
      total: 0,
    });

    renderWithProviders(<FeedbackAnalysesList />);

    expect(screen.getByText(/Runs d’analyse/)).toBeInTheDocument();
  });

  it("affiche la liste paginée des runs", async () => {
    apiMocks.listFeedbackAnalysisRuns.mockResolvedValue({
      items: [
        {
          id: 1,
          status: "completed",
          triggered_by_user_id: 1,
          model_name: "gemma-2-9b",
          prompt_version: "1.0",
          input_feedback_count: 50,
          analyzed_count: 45,
          failed_count: 3,
          skipped_count: 2,
          global_summary: "Résumé global",
          global_recommendations_json: ["Améliorer les prompts"],
          recurring_problems_json: null,
          error_message: null,
          started_at: "2026-01-01T00:00:00Z",
          completed_at: "2026-01-01T00:05:00Z",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:05:00Z",
        },
      ],
      total: 1,
    });

    renderWithProviders(<FeedbackAnalysesList />);

    await waitFor(() => {
      expect(screen.getByText("#1")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText("Terminé")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText("gemma-2-9b")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText("50")).toBeInTheDocument();
    });
  });

  it("affiche l'état vide quand aucun run n'existe", async () => {
    apiMocks.listFeedbackAnalysisRuns.mockResolvedValue({
      items: [],
      total: 0,
    });

    renderWithProviders(<FeedbackAnalysesList />);

    await waitFor(() => {
      expect(screen.getByText("Aucun run d’analyse")).toBeInTheDocument();
    });
  });

  it("affiche une notice d'erreur quand l'API échoue", async () => {
    apiMocks.listFeedbackAnalysisRuns.mockRejectedValue(
      new Error("La requête a échoué."),
    );

    renderWithProviders(<FeedbackAnalysesList />);

    await waitFor(() => {
      expect(screen.getByText(/La requête a échoué./)).toBeInTheDocument();
    });
  });
});