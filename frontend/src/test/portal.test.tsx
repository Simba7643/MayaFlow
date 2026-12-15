import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "../contexts/AuthContext";
import { ToastProvider } from "../components/UI";
import { PortalPage } from "../pages/Portal";

const organizations = [
  { id: "customer-org", name: "Customer organization", role: "customer" },
  { id: "agent-org", name: "Agent organization", role: "agent" },
];

function overview(
  organization = organizations[0],
  phone = "111",
  bio = "Original summary",
) {
  return {
    role: organization.role,
    organization: { ...organization, currency: "USD", timezone: "UTC" },
    projects: [],
    service_requests: [],
    invoices: [],
    quotations: [],
    services: [],
    referrals: [],
    commissions: [],
    documents: [],
    pagination: {},
    agent:
      organization.role === "agent"
        ? {
            id: "agent-profile",
            status: "active",
            referral_code: "TEST-REF",
            phone,
            bio,
          }
        : undefined,
  };
}

function renderPortal(accountType = "agent") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  client.setQueryData(["auth"], {
    user: {
      id: "external-user",
      name: "Amina Client",
      email: "amina@example.com",
      email_verified: true,
      account_type: accountType,
    },
    memberships: organizations.map((o) => ({
      id: `member-${o.id}`,
      organization_id: o.id,
      organization_name: o.name,
      role: o.role,
      permissions: [],
    })),
  });
  client.setQueryData(["portal-organizations"], {
    items: organizations,
    total: 2,
  });
  for (const organization of organizations) {
    client.setQueryData(
      ["portal-overview", organization.id],
      overview(organization),
    );
  }
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/portal"]}>
        <AuthProvider>
          <ToastProvider>
            <PortalPage />
          </ToastProvider>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return client;
}

describe("Portal organization boundaries", () => {
  it.each(["agent", "customer"])(
    "uses each organization's membership for an account registered as %s",
    async (accountType) => {
      renderPortal(accountType);
      const navigation = within(
        screen.getByRole("navigation", { name: "Portal navigation" }),
      );
      expect(
        navigation.getByRole("button", { name: "My projects" }),
      ).toBeVisible();
      expect(
        screen.getByRole("button", { name: "Request a service" }),
      ).toBeVisible();
      expect(
        navigation.queryByRole("button", { name: "My referrals" }),
      ).not.toBeInTheDocument();

      await userEvent.selectOptions(
        screen.getByLabelText("Connected organization"),
        "agent-org",
      );
      expect(
        navigation.getByRole("button", { name: "My referrals" }),
      ).toBeVisible();
      expect(
        screen.getByRole("button", { name: "New referral" }),
      ).toBeVisible();
      expect(
        navigation.queryByRole("button", { name: "My projects" }),
      ).not.toBeInTheDocument();

      await userEvent.selectOptions(
        screen.getByLabelText("Connected organization"),
        "customer-org",
      );
      expect(
        navigation.getByRole("button", { name: "My projects" }),
      ).toBeVisible();
      expect(
        screen.queryByRole("button", { name: "New referral" }),
      ).not.toBeInTheDocument();
    },
  );

  it("starts the next record module on page one", async () => {
    const client = renderPortal();
    for (const resource of ["projects", "invoices"]) {
      for (const page of [1, 2]) {
        client.setQueryData(
          ["portal-records", "customer-org", resource, page],
          {
            items: [
              {
                id: `${resource}-${page}`,
                name: `Project page ${page}`,
                number: `INV-PAGE-${page}`,
                status: "active",
              },
            ],
            total: 25,
            page,
            page_size: 20,
          },
        );
      }
    }
    const navigation = within(
      screen.getByRole("navigation", { name: "Portal navigation" }),
    );
    await userEvent.click(
      navigation.getByRole("button", { name: "My projects" }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(screen.getByText("Page 2 of 2")).toBeVisible();

    await userEvent.click(navigation.getByRole("button", { name: "Invoices" }));
    expect(screen.getByText("Page 1 of 2")).toBeVisible();
    expect(screen.getByRole("button", { name: "INV-PAGE-1" })).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "INV-PAGE-2" }),
    ).not.toBeInTheDocument();
  });

  it("refreshes a saved agent profile before reopening its form", async () => {
    const client = renderPortal();
    const fetchMock = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const path = String(input);
        if (
          path.endsWith("/portal/agent-org/agent-profile") &&
          init?.method === "PATCH"
        ) {
          return new Response(
            JSON.stringify({
              id: "agent-profile",
              phone: "222",
              bio: "Updated summary",
            }),
            { status: 200 },
          );
        }
        if (path.endsWith("/portal/agent-org/overview")) {
          return new Response(
            JSON.stringify(
              overview(organizations[1], "222", "Updated summary"),
            ),
            { status: 200 },
          );
        }
        throw new Error(`Unexpected request: ${path}`);
      },
    );
    vi.stubGlobal("fetch", fetchMock);
    await userEvent.selectOptions(
      screen.getByLabelText("Connected organization"),
      "agent-org",
    );
    await userEvent.click(screen.getByRole("button", { name: "My profile" }));
    await userEvent.click(
      screen.getByRole("button", { name: "Edit agent profile" }),
    );
    await userEvent.clear(screen.getByLabelText("Phone number"));
    await userEvent.type(screen.getByLabelText("Phone number"), "222");
    await userEvent.clear(screen.getByLabelText("Profile summary"));
    await userEvent.type(
      screen.getByLabelText("Profile summary"),
      "Updated summary",
    );
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() =>
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
    );
    expect(screen.getByText("Updated summary")).toBeVisible();
    expect(client.getQueryData(["portal-overview", "agent-org"])).toMatchObject(
      { agent: { phone: "222", bio: "Updated summary" } },
    );
    expect(
      fetchMock.mock.calls.some(
        ([, init]) =>
          init?.method === "PATCH" &&
          init.body ===
            JSON.stringify({ phone: "222", bio: "Updated summary" }),
      ),
    ).toBe(true);

    await userEvent.click(
      screen.getByRole("button", { name: "Edit agent profile" }),
    );
    expect(screen.getByLabelText("Phone number")).toHaveValue("222");
    expect(screen.getByLabelText("Profile summary")).toHaveValue(
      "Updated summary",
    );
  });
});
