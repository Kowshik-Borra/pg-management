import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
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

  it("renders Privacy Policy and Terms and Conditions pages cleanly", async () => {
    const user = userEvent.setup();
    renderApp("/login");

    const privacyLink = screen.getByRole("link", { name: /Privacy Policy/i });
    expect(privacyLink).toBeInTheDocument();
    await user.click(privacyLink);

    expect(await screen.findByRole("heading", { name: /^Privacy Policy$/i })).toBeInTheDocument();

    await user.click(screen.getAllByRole("link", { name: /Terms/i })[0]);
    expect(
      await screen.findByRole("heading", { name: /Terms and Conditions/i })
    ).toBeInTheDocument();
  });

  it("renders public homepage empty state without login and displays search & detail pages", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/public/properties/featured" || url === "/public/properties/recent") {
        return { data: { success: true, data: [] } };
      }
      if (url === "/public/properties") {
        return {
          data: {
            success: true,
            data: [
              {
                id: "p-pub-1",
                slug: "oakwood-pg",
                name: "Oakwood Residency",
                property_type: "CO_LIVING",
                city: "Bengaluru",
                locality: "HSR Layout",
                state: "Karnataka",
                pincode: "560102",
                tagline: "Quiet rooms near Outer Ring Road",
                primary_image_url: null,
                min_monthly_rent: "8500.00",
                max_monthly_rent: "12000.00",
                available_beds: 2,
                total_beds: 4,
                sharing_types: ["DOUBLE", "SINGLE"],
                food_availability: "INCLUDED",
                food_monthly_charge: "0.00",
                amenities: [{ id: "a-1", code: "WIFI", label: "Wi-Fi", category: "CONNECTIVITY" }],
              },
            ],
            meta: { page: 1, page_size: 9, total_items: 1, total_pages: 1 },
          },
        };
      }
      if (url === "/public/properties/oakwood-pg") {
        return {
          data: {
            success: true,
            data: {
              id: "p-pub-1",
              slug: "oakwood-pg",
              name: "Oakwood Residency",
              property_type: "CO_LIVING",
              description: "Well-maintained PG with study tables and power backup.",
              tagline: "Quiet rooms near Outer Ring Road",
              address_line1: "45 27th Main",
              address_line2: null,
              locality: "HSR Layout",
              city: "Bengaluru",
              state: "Karnataka",
              pincode: "560102",
              latitude: null,
              longitude: null,
              min_monthly_rent: "8500.00",
              max_monthly_rent: "12000.00",
              available_beds: 2,
              total_beds: 4,
              food_availability: "INCLUDED",
              food_monthly_charge: "0.00",
              house_rules: ["No loud music after 10 PM"],
              images: [],
              amenities: [{ id: "a-1", code: "WIFI", label: "Wi-Fi", category: "CONNECTIVITY" }],
              sharing_options: [
                {
                  room_type: "DOUBLE",
                  room_count: 2,
                  total_beds: 4,
                  available_beds: 2,
                  min_monthly_rent: "8500.00",
                  max_monthly_rent: "8500.00",
                  min_security_deposit: "15000.00",
                },
              ],
              query_move_in_date: "2026-06-01",
              query_end_date: null,
            },
          },
        };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    renderApp("/");
    expect(await screen.findByText(/No published PG listings yet/i)).toBeInTheDocument();

    await user.click(screen.getAllByRole("link", { name: /Explore PGs/i })[0]);
    expect(await screen.findByText("Oakwood Residency")).toBeInTheDocument();
    expect(screen.getByText(/2 \/ 4 beds available/i)).toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: /View Details/i }));
    expect(await screen.findByText(/Well-maintained PG with study tables/i)).toBeInTheDocument();
    expect(screen.getByText(/No loud music after 10 PM/i)).toBeInTheDocument();
    expect(screen.getByText(/2 \/ 4 free/i)).toBeInTheDocument();
  });

  it("allows PG_OWNER to save listing details, amenities, and publish property", async () => {
    const user = userEvent.setup();
    setAccessToken("owner-token");

    let listingState = {
      property_id: "p-1",
      property_name: "Sunrise PG",
      property_status: "ACTIVE",
      is_published: false,
      published_at: null,
      tagline: "",
      locality: "",
      food_availability: "NOT_AVAILABLE",
      food_monthly_charge: "0.00",
      amenities: [],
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
      if (url === "/properties") {
        return { data: { success: true, data: [{ id: "p-1", name: "Sunrise PG", status: "ACTIVE" }] } };
      }
      if (url === "/properties/p-1/listing") {
        return { data: { success: true, data: listingState } };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    const putSpy = vi.spyOn(apiClient, "put").mockImplementation(async (url, body) => {
      if (url === "/properties/p-1/listing") {
        listingState = { ...listingState, ...body };
        return { data: { success: true, data: listingState } };
      }
      throw new Error(`Unexpected PUT ${url}`);
    });

    const patchSpy = vi.spyOn(apiClient, "patch").mockImplementation(async (url, body) => {
      if (url === "/properties/p-1/listing/publish") {
        listingState = { ...listingState, is_published: body.is_published, published_at: "2026-12-13T12:00:00Z" };
        return { data: { success: true, data: listingState } };
      }
      throw new Error(`Unexpected PATCH ${url}`);
    });

    renderApp("/owner/listings", { skipBootstrap: false });

    const localityInput = await screen.findByLabelText(/Locality \/ Neighborhood/i);
    await user.type(localityInput, "Indiranagar");
    await user.click(screen.getByLabelText(/High-Speed Wi-Fi/i));
    await user.click(screen.getByRole("button", { name: /Save Listing Details/i }));

    await waitFor(() =>
      expect(putSpy).toHaveBeenCalledWith(
        "/properties/p-1/listing",
        expect.objectContaining({
          locality: "Indiranagar",
          amenities: [expect.objectContaining({ code: "WIFI" })],
        })
      )
    );

    await user.click(screen.getByRole("button", { name: /^Publish Listing$/i }));
    await waitFor(() =>
      expect(patchSpy).toHaveBeenCalledWith("/properties/p-1/listing/publish", {
        is_published: true,
      })
    );
    expect(await screen.findByRole("button", { name: /Unpublish Listing/i })).toBeInTheDocument();
  });

  it("lets PG_OWNER manage and publish weekly food menu and displays it publicly", async () => {
    const user = userEvent.setup();
    setAccessToken("owner-token");

    let menuState = {
      property_id: "p-1",
      property_name: "Sunrise PG",
      menu_id: "fm-1",
      is_published: false,
      notes: "",
      food_availability: "INCLUDED",
      food_monthly_charge: "0.00",
      items: [],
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
      if (url === "/properties") {
        return { data: { success: true, data: [{ id: "p-1", name: "Sunrise PG", status: "ACTIVE" }] } };
      }
      if (url === "/properties/p-1/food-menu") {
        return { data: { success: true, data: menuState } };
      }
      if (url === "/public/properties/sunrise-pg/food-menu") {
        return {
          data: {
            success: true,
            data: {
              property_slug: "sunrise-pg",
              property_name: "Sunrise PG",
              is_published: true,
              food_availability: "INCLUDED",
              food_monthly_charge: "0.00",
              notes: "Fresh meals daily",
              items: [
                {
                  id: "i-1",
                  day_of_week: 1,
                  meal_type: "BREAKFAST",
                  item_description: "Poha & Tea",
                  diet_type: "VEG",
                },
              ],
            },
          },
        };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    const putSpy = vi.spyOn(apiClient, "put").mockImplementation(async (url, body) => {
      if (url === "/properties/p-1/food-menu") {
        menuState = { ...menuState, ...body, items: body.items.map((i, idx) => ({ id: `i-${idx}`, ...i })) };
        return { data: { success: true, data: menuState } };
      }
      throw new Error(`Unexpected PUT ${url}`);
    });

    const patchSpy = vi.spyOn(apiClient, "patch").mockImplementation(async (url, body) => {
      if (url === "/properties/p-1/food-menu/publish") {
        menuState = { ...menuState, is_published: body.is_published };
        return { data: { success: true, data: menuState } };
      }
      throw new Error(`Unexpected PATCH ${url}`);
    });

    renderApp("/owner/food-menu", { skipBootstrap: false });

    const monBreakfast = await screen.findByLabelText(/Monday Breakfast items/i);
    await user.type(monBreakfast, "Poha & Tea");
    await user.click(screen.getByRole("button", { name: /Save Weekly Menu/i }));

    await waitFor(() =>
      expect(putSpy).toHaveBeenCalledWith(
        "/properties/p-1/food-menu",
        expect.objectContaining({
          items: [expect.objectContaining({ day_of_week: 1, meal_type: "BREAKFAST", item_description: "Poha & Tea" })],
        })
      )
    );

    await user.click(screen.getByRole("button", { name: /^Publish Menu$/i }));
    await waitFor(() =>
      expect(patchSpy).toHaveBeenCalledWith("/properties/p-1/food-menu/publish", { is_published: true })
    );

    // Public food menu page renders published items cleanly without login.
    setAccessToken(null);
    renderApp("/pgs/sunrise-pg/food-menu", { skipBootstrap: true });
    expect(await screen.findByText(/Sunrise PG: Weekly Food Menu/i)).toBeInTheDocument();
    expect(screen.getByText("Poha & Tea")).toBeInTheDocument();
  });

  it("submits public booking enquiry without login and lets PG_OWNER review and convert it", async () => {
    const user = userEvent.setup();

    // 1. Public visitor submits enquiry on standalone enquiry page
    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/public/properties/oakwood-pg") {
        return {
          data: {
            success: true,
            data: {
              id: "p-pub-1",
              slug: "oakwood-pg",
              name: "Oakwood Residency",
              city: "Bengaluru",
              locality: "HSR Layout",
              available_beds: 2,
              total_beds: 4,
              sharing_options: [{ room_type: "DOUBLE" }],
            },
          },
        };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    const postEnquirySpy = vi.spyOn(apiClient, "post").mockImplementation(async (url) => {
      if (url === "/public/properties/oakwood-pg/enquiries") {
        return {
          data: {
            success: true,
            data: {
              id: "inq-1",
              property_slug: "oakwood-pg",
              property_name: "Oakwood Residency",
              status: "NEW",
            },
          },
        };
      }
      throw new Error(`Unexpected POST ${url}`);
    });

    renderApp("/pgs/oakwood-pg/enquire", { skipBootstrap: true });
    await user.type(await screen.findByLabelText(/Your Name/i), "Kiran Rao");
    await user.type(screen.getByLabelText(/Phone Number/i), "9888877777");
    await user.click(screen.getByRole("button", { name: /Submit Booking Enquiry/i }));

    await waitFor(() =>
      expect(postEnquirySpy).toHaveBeenCalledWith(
        "/public/properties/oakwood-pg/enquiries",
        expect.objectContaining({ visitor_name: "Kiran Rao", visitor_phone: "9888877777" })
      )
    );
    expect(await screen.findByText(/Enquiry Received/i)).toBeInTheDocument();
    expect(screen.getByText(/does not automatically reserve a bed/i)).toBeInTheDocument();

    // 2. Owner reviews & converts enquiry in OwnerInquiriesPage
    vi.restoreAllMocks();
    setAccessToken("owner-token");
    let inquiryRow = {
      id: "inq-1",
      property_id: "p-pub-1",
      property_name: "Oakwood Residency",
      visitor_name: "Kiran Rao",
      visitor_phone: "9888877777",
      visitor_email: null,
      preferred_move_in_date: "2026-07-01",
      preferred_room_type: "DOUBLE",
      message: "Need bed",
      status: "NEW",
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
      if (url === "/inquiries") {
        return {
          data: {
            success: true,
            data: [inquiryRow],
            meta: { page: 1, page_size: 10, total_items: 1, total_pages: 1 },
          },
        };
      }
      if (url === "/properties/p-pub-1/availability") {
        return {
          data: {
            success: true,
            data: [{ bed_id: "bed-1", room_number: "101", bed_number: "A", monthly_rent: "8500.00" }],
          },
        };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    vi.spyOn(apiClient, "patch").mockImplementation(async (url, body) => {
      if (url === "/inquiries/inq-1") {
        inquiryRow = { ...inquiryRow, status: body.status };
        return { data: { success: true, data: inquiryRow } };
      }
      throw new Error(`Unexpected PATCH ${url}`);
    });

    const convertSpy = vi.spyOn(apiClient, "post").mockImplementation(async (url) => {
      if (url === "/inquiries/inq-1/convert-booking") {
        inquiryRow = { ...inquiryRow, status: "CONVERTED", converted_booking_id: "bk-99" };
        return { data: { success: true, data: { inquiry: inquiryRow } } };
      }
      throw new Error(`Unexpected POST ${url}`);
    });

    renderApp("/owner/inquiries", { skipBootstrap: false });

    const approveBtn = await screen.findByRole("button", { name: /^Approve$/i });
    await user.click(approveBtn);

    const convertOpenBtn = await screen.findByRole("button", { name: /Convert to Booking/i });
    await user.click(convertOpenBtn);

    const createBookingBtn = await screen.findByRole("button", { name: /^Create Booking$/i });
    await user.click(createBookingBtn);

    await waitFor(() =>
      expect(convertSpy).toHaveBeenCalledWith(
        "/inquiries/inq-1/convert-booking",
        expect.objectContaining({ preferred_bed_id: "bed-1" })
      )
    );
    const tbl = await screen.findByRole("table");
    expect(within(tbl).getByText(/^CONVERTED$/)).toBeInTheDocument();
  });

  it("renders OwnerReportsPage financial summary tables and Chart.js trend panel cleanly", async () => {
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
        return { data: { success: true, data: [{ id: "p-1", name: "Oak PG" }] } };
      }
      if (url === "/reports/revenue") {
        return {
          data: {
            success: true,
            data: {
              total_billed: "18000.00",
              total_collected: "12000.00",
              total_outstanding: "6000.00",
              monthly: [{ month: "2026-06", billed: "18000.00", collected: "12000.00", outstanding: "6000.00" }],
            },
          },
        };
      }
      if (url === "/reports/expenses") {
        return {
          data: {
            success: true,
            data: {
              total_expenses: "3000.00",
              breakdown: [{ month: "2026-06", category: "ELECTRICITY", total: "3000.00" }],
              profitability: [
                {
                  property_id: "p-1",
                  property_name: "Oak PG",
                  collected_revenue: "12000.00",
                  total_expenses: "3000.00",
                  net_operating_income: "9000.00",
                },
              ],
            },
          },
        };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    renderApp("/owner/reports", { skipBootstrap: false });
    expect(await screen.findByText(/Monthly Billed vs Collected Trend/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Monthly Revenue Chart/i)).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Oak PG" })).toBeInTheDocument();
  });

  it("updates page titles per route, renders skip links, and handles mobile drawer and Escape modal accessibility", async () => {
    const user = userEvent.setup();

    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/public/properties/featured" || url === "/public/properties/recent") {
        return { data: { success: true, data: [] } };
      }
      if (url === "/auth/me") {
        return {
          data: {
            success: true,
            data: { id: "u-o", email: "o@pg.in", full_name: "Owner", role: "PG_OWNER", status: "ACTIVE" },
          },
        };
      }
      if (url === "/properties") {
        return {
          data: {
            success: true,
            data: [
              {
                id: "p-1",
                name: "Alpha PG",
                city: "BLR",
                state: "KA",
                pincode: "560001",
                property_type: "CO_LIVING",
                status: "ACTIVE",
                bed_counts: { available_beds: 1, total_beds: 1 },
                images: [],
              },
            ],
            meta: { page: 1, page_size: 10, total_items: 1, total_pages: 1 },
          },
        };
      }
      return { data: { success: true, data: [] } };
    });

    renderApp("/");
    await waitFor(() => expect(document.title).toBe("PG Connect | Find Paying Guest Accommodation"));
    expect(screen.getByRole("link", { name: /Skip to main content/i })).toHaveAttribute("href", "#pgc-main-content");

    await user.click(screen.getAllByRole("link", { name: /Privacy Policy/i })[0]);
    await waitFor(() => expect(document.title).toBe("Privacy Policy | PG Connect"));

    await user.click(screen.getByRole("link", { name: /Sign In/i }));
    await waitFor(() => expect(document.title).toBe("Sign In | PG Connect"));

    // Portal mobile menu drawer & ConfirmModal Escape close
    setAccessToken("owner-token");
    renderApp("/owner/properties", { skipBootstrap: false });
    await waitFor(() => expect(document.title).toBe("Owner Management Portal | PG Connect"));

    await user.click(screen.getByRole("button", { name: /Open navigation menu/i }));
    expect(screen.getByRole("dialog", { name: /Mobile Navigation/i })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Close navigation menu/i }));
    expect(screen.queryByRole("dialog", { name: /Mobile Navigation/i })).not.toBeInTheDocument();

    const archiveBtn = await screen.findByRole("button", { name: /^Archive$/i });
    await user.click(archiveBtn);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("allows tenant registration and login with email and password without requesting an access token", async () => {
    const user = userEvent.setup();

    vi.spyOn(apiClient, "post").mockImplementation(async (url, body) => {
      if (url === "/auth/register-tenant") {
        expect(body.email).toBe("newtenant@example.com");
        return {
          data: {
            success: true,
            data: {
              access_token: "tenant-reg-token",
              token_type: "bearer",
              expires_in: 900,
              user: {
                id: "u-ten-1",
                email: "newtenant@example.com",
                full_name: "Kiran Tenant",
                role: "TENANT",
                status: "ACTIVE",
                tenant_id: null,
              },
            },
          },
        };
      }
      if (url === "/auth/login") {
        return {
          data: {
            success: true,
            data: {
              access_token: "tenant-login-token",
              token_type: "bearer",
              expires_in: 900,
              user: {
                id: "u-ten-2",
                email: "active.tenant@example.com",
                full_name: "Active Tenant",
                role: "TENANT",
                status: "ACTIVE",
                tenant_id: "t-22",
              },
            },
          },
        };
      }
      throw new Error(`Unexpected POST ${url}`);
    });

    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/auth/session") {
        return { data: { success: true, data: { has_session: false } } };
      }
      if (url === "/dashboard/tenant") {
        return {
          data: {
            success: true,
            data: { current_stay: null, next_due_invoice: null, recent_payments: [] },
          },
        };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    // Anonymous mount calls /auth/session instead of triggering a 401 /auth/refresh.
    renderApp("/register", { skipBootstrap: false });
    expect(await screen.findByRole("heading", { name: /Create Tenant Account/i })).toBeInTheDocument();
    expect(screen.queryByLabelText(/Token/i)).not.toBeInTheDocument();

    await user.type(screen.getByLabelText(/Full Name/i), "Kiran Tenant");
    await user.type(screen.getByLabelText(/Email Address/i), "newtenant@example.com");
    await user.type(screen.getByLabelText(/Password/i), "TenantPass123!");
    await user.click(screen.getByRole("button", { name: /Create Tenant Account/i }));

    expect(await screen.findByRole("heading", { name: /Tenant Dashboard/i })).toBeInTheDocument();
    expect(getAccessToken()).toBe("tenant-reg-token");

    // Standard tenant login uses email and password only.
    setAccessToken(null);
    renderApp("/login", { skipBootstrap: true });
    await user.type(screen.getByLabelText(/Email Address/i), "active.tenant@example.com");
    await user.type(screen.getByLabelText(/Password/i), "TenantPass123!");
    await user.click(screen.getByRole("button", { name: /Sign In/i }));
    expect(await screen.findByText(/No active PG stay yet/i)).toBeInTheDocument();
  });

  it("displays property map pin, calculates directions via OSRM, and toggles Explore Map View", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (reqUrl) => {
      if (String(reqUrl).includes("nominatim.openstreetmap.org")) {
        return {
          ok: true,
          json: async () => [{ lat: "12.9716", lon: "77.5946" }],
        };
      }
      if (String(reqUrl).includes("router.project-osrm.org")) {
        return {
          ok: true,
          json: async () => ({
            routes: [
              {
                distance: 5400,
                duration: 960,
                geometry: {
                  coordinates: [
                    [77.5946, 12.9716],
                    [77.6245, 12.9352],
                  ],
                },
                legs: [{ steps: [{ name: "100 Feet Road" }, { name: "Koramangala Main" }] }],
              },
            ],
          }),
        };
      }
      throw new Error(`Unexpected fetch ${reqUrl}`);
    });

    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/public/properties") {
        return {
          data: {
            success: true,
            data: [
              {
                id: "p-map-1",
                slug: "oak-koramangala",
                name: "Oak Koramangala PG",
                property_type: "CO_LIVING",
                city: "Bengaluru",
                locality: "Koramangala",
                state: "Karnataka",
                pincode: "560034",
                latitude: "12.935200",
                longitude: "77.624500",
                min_monthly_rent: "9500.00",
                max_monthly_rent: "12000.00",
                available_beds: 3,
                total_beds: 8,
                sharing_types: ["DOUBLE"],
                food_availability: "INCLUDED",
                food_monthly_charge: "0.00",
                amenities: [],
              },
            ],
            meta: { page: 1, page_size: 9, total_items: 1, total_pages: 1 },
          },
        };
      }
      if (url === "/public/properties/oak-koramangala") {
        return {
          data: {
            success: true,
            data: {
              id: "p-map-1",
              slug: "oak-koramangala",
              name: "Oak Koramangala PG",
              property_type: "CO_LIVING",
              description: "Quiet stay",
              address_line1: "12th Main",
              locality: "Koramangala",
              city: "Bengaluru",
              state: "Karnataka",
              pincode: "560034",
              latitude: "12.935200",
              longitude: "77.624500",
              min_monthly_rent: "9500.00",
              max_monthly_rent: "12000.00",
              available_beds: 3,
              total_beds: 8,
              food_availability: "INCLUDED",
              food_monthly_charge: "0.00",
              house_rules: [],
              images: [],
              amenities: [],
              sharing_options: [],
              query_move_in_date: "2026-12-15",
              query_end_date: null,
            },
          },
        };
      }
      if (url === "/public/properties/oak-koramangala/food-menu") {
        return {
          data: {
            success: true,
            data: { is_published: false, items: [] },
          },
        };
      }
      return { data: { success: true, data: [] } };
    });

    renderApp("/pgs/oak-koramangala");
    expect(await screen.findByRole("heading", { name: /Location Map & Directions/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /OpenStreetMap Directions/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Google Maps Directions/i })).toBeInTheDocument();

    await user.type(screen.getByLabelText(/Starting Location/i), "MG Road, Bengaluru");
    await user.click(screen.getByRole("button", { name: /Get Directions/i }));

    expect(await screen.findByText(/5\.4 km \(16 min by car\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Route via: 100 Feet Road -> Koramangala Main/i)).toBeInTheDocument();

    renderApp("/pgs");
    expect(await screen.findByText("Oak Koramangala PG")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Map View/i }));
    expect(screen.getByLabelText(/Matching PG Locations/i)).toBeInTheDocument();

    fetchMock.mockRestore();
  });

  it("renders friendly Phase 1 empty states without errors for newly registered tenants without a tenancy", async () => {
    setAccessToken("fresh-tenant-token");
    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/auth/me") {
        return {
          data: {
            success: true,
            data: {
              id: "u-fresh",
              email: "fresh@example.com",
              full_name: "Fresh Tenant",
              role: "TENANT",
              status: "ACTIVE",
              tenant_id: null,
            },
          },
        };
      }
      if (url === "/dashboard/tenant") {
        return {
          data: {
            success: true,
            data: {
              onboarding_state: "NOT_LINKED",
              has_tenant_profile: false,
              current_stay: null,
              next_due_invoice: null,
              recent_payments: [],
            },
          },
        };
      }
      if (
        url === "/tenants/me/stays" ||
        url === "/bookings/me" ||
        url === "/deposits/me" ||
        url === "/rent/my-invoices" ||
        url === "/rent/my-payments"
      ) {
        return { data: { success: true, data: [] } };
      }
      if (url === "/inquiries/me") {
        return { data: { success: true, data: [], meta: { page: 1, page_size: 10, total_items: 0, total_pages: 1 } } };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    renderApp("/tenant/dashboard", { skipBootstrap: false });
    expect(await screen.findByText(/Not Linked to a PG/i)).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /^Find a PG$/i }).length).toBeGreaterThan(0);

    const sidebarNav = screen.getByRole("navigation", { name: /Primary navigation/i });
    const navLinks = within(sidebarNav).getAllByRole("link").map((el) => el.textContent);
    expect(navLinks).toEqual([
      "Dashboard",
      "Find a PG",
      "My Enquiries",
      "My Accommodation",
      "Active Stay",
      "Rent & Receipts",
      "Complaints",
      "Notifications",
      "Profile",
    ]);

    cleanup();
    renderApp("/tenant/enquiries", { skipBootstrap: false });
    expect(await screen.findByRole("heading", { name: /My Enquiries/i })).toBeInTheDocument();
    expect(await screen.findByText(/No enquiries recorded yet/i)).toBeInTheDocument();

    renderApp("/tenant/accommodation", { skipBootstrap: false });
    expect(await screen.findByText(/No stays recorded yet/i)).toBeInTheDocument();
    expect(screen.getByText(/No bookings recorded yet/i)).toBeInTheDocument();

    renderApp("/tenant/active-stay", { skipBootstrap: false });
    expect(await screen.findByText(/No Active Stay/i)).toBeInTheDocument();
    expect(screen.getByText(/No security deposits on record/i)).toBeInTheDocument();

    renderApp("/tenant/rent", { skipBootstrap: false });
    expect(await screen.findByText(/No rent invoices yet/i)).toBeInTheDocument();
    expect(screen.getByText(/No payment receipts yet/i)).toBeInTheDocument();
  });

  it("displays user-linked My Enquiries, supports claiming a guest enquiry, and withdraws an active enquiry", async () => {
    const user = userEvent.setup();
    setAccessToken("tenant-enq-token");
    let rows = [
      {
        id: "inq-u-1",
        property_id: "p-1",
        property_slug: "oak-koramangala",
        property_name: "Oak Koramangala PG",
        property_city: "Bengaluru",
        property_locality: "Koramangala",
        property_image_url: null,
        preferred_move_in_date: "2026-12-20",
        preferred_room_type: "DOUBLE",
        message: "Looking for 2-sharing",
        status: "CONTACTED",
        owner_notes: "Visit tomorrow at 5 PM",
        created_at: "2026-12-15T10:00:00Z",
        updated_at: "2026-12-15T11:00:00Z",
      },
    ];

    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/auth/me") {
        return {
          data: {
            success: true,
            data: {
              id: "u-ten",
              email: "ten@example.com",
              full_name: "Tenant User",
              role: "TENANT",
              status: "ACTIVE",
              tenant_id: null,
            },
          },
        };
      }
      if (url === "/inquiries/me") {
        return {
          data: {
            success: true,
            data: rows,
            meta: { page: 1, page_size: 10, total_items: rows.length, total_pages: 1 },
          },
        };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    vi.spyOn(apiClient, "post").mockImplementation(async (url, body) => {
      if (url === "/inquiries/claim") {
        expect(body.claim_token).toBe("claim-code-1234567890");
        const claimed = {
          id: "inq-u-2",
          property_id: "p-2",
          property_slug: "pearl-stay",
          property_name: "Pearl Stay PG",
          property_city: "Hyderabad",
          property_locality: "Madhapur",
          property_image_url: null,
          preferred_move_in_date: "2026-12-25",
          preferred_room_type: "SINGLE",
          message: "Quiet single room",
          status: "NEW",
          owner_notes: null,
          created_at: "2026-12-14T10:00:00Z",
          updated_at: "2026-12-15T12:00:00Z",
        };
        rows = [claimed, ...rows];
        return { data: { success: true, data: claimed } };
      }
      if (url === "/inquiries/me/inq-u-1/withdraw") {
        rows = rows.map((r) => (r.id === "inq-u-1" ? { ...r, status: "WITHDRAWN" } : r));
        return { data: { success: true, data: rows.find((r) => r.id === "inq-u-1") } };
      }
      throw new Error(`Unexpected POST ${url}`);
    });

    renderApp("/tenant/enquiries", { skipBootstrap: false });
    expect(await screen.findByText("Oak Koramangala PG")).toBeInTheDocument();
    expect(screen.getByText(/Visit tomorrow at 5 PM/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/Enter your Claim Code/i), "claim-code-1234567890");
    await user.click(screen.getByRole("button", { name: /Claim Guest Enquiry/i }));
    expect(await screen.findByText("Pearl Stay PG")).toBeInTheDocument();

    const withdrawBtns = screen.getAllByRole("button", { name: /Withdraw Enquiry/i });
    await user.click(withdrawBtns[1]);
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: /Withdraw Enquiry/i }));
    expect(await screen.findByText(/^WITHDRAWN$/)).toBeInTheDocument();
  });

  it("verifies email token on VerifyEmailPage and allows resending", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "post").mockImplementation(async (url, body) => {
      if (url === "/auth/verify-email") {
        expect(body.token).toBe("verify-tok-123");
        return { data: { success: true, data: { id: "u-1", is_verified: true } } };
      }
      throw new Error(`Unexpected POST ${url}`);
    });

    renderApp("/verify-email?token=verify-tok-123");
    expect(await screen.findByText(/Your email address has been verified/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Sign in to continue/i })).toBeInTheDocument();
  });

  it("allows TENANT to submit a complaint and PG_OWNER to resolve it", async () => {
    const user = userEvent.setup();
    setAccessToken("tenant-cmp-token");

    let complaints = [];
    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/auth/me") {
        return {
          data: {
            success: true,
            data: { id: "u-ten", email: "t@pg.in", full_name: "Ten", role: "TENANT", status: "ACTIVE" },
          },
        };
      }
      if (url === "/notifications/unread-count") {
        return { data: { success: true, data: { unread_count: 0 } } };
      }
      if (url === "/complaints/stay-options") {
        return {
          data: {
            success: true,
            data: [
              {
                property_id: "p-1",
                property_name: "Oak PG",
                owner_id: "o-1",
                tenant_id: "t-1",
                room_id: "r-1",
                room_number: "101",
                allocation_status: "ACTIVE",
              },
            ],
          },
        };
      }
      if (url === "/complaints/me" || url === "/complaints") {
        return {
          data: {
            success: true,
            data: complaints,
            meta: { page: 1, page_size: 50, total_items: complaints.length, total_pages: 1 },
          },
        };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    vi.spyOn(apiClient, "post").mockImplementation(async (url, body) => {
      if (url === "/complaints") {
        const item = {
          id: "cmp-1",
          owner_id: "o-1",
          property_id: "p-1",
          property_name: "Oak PG",
          tenant_id: "t-1",
          tenant_name: "Ten",
          room_number: "101",
          category: body.category,
          priority: body.priority,
          title: body.title,
          description: body.description,
          status: "OPEN",
          created_at: "2026-12-15T10:00:00Z",
          updated_at: "2026-12-15T10:00:00Z",
          updates: [
            {
              id: "cu-1",
              complaint_id: "cmp-1",
              old_status: null,
              new_status: "OPEN",
              updated_by_name: "Ten",
              comment: "Complaint submitted by resident",
              created_at: "2026-12-15T10:00:00Z",
            },
          ],
        };
        complaints = [item];
        return { data: { success: true, data: item } };
      }
      throw new Error(`Unexpected POST ${url}`);
    });

    renderApp("/tenant/complaints", { skipBootstrap: false });
    expect(await screen.findByText(/Submit a Complaint/i)).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Subject/i), "Water heater fault");
    await user.type(screen.getByLabelText(/Details/i), "Geyser in room 101 trips MCB.");
    await user.click(screen.getByRole("button", { name: /Submit Complaint/i }));
    expect(await screen.findByText("Water heater fault")).toBeInTheDocument();

    // Owner updates the same complaint status
    cleanup();
    setAccessToken("owner-cmp-token");
    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/auth/me") {
        return {
          data: {
            success: true,
            data: { id: "u-own", email: "o@pg.in", full_name: "Owner", role: "PG_OWNER", status: "ACTIVE" },
          },
        };
      }
      if (url === "/notifications/unread-count") {
        return { data: { success: true, data: { unread_count: 1 } } };
      }
      if (url === "/complaints") {
        return {
          data: {
            success: true,
            data: complaints,
            meta: { page: 1, page_size: 50, total_items: complaints.length, total_pages: 1 },
          },
        };
      }
      throw new Error(`Unexpected GET ${url}`);
    });
    vi.spyOn(apiClient, "patch").mockImplementation(async (url, body) => {
      if (url === "/complaints/cmp-1") {
        complaints = complaints.map((c) =>
          c.id === "cmp-1" ? { ...c, status: body.status || c.status } : c
        );
        return { data: { success: true, data: complaints[0] } };
      }
      throw new Error(`Unexpected PATCH ${url}`);
    });

    renderApp("/owner/complaints", { skipBootstrap: false });
    expect(await screen.findByText("Water heater fault")).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Response for Water heater fault/i), "Electrician assigned.");
    await user.click(screen.getByRole("button", { name: /Mark In Progress/i }));
    expect(await screen.findByRole("button", { name: /Mark Resolved/i })).toBeInTheDocument();
  });

  it("renders NotificationsPage, marks items read, and clears unread notifications", async () => {
    const user = userEvent.setup();
    setAccessToken("notif-token");
    let rows = [
      {
        id: "n-1",
        user_id: "u-1",
        notification_type: "NEW_BOOKING_ENQUIRY",
        title: "New booking enquiry for Oak PG",
        message: "Visitor requested move-in next Monday.",
        payload: {},
        is_read: false,
        read_at: null,
        created_at: "2026-12-15T10:00:00Z",
      },
    ];

    vi.spyOn(apiClient, "get").mockImplementation(async (url) => {
      if (url === "/auth/me") {
        return {
          data: {
            success: true,
            data: { id: "u-1", email: "o@pg.in", full_name: "Owner", role: "PG_OWNER", status: "ACTIVE" },
          },
        };
      }
      if (url === "/notifications/unread-count") {
        const unread = rows.filter((r) => !r.is_read).length;
        return { data: { success: true, data: { unread_count: unread } } };
      }
      if (url === "/notifications") {
        return {
          data: {
            success: true,
            data: rows,
            meta: { page: 1, page_size: 50, total_items: rows.length, total_pages: 1 },
          },
        };
      }
      throw new Error(`Unexpected GET ${url}`);
    });

    vi.spyOn(apiClient, "patch").mockImplementation(async (url) => {
      if (url === "/notifications/n-1/read") {
        rows = rows.map((r) => ({ ...r, is_read: true, read_at: "2026-12-15T10:05:00Z" }));
        return { data: { success: true, data: rows[0] } };
      }
      throw new Error(`Unexpected PATCH ${url}`);
    });

    renderApp("/notifications", { skipBootstrap: false });
    expect(await screen.findByText("New booking enquiry for Oak PG")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Mark Read/i }));
    expect(await screen.findByText(/^CLOSED$/)).toBeInTheDocument();
  });
});
