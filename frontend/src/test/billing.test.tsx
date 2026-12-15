import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "../contexts/AuthContext";
import { ToastProvider } from "../components/UI";
import { BillingSettings, PendingCheckouts } from "../pages/Settings";
import { workspaceHasWriteAccess } from "../lib/billing";
import * as transport from "../lib/api";
import type { Organization, RecordRow } from "../lib/types";

const organization: Organization = {
  id: "billing-org",
  name: "Billing test organization",
  industry: "Consulting",
  country: "ET",
  timezone: "UTC",
  currency: "USD",
  language: "en",
  is_demo: false,
  is_active: true,
  plan_slug: "starter",
  subscription_status: "trialing",
  trial_ends_at: "2027-01-01T00:00:00Z",
  subscription_ends_at: "2027-01-01T00:00:00Z",
};

const enterprise = {
  id: "enterprise-plan",
  slug: "enterprise",
  name: "Enterprise",
  monthly_price: "299.00",
  annual_price: "2990.00",
  currency: "USD",
  employee_limit: 250,
  features: ["Enterprise workspace"],
  ai_monthly_limit: 10000,
};

function renderBilling(
  content: ReactNode,
  {
    plans = [enterprise],
    checkouts = [],
  }: { plans?: RecordRow[]; checkouts?: RecordRow[] } = {},
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  client.setQueryData(["auth"], {
    user: {
      id: "billing-owner",
      name: "Workspace Owner",
      email: "owner@example.com",
      email_verified: true,
    },
    memberships: [
      {
        id: "owner-membership",
        organization_id: organization.id,
        organization_name: organization.name,
        role: "owner",
        permissions: ["*"],
      },
    ],
  });
  client.setQueryData(["billing", organization.id], {
    organization,
    subscription: null,
    plans,
    providers: { stripe: { configured: true }, chapa: { configured: true } },
    transactions: [],
    read_only: false,
  });
  client.setQueryData(["pending-checkouts", organization.id], {
    items: checkouts,
    total: checkouts.length,
    page: 1,
    page_size: 25,
  });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <AuthProvider>
          <ToastProvider>{content}</ToastProvider>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Configured billing plans", () => {
  it("offers a priced Enterprise plan and makes an arbitrary null-priced plan contact-only", async () => {
    renderBilling(<BillingSettings />, {
      plans: [
        enterprise,
        {
          ...enterprise,
          id: "custom-plan",
          slug: "founders-circle",
          name: "Founders Circle",
          monthly_price: null,
          annual_price: null,
        },
      ],
    });
    const enterpriseCard = within(
      screen.getByRole("heading", { name: "Enterprise" }).closest("section")!,
    );
    expect(
      enterpriseCard.getByRole("button", { name: "Choose Enterprise" }),
    ).toBeEnabled();
    expect(
      enterpriseCard.queryByRole("link", { name: "Contact us" }),
    ).not.toBeInTheDocument();
    const customCard = within(
      screen
        .getByRole("heading", { name: "Founders Circle" })
        .closest("section")!,
    );
    expect(
      customCard.getByRole("link", { name: "Contact us" }),
    ).toHaveAttribute("href", "/contact");
    expect(
      customCard.queryByRole("button", { name: "Choose Founders Circle" }),
    ).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Annual" }));
    expect(
      enterpriseCard.getByRole("button", { name: "Choose Enterprise" }),
    ).toBeEnabled();
    expect(enterpriseCard.getByText(/billed annually/)).toHaveTextContent(
      "2,990",
    );
    expect(customCard.getByRole("link", { name: "Contact us" })).toBeVisible();
  });

  it("uses the selected billing interval to decide whether a plan needs a quote", async () => {
    renderBilling(<BillingSettings />, {
      plans: [
        {
          ...enterprise,
          id: "monthly-plan",
          slug: "flexible",
          name: "Flexible",
          monthly_price: "19.00",
          annual_price: null,
        },
      ],
    });
    expect(
      screen.getByRole("button", { name: "Choose Flexible" }),
    ).toBeEnabled();
    await userEvent.click(screen.getByRole("button", { name: "Annual" }));
    expect(
      screen.queryByRole("button", { name: "Choose Flexible" }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Contact us" })).toBeVisible();
  });
});

describe("Pending checkout recovery", () => {
  it("shows initializing attempts and retries the exact stored selection", async () => {
    const post = vi
      .spyOn(transport, "post")
      .mockRejectedValue(new Error("Provider still unavailable."));
    renderBilling(<PendingCheckouts />, {
      checkouts: [
        {
          id: "uncertain-attempt",
          status: "initializing",
          plan_slug: "professional",
          interval: "annual",
          provider: "chapa",
          provider_id: null,
          amount: "468.00",
          currency: "ETB",
        },
      ],
    });
    await userEvent.click(
      screen.getByRole("button", { name: "Retry same selection" }),
    );
    expect(post).toHaveBeenCalledExactlyOnceWith(
      "/orgs/billing-org/billing/checkout",
      {
        plan_slug: "professional",
        interval: "annual",
        provider: "chapa",
      },
    );
    expect(
      await screen.findByText("Provider still unavailable."),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Cancel checkout" }),
    ).not.toBeInTheDocument();
  });

  it.each([
    ["stripe", "initializing", null],
    ["stripe", "pending", ""],
    ["chapa", "initializing", null],
    ["chapa", "pending", "chapa-known-reference"],
  ])(
    "does not offer cancellation for %s %s without a cancellable provider session",
    (provider, status, providerId) => {
      renderBilling(<PendingCheckouts />, {
        checkouts: [
          {
            id: "uncancellable-attempt",
            status,
            plan_slug: "starter",
            interval: "monthly",
            provider,
            provider_id: providerId,
            amount: "15.00",
            currency: "USD",
          },
        ],
      });
      expect(
        screen.queryByRole("button", { name: "Cancel checkout" }),
      ).not.toBeInTheDocument();
    },
  );

  it("offers cancellation when Stripe returned a known session", async () => {
    renderBilling(<PendingCheckouts />, {
      checkouts: [
        {
          id: "known-attempt",
          status: "pending",
          plan_slug: "starter",
          interval: "monthly",
          provider: "stripe",
          provider_id: "cs_test_known_session",
          checkout_url: "https://checkout.stripe.com/test-session",
          amount: "15.00",
          currency: "USD",
        },
      ],
    });
    expect(
      screen.getByRole("link", { name: "Continue checkout" }),
    ).toHaveAttribute("href", "https://checkout.stripe.com/test-session");
    await userEvent.click(
      screen.getByRole("button", { name: "Cancel checkout" }),
    );
    expect(
      screen.getByRole("dialog", { name: "Cancel this pending checkout?" }),
    ).toBeVisible();
  });
});

describe("Workspace subscription write access", () => {
  const at = new Date("2026-12-12T12:00:00Z").getTime();
  const past = "2026-12-12T11:59:59Z",
    future = "2026-12-12T12:00:01Z",
    exact = "2026-12-12T12:00:00Z";
  const cases: {
    name: string;
    changes: Partial<Organization>;
    expected: boolean;
  }[] = [
    {
      name: "unexpired trial",
      changes: {
        subscription_status: "trialing",
        trial_ends_at: future,
        subscription_ends_at: past,
      },
      expected: true,
    },
    {
      name: "trial ending now",
      changes: { subscription_status: "trialing", trial_ends_at: exact },
      expected: false,
    },
    {
      name: "expired trial",
      changes: { subscription_status: "trialing", trial_ends_at: past },
      expected: false,
    },
    {
      name: "unexpired active subscription",
      changes: {
        subscription_status: "active",
        subscription_ends_at: future,
        trial_ends_at: past,
      },
      expected: true,
    },
    {
      name: "active subscription ending now",
      changes: { subscription_status: "active", subscription_ends_at: exact },
      expected: false,
    },
    {
      name: "expired active subscription with a future trial date",
      changes: {
        subscription_status: "active",
        subscription_ends_at: past,
        trial_ends_at: future,
      },
      expected: false,
    },
    {
      name: "active subscription without an end date",
      changes: {
        subscription_status: "active",
        subscription_ends_at: undefined,
      },
      expected: false,
    },
    {
      name: "canceled subscription with a future paid date",
      changes: {
        subscription_status: "canceled",
        subscription_ends_at: future,
      },
      expected: false,
    },
    {
      name: "inactive organization with an unexpired subscription",
      changes: {
        is_active: false,
        subscription_status: "active",
        subscription_ends_at: future,
      },
      expected: false,
    },
  ];
  it.each(cases)("handles $name", ({ changes, expected }) => {
    expect(workspaceHasWriteAccess({ ...organization, ...changes }, at)).toBe(
      expected,
    );
  });
});
