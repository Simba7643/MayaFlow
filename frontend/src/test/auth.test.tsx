import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "../contexts/AuthContext";
import { AuthPage, destination, registerSchema } from "../pages/Auth";
import { ToastProvider } from "../components/UI";
import type { AuthResponse } from "../lib/types";
function authRender(mode: "login" | "register") {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "Authentication required." }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      }),
    ),
  );
  return render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <MemoryRouter>
        <AuthProvider>
          <ToastProvider>
            <AuthPage mode={mode} />
          </ToastProvider>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
describe("Authentication forms", () => {
  it("shows field validation without submitting an invalid login", async () => {
    authRender("login");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
    expect(
      await screen.findByText("Enter a valid email address."),
    ).toBeVisible();
    expect(screen.getByText("Enter your password.")).toBeVisible();
    expect(
      vi
        .mocked(fetch)
        .mock.calls.every(([path]) => String(path).endsWith("/auth/me")),
    ).toBe(true);
  });
  it("requires a business name only for organization registrations", async () => {
    authRender("register");
    await userEvent.type(screen.getByLabelText("Full name"), "Amina Client");
    await userEvent.type(
      screen.getByLabelText("Email address"),
      "amina@example.com",
    );
    await userEvent.type(
      screen.getByLabelText("New password"),
      "a-unique-long-passphrase",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Create your workspace" }),
    );
    expect(
      await screen.findByText("Enter your organization name."),
    ).toBeVisible();
    await userEvent.selectOptions(
      screen.getByLabelText("I’m joining as"),
      "individual",
    );
    await waitFor(() =>
      expect(
        screen.queryByLabelText("Organization name"),
      ).not.toBeInTheDocument(),
    );
  });
  it("supports external registration without requiring a company", () => {
    expect(
      registerSchema.safeParse({
        name: "Amina Client",
        email: "amina@example.com",
        password: "a-unique-long-passphrase",
        account_type: "customer",
      }).success,
    ).toBe(true);
  });
  it("rejects short account passwords", () => {
    const result = registerSchema.safeParse({
      name: "Amina Client",
      email: "amina@example.com",
      password: "short",
      account_type: "individual",
    });
    expect(result.success).toBe(false);
  });
  it("routes external accounts into their separate portal", () => {
    const data = {
      user: {
        id: "a",
        name: "Amina",
        email: "a@example.com",
        email_verified: true,
        is_platform_admin: false,
        account_type: "customer",
      },
      memberships: [
        {
          id: "m",
          organization_id: "o",
          organization_name: "Studio",
          role: "customer",
          permissions: [],
        },
      ],
      csrf_token: "token",
      email_configured: false,
    } satisfies AuthResponse;
    expect(destination(data)).toBe("/portal");
  });
});
