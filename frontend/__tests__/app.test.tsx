import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";
import { Text } from "react-native";

import FarmerOrdersScreen from "@/app/(farmer)/orders";
import FarmerProfileScreen from "@/app/(farmer)/profile";
import OwnerFinancialsScreen from "@/app/(owner)/financials";
import { roleToRoute } from "@/app/index";
import { RoleGuard } from "@/components/auth/RoleGuard";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { API_BASE_URL, apiRequest, registerTokenRefreshHandler } from "@/lib/api";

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
});
