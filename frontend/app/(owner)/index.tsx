import { Ionicons } from "@expo/vector-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React from "react";
import { useTranslation } from "react-i18next";
import { ActivityIndicator, StyleSheet, Text, View } from "react-native";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { RoleDashboardShell } from "@/components/ui/RoleDashboardShell";
import { apiRequest, UserPublic } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, spacing, typography } from "@/theme/tokens";

interface PlatformOverview {
  total_users: number;
  farmers_count: number;
  consumers_count: number;
  businesses_count: number;
  logistics_count: number;
  owners_count: number;
  active_listings_count: number;
  total_orders_count: number;
  gmv_inr: number;
  active_deliveries_count: number;
  pending_farmtrust_count: number;
}

export default function OwnerDashboard() {
  const { t } = useTranslation();
  const { accessToken, user } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const overviewQuery = useQuery({
    queryKey: ["owner", "overview"],
    queryFn: () => apiRequest<PlatformOverview>("/owner/overview", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const usersQuery = useQuery({
    queryKey: ["owner", "users"],
    queryFn: () => apiRequest<UserPublic[]>("/owner/users?limit=15", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: "active" | "suspended" }) =>
      apiRequest(`/owner/users/${id}/status`, {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify({ status }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["owner", "users"] });
      queryClient.invalidateQueries({ queryKey: ["owner", "overview"] });
    },
  });

  return (
    <RoleGuard allowedRole="owner">
      <RoleDashboardShell
        title={t("dashboard.ownerTitle")}
        roleLabel={t("roles.owner")}
        subtitle="Platform-wide analytics, FarmTrust lot inspections, revenue configuration, user governance, and audit logs."
      >
        <View style={styles.actionsRow}>
          <Button
            title="Financial Ledger & P&L"
            icon="cash-outline"
            onPress={() => router.push("/(owner)/financials")}
          />
          <Button
            title="Business Subscriptions"
            icon="card-outline"
            variant="secondary"
            onPress={() => router.push("/(owner)/subscriptions")}
          />
          <Button
            title="FarmTrust Inspections"
            icon="shield-checkmark-outline"
            variant="secondary"
            onPress={() => router.push("/(owner)/farmtrust")}
          />
          <Button
            title="Revenue & Settings"
            icon="settings-outline"
            variant="outline"
            onPress={() => router.push("/(owner)/settings")}
          />
          <Button
            title="Support Tickets"
            icon="chatbox-ellipses-outline"
            variant="outline"
            onPress={() => router.push("/(owner)/support")}
          />
          <Button
            title="Operations & Health"
            icon="pulse-outline"
            variant="outline"
            onPress={() => router.push("/(owner)/operations")}
          />
          <Button
            title="Centres & Categories"
            icon="business-outline"
            variant="outline"
            onPress={() => router.push("/(owner)/centres")}
          />
          <Button
            title="Trust & Privacy"
            icon="shield-outline"
            variant="outline"
            onPress={() => router.push("/(owner)/trust")}
          />
        </View>

        {overviewQuery.isLoading ? (
          <ActivityIndicator color={colors.primary} />
        ) : overviewQuery.data ? (
          <View style={styles.statsRow}>
            <Card style={styles.statCard}>
              <Ionicons name="people-outline" size={20} color={colors.primary} />
              <Text style={styles.statNum}>{overviewQuery.data.total_users}</Text>
              <Text style={typography.caption}>Total Users</Text>
            </Card>
            <Card style={styles.statCard}>
              <Ionicons name="leaf-outline" size={20} color={colors.primaryFresh} />
              <Text style={styles.statNum}>{overviewQuery.data.active_listings_count}</Text>
              <Text style={typography.caption}>Active Listings</Text>
            </Card>
            <Card style={styles.statCard}>
              <Ionicons name="receipt-outline" size={20} color={colors.info} />
              <Text style={styles.statNum}>{overviewQuery.data.total_orders_count}</Text>
              <Text style={typography.caption}>Orders</Text>
            </Card>
            <Card style={styles.statCard}>
              <Ionicons name="cash-outline" size={20} color={colors.primary} />
              <Text style={styles.statNum}>₹{overviewQuery.data.gmv_inr}</Text>
              <Text style={typography.caption}>Platform GMV</Text>
            </Card>
            <Card style={styles.statCard}>
              <Ionicons name="shield-outline" size={20} color={colors.accent} />
              <Text style={styles.statNum}>{overviewQuery.data.pending_farmtrust_count}</Text>
              <Text style={typography.caption}>Pending FarmTrust</Text>
            </Card>
          </View>
        ) : null}

        <Card elevated>
          <Text style={[typography.heading, { marginBottom: spacing.sm }]}>User Accounts</Text>
          {usersQuery.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : (
            (usersQuery.data || []).map((u) => (
              <View key={u.id} style={styles.userRow}>
                <View style={{ flex: 1, gap: 4 }}>
                  <Text style={typography.subheading}>{u.full_name}</Text>
                  <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.xs, alignItems: "center" }}>
                    <Text style={typography.caption}>{u.email || u.phone}</Text>
                    <Badge label={u.role} tone="blue" />
                    <Badge label={u.status} tone={u.status === "active" ? "green" : "red"} />
                  </View>
                </View>
                {u.id !== user?.id ? (
                  <Button
                    title={u.status === "suspended" ? "Activate" : "Suspend"}
                    variant={u.status === "suspended" ? "secondary" : "danger"}
                    onPress={() =>
                      statusMutation.mutate({
                        id: u.id,
                        status: u.status === "suspended" ? "active" : "suspended",
                      })
                    }
                  />
                ) : null}
              </View>
            ))
          )}
        </Card>
      </RoleDashboardShell>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  actionsRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs + 2 },
  statsRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  statCard: { flexGrow: 1, flexBasis: 140, alignItems: "center", gap: 4 },
  statNum: { fontSize: 22, fontWeight: "800", color: colors.primary },
  userRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.surfaceMuted,
    gap: spacing.sm,
  },
});
