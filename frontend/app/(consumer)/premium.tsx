import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React from "react";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, spacing, typography } from "@/theme/tokens";

interface PlanConfig {
  annual_price_inr: number;
  delivery_discount_pct: number;
  delivery_discount_cap_inr: number;
  is_sandbox_mode: boolean;
  eligibility_note: string;
}

interface Membership {
  id: string;
  status: string;
  annual_price: number;
  discount_pct: number;
  discount_cap_per_order: number;
}

export default function ConsumerPremiumScreen() {
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const planQuery = useQuery({
    queryKey: ["premium", "plan"],
    queryFn: () => apiRequest<PlanConfig>("/premium/plan", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const meQuery = useQuery({
    queryKey: ["premium", "me"],
    queryFn: () => apiRequest<Membership | null>("/premium/me", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const subMutation = useMutation({
    mutationFn: () => apiRequest("/premium/subscribe-sandbox", { method: "POST", token: accessToken }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["premium", "me"] }),
  });

  return (
    <RoleGuard allowedRole="consumer">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>Consumer Premium</Text>
        </View>

        {planQuery.isLoading ? (
          <ActivityIndicator color={colors.primary} />
        ) : planQuery.data ? (
          <Card style={{ gap: spacing.sm }}>
            <Text style={typography.heading}>KrishiConnect Pilot Membership</Text>
            <Text style={[typography.title, { color: colors.primary }]}>
              ₹{planQuery.data.annual_price_inr} / year
            </Text>
            <Text style={typography.body}>{planQuery.data.eligibility_note}</Text>
            <Text style={typography.caption}>
              Sandbox mode: no real payment credentials are collected or stored.
            </Text>

            {meQuery.data ? (
              <View style={styles.activeBox}>
                <Text style={{ color: colors.primaryDark, fontWeight: "700" }}>
                  Active Membership ({meQuery.data.status}) — {meQuery.data.discount_pct}% delivery discount
                  (cap ₹{meQuery.data.discount_cap_per_order}/order)
                </Text>
              </View>
            ) : (
              <Button
                title="Activate Pilot Membership (Sandbox)"
                onPress={() => subMutation.mutate()}
                loading={subMutation.isPending}
              />
            )}
          </Card>
        ) : null}
      </ScrollView>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { padding: spacing.lg, maxWidth: 680, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  activeBox: { backgroundColor: colors.primaryLight, padding: spacing.md, borderRadius: 8 },
});
