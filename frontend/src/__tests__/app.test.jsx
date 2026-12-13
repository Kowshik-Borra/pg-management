import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { apiClient, getAccessToken, setAccessToken } from "../api/client";
import { AuthProvider } from "../context/AuthContext";
import { ToastProvider } from "../context/ToastContext";

function renderApp(initialRoute = "/login", { skipBootstrap = true } = {}) {
  return render(
    <MemoryRouter initialEntries={[initialRoute]}>
      <ToastProvider>
        <AuthProvider skipBootstrap={skipBootstrap}>
          <App />
        </AuthProvider>
      </ToastProvider>
    </MemoryRouter>
  );
}

describe("PG Connect Frontend (Phase 6)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    setAccessToken(null);
    window.localStorage.clear();
    window.sessionStorage.clear();
  });

  it("logs in as PG_OWNER, redirects to /owner/dashboard, and keeps tokens out of web storage", async () => {
    const user = userEvent.setup();

    vi.spyOn(apiClient, "post").mockImplementation(async (url) => {
      if (url === "/auth/login") {
        return {
          data: {
            success: true,
            message: "Logged in",
            data: {
              access_token: "access-owner-123",
              token_type: "bearer",
              expires_in: 900,
              user: {
                id: "u-owner",
                email: "owner@example.com",
                full_name: "Owner One",
                role: "PG_OWNER",
                status: "ACTIVE",
                owner_id: "o-1",
              },
            },
          },
        };
      }
      throw new Error(`Unexpected POST ${url}`);
    });

    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/dashboard/owner") {
        return {
          data: {
            success: true,
            data: {
              total_properties: 2,
              active_properties: 1,
              total_rooms: 6,
              total_beds: 12,
              available_beds: 5,
              reserved_beds: 1,
              occupied_beds: 6,
              maintenance_beds: 0,
              occupancy_percentage: "50.00",
              monthly_income: "48000.00",
              pending_rent: "8000.00",
              monthly_expenses: "12000.00",
              net_operating_income: "36000.00",
              total_tenants: 6,
              active_tenants: 6,
            },
          },
        };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    renderApp("/login");

    await user.type(screen.getByLabelText(/Email Address/i), "owner@example.com");
    await user.type(screen.getByLabelText(/Password/i), "StrongPass123!");
    await user.click(screen.getByRole("button", { name: /Sign In/i }));

    expect(await screen.findByRole("heading", { name: /PG Owner Dashboard/i })).toBeInTheDocument();
    expect(getAccessToken()).toBe("access-owner-123");
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });

  it("blocks wrong roles in ProtectedRoute and redirects tenant away from owner routes", async () => {
    setAccessToken("tenant-token");
    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/auth/me") {
        return {
          data: {
            success: true,
            data: {
              id: "u-tenant",
              email: "tenant@example.com",
              full_name: "Tenant One",
              role: "TENANT",
              status: "ACTIVE",
              tenant_id: "t-1",
            },
          },
        };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    renderApp("/owner/properties", { skipBootstrap: false });

    expect(await screen.findByText("403")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Access Denied/i })).toBeInTheDocument();
  });

  it("refreshes access token once on 401 via response interceptor and retries request", async () => {
    setAccessToken("expired-token");
    let getCallCount = 0;

    apiClient.defaults.adapter = async (config) => {
      if (config.url === "/auth/refresh" && config.method === "post") {
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: {
            success: true,
            data: {
              access_token: "fresh-token-999",
              token_type: "bearer",
              expires_in: 900,
              user: { id: "u-1", role: "PG_OWNER", status: "ACTIVE", full_name: "Owner" },
            },
          },
        };
      }

      if (config.url === "/dashboard/owner") {
        getCallCount += 1;
        if (getCallCount === 1) {
          const err = new Error("Unauthorized");
          err.config = config;
          err.response = { status: 401, data: { success: false, message: "Expired" } };
          throw err;
        }
        expect(config.headers.Authorization).toBe("Bearer fresh-token-999");
        return {
          status: 200,
          statusText: "OK",
          headers: {},
          config,
          data: { success: true, data: { total_properties: 3 } },
        };
      }

      throw new Error(`Unexpected adapter call ${config.method} ${config.url}`);
    };

    try {
      const res = await apiClient.get("/dashboard/owner");
      expect(res.data.data.total_properties).toBe(3);
      expect(getCallCount).toBe(2);
      expect(getAccessToken()).toBe("fresh-token-999");
    } finally {
      delete apiClient.defaults.adapter;
    }
  });

  it("validates property form fields and displays API errors", async () => {
    const user = userEvent.setup();
    setAccessToken("owner-token");

    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/auth/me") {
        return {
          data: {
            success: true,
            data: { id: "u-o", email: "o@pg.in", full_name: "Owner", role: "PG_OWNER", status: "ACTIVE" },
          },
        };
      }
      if (url === "/properties") {
        return { data: { success: true, data: [], meta: { page: 1, page_size: 10, total_items: 0, total_pages: 1 } } };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    vi.spyOn(apiClient, "post").mockRejectedValueOnce({
      response: {
        status: 409,
        data: { success: false, message: "Property name already exists", error_code: "DUPLICATE_PROPERTY" },
      },
    });

    renderApp("/owner/properties", { skipBootstrap: false });

    const addBtn = await screen.findByRole("button", { name: /\+ New Property/i });
    await user.click(addBtn);

    // Client validation on empty required fields
    await user.click(screen.getByRole("button", { name: /Create Property/i }));
    expect(await screen.findByText(/Property name is required/i)).toBeInTheDocument();

    // Fill valid fields and assert API 409 error is displayed
    await user.type(screen.getByLabelText(/Property Name/i), "Sunrise PG");
    await user.type(screen.getByLabelText(/Address Line 1/i), "12 MG Road");
    await user.type(screen.getByLabelText(/City/i), "Bengaluru");
    await user.type(screen.getByLabelText(/State/i), "Karnataka");
    await user.type(screen.getByLabelText(/Pincode/i), "560001");
    await user.click(screen.getByRole("button", { name: /Create Property/i }));

    expect(await screen.findByText(/Property name already exists/i)).toBeInTheDocument();
  });

  it("supports booking approval and active stay check-in flow", async () => {
    const user = userEvent.setup();
    setAccessToken("owner-token");

    let bookingsData = [
      {
        id: "bk-1",
        property_id: "p-1",
        tenant_id: "t-1",
        preferred_bed_id: "bed-1",
        requested_start_date: "2026-05-01",
        requested_end_date: null,
        agreed_monthly_rent: "9000.00",
        agreed_deposit: "10000.00",
        status: "PENDING",
      },
    ];
    let allocationsData = [
      {
        id: "alloc-1",
        property_id: "p-1",
        tenant_id: "t-1",
        bed_id: "bed-1",
        start_date: "2026-05-01",
        end_date: null,
        monthly_rent: "9000.00",
        status: "RESERVED",
      },
    ];

    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/auth/me") {
        return {
          data: {
            success: true,
            data: { id: "u-o", email: "o@pg.in", full_name: "Owner", role: "PG_OWNER", status: "ACTIVE" },
          },
        };
      }
      if (url === "/properties") {
        return { data: { success: true, data: [{ id: "p-1", name: "Oak PG" }] } };
      }
      if (url === "/tenants") {
        return { data: { success: true, data: [{ id: "t-1", full_name: "Ravi Kumar" }] } };
      }
      if (url.includes("/availability")) {
        return { data: { success: true, data: [] } };
      }
      if (url === "/bookings") {
        return {
          data: {
            success: true,
            data: bookingsData,
            meta: { page: 1, page_size: 10, total_items: 1, total_pages: 1 },
          },
        };
      }
      if (url === "/allocations") {
        return {
          data: {
            success: true,
            data: allocationsData,
            meta: { page: 1, page_size: 10, total_items: 1, total_pages: 1 },
          },
        };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    const patchSpy = vi.spyOn(apiClient, "patch").mockImplementation(async (url) => {
      if (url === "/bookings/bk-1/approve") {
        bookingsData = [{ ...bookingsData[0], status: "CONFIRMED" }];
        return { data: { success: true, data: { booking: bookingsData[0] } } };
      }
      throw new Error(`Unexpected PATCH ${url}`);
    });

    const postSpy = vi.spyOn(apiClient, "post").mockImplementation(async (url) => {
      if (url === "/allocations/alloc-1/check-in") {
        allocationsData = [{ ...allocationsData[0], status: "ACTIVE" }];
        return { data: { success: true, data: allocationsData[0] } };
      }
      throw new Error(`Unexpected POST ${url}`);
    });

    renderApp("/owner/bookings", { skipBootstrap: false });

    const approveBtn = await screen.findByRole("button", { name: /^Approve$/i });
    await user.click(approveBtn);

    await waitFor(() => expect(patchSpy).toHaveBeenCalledWith("/bookings/bk-1/approve", { bed_id: "bed-1" }));
    const bookingsTable = await screen.findByRole("table");
    expect(within(bookingsTable).getByText(/CONFIRMED/i)).toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: /Active Stays/i }));
    const checkInBtn = await screen.findByRole("button", { name: /Check In/i });
    await user.click(checkInBtn);

    await waitFor(() => expect(postSpy).toHaveBeenCalledWith("/allocations/alloc-1/check-in", {}));
    const staysTable = await screen.findByRole("table");
    expect(within(staysTable).getByText(/^ACTIVE$/)).toBeInTheDocument();
  });

  it("redirects SUPER_ADMIN login to /admin/dashboard", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "post").mockResolvedValueOnce({
      data: {
        success: true,
        data: {
          access_token: "admin-jwt",
          user: { id: "u-admin", email: "admin@pg.in", full_name: "Admin", role: "SUPER_ADMIN", status: "ACTIVE" },
        },
      },
    });
    vi.spyOn(apiClient, "get").mockResolvedValueOnce({
      data: {
        success: true,
        data: { total_owners: 4, pending_owners: 1, approved_owners: 3, suspended_owners: 0, active_properties: 5, platform_tenants: 12, new_registrations_30d: 2, suspended_accounts: 0 },
      },
    });

    renderApp("/login");
    await user.type(screen.getByLabelText(/Email Address/i), "admin@pg.in");
    await user.type(screen.getByLabelText(/Password/i), "AdminPass123!");
    await user.click(screen.getByRole("button", { name: /Sign In/i }));

    expect(await screen.findByRole("heading", { name: /Super Admin Dashboard/i })).toBeInTheDocument();
  });

  it("handles rent payment flow including overpayment API error and valid payment", async () => {
    const user = userEvent.setup();
    setAccessToken("owner-token");

    let invoice = {
      id: "inv-1",
      invoice_number: "INV-202605-0001",
      tenant_id: "t-1",
      billing_month: "2026-05-01",
      amount_due: "9000.00",
      amount_paid: "0.00",
      balance_due: "9000.00",
      status: "PENDING",
    };

    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/auth/me") {
        return {
          data: {
            success: true,
            data: { id: "u-o", email: "o@pg.in", full_name: "Owner", role: "PG_OWNER", status: "ACTIVE" },
          },
        };
      }
      if (url === "/rent/invoices") {
        return {
          data: {
            success: true,
            data: [invoice],
            meta: { page: 1, page_size: 10, total_items: 1, total_pages: 1 },
          },
        };
      }
      if (url === "/rent/payments") {
        return { data: { success: true, data: [], meta: { page: 1, page_size: 10, total_items: 0, total_pages: 1 } } };
      }
      if (url === "/rent/overdue") return { data: { success: true, data: [] } };
      if (url === "/allocations") return { data: { success: true, data: [] } };
      if (url === "/tenants") return { data: { success: true, data: [{ id: "t-1", full_name: "Ravi Kumar" }] } };
      throw new Error(`Unexpected GET ${url}`);
    });

    const postSpy = vi
      .spyOn(apiClient, "post")
      .mockRejectedValueOnce({
        response: {
          status: 422,
          data: { success: false, message: "Payment amount exceeds outstanding invoice balance" },
        },
      })
      .mockImplementationOnce(async (url, body) => {
        if (url === "/rent/payments") {
          invoice = {
            ...invoice,
            amount_paid: body.amount,
            balance_due: "4000.00",
            status: "PARTIAL",
          };
          return { data: { success: true, data: { id: "pay-1", receipt_number: "RCP-000001" } } };
        }
        throw new Error(`Unexpected POST ${url}`);
      });

    renderApp("/owner/rent", { skipBootstrap: false });

    const payBtn = await screen.findByRole("button", { name: /Record Payment/i });
    await user.click(payBtn);

    const amountInput = screen.getByLabelText(/Payment Amount/i);
    await user.clear(amountInput);
    await user.type(amountInput, "15000");
    await user.click(screen.getByRole("button", { name: /Submit Payment/i }));

    expect(
      await screen.findByText(/Payment amount exceeds outstanding invoice balance/i)
    ).toBeInTheDocument();

    await user.clear(amountInput);
    await user.type(amountInput, "5000");
    await user.click(screen.getByRole("button", { name: /Submit Payment/i }));

    await waitFor(() =>
      expect(postSpy).toHaveBeenLastCalledWith("/rent/payments", {
        invoice_id: "inv-1",
        amount: "5000",
        payment_method: "UPI",
        payment_reference: null,
      })
    );

    const table = await screen.findByRole("table");
    expect(within(table).getByText(/PARTIAL/i)).toBeInTheDocument();
  });
});
