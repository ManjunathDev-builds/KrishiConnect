import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { API_BASE_URL, apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, spacing, typography } from "@/theme/tokens";

interface MonthlySummary {
  month: string;
  gmv_inr: number;
  platform_revenue_inr: number;
  variable_costs_inr: number;
  refunds_inr: number;
}

interface FinancialSummaryOut {
  total_gmv_inr: number;
  completed_orders_count: number;
  gross_commission_inr: number;
  commission_reversals_inr: number;
  net_commission_revenue_inr: number;
  subscription_revenue_inr: number;
  farmtrust_revenue_inr: number;
  service_fee_revenue_inr: number;
  total_platform_revenue_inr: number;
  customer_delivery_collections_inr: number;
  logistics_partner_payouts_inr: number;
  farmer_payables_inr: number;
  refunds_inr: number;
  variable_costs_inr: number;
  contribution_per_order_inr: number;
  monthly_breakdown: MonthlySummary[];
}

interface LedgerEntryOut {
  id: string;
  entry_type: string;
  direction: string;
  amount_inr: number;
  reference_type: string;
  reference_id: string;
  is_reversal: boolean;
  notes: string | null;
  created_at: string;
}

export default function OwnerFinancialsScreen() {
  const { accessToken } = useAuth();
  const router = useRouter();
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [csvPreview, setCsvPreview] = useState<string | null>(null);

  const queryParams = [
    startDate.trim() ? `start_date=${encodeURIComponent(startDate.trim())}` : "",
    endDate.trim() ? `end_date=${encodeURIComponent(endDate.trim())}` : "",
  ]
    .filter(Boolean)
    .join("&");
  const qs = queryParams ? `?${queryParams}` : "";

  const summaryQuery = useQuery({
    queryKey: ["owner", "financials", "summary", qs],
    queryFn: () => apiRequest<FinancialSummaryOut>(`/owner/financials/summary${qs}`, { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const ledgerQuery = useQuery({
    queryKey: ["owner", "financials", "ledger", qs],
    queryFn: () =>
      apiRequest<LedgerEntryOut[]>(`/owner/financials/ledger${qs ? `${qs}&limit=30` : "?limit=30"}`, {
        token: accessToken,
      }),
    enabled: Boolean(accessToken),
  });

  const handleExportCsv = async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/owner/financials/export${qs}`, {
        headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
      });
      const text = await res.text();
      setCsvPreview(text.split("\n").slice(0, 8).join("\n"));
    } catch {
      setCsvPreview("Failed to export CSV.");
    }
  };

  const s = summaryQuery.data;

  return (
    <RoleGuard allowedRole="owner">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>Owner Financial Ledger & P&L</Text>
        </View>

        <Card style={{ gap: spacing.xs }}>
          <Text style={typography.heading}>Date Filters & Reconciliation Export</Text>
          <View style={styles.filterRow}>
            <View style={{ flex: 1 }}>
              <Input label="Start Date (YYYY-MM-DD)" value={startDate} onChangeText={setStartDate} placeholder="2026-12-01" />
            </View>
            <View style={{ flex: 1 }}>
              <Input label="End Date (YYYY-MM-DD)" value={endDate} onChangeText={setEndDate} placeholder="2026-12-31" />
            </View>
          </View>
          <Button title="Export Reconciliation CSV" variant="secondary" onPress={handleExportCsv} />
          {csvPreview ? <Text style={styles.csvBox}>{csvPreview}</Text> : null}
        </Card>

        {summaryQuery.isLoading || !s ? (
          <ActivityIndicator color={colors.primary} />
        ) : (
          <>
            <View style={styles.grid}>
              <Card style={styles.metricCard}>
                <Text style={typography.caption}>Total Product GMV</Text>
                <Text style={[typography.title, { color: colors.primary }]}>₹{s.total_gmv_inr.toFixed(2)}</Text>
                <Text style={typography.caption}>{s.completed_orders_count} completed suborders</Text>
              </Card>
              <Card style={styles.metricCard}>
                <Text style={typography.caption}>Total Platform Revenue</Text>
                <Text style={[typography.title, { color: colors.success }]}>₹{s.total_platform_revenue_inr.toFixed(2)}</Text>
                <Text style={typography.caption}>Net Comm: ₹{s.net_commission_revenue_inr.toFixed(2)}</Text>
              </Card>
              <Card style={styles.metricCard}>
                <Text style={typography.caption}>Subscriptions & FarmTrust</Text>
                <Text style={typography.heading}>
                  Sub ₹{s.subscription_revenue_inr.toFixed(2)} • FT ₹{s.farmtrust_revenue_inr.toFixed(2)}
                </Text>
                <Text style={typography.caption}>Service Fees: ₹{s.service_fee_revenue_inr.toFixed(2)}</Text>
              </Card>
              <Card style={styles.metricCard}>
                <Text style={typography.caption}>Pass-Through & Payables</Text>
                <Text style={typography.heading}>
                  Deliv Coll: ₹{s.customer_delivery_collections_inr.toFixed(2)}
                </Text>
                <Text style={typography.caption}>
                  Logistics Payouts: ₹{s.logistics_partner_payouts_inr.toFixed(2)} • Farmer Payables: ₹{s.farmer_payables_inr.toFixed(2)}
                </Text>
              </Card>
              <Card style={styles.metricCard}>
                <Text style={typography.caption}>Refunds & Variable Costs</Text>
                <Text style={[typography.heading, { color: colors.danger }]}>
                  Refunds: ₹{s.refunds_inr.toFixed(2)}
                </Text>
                <Text style={typography.caption}>
                  Var Costs: ₹{s.variable_costs_inr.toFixed(2)} • Contribution/Order: ₹{s.contribution_per_order_inr.toFixed(2)}
                </Text>
              </Card>
            </View>

            <Card style={{ gap: spacing.xs }}>
              <Text style={typography.heading}>Monthly Revenue & Expense Summary</Text>
              {s.monthly_breakdown.length === 0 ? (
                <Text style={typography.caption}>No monthly financial entries yet.</Text>
              ) : (
                s.monthly_breakdown.map((m) => (
                  <View key={m.month} style={styles.rowItem}>
                    <Text style={typography.subheading}>{m.month}</Text>
                    <Text style={typography.caption}>
                      GMV ₹{m.gmv_inr.toFixed(2)} • Rev ₹{m.platform_revenue_inr.toFixed(2)} • Var Cost ₹{m.variable_costs_inr.toFixed(2)} • Refunds ₹{m.refunds_inr.toFixed(2)}
                    </Text>
                  </View>
                ))
              )}
            </Card>
          </>
        )}

        <Card style={{ gap: spacing.xs }}>
          <Text style={typography.heading}>Immutable Financial Ledger (Latest 30)</Text>
          {ledgerQuery.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : (ledgerQuery.data || []).length === 0 ? (
            <Text style={typography.caption}>No ledger entries recorded yet.</Text>
          ) : (
            (ledgerQuery.data || []).map((e) => (
              <View key={e.id} style={styles.rowItem}>
                <Text style={typography.subheading}>
                  {e.entry_type} ({e.direction}) — ₹{e.amount_inr.toFixed(2)} {e.is_reversal ? "[REVERSAL]" : ""}
                </Text>
                <Text style={typography.caption}>
                  {e.reference_type}: {e.reference_id} • {e.notes || ""}
                </Text>
              </View>
            ))
          )}
        </Card>
      </ScrollView>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { padding: spacing.lg, maxWidth: 960, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  filterRow: { flexDirection: "row", gap: spacing.sm },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  metricCard: { minWidth: 260, flex: 1, gap: 4 },
  rowItem: { paddingVertical: spacing.xs, borderBottomWidth: 1, borderBottomColor: colors.surfaceMuted },
  csvBox: {
    fontFamily: "monospace",
    fontSize: 11,
    backgroundColor: colors.surfaceMuted,
    padding: spacing.sm,
    borderRadius: 6,
  },
});
