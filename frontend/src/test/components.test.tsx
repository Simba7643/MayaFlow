import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { DataTable } from "../components/DataTable";
import { Modal } from "../components/UI";
import { MarketingLayout } from "../layouts/MarketingLayout";
import { configureFormatting, date, money } from "../lib/format";
describe("Workspace components", () => {
  it("sorts through an explicit table control and opens a selected record", async () => {
    const sort = vi.fn(),
      open = vi.fn();
    render(
      <DataTable
        rows={[{ id: "a", name: "Horizon Services" }]}
        columns={[{ key: "name", label: "Customer" }]}
        onSort={sort}
        onRow={open}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Customer" }));
    expect(sort).toHaveBeenCalledWith("name");
    await userEvent.click(
      screen.getByRole("button", { name: "Horizon Services" }),
    );
    expect(open).toHaveBeenCalledWith({ id: "a", name: "Horizon Services" });
  });
  it("uses a focusable dialog and closes with Escape", async () => {
    const close = vi.fn();
    render(
      <Modal title="Review record" onClose={close}>
        <button>Save</button>
      </Modal>,
    );
    expect(screen.getByRole("dialog", { name: "Review record" })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(close).toHaveBeenCalledTimes(1);
  });
  it("provides real navigation from the product menu", async () => {
    render(
      <QueryClientProvider
        client={
          new QueryClient({ defaultOptions: { queries: { retry: false } } })
        }
      >
        <MemoryRouter>
          <Routes>
            <Route element={<MarketingLayout />}>
              <Route index element={<p>Home content</p>} />
              <Route path="product/crm" element={<h1>Customer workspace</h1>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Product" }));
    await userEvent.click(
      screen.getByRole("link", { name: "Customers & relationships" }),
    );
    expect(
      screen.getByRole("heading", { name: "Customer workspace" }),
    ).toBeVisible();
  });
  it("preserves date-only deadlines across timezones while localizing timestamps", () => {
    configureFormatting({
      currency: "ETB",
      timezone: "America/Bogota",
      locale: "en",
    });
    expect(date("2026-12-11")).toBe("Dec 11, 2026");
    expect(date("2026-12-11T02:00:00Z")).toBe("Dec 10, 2026");
    expect(money("100.25")).toContain("100.25");
    expect(money("100.25")).toMatch(/ETB/);
    configureFormatting({ currency: "USD", timezone: "UTC" });
  });
});
