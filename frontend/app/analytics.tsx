import { useQuery } from "@tanstack/react-query";
import { Redirect, useRouter } from "expo-router";
import React, { useState } from "react";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";

import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { Input } from "@/components/ui/Input";
import { MetricBarChart } from "@/components/ui/MetricBarChart";
import { API_BASE_URL, apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, spacing, typography } from "@/theme/tokens";

interface FarmerAnalytics {
  total_listings: number;
  active_listings: number;
  total_orders: number;
  completed_orders: number;
  cancelled_or_rejected_orders: number;
  gross_sales_inr: number;
  commission_deducted_inr: number;
  net_earnings_inr: number;
  refunded_inr: number;
  average_rating: number | null;
  review_count: number;
  product_sales: { listing_id: string | null; product_name: string; quantity_sold: number; gross_revenue_inr: number; orders_count: number }[];
}

interface ConsumerAnalytics {
  total_orders: number;
  completed_orders: number;
  cancelled_orders: number;
  total_spent_inr: number;
  delivery_spent_inr: number;
  premium_savings_inr: number;
  refunded_inr: number;
  top_farmers: { farmer_id: string; farmer_name: string; orders_count: number; total_spent_inr: number }[];
  top_products: { product_name: string; quantity_bought: number; total_spent_inr: number }[];
}

interface BusinessAnalytics {
  total_orders: number;
  completed_orders: number;
  total_procurement_spend_inr: number;
  delivery_spend_inr: number;
  subscription_status: string | null;
  subscription_expires_at: string | null;
  supplier_performance: { farmer_id: string; farmer_name: string; suborders_count: number; delivered_count: number; rejected_count: number; total_spend_inr: number }[];
}

interface LogisticsAnalytics {
  total_assigned: number;
  completed_deliveries: number;
  failed_deliveries: number;
  active_deliveries: number;
  completion_rate_pct: number;
  total_earnings_inr: number;
  total_distance_km: number;
}

export default function RoleAnalyticsScreen() {
  const { user, accessToken } = useAuth();
  const router = useRouter();
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [csvPreview, setCsvPreview] = useState<string | null>(null);

  if (!user) {
    return <Redirect href="/(auth)/login" />;
  }
  if (user.role === "owner") {
    return <Redirect href="/(owner)/financials" />;
  }

  const queryParams = [
    startDate.trim() ? `start_date=${encodeURIComponent(startDate.trim())}` : "",
    endDate.trim() ? `end_date=${encodeURIComponent(endDate.trim())}` : "",
  ]
    .filter(Boolean)
    .join("&");
  const qs = queryParams ? `?${queryParams}` : "";

  const analyticsQuery = useQuery({
    queryKey: ["analytics", user.role, qs],
    queryFn: () => apiRequest<Record<string, unknown>>(`/analytics/${user.role}${qs}`, { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const handleExportFarmerCsv = async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/analytics/farmer/export${qs}`, {
        headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
      });
      const text = await res.text();
      setCsvPreview(text.split("\n").slice(0, 8).join("\n"));
    } catch {
      setCsvPreview("Failed to export sales CSV.");
    }
  };

  const data = analyticsQuery.data;

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
      <View style={styles.topBar}>
        <Button title="← Back" variant="outline" onPress={() => router.back()} />
        <Text style={typography.title}>Analytics & Reports</Text>
      </View>

      <Card style={{ gap: spacing.xs }}>
        <Text style={typography.heading}>Date Range Filter</Text>
        <View style={styles.filterRow}>
          <View style={{ flex: 1 }}>
            <Input label="Start Date (YYYY-MM-DD)" value={startDate} onChangeText={setStartDate} placeholder="2026-12-01" />
          </View>
          <View style={{ flex: 1 }}>
            <Input label="End Date (YYYY-MM-DD)" value={endDate} onChangeText={setEndDate} placeholder="2026-12-31" />
          </View>
        </View>
        {user.role === "farmer" ? (
          <Button title="Export Sales CSV" variant="secondary" onPress={handleExportFarmerCsv} />
        ) : null}
        {csvPreview ? <Text style={styles.csvBox}>{csvPreview}</Text> : null}
      </Card>

      {analyticsQuery.isLoading ? (
        <ActivityIndicator color={colors.primary} />
      ) : analyticsQuery.isError || !data ? (
        <ErrorState message="Could not load analytics data." onRetry={() => analyticsQuery.refetch()} />
      ) : user.role === "farmer" ? (
        (() => {
          const f = data as unknown as FarmerAnalytics;
          return (
            <View style={{ gap: spacing.md }}>
              <View style={styles.grid}>
                <Card style={styles.metricCard}>
                  <Text style={typography.caption}>Gross Sales</Text>
                  <Text style={[typography.title, { color: colors.primary }]}>₹{f.gross_sales_inr.toFixed(2)}</Text>
                  <Text style={typography.caption}>{f.completed_orders}/{f.total_orders} orders delivered</Text>
                </Card>
                <Card style={styles.metricCard}>
                  <Text style={typography.caption}>Net Farmer Earnings</Text>
                  <Text style={[typography.title, { color: colors.success }]}>₹{f.net_earnings_inr.toFixed(2)}</Text>
                  <Text style={typography.caption}>Commission: -₹{f.commission_deducted_inr.toFixed(2)}</Text>
                </Card>
                <Card style={styles.metricCard}>
                  <Text style={typography.caption}>Listings & Rating</Text>
                  <Text style={typography.heading}>{f.active_listings}/{f.total_listings} active</Text>
                  <Text style={typography.caption}>
                    Rating: {f.average_rating !== null ? `${f.average_rating}/5` : "No reviews"} ({f.review_count})
                  </Text>
                </Card>
              </View>
              <Card>
                {f.product_sales.length === 0 ? (
                  <EmptyState icon="bar-chart-outline" title="No completed product sales yet" />
                ) : (
                  <MetricBarChart
                    title="Product-Wise Revenue (INR)"
                    items={f.product_sales.map((p) => ({
                      label: `${p.product_name} (${p.quantity_sold} sold)`,
                      value: p.gross_revenue_inr,
                      valueLabel: `₹${p.gross_revenue_inr.toFixed(2)}`,
                    }))}
                  />
                )}
              </Card>
            </View>
          );
        })()
      ) : user.role === "consumer" ? (
        (() => {
          const c = data as unknown as ConsumerAnalytics;
          return (
            <View style={{ gap: spacing.md }}>
              <View style={styles.grid}>
                <Card style={styles.metricCard}>
                  <Text style={typography.caption}>Total Spent</Text>
                  <Text style={[typography.title, { color: colors.primary }]}>₹{c.total_spent_inr.toFixed(2)}</Text>
                  <Text style={typography.caption}>{c.completed_orders}/{c.total_orders} orders completed</Text>
                </Card>
                <Card style={styles.metricCard}>
                  <Text style={typography.caption}>Delivery & Savings</Text>
                  <Text style={typography.heading}>Deliv: ₹{c.delivery_spent_inr.toFixed(2)}</Text>
                  <Text style={typography.caption}>Premium Savings: ₹{c.premium_savings_inr.toFixed(2)}</Text>
                </Card>
              </View>
              <Card>
                {c.top_farmers.length === 0 ? (
                  <EmptyState icon="basket-outline" title="No purchase history yet" />
                ) : (
                  <MetricBarChart
                    title="Top Farmers by Spend"
                    items={c.top_farmers.map((f) => ({
                      label: `${f.farmer_name} (${f.orders_count} orders)`,
                      value: f.total_spent_inr,
                      valueLabel: `₹${f.total_spent_inr.toFixed(2)}`,
                    }))}
                  />
                )}
              </Card>
            </View>
          );
        })()
      ) : user.role === "business" ? (
        (() => {
          const b = data as unknown as BusinessAnalytics;
          return (
            <View style={{ gap: spacing.md }}>
              <View style={styles.grid}>
                <Card style={styles.metricCard}>
                  <Text style={typography.caption}>Total Procurement Spend</Text>
                  <Text style={[typography.title, { color: colors.primary }]}>
                    ₹{b.total_procurement_spend_inr.toFixed(2)}
                  </Text>
                  <Text style={typography.caption}>{b.completed_orders}/{b.total_orders} POs completed</Text>
                </Card>
                <Card style={styles.metricCard}>
                  <Text style={typography.caption}>Subscription Status</Text>
                  <Text style={typography.heading}>{b.subscription_status || "Not Subscribed"}</Text>
                  <Text style={typography.caption}>
                    Expires: {b.subscription_expires_at ? b.subscription_expires_at.slice(0, 10) : "—"}
                  </Text>
                </Card>
              </View>
              <Card>
                {b.supplier_performance.length === 0 ? (
                  <EmptyState icon="briefcase-outline" title="No B2B supplier orders yet" />
                ) : (
                  <MetricBarChart
                    title="Supplier Performance (Spend)"
                    items={b.supplier_performance.map((s) => ({
                      label: `${s.farmer_name} (${s.delivered_count}/${s.suborders_count} delivered)`,
                      value: s.total_spend_inr,
                      valueLabel: `₹${s.total_spend_inr.toFixed(2)}`,
                    }))}
                  />
                )}
              </Card>
            </View>
          );
        })()
      ) : (
        (() => {
          const l = data as unknown as LogisticsAnalytics;
          return (
            <View style={styles.grid}>
              <Card style={styles.metricCard}>
                <Text style={typography.caption}>Delivery Earnings</Text>
                <Text style={[typography.title, { color: colors.primary }]}>₹{l.total_earnings_inr.toFixed(2)}</Text>
                <Text style={typography.caption}>{l.completed_deliveries}/{l.total_assigned} completed</Text>
              </Card>
              <Card style={styles.metricCard}>
                <Text style={typography.caption}>Performance & Distance</Text>
                <Text style={typography.heading}>{l.completion_rate_pct}% completion rate</Text>
                <Text style={typography.caption}>
                  {l.total_distance_km} km • Failed: {l.failed_deliveries} • Active: {l.active_deliveries}
                </Text>
              </Card>
            </View>
          );
        })()
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { padding: spacing.lg, maxWidth: 940, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  filterRow: { flexDirection: "row", gap: spacing.sm },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  metricCard: { minWidth: 240, flex: 1, gap: 4 },
  csvBox: { fontFamily: "monospace", fontSize: 11, backgroundColor: colors.surfaceMuted, padding: spacing.sm, borderRadius: 6 },
});
