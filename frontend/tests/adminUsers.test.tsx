import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const apiMocks = vi.hoisted(() => ({
  createAdminUser: vi.fn(),
  listAdminUsers: vi.fn(),
  login: vi.fn(),
  updateAdminUserRole: vi.fn(),
  updateAdminUserStatus: vi.fn(),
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

import AdminUsersPage from "@/app/admin/users/page";
import LoginPage from "@/app/login/page";

const candidate = {
  id: 7,
  email: "candidate@example.com",
  full_name: "Candidate Test",
  role: "candidate",
  is_active: true,
};

describe("admin user role management", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authMocks.useAuth.mockReturnValue({ token: "admin-token" });
    apiMocks.listAdminUsers.mockResolvedValue([candidate]);
    apiMocks.updateAdminUserRole.mockResolvedValue({
      id: candidate.id,
      role: "responsable_nau",
    });
    vi.spyOn(window, "confirm").mockReturnValue(true);
  });

  it("creates a Responsable NAU with the API role value", async () => {
    const user = userEvent.setup();
    apiMocks.createAdminUser.mockResolvedValue({
      id: 8,
      email: "responsable@example.com",
      full_name: "Responsable NAU",
      role: "responsable_nau",
      is_active: true,
    });

    render(<AdminUsersPage />);
    await screen.findAllByText(candidate.email);
    await user.click(
      screen.getByRole("button", { name: "Ajouter un utilisateur" }),
    );

    const roleSelect = screen.getByLabelText("Rôle initial");
    expect(
      within(roleSelect).getByRole("option", {
        name: "Responsable NAU",
      }),
    ).toHaveValue("responsable_nau");
    await user.selectOptions(roleSelect, "responsable_nau");
    await user.type(screen.getByLabelText("Adresse e-mail"), "responsable@example.com");
    await user.type(
      screen.getByLabelText("Mot de passe temporaire"),
      "StrongPassword123!",
    );
    await user.click(screen.getByRole("button", { name: "Créer le compte" }));

    await waitFor(() => {
      expect(apiMocks.createAdminUser).toHaveBeenCalledWith(
        expect.objectContaining({ role: "responsable_nau" }),
        "admin-token",
      );
    });
    expect(await screen.findAllByText("Responsable NAU")).not.toHaveLength(0);
  });

  it("assigns the Responsable NAU role from the users table", async () => {
    const user = userEvent.setup();
    render(<AdminUsersPage />);

    const roleSelect = await screen.findByLabelText(
      `Changer le rôle de ${candidate.email}`,
    );
    expect(
      within(roleSelect).getByRole("option", {
      name: "Responsable NAU",
      }),
    ).toHaveValue("responsable_nau");
    await user.selectOptions(roleSelect, "responsable_nau");

    await waitFor(() => {
      expect(apiMocks.updateAdminUserRole).toHaveBeenCalledWith(
        candidate.id,
        "responsable_nau",
        "admin-token",
      );
    });
    expect(await screen.findAllByText("Responsable NAU")).not.toHaveLength(0);
  });

  it("accepts and redirects a responsable_nau login", async () => {
    const user = userEvent.setup();
    const loginUser = vi.fn();
    apiMocks.login.mockResolvedValue({
      access_token: "responsable-token",
      role: "responsable_nau",
      user: {
        email: "responsable@example.com",
        role: "responsable_nau",
      },
    });
    authMocks.useAuth.mockReturnValue({
      token: null,
      role: null,
      user: null,
      isLoading: false,
      loginUser,
    });

    render(<LoginPage />);
    await user.type(
      screen.getByPlaceholderText("nom@exemple.tn"),
      "responsable@example.com",
    );
    await user.type(screen.getByPlaceholderText("••••••••"), "Password123!");
    await user.click(screen.getByRole("button", { name: /Se connecter/i }));

    await waitFor(() => {
      expect(loginUser).toHaveBeenCalledWith(
        "responsable-token",
        expect.objectContaining({ role: "responsable_nau" }),
      );
      expect(routerMocks.replace).toHaveBeenCalledWith("/responsable/dashboard");
    });
  });
});
