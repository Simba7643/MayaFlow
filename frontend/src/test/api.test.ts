import { describe, expect, it, vi } from "vitest";
import { api, ApiError, post } from "../lib/api";
describe("API transport", () => {
  it("sends credentials and the CSRF token on mutations", async () => {
    document.cookie = "mayaflow_csrf=csrf-token";
    const fetcher = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "created" }), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetcher);
    await post("/orgs/org/customers", { name: "Horizon" });
    const [url, request] = fetcher.mock.calls[0];
    expect(url).toBe("/api/v1/orgs/org/customers");
    expect(request.credentials).toBe("include");
    expect(request.headers.get("X-CSRF-Token")).toBe("csrf-token");
    expect(JSON.parse(request.body)).toEqual({ name: "Horizon" });
  });
  it("preserves authorization errors instead of returning empty business records", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Permission denied." }), {
          status: 403,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    await expect(api("/orgs/other/customers")).rejects.toMatchObject({
      status: 403,
      message: "Permission denied.",
    });
  });
  it("turns field validation errors into readable feedback", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            detail: [{ loc: ["body", "email"], msg: "Invalid email address" }],
          }),
          { status: 422, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );
    await expect(post("/contact", { email: "wrong" })).rejects.toThrow(
      "email: Invalid email address",
    );
  });
  it("provides a clear connection failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("network")));
    await expect(api("/plans")).rejects.toBeInstanceOf(ApiError);
  });
});
