import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const apiMocks = vi.hoisted(() => ({
  bookCandidateAppointment: vi.fn(),
  cancelCandidateAppointment: vi.fn(),
  getLatestCompanionConversation: vi.fn(),
  getCandidateOrientationProfile: vi.fn(),
  saveCandidateOrientationProfile: vi.fn(),
  listAvailableAppointmentSlots: vi.fn(),
  listCandidateAppointments: vi.fn(),
  sendCompanionMessage: vi.fn(),
}));
const authMocks = vi.hoisted(() => ({
  useAuth: vi.fn(),
}));
const routerMocks = vi.hoisted(() => ({
  replace: vi.fn(),
}));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  ...apiMocks,
}));
vi.mock("@/lib/AuthContext", () => authMocks);
vi.mock("@/components/WorkspaceLayout", () => ({
  default: ({ children }: { children: ReactNode }) => <main>{children}</main>,
}));
vi.mock("next/navigation", () => ({
  useRouter: () => routerMocks,
  useSearchParams: () => new URLSearchParams(),
}));

import CandidateAppointmentsPage from "@/app/candidate/appointments/page";
import CandidatePreRegistrationPage from "@/app/candidate/pre-registration/page";
import CandidateProfilePage from "@/app/candidate/profile/page";

const slot = {
  id: 11,
  responsable_user_id: 3,
  starts_at: "2027-01-10T10:00:00+00:00",
  ends_at: "2027-01-10T10:30:00+00:00",
  location: "Visio",
  is_available: true,
  created_at: "2026-12-01T10:00:00+00:00",
  updated_at: "2026-12-01T10:00:00+00:00",
};

describe("candidate feature routes", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authMocks.useAuth.mockReturnValue({
      token: "candidate-token",
      role: "candidate",
      user: {
        id: 12,
        email: "candidate@example.com",
        full_name: "Candidate Test",
        role: "candidate",
      },
      isLoading: false,
    });
    apiMocks.listCandidateAppointments.mockResolvedValue([]);
    apiMocks.listAvailableAppointmentSlots.mockResolvedValue([slot]);
    apiMocks.bookCandidateAppointment.mockResolvedValue({ id: 4 });
    apiMocks.cancelCandidateAppointment.mockResolvedValue({ id: 4 });
    apiMocks.getLatestCompanionConversation.mockResolvedValue(null);
    apiMocks.getCandidateOrientationProfile.mockResolvedValue({
      diplome: null, specialite: null, niveau_etudes: null, etablissement_origine: null,
      competences: null, objectifs_academiques: null, objectifs_professionnels: null, domaine_souhaite: null,
    });
    apiMocks.saveCandidateOrientationProfile.mockImplementation(async (profile) => profile);
    apiMocks.sendCompanionMessage.mockResolvedValue({
      conversation_id: "existing-sa76-conversation",
      state: "collecting",
      reply: "Merci, poursuivons.",
      collected_data: {
        programme_id: 1,
        academic_year: "2026-2027",
      },
      missing_fields: ["phone"],
      summary: null,
      confirmation_token: null,
      preinscription_id: null,
      programme_name: "Cycle Ingénieur Informatique",
      programme_candidates: [],
    });
  });

  it("shows the authenticated candidate's profile", () => {
    render(<CandidateProfilePage />);

    expect(screen.getByText("Candidate Test")).toBeInTheDocument();
    expect(screen.getByText("candidate@example.com")).toBeInTheDocument();
  });

  it("loads and saves the candidate orientation profile", async () => {
    const user = userEvent.setup();
    render(<CandidateProfilePage />);
    const diploma = await screen.findByLabelText(/Diplôme obtenu ou préparé/i);
    await user.type(diploma, "Baccalauréat mathématiques");
    await user.click(screen.getByRole("button", { name: /Enregistrer mon profil/i }));
    await waitFor(() => expect(apiMocks.saveCandidateOrientationProfile).toHaveBeenCalledWith(
      expect.objectContaining({ diplome: "Baccalauréat mathématiques" }),
      "candidate-token",
    ));
    expect(await screen.findByRole("status")).toHaveTextContent(/profil d’orientation a été enregistré/i);
  });

  it("reuses the SA-76 pre-registration panel", () => {
    render(<CandidatePreRegistrationPage />);

    expect(
      screen.getByText(/Démarrez votre préinscription assistée/i),
    ).toBeInTheDocument();
  });

  it("restores the latest SA-76 conversation and displays the resolved programme name", async () => {
    const user = userEvent.setup();
    apiMocks.getLatestCompanionConversation.mockResolvedValue({
      conversation_id: "existing-sa76-conversation",
      state: "collecting",
      messages: [
        {
          id: 1,
          role: "user",
          content: "Je souhaite une formation d'ingénieur",
          created_at: "2026-12-01T10:00:00+00:00",
        },
        {
          id: 2,
          role: "user",
          content: "Je souhaite une formation d'ingénieur",
          created_at: "2026-12-01T10:00:00+00:00",
        },
        {
          id: 3,
          role: "assistant",
          content: "Quel est votre numéro de téléphone ?",
          created_at: "2026-12-01T10:00:01+00:00",
        },
        {
          id: 4,
          role: "user",
          content: "Je souhaite une formation d'ingénieur",
          created_at: "2026-12-01T10:00:05+00:00",
        },
      ],
      collected_data: {
        programme_id: 1,
        academic_year: "2026-2027",
      },
      missing_fields: ["phone"],
      summary: null,
      confirmation_token: null,
      preinscription_id: null,
      available_slots: [],
      selected_slot: null,
      appointment_id: null,
      appointment: null,
      programme_name: "Cycle Ingénieur Informatique",
    });

    render(<CandidatePreRegistrationPage />);

    expect(
      await screen.findAllByText("Je souhaite une formation d'ingénieur"),
    ).toHaveLength(2);
    expect(
      screen.getByText("Quel est votre numéro de téléphone ?"),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Vous")).toHaveLength(2);
    expect(screen.getAllByText("Assistant SA-76")).toHaveLength(1);
    expect(
      screen.getByText(/Formation : Cycle Ingénieur Informatique/),
    ).toBeInTheDocument();
    expect(apiMocks.getLatestCompanionConversation).toHaveBeenCalledWith(
      "candidate-token",
    );
    const input = screen.getByPlaceholderText("Écrivez votre message...");
    await waitFor(() => expect(input).toBeEnabled());
    await user.type(input, "Je continue");
    const sendButton = screen.getByRole("button", { name: "Envoyer" });
    await waitFor(() => expect(sendButton).toBeEnabled());
    await user.click(sendButton);
    await waitFor(() => {
      expect(apiMocks.sendCompanionMessage).toHaveBeenCalledWith(
        {
          conversation_id: "existing-sa76-conversation",
          message: "Je continue",
        },
        "candidate-token",
      );
    });
    expect(await screen.findByText("Merci, poursuivons.")).toBeInTheDocument();
  });

  it("keeps explicit pre-registration confirmation and appointment booking", async () => {
    const user = userEvent.setup();
    apiMocks.getLatestCompanionConversation.mockResolvedValue({
      conversation_id: "confirmation-conversation",
      state: "awaiting_confirmation",
      messages: [
        {
          id: 1,
          role: "user",
          content: "Je confirme mes informations",
          created_at: "2026-12-01T10:00:00+00:00",
        },
        {
          id: 2,
          role: "assistant",
          content: "Vérifiez votre récapitulatif.",
          created_at: "2026-12-01T10:00:01+00:00",
        },
      ],
      collected_data: {
        programme_id: 1,
        academic_year: "2026-2027",
      },
      missing_fields: [],
      summary: {
        programme_id: 1,
        programme_name: "Cycle Ingénieur Informatique",
        academic_year: "2026-2027",
      },
      confirmation_token: "pre-registration-token",
      preinscription_id: null,
      available_slots: [],
      selected_slot: null,
      appointment_id: null,
      appointment: null,
      programme_name: "Cycle Ingénieur Informatique",
      programme_candidates: [],
    });
    apiMocks.sendCompanionMessage
      .mockResolvedValueOnce({
        conversation_id: "confirmation-conversation",
        state: "submitted",
        reply: "Préinscription soumise.",
        collected_data: { programme_id: 1, academic_year: "2026-2027" },
        missing_fields: [],
        summary: null,
        confirmation_token: null,
        preinscription_id: 44,
      })
      .mockResolvedValueOnce({
        conversation_id: "confirmation-conversation",
        state: "appointment_selecting",
        reply: "Choisissez un créneau.",
        collected_data: {},
        missing_fields: [],
        summary: null,
        confirmation_token: null,
        preinscription_id: 44,
        available_slots: [slot],
      })
      .mockResolvedValueOnce({
        conversation_id: "confirmation-conversation",
        state: "appointment_awaiting_confirmation",
        reply: "Confirmez votre rendez-vous.",
        collected_data: {},
        missing_fields: [],
        summary: { notes: "" },
        confirmation_token: "appointment-token",
        preinscription_id: 44,
        available_slots: [slot],
        selected_slot: slot,
      })
      .mockResolvedValueOnce({
        conversation_id: "confirmation-conversation",
        state: "appointment_booked",
        reply: "Rendez-vous réservé.",
        collected_data: {},
        missing_fields: [],
        summary: null,
        confirmation_token: null,
        preinscription_id: 44,
        appointment_id: 7,
      });

    render(<CandidatePreRegistrationPage />);
    await user.click(
      await screen.findByRole("button", { name: "Confirmer et soumettre" }),
    );
    await waitFor(() => {
      expect(apiMocks.sendCompanionMessage).toHaveBeenNthCalledWith(
        1,
        {
          conversation_id: "confirmation-conversation",
          confirm: true,
          confirmation_token: "pre-registration-token",
        },
        "candidate-token",
      );
    });

    await user.click(
      await screen.findByRole("button", { name: "Prendre un rendez-vous" }),
    );
    await user.click(
      await screen.findByRole("button", { name: "Sélectionner" }),
    );
    await user.click(
      await screen.findByRole("button", {
        name: "Confirmer le rendez-vous",
      }),
    );
    await waitFor(() => {
      expect(apiMocks.sendCompanionMessage).toHaveBeenNthCalledWith(
        4,
        {
          conversation_id: "confirmation-conversation",
          confirm: true,
          confirmation_token: "appointment-token",
        },
        "candidate-token",
      );
    });
    expect(
      await screen.findByText("Rendez-vous réservé avec succès"),
    ).toBeInTheDocument();
  });

  it("starts a separate request without deleting the resumed conversation", async () => {
    const user = userEvent.setup();
    apiMocks.getLatestCompanionConversation.mockResolvedValue({
      conversation_id: "older-sa76-conversation",
      state: "collecting",
      messages: [
        {
          id: 1,
          role: "user",
          content: "Ancienne demande",
          created_at: "2026-12-01T10:00:00+00:00",
        },
        {
          id: 2,
          role: "assistant",
          content: "Ancienne réponse",
          created_at: "2026-12-01T10:00:01+00:00",
        },
      ],
      collected_data: { academic_year: "2026-2027" },
      missing_fields: [],
      summary: null,
      confirmation_token: null,
      preinscription_id: null,
      available_slots: [],
      selected_slot: null,
      appointment_id: null,
      appointment: null,
      programme_name: null,
      programme_candidates: [],
    });

    render(<CandidatePreRegistrationPage />);
    expect(await screen.findByText("Ancienne demande")).toBeInTheDocument();
    const newRequestButton = screen.getByRole("button", {
      name: "Nouvelle demande",
    });
    await waitFor(() => expect(newRequestButton).toBeEnabled());
    await user.click(newRequestButton);

    expect(screen.queryByText("Ancienne demande")).not.toBeInTheDocument();
    expect(screen.getByText(/Démarrez votre préinscription assistée/i))
      .toBeInTheDocument();
    const input = screen.getByPlaceholderText("Écrivez votre message...");
    await user.type(input, "Nouvelle demande");
    await user.click(screen.getByRole("button", { name: "Envoyer" }));

    await waitFor(() => {
      expect(apiMocks.sendCompanionMessage).toHaveBeenCalledWith(
        { conversation_id: null, message: "Nouvelle demande" },
        "candidate-token",
      );
    });
    expect(apiMocks.getLatestCompanionConversation).toHaveBeenCalledTimes(1);
  });

  it("loads available slots and books one through the candidate API", async () => {
    const user = userEvent.setup();
    render(<CandidateAppointmentsPage />);

    expect(await screen.findByText("Visio")).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: "Réserver ce créneau" }),
    );
    await user.click(
      await screen.findByRole("button", { name: "Confirmer la réservation" }),
    );

    await waitFor(() => {
      expect(apiMocks.bookCandidateAppointment).toHaveBeenCalledWith(
        { slot_id: slot.id, notes: null },
        "candidate-token",
      );
    });
    expect(
      await screen.findByText("Votre demande de rendez-vous a été envoyée."),
    ).toBeInTheDocument();
  });

  it("keeps candidate routes protected by the candidate role guard", async () => {
    authMocks.useAuth.mockReturnValue({
      token: "admin-token",
      role: "admin",
      user: { id: 1, email: "admin@example.com", role: "admin" },
      isLoading: false,
    });

    render(<CandidateProfilePage />);

    await waitFor(() => {
      expect(routerMocks.replace).toHaveBeenCalledWith("/admin/dashboard");
    });
  });
});
