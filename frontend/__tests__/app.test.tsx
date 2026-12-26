import AsyncStorage from "@react-native-async-storage/async-storage";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";
import { Text, View } from "react-native";

import BusinessDashboard from "@/app/(business)/index";
import ConsumerDemandScreen from "@/app/(consumer)/demand";
import NewListingScreen from "@/app/(farmer)/listings/new";
import FarmerOrdersScreen from "@/app/(farmer)/orders";
import FarmerProfileScreen from "@/app/(farmer)/profile";
import LogisticsVehiclesScreen from "@/app/(logistics)/vehicles";
import OwnerCentresScreen from "@/app/(owner)/centres";
import OwnerFinancialsScreen from "@/app/(owner)/financials";
import OwnerOperationsScreen from "@/app/(owner)/operations";
import OwnerSubscriptionsScreen from "@/app/(owner)/subscriptions";
import OwnerTrustScreen from "@/app/(owner)/trust";
import RoleAnalyticsScreen from "@/app/analytics";
import { roleToRoute } from "@/app/index";
import { RoleGuard } from "@/components/auth/RoleGuard";
import { Button } from "@/components/ui/Button";
import { ErrorBoundary } from "@/components/ui/ErrorBoundary";
import { ErrorState } from "@/components/ui/ErrorState";
import { Input } from "@/components/ui/Input";
import i18n from "@/lib/i18n";
import { cacheMarketplaceListings, loadCachedMarketplaceListings } from "@/lib/offline";
import { API_BASE_URL, apiRequest, registerTokenRefreshHandler, resolveApiBaseUrl } from "@/lib/api";

const mockRedirect = jest.fn();
jest.mock("expo-router", () => ({
  Redirect: ({ href }: { href: string }) => {
    mockRedirect(href);
    return null;
  },
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn() }),
  Link: ({ children }: { children: React.ReactNode }) => children,
}));

const mockUseAuth = jest.fn();
jest.mock("@/lib/auth", () => ({
  useAuth: () => mockUseAuth(),
}));
jest.mock("expo-image-picker", () => ({
  launchImageLibraryAsync: jest.fn(),
  requestMediaLibraryPermissionsAsync: jest.fn(),
}));

describe("KrishiConnect Frontend Tests", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  test("roleToRoute maps all 5 roles accurately", () => {
    expect(roleToRoute("farmer")).toBe("/(farmer)");
    expect(roleToRoute("consumer")).toBe("/(consumer)");
    expect(roleToRoute("business")).toBe("/(business)");
    expect(roleToRoute("logistics")).toBe("/(logistics)");
    expect(roleToRoute("owner")).toBe("/(owner)");
  });

  test("RoleGuard redirects unauthenticated users and mismatched roles", async () => {
    mockUseAuth.mockReturnValue({ user: null, isLoading: false });
    await render(
      <RoleGuard allowedRole="farmer">
        <Text>Farmer Only</Text>
      </RoleGuard>
    );
    expect(mockRedirect).toHaveBeenCalledWith("/(auth)/login");

    mockRedirect.mockClear();
    mockUseAuth.mockReturnValue({ user: { role: "consumer" }, isLoading: false });
    await render(
      <RoleGuard allowedRole="owner">
        <Text>Owner Only</Text>
      </RoleGuard>
    );
    expect(mockRedirect).toHaveBeenCalledWith("/(consumer)");
  });

  test("RoleGuard renders children for authorized role", async () => {
    mockUseAuth.mockReturnValue({ user: { role: "business" }, isLoading: false });
    const { getByText } = await render(
      <RoleGuard allowedRole="business">
        <Text>B2B Portal</Text>
      </RoleGuard>
    );
    expect(getByText("B2B Portal")).toBeTruthy();
  });

  test("Button and Input render and handle interactions", async () => {
    const onPress = jest.fn();
    const { getByText } = await render(<Button title="Place Order" onPress={onPress} />);
    await fireEvent.press(getByText("Place Order"));
    expect(onPress).toHaveBeenCalledTimes(1);

    const { getByText: getInputText } = await render(
      <Input label="Farm Name" error="Farm name is required" />
    );
    expect(getInputText("Farm name is required")).toBeTruthy();
  });

  test("apiRequest refreshes token on 401 and retries once", async () => {
    const mockFetch = jest
      .fn()
      .mockResolvedValueOnce({
        ok: false,
        status: 401,
        json: async () => ({ detail: "Expired" }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ id: "u1", role: "farmer" }),
      });
    global.fetch = mockFetch as unknown as typeof fetch;

    const refreshMock = jest.fn(async () => "new-access-token");
    registerTokenRefreshHandler(refreshMock);

    const data = await apiRequest<{ id: string }>("/users/me", { token: "expired-token" });
    expect(refreshMock).toHaveBeenCalledTimes(1);
    expect(mockFetch).toHaveBeenCalledTimes(2);
    expect(data.id).toBe("u1");
  });

  test("API_BASE_URL points to production backend and avoids duplicate /api/v1 prefixes", async () => {
    expect(API_BASE_URL).toBe("https://krishiconnect-api-cgks.onrender.com/api/v1");
    const mockFetch = jest.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({ ok: true }),
    }));
    global.fetch = mockFetch as unknown as typeof fetch;

    await apiRequest("/api/v1/categories");
    await apiRequest("/categories");

    expect(mockFetch).toHaveBeenNthCalledWith(
      1,
      "https://krishiconnect-api-cgks.onrender.com/api/v1/categories",
      expect.any(Object)
    );
    expect(mockFetch).toHaveBeenNthCalledWith(
      2,
      "https://krishiconnect-api-cgks.onrender.com/api/v1/categories",
      expect.any(Object)
    );
  });

  test("FarmerProfileScreen displays reputation summary and reviews", async () => {
    mockUseAuth.mockReturnValue({
      user: { id: "farmer-1", role: "farmer", full_name: "Ramesh" },
      accessToken: "valid-token",
      isLoading: false,
    });

    const mockFetch = jest.fn(async (url: string) => {
      if (url.endsWith("/farmer/profile")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ id: "fp1", user_id: "farmer-1", farm_name: "Kaveri Farm", district: "Mandya" }),
        };
      }
      if (url.endsWith("/reviews/user/farmer-1")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ user_id: "farmer-1", average_rating: 5.0, review_count: 1 }),
        };
      }
      if (url.endsWith("/reviews/user/farmer-1/list")) {
        return {
          ok: true,
          status: 200,
          json: async () => [
            {
              id: "rev-1",
              order_id: "ord-1",
              order_number: "KC-22BC29B4",
              reviewer_id: "cons-1",
              reviewer_name: "Demo Consumer",
              rating: 5,
              comment: "good",
              created_at: "2026-12-25T04:26:26Z",
            },
          ],
        };
      }
      return { ok: false, status: 404, json: async () => ({ detail: "Not found" }) };
    });
    global.fetch = mockFetch as unknown as typeof fetch;

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
    const { getByText } = await render(
      <QueryClientProvider client={qc}>
        <FarmerProfileScreen />
      </QueryClientProvider>
    );

    await waitFor(
      () => {
        expect(getByText("Reviews & Reputation")).toBeTruthy();
        expect(getByText("5.0")).toBeTruthy();
        expect(getByText("good")).toBeTruthy();
        expect(getByText("Order KC-22BC29B4")).toBeTruthy();
      },
      { timeout: 10000 }
    );
    qc.clear();
  }, 15000);

  test("FarmerOrdersScreen displays gross subtotal, 3% commission, and net payable", async () => {
    mockUseAuth.mockReturnValue({
      user: { id: "farmer-1", role: "farmer", full_name: "Ramesh" },
      accessToken: "valid-token",
      isLoading: false,
    });

    global.fetch = jest.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => [
        {
          id: "sub-1",
          suborder_number: "KC-SUB-1001",
          pickup_location: "Mandya",
          items_subtotal: 1000,
          delivery_fee: 45,
          suborder_total: 1045,
          delivery_mode: "shared",
          commission_rate: 0.03,
          commission_amount: 30,
          farmer_payable_amount: 970,
          refunded_amount: 0,
          status: "delivered",
          items: [
            {
              id: "item-1",
              product_name: "Organic Ragi",
              unit: "kg",
              quantity: 10,
              unit_price: 100,
              line_total: 1000,
            },
          ],
        },
      ],
    })) as unknown as typeof fetch;

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
    const { getByText } = await render(
      <QueryClientProvider client={qc}>
        <FarmerOrdersScreen />
      </QueryClientProvider>
    );

    await waitFor(
      () => {
        expect(getByText("Gross Produce Subtotal: ₹1000.00")).toBeTruthy();
        expect(getByText("Platform Commission (3.0%): -₹30.00")).toBeTruthy();
        expect(getByText("Net Farmer Payable: ₹970.00")).toBeTruthy();
      },
      { timeout: 10000 }
    );
    qc.clear();
  }, 15000);

  test("OwnerFinancialsScreen renders GMV, platform revenue, and ledger entries", async () => {
    mockUseAuth.mockReturnValue({
      user: { id: "owner-1", role: "owner", full_name: "Super Admin" },
      accessToken: "valid-token",
      isLoading: false,
    });

    global.fetch = jest.fn(async (url: string) => {
      if (url.includes("/owner/financials/summary")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            total_gmv_inr: 1000,
            completed_orders_count: 1,
            gross_commission_inr: 30,
            commission_reversals_inr: 0,
            net_commission_revenue_inr: 30,
            subscription_revenue_inr: 499,
            farmtrust_revenue_inr: 199,
            service_fee_revenue_inr: 0,
            total_platform_revenue_inr: 728,
            customer_delivery_collections_inr: 65,
            logistics_partner_payouts_inr: 55.25,
            farmer_payables_inr: 970,
            refunds_inr: 0,
            variable_costs_inr: 20,
            contribution_per_order_inr: 708,
            monthly_breakdown: [],
          }),
        };
      }
      if (url.includes("/owner/financials/ledger")) {
        return {
          ok: true,
          status: 200,
          json: async () => [
            {
              id: "led-1",
              entry_type: "farmer_commission",
              direction: "credit",
              amount_inr: 30,
              reference_type: "suborder",
              reference_id: "sub-1",
              is_reversal: false,
              notes: "3% commission",
              created_at: "2026-12-25T05:00:00Z",
            },
          ],
        };
      }
      return { ok: false, status: 404, json: async () => ({ detail: "Not found" }) };
    }) as unknown as typeof fetch;

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
    const { getByText } = await render(
      <QueryClientProvider client={qc}>
        <OwnerFinancialsScreen />
      </QueryClientProvider>
    );

    await waitFor(
      () => {
        expect(getByText("Owner Financial Ledger & P&L")).toBeTruthy();
        expect(getByText("₹1000.00")).toBeTruthy();
        expect(getByText("₹728.00")).toBeTruthy();
        expect(getByText("farmer_commission (credit) — ₹30.00 ")).toBeTruthy();
      },
      { timeout: 10000 }
    );
    qc.clear();
  }, 15000);

  test("ErrorState renders message and triggers retry callback; apiRequest retries GET on 503", async () => {
    const onRetry = jest.fn();
    const { getByText } = await render(
      <ErrorState message="Network unavailable" onRetry={onRetry} />
    );
    await fireEvent.press(getByText("Retry"));
    expect(onRetry).toHaveBeenCalledTimes(1);

    const mockFetch = jest
      .fn()
      .mockResolvedValueOnce({ ok: false, status: 503, json: async () => ({ detail: "Busy" }) })
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ status: "ok" }) });
    global.fetch = mockFetch as unknown as typeof fetch;

    const res = await apiRequest<{ status: string }>("/health");
    expect(mockFetch).toHaveBeenCalledTimes(2);
    expect(res.status).toBe("ok");
  });

  test("OwnerSubscriptionsScreen displays expiry, days remaining, and missing-date review state", async () => {
    mockUseAuth.mockReturnValue({
      user: { id: "owner-1", role: "owner", full_name: "Super Admin" },
      accessToken: "valid-token",
      isLoading: false,
    });

    global.fetch = jest.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => [
        {
          id: "sub-1",
          user_id: "b-1",
          business_name: "Kaveri Agro Foods",
          business_email: "kaveri@b2b.in",
          plan_name: "B2B Pro Monthly",
          billing_period: "monthly",
          price_inr: 499,
          status: "active_sandbox",
          auto_renew: true,
          started_at: "2026-12-25T00:00:00Z",
          expires_at: "2027-01-25T00:00:00Z",
          cancelled_at: null,
          days_remaining: 31,
          requires_review: false,
          review_reason: null,
        },
        {
          id: "sub-2",
          user_id: "b-2",
          business_name: "Legacy Traders",
          business_email: "legacy@b2b.in",
          plan_name: "B2B Pro Monthly",
          billing_period: "monthly",
          price_inr: 499,
          status: "active_sandbox",
          auto_renew: false,
          started_at: "2026-12-01T00:00:00Z",
          expires_at: null,
          cancelled_at: null,
          days_remaining: null,
          requires_review: true,
          review_reason: "Missing start or expiry date; manual review required.",
        },
      ],
    })) as unknown as typeof fetch;

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
    const { getByText } = await render(
      <QueryClientProvider client={qc}>
        <OwnerSubscriptionsScreen />
      </QueryClientProvider>
    );

    await waitFor(
      () => {
        expect(getByText("Business Subscriptions")).toBeTruthy();
        expect(getByText("Kaveri Agro Foods")).toBeTruthy();
        expect(getByText("Expiry Date: 2027-01-25")).toBeTruthy();
        expect(getByText("Days Remaining: 31 days remaining")).toBeTruthy();
        expect(getByText("Legacy Traders")).toBeTruthy();
        expect(getByText("Expiry Date: Missing — Requires Review")).toBeTruthy();
        expect(getByText("Days Remaining: Requires Review")).toBeTruthy();
      },
      { timeout: 10000 }
    );
    qc.clear();
  }, 15000);

  test("RoleAnalyticsScreen renders farmer sales metrics and product bar chart", async () => {
    mockUseAuth.mockReturnValue({
      user: { id: "farmer-1", role: "farmer", full_name: "Ramesh" },
      accessToken: "valid-token",
      isLoading: false,
    });

    global.fetch = jest.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        total_listings: 2,
        active_listings: 2,
        total_orders: 1,
        completed_orders: 1,
        cancelled_or_rejected_orders: 0,
        gross_sales_inr: 300,
        commission_deducted_inr: 9,
        net_earnings_inr: 291,
        refunded_inr: 0,
        average_rating: 5.0,
        review_count: 1,
        product_sales: [
          { listing_id: "l1", product_name: "Organic Tomatoes", quantity_sold: 10, gross_revenue_inr: 300, orders_count: 1 },
        ],
      }),
    })) as unknown as typeof fetch;

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
    const { getByText } = await render(
      <QueryClientProvider client={qc}>
        <RoleAnalyticsScreen />
      </QueryClientProvider>
    );

    await waitFor(
      () => {
        expect(getByText("Analytics & Reports")).toBeTruthy();
        expect(getByText("₹291.00")).toBeTruthy();
        expect(getByText("Product-Wise Revenue (INR)")).toBeTruthy();
      },
      { timeout: 10000 }
    );
    qc.clear();
  }, 15000);

  test("Kannada and English translations, offline marketplace cache, and accessibility props work", async () => {
    expect(i18n.t("nav.alerts", { lng: "en" })).toBe("Alerts");
    expect(i18n.t("nav.alerts", { lng: "kn" })).toBe("ಸೂಚನೆಗಳು");
    expect(i18n.t("offlineBanner", { lng: "kn" })).toContain("ಇಂಟರ್ನೆಟ್");

    const store: Record<string, string> = {};
    (AsyncStorage.setItem as jest.Mock).mockImplementationOnce(async (k: string, v: string) => {
      store[k] = v;
    });
    (AsyncStorage.getItem as jest.Mock).mockImplementationOnce(async (k: string) => store[k] ?? null);

    await cacheMarketplaceListings([{ id: "l-cache", product_name: "Cached Ragi" }]);
    const cached = await loadCachedMarketplaceListings<{ id: string; product_name: string }>();
    expect(cached.listings).toHaveLength(1);
    expect(cached.listings[0].product_name).toBe("Cached Ragi");

    const { getByRole, getByLabelText } = await render(
      <View>
        <Button title="Accessible Submit" onPress={jest.fn()} />
        <Input label="Crop Quantity" value="10" />
      </View>
    );
    expect(getByRole("button", { name: "Accessible Submit" })).toBeTruthy();
    expect(getByLabelText("Crop Quantity")).toBeTruthy();
  });

  test("ErrorBoundary catches render crash and OwnerOperationsScreen displays health metrics", async () => {
    const consoleSpy = jest.spyOn(console, "error").mockImplementation(() => {});
    global.fetch = jest.fn(async (url: string) => {
      if (url.includes("/monitoring/client-error")) {
        return { ok: true, status: 202, json: async () => ({ accepted: true, report_id: "err-1" }) };
      }
      if (url.includes("/owner/operations/overview")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            service_health: {
              api_status: "healthy",
              database_status: "connected",
              total_requests: 42,
              server_errors: 0,
              error_rate_pct: 0,
              avg_latency_ms: 12.5,
            },
            business_signals: {
              failed_deliveries: 0,
              stuck_deliveries: 0,
              failed_payments: 0,
              cancelled_or_rejected_orders: 0,
              refunded_orders: 0,
              ledger_discrepancy_inr: 0,
              has_ledger_discrepancy: false,
              anomalies: [],
            },
            integrations: [{ service: "database", status: "configured", detail: "PostgreSQL/SQLAlchemy active" }],
            recent_client_errors: [],
            recent_alerts: [],
          }),
        };
      }
      return { ok: false, status: 404, json: async () => ({ detail: "Not found" }) };
    }) as unknown as typeof fetch;

    const CrashChild = () => {
      throw new Error("Simulated crash token=secret123");
    };

    const { getByText } = await render(
      <ErrorBoundary screenName="test_screen">
        <CrashChild />
      </ErrorBoundary>
    );
    expect(getByText("Something went wrong")).toBeTruthy();
    expect(getByText("Reload Screen")).toBeTruthy();
    consoleSpy.mockRestore();

    mockUseAuth.mockReturnValue({
      user: { id: "owner-1", role: "owner", full_name: "Super Admin" },
      accessToken: "valid-token",
      isLoading: false,
    });
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
    const ops = await render(
      <QueryClientProvider client={qc}>
        <OwnerOperationsScreen />
      </QueryClientProvider>
    );

    await waitFor(
      () => {
        expect(ops.getByText("Operations & Health")).toBeTruthy();
        expect(ops.getByText("No active business anomalies")).toBeTruthy();
      },
      { timeout: 10000 }
    );
    qc.clear();
  }, 15000);

  test("OwnerCentresScreen and OwnerTrustScreen render centres, categories, flags, and deletion requests", async () => {
    mockUseAuth.mockReturnValue({
      user: { id: "owner-1", role: "owner", full_name: "Super Admin" },
      accessToken: "valid-token",
      isLoading: false,
    });

    global.fetch = jest.fn(async (url: string) => {
      if (url.includes("/logistics/centres")) {
        return {
          ok: true,
          status: 200,
          json: async () => [
            {
              id: "c1",
              name: "Mandya Village Hub",
              village_or_town: "Maddur",
              district: "Mandya",
              state: "Karnataka",
              storage_capacity_kg: 5000,
              supported_categories: "all",
              operating_status: "active",
              is_regional_hub: true,
            },
          ],
        };
      }
      if (url.includes("/categories")) {
        return {
          ok: true,
          status: 200,
          json: async () => [{ id: "cat1", name: "Vegetables", slug: "vegetables" }],
        };
      }
      if (url.includes("/owner/trust-safety/flags")) {
        return {
          ok: true,
          status: 200,
          json: async () => [
            {
              flag_type: "abnormal_price",
              severity: "medium",
              entity_type: "listing",
              entity_id: "l-99",
              summary: "Listing price deviates from category median",
              requires_human_review: true,
            },
          ],
        };
      }
      if (url.includes("/owner/privacy/deletion-requests")) {
        return {
          ok: true,
          status: 200,
          json: async () => [
            {
              id: "del-1",
              user_id: "user-12345678",
              request_type: "account_deletion",
              reason: "No longer needed",
              status: "pending",
              retained_financial_records_count: 2,
              created_at: "2026-12-25T10:00:00Z",
            },
          ],
        };
      }
      return { ok: false, status: 404, json: async () => ({ detail: "Not found" }) };
    }) as unknown as typeof fetch;

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
    const centres = await render(
      <QueryClientProvider client={qc}>
        <OwnerCentresScreen />
      </QueryClientProvider>
    );
    await waitFor(
      () => {
        expect(centres.getByText("Mandya Village Hub")).toBeTruthy();
        expect(centres.getByText("Vegetables")).toBeTruthy();
      },
      { timeout: 10000 }
    );

    const trust = await render(
      <QueryClientProvider client={qc}>
        <OwnerTrustScreen />
      </QueryClientProvider>
    );
    await waitFor(
      () => {
        expect(trust.getByText("Listing price deviates from category median")).toBeTruthy();
        expect(trust.getByText("Anonymize")).toBeTruthy();
      },
      { timeout: 10000 }
    );
    qc.clear();
  }, 15000);

  test("resolveApiBaseUrl enforces dedicated staging URL and blocks silent production fallback", () => {
    expect(() => resolveApiBaseUrl({ appEnv: "staging", apiUrl: "" })).toThrow(
      /Staging API URL is required/
    );
    expect(() =>
      resolveApiBaseUrl({
        appEnv: "staging",
        apiUrl: "https://krishiconnect-api-cgks.onrender.com/api/v1",
      })
    ).toThrow(/Refusing to use production API URL/);
    expect(
      resolveApiBaseUrl({ appEnv: "staging", apiUrl: "http://127.0.0.1:8000" })
    ).toBe("http://127.0.0.1:8000/api/v1");
  });

  test("LogisticsVehiclesScreen validates and coerces numeric capacity with Zod v4 + zodResolver", async () => {
    mockUseAuth.mockReturnValue({
      user: { id: "log-1", role: "logistics", full_name: "Partner One" },
      accessToken: "valid-token",
      isLoading: false,
    });

    const mockFetch = jest.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/logistics/vehicles") && (!init?.method || init.method === "GET")) {
        return { ok: true, status: 200, json: async () => [] };
      }
      if (url.includes("/logistics/vehicles") && init?.method === "POST") {
        return {
          ok: true,
          status: 201,
          json: async () => ({
            id: "v-1",
            vehicle_type: "pickup_van",
            registration_number: "KA01AB1234",
            capacity_kg: 1500,
            is_active: true,
          }),
        };
      }
      return { ok: false, status: 404, json: async () => ({ detail: "Not found" }) };
    });
    global.fetch = mockFetch as unknown as typeof fetch;

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
    const { getByLabelText, getByText } = await render(
      <QueryClientProvider client={qc}>
        <LogisticsVehiclesScreen />
      </QueryClientProvider>
    );

    await fireEvent.changeText(getByLabelText("Registration Number"), "KA1");
    await fireEvent.changeText(getByLabelText("Capacity (kg)"), "0");
    await fireEvent.press(getByText("Register Vehicle"));

    await waitFor(() => {
      expect(getByText("Enter valid registration number")).toBeTruthy();
      expect(getByText("Capacity must be positive")).toBeTruthy();
    });

    await fireEvent.changeText(getByLabelText("Registration Number"), "KA01AB1234");
    await fireEvent.changeText(getByLabelText("Capacity (kg)"), "1500");
    await fireEvent.press(getByText("Register Vehicle"));

    await waitFor(() => {
      const postCall = mockFetch.mock.calls.find((c) => c[1]?.method === "POST");
      expect(postCall).toBeTruthy();
      expect(JSON.parse(String(postCall?.[1]?.body))).toEqual({
        vehicle_type: "pickup_van",
        registration_number: "KA01AB1234",
        capacity_kg: 1500,
      });
    });
    qc.clear();
  }, 15000);

  test("BusinessDashboard validates bulk form and coerces required_quantity", async () => {
    mockUseAuth.mockReturnValue({
      user: { id: "biz-1", role: "business", full_name: "Biz Buyer" },
      accessToken: "valid-token",
      isLoading: false,
    });

    const mockFetch = jest.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/business/demands") && (!init?.method || init.method === "GET")) {
        return { ok: true, status: 200, json: async () => [] };
      }
      if (url.includes("/business/subscription/plan")) {
        return { ok: true, status: 200, json: async () => ({ plan_name: "B2B Pro Monthly", monthly_price_inr: 499, features: [] }) };
      }
      if (url.includes("/business/subscription/me")) {
        return { ok: true, status: 200, json: async () => null };
      }
      if (url.includes("/business/demands") && init?.method === "POST") {
        return { ok: true, status: 201, json: async () => ({ id: "d-1" }) };
      }
      return { ok: false, status: 404, json: async () => ({ detail: "Not found" }) };
    });
    global.fetch = mockFetch as unknown as typeof fetch;

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
    const { getByLabelText, getByText } = await render(
      <QueryClientProvider client={qc}>
        <BusinessDashboard />
      </QueryClientProvider>
    );

    await fireEvent.changeText(getByLabelText("Bulk Quantity (kg)"), "0");
    await fireEvent.press(getByText("Submit Bulk Requirement"));

    await waitFor(() => {
      expect(getByText("Enter crop name")).toBeTruthy();
      expect(getByText("Quantity must be positive")).toBeTruthy();
    });

    await fireEvent.changeText(getByLabelText("Product (kg)"), "Ragi");
    await fireEvent.changeText(getByLabelText("Bulk Quantity (kg)"), "250");
    await fireEvent.press(getByText("Submit Bulk Requirement"));

    await waitFor(() => {
      const postCall = mockFetch.mock.calls.find(
        (c) => String(c[0]).includes("/business/demands") && c[1]?.method === "POST"
      );
      expect(postCall).toBeTruthy();
      expect(JSON.parse(String(postCall?.[1]?.body))).toEqual({
        product_name: "Ragi",
        required_quantity: 250,
        delivery_location: "Bengaluru",
        unit: "kg",
        urgency: "standard",
      });
    });
    qc.clear();
  }, 15000);

  test("ConsumerDemandScreen validates demand form and coerces quantity and max_budget", async () => {
    mockUseAuth.mockReturnValue({
      user: { id: "cons-1", role: "consumer", full_name: "Consumer One", district: "Bengaluru" },
      accessToken: "valid-token",
      isLoading: false,
    });

    const mockFetch = jest.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/consumer/demands") && (!init?.method || init.method === "GET")) {
        return { ok: true, status: 200, json: async () => [] };
      }
      if (url.includes("/consumer/demands") && init?.method === "POST") {
        return { ok: true, status: 201, json: async () => ({ id: "cd-1" }) };
      }
      return { ok: false, status: 404, json: async () => ({ detail: "Not found" }) };
    });
    global.fetch = mockFetch as unknown as typeof fetch;

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
    const { getByLabelText, getByText } = await render(
      <QueryClientProvider client={qc}>
        <ConsumerDemandScreen />
      </QueryClientProvider>
    );

    await fireEvent.changeText(getByLabelText("Quantity"), "-5");
    await fireEvent.press(getByText("Submit Demand"));

    await waitFor(() => {
      expect(getByText("Enter product name")).toBeTruthy();
      expect(getByText("Quantity must be positive")).toBeTruthy();
    });

    await fireEvent.changeText(getByLabelText("What do you need?"), "Organic Tomatoes");
    await fireEvent.changeText(getByLabelText("Quantity"), "15");
    await fireEvent.changeText(getByLabelText("Max Budget (₹, optional)"), "900");
    await fireEvent.press(getByText("Submit Demand"));

    await waitFor(() => {
      const postCall = mockFetch.mock.calls.find(
        (c) => String(c[0]).includes("/consumer/demands") && c[1]?.method === "POST"
      );
      expect(postCall).toBeTruthy();
      expect(JSON.parse(String(postCall?.[1]?.body))).toEqual({
        product_name: "Organic Tomatoes",
        required_quantity: 15,
        unit: "kg",
        max_budget: 900,
        delivery_location: "Bengaluru",
        urgency: "standard",
      });
    });
    qc.clear();
  }, 15000);

  test("NewListingScreen validates listing form and coerces available_quantity and asking_price", async () => {
    mockUseAuth.mockReturnValue({
      user: { id: "farm-1", role: "farmer", full_name: "Farmer One", district: "Mandya", preferred_language: "en" },
      accessToken: "valid-token",
      isLoading: false,
    });

    const mockFetch = jest.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/categories")) {
        return { ok: true, status: 200, json: async () => [{ id: "cat-1", slug: "vegetables", name_en: "Vegetables" }] };
      }
      if (url.includes("/farmer/listings") && init?.method === "POST") {
        return { ok: true, status: 201, json: async () => ({ id: "l-new" }) };
      }
      return { ok: false, status: 404, json: async () => ({ detail: "Not found" }) };
    });
    global.fetch = mockFetch as unknown as typeof fetch;

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
    const { getByLabelText, getByText } = await render(
      <QueryClientProvider client={qc}>
        <NewListingScreen />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(getByText("Vegetables")).toBeTruthy();
    });

    await fireEvent.changeText(getByLabelText("Available Quantity"), "-2");
    await fireEvent.changeText(getByLabelText("Asking Price (₹ per unit)"), "0");
    await fireEvent.press(getByText("Publish Product Listing"));

    await waitFor(() => {
      expect(getByText("Product name is required")).toBeTruthy();
      expect(getByText("Quantity cannot be negative")).toBeTruthy();
      expect(getByText("Price must be greater than 0")).toBeTruthy();
    });

    await fireEvent.changeText(getByLabelText("Product Name"), "Nati Tomatoes");
    await fireEvent.changeText(getByLabelText("Available Quantity"), "80");
    await fireEvent.changeText(getByLabelText("Asking Price (₹ per unit)"), "45");
    await fireEvent.press(getByText("Publish Product Listing"));

    await waitFor(() => {
      const postCall = mockFetch.mock.calls.find(
        (c) => String(c[0]).includes("/farmer/listings") && c[1]?.method === "POST"
      );
      expect(postCall).toBeTruthy();
      const body = JSON.parse(String(postCall?.[1]?.body));
      expect(body.category_id).toBe("cat-1");
      expect(body.product_name).toBe("Nati Tomatoes");
      expect(body.available_quantity).toBe(80);
      expect(body.asking_price).toBe(45);
    });
    qc.clear();
  }, 15000);
});
