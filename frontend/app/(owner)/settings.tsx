import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, spacing, typography } from "@/theme/tokens";

interface AuditLog {
  id: string;
  action: string;
  target_type: string;
  target_id: string | null;
  created_at: string;
}

interface SettingHistoryOut {
  id: string;
  setting_key: string;
  old_value: string | null;
  new_value: string;
  changed_by: string;
  effective_from: string;
}

export default function OwnerSettingsScreen() {
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const [commissionRate, setCommissionRate] = useState("0.03");
  const [b2bSubPrice, setB2bSubPrice] = useState("499.00");
  const [coordFee, setCoordFee] = useState("0.00");
  const [farmtrustFee, setFarmtrustFee] = useState("199.00");
  const [annualPrice, setAnnualPrice] = useState("499");
  const [discountPct, setDiscountPct] = useState("10");
  const [discountCap, setDiscountCap] = useState("50");
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const logsQuery = useQuery({
    queryKey: ["owner", "audit-logs"],
    queryFn: () => apiRequest<AuditLog[]>("/owner/audit-logs?limit=15", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const historyQuery = useQuery({
    queryKey: ["owner", "financial-settings-history"],
    queryFn: () => apiRequest<SettingHistoryOut[]>("/owner/financials/settings-history?limit=15", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const saveMutation = useMutation({
    mutationFn: async () => {
      await apiRequest("/owner/settings/farmer_commission_rate", {
        method: "PUT",
        token: accessToken,
        body: JSON.stringify({ value: commissionRate, description: "Farmer commission rate (prospective)" }),
      });
      await apiRequest("/owner/settings/business_subscription_monthly_inr", {
        method: "PUT",
        token: accessToken,
        body: JSON.stringify({ value: b2bSubPrice, description: "B2B Pro monthly subscription (INR)" }),
      });
      await apiRequest("/owner/settings/logistics_coordination_fee_inr", {
        method: "PUT",
        token: accessToken,
        body: JSON.stringify({ value: coordFee, description: "Optional logistics coordination fee (INR)" }),
      });
      await apiRequest("/owner/settings/farmtrust_verification_fee_inr", {
        method: "PUT",
        token: accessToken,
        body: JSON.stringify({ value: farmtrustFee, description: "FarmTrust paid lab check fee (INR)" }),
      });
      await apiRequest("/owner/settings/premium_annual_price_inr", {
        method: "PUT",
        token: accessToken,
        body: JSON.stringify({ value: annualPrice, description: "Consumer Premium annual fee (INR)" }),
      });
      await apiRequest("/owner/settings/premium_delivery_discount_pct", {
        method: "PUT",
        token: accessToken,
        body: JSON.stringify({ value: discountPct, description: "Consumer Premium delivery discount (%)" }),
      });
      await apiRequest("/owner/settings/premium_delivery_discount_cap_inr", {
        method: "PUT",
        token: accessToken,
        body: JSON.stringify({ value: discountCap, description: "Consumer Premium max discount per order (INR)" }),
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["owner", "audit-logs"] });
      queryClient.invalidateQueries({ queryKey: ["owner", "financial-settings-history"] });
      setSavedMsg("Financial & revenue settings updated prospectively and audited.");
    },
  });

  return (
    <RoleGuard allowedRole="owner">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>Platform & Revenue Settings</Text>
        </View>

        <Card>
          <Text style={[typography.heading, { marginBottom: spacing.sm }]}>Business Model & Financial Config</Text>
          {savedMsg ? <Text style={styles.savedBox}>{savedMsg}</Text> : null}
          <Input
            label="Farmer Commission Rate (e.g. 0.03 = 3%, prospective)"
            value={commissionRate}
            onChangeText={setCommissionRate}
            keyboardType="numeric"
          />
          <Input
            label="B2B Monthly Subscription (INR)"
            value={b2bSubPrice}
            onChangeText={setB2bSubPrice}
            keyboardType="numeric"
          />
          <Input
            label="Logistics Coordination Fee (INR)"
            value={coordFee}
            onChangeText={setCoordFee}
            keyboardType="numeric"
          />
          <Input
            label="FarmTrust Lab Verification Fee (INR)"
            value={farmtrustFee}
            onChangeText={setFarmtrustFee}
            keyboardType="numeric"
          />
          <Input label="Consumer Premium Annual Price (INR)" value={annualPrice} onChangeText={setAnnualPrice} keyboardType="numeric" />
          <Input label="Delivery Discount (%)" value={discountPct} onChangeText={setDiscountPct} keyboardType="numeric" />
          <Input label="Discount Cap per Order (INR)" value={discountCap} onChangeText={setDiscountCap} keyboardType="numeric" />
          <Button title="Save Revenue Config" onPress={() => saveMutation.mutate()} loading={saveMutation.isPending} />
        </Card>

        <Card style={{ gap: spacing.xs }}>
          <Text style={typography.heading}>Financial Setting Change History</Text>
          {(historyQuery.data || []).length === 0 ? (
            <Text style={typography.caption}>No financial setting changes recorded yet.</Text>
          ) : (
            (historyQuery.data || []).map((h) => (
              <View key={h.id} style={styles.logRow}>
                <Text style={typography.subheading}>
                  {h.setting_key}: {h.old_value ?? "default"} → {h.new_value}
                </Text>
                <Text style={typography.caption}>
                  Effective: {h.effective_from.slice(0, 10)} • By: {h.changed_by}
                </Text>
              </View>
            ))
          )}
        </Card>

        <Card style={{ gap: spacing.xs }}>
          <Text style={typography.heading}>Recent Admin Audit Logs</Text>
          {(logsQuery.data || []).map((log) => (
            <View key={log.id} style={styles.logRow}>
              <Text style={typography.subheading}>{log.action}</Text>
              <Text style={typography.caption}>
                {log.target_type} ({log.target_id || "—"})
              </Text>
            </View>
          ))}
        </Card>
      </ScrollView>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { padding: spacing.lg, maxWidth: 780, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  savedBox: { backgroundColor: colors.primaryLight, color: colors.primaryDark, padding: spacing.sm, borderRadius: 8, marginBottom: spacing.sm },
  logRow: { paddingVertical: spacing.xs, borderBottomWidth: 1, borderBottomColor: colors.surfaceMuted },
});
