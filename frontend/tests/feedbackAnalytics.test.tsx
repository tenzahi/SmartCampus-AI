import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const apiMocks = vi.hoisted(() => ({
  getFeedbackAnalyticsSummary: vi.fn(),
  getFeedbackAnalyticsTrend: vi.fn(),
  getFeedbackAnalyticsReasons: vi.fn(),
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
  }) => <a href={href}>{children}</a>,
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

import FeedbackAnalyticsDashboard from "@/components/admin/FeedbackAnalyticsDashboard";

describe("feedback analytics dashboard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authMocks.useAuth.mockReturnValue({ token: "admin-token", role: "admin" });
    queryClient.clear();
  });

  it("affiche des squelettes pendant le chargement", () => {
    apiMocks.getFeedbackAnalyticsSummary.mockResolvedValue({
      total: 0,
      useful: 0,
      not_useful: 0,
      reasons: { incorrect: 0, incomplete: 0, irrelevant: 0 },
    });
    apiMocks.getFeedbackAnalyticsTrend.mockResolvedValue({ trend: [] });
    apiMocks.getFeedbackAnalyticsReasons.mockResolvedValue({
      reasons: { incorrect: 0, incomplete: 0, irrelevant: 0 },
    });

    renderWithProviders(<FeedbackAnalyticsDashboard />);

    expect(screen.getByText(/Statistiques des feedbacks/)).toBeInTheDocument();
    expect(screen.getByText(/Analyse des retours candidats/)).toBeInTheDocument();
    expect(screen.getByText(/Voir les analyses d'IA/)).toBeInTheDocument();
  });

  it("affiche les cartes statistiques une fois les données chargées", async () => {
    apiMocks.getFeedbackAnalyticsSummary.mockResolvedValue({
      total: 120,
      useful: 80,
      not_useful: 40,
      reasons: { incorrect: 15, incomplete: 15, irrelevant: 10 },
    });
    apiMocks.getFeedbackAnalyticsTrend.mockResolvedValue({ trend: [] });
    apiMocks.getFeedbackAnalyticsReasons.mockResolvedValue({
      reasons: { incorrect: 15, incomplete: 15, irrelevant: 10 },
    });

    renderWithProviders(<FeedbackAnalyticsDashboard />);

    await waitFor(() => {
      expect(screen.getByText("120")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText("Total feedbacks")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText("Feedbacks utiles")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText("Feedbacks non utiles")).toBeInTheDocument();
    });
  });

  it("affiche la répartition des motifs", async () => {
    apiMocks.getFeedbackAnalyticsSummary.mockResolvedValue({
      total: 40,
      useful: 20,
      not_useful: 20,
      reasons: { incorrect: 10, incomplete: 6, irrelevant: 4 },
    });
    apiMocks.getFeedbackAnalyticsTrend.mockResolvedValue({ trend: [] });
    apiMocks.getFeedbackAnalyticsReasons.mockResolvedValue({
      reasons: { incorrect: 10, incomplete: 6, irrelevant: 4 },
    });

    renderWithProviders(<FeedbackAnalyticsDashboard />);

    await waitFor(() => {
      expect(screen.getByText("Information incorrecte")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText("Réponse incomplète")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText("Réponse hors sujet")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText("10 signalements")).toBeInTheDocument();
    });
  });

  it("affiche l'état vide quand aucun motif n'est enregistré", async () => {
    apiMocks.getFeedbackAnalyticsSummary.mockResolvedValue({
      total: 0,
      useful: 0,
      not_useful: 0,
      reasons: { incorrect: 0, incomplete: 0, irrelevant: 0 },
    });
    apiMocks.getFeedbackAnalyticsTrend.mockResolvedValue({ trend: [] });
    apiMocks.getFeedbackAnalyticsReasons.mockResolvedValue({
      reasons: { incorrect: 0, incomplete: 0, irrelevant: 0 },
    });

    renderWithProviders(<FeedbackAnalyticsDashboard />);

    await waitFor(() => {
      expect(screen.getByText("Aucun motif enregistré")).toBeInTheDocument();
    });
  });

  it("affiche une notice d'erreur quand l'API échoue", async () => {
    apiMocks.getFeedbackAnalyticsSummary.mockRejectedValue(
      new Error("La requête a échoué."),
    );
    apiMocks.getFeedbackAnalyticsTrend.mockRejectedValue(
      new Error("La requête a échoué."),
    );
    apiMocks.getFeedbackAnalyticsReasons.mockRejectedValue(
      new Error("La requête a échoué."),
    );

    renderWithProviders(<FeedbackAnalyticsDashboard />);

    await waitFor(() => {
      expect(screen.getByText(/La requête a échoué./)).toBeInTheDocument();
    });
  });
});
