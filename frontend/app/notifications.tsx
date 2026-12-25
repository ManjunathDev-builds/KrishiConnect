import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Redirect, useRouter } from "expo-router";
import React from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, spacing, typography } from "@/theme/tokens";

interface NotificationOut {
  id: string;
  title: string;
  message: string;
  category?: string;
  delivery_status?: string;
  is_read: boolean;
  created_at: string;
}

interface NotificationPrefs {
  orders_enabled: boolean;
  payments_enabled: boolean;
  delivery_enabled: boolean;
  farmtrust_enabled: boolean;
  subscriptions_enabled: boolean;
  support_enabled: boolean;
  push_enabled: boolean;
  email_enabled: boolean;
  sms_enabled: boolean;
}

const PREF_ITEMS: { key: keyof NotificationPrefs; label: string }[] = [
  { key: "orders_enabled", label: "Orders" },
  { key: "payments_enabled", label: "Payments & Refunds" },
  { key: "delivery_enabled", label: "Delivery & Tracking" },
  { key: "farmtrust_enabled", label: "FarmTrust" },
  { key: "subscriptions_enabled", label: "Subscriptions" },
  { key: "support_enabled", label: "Support Replies" },
];

export default function NotificationsScreen() {
  const { user, accessToken, isLoading } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const query = useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiRequest<NotificationOut[]>("/orders/notifications", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const prefsQuery = useQuery({
    queryKey: ["notifications", "preferences"],
    queryFn: () => apiRequest<NotificationPrefs>("/notifications/preferences", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const markReadMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/orders/notifications/${id}/read`, { method: "PATCH", token: accessToken }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const updatePrefsMutation = useMutation({
    mutationFn: (next: NotificationPrefs) =>
      apiRequest<NotificationPrefs>("/notifications/preferences", {
        method: "PUT",
        token: accessToken,
        body: JSON.stringify(next),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications", "preferences"] }),
  });

  if (!isLoading && !user) {
    return <Redirect href="/(auth)/login" />;
  }

  const prefs = prefsQuery.data;

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
      <View style={styles.topBar}>
        <Button title="← Back" variant="outline" onPress={() => router.back()} />
        <Text style={typography.title}>Notifications & Preferences</Text>
      </View>

      {prefs ? (
        <Card style={{ gap: spacing.xs }}>
          <Text style={typography.heading}>Notification Categories</Text>
          <View style={styles.prefRow}>
            {PREF_ITEMS.map((item) => {
              const enabled = prefs[item.key];
              return (
                <Pressable
                  key={item.key}
                  accessibilityRole="button"
                  accessibilityLabel={`${item.label} notifications ${enabled ? "enabled" : "disabled"}`}
                  onPress={() => updatePrefsMutation.mutate({ ...prefs, [item.key]: !enabled })}
                  style={[styles.prefChip, enabled ? styles.prefOn : styles.prefOff]}
                >
                  <Text style={{ color: enabled ? colors.textOnPrimary : colors.text, fontWeight: "600", fontSize: 12 }}>
                    {enabled ? "✓ " : "✕ "}
                    {item.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </Card>
      ) : null}

      {query.isLoading ? (
        <ActivityIndicator color={colors.primary} />
      ) : (query.data || []).length === 0 ? (
        <Card style={styles.emptyState}>
          <Text style={typography.body}>No notifications yet.</Text>
        </Card>
      ) : (
        (query.data || []).map((n) => (
          <Card
            key={n.id}
            style={{
              gap: spacing.xs,
              backgroundColor: n.is_read ? colors.surface : colors.primaryLight,
              borderColor: n.is_read ? colors.border : colors.primary,
            }}
          >
            <View style={styles.rowBetween}>
              <Text style={typography.subheading}>{n.title}</Text>
              {!n.is_read ? (
                <Button title="Mark Read" variant="outline" onPress={() => markReadMutation.mutate(n.id)} />
              ) : (
                <Text style={typography.caption}>Read</Text>
              )}
            </View>
            <Text style={typography.body}>{n.message}</Text>
            <View style={styles.prefRow}>
              {n.category ? <Badge label={n.category} tone="blue" /> : null}
              {n.delivery_status ? (
                <Badge label={n.delivery_status} tone={n.delivery_status === "sent" ? "green" : "red"} />
              ) : null}
            </View>
          </Card>
        ))
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { padding: spacing.lg, maxWidth: 760, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  emptyState: { paddingVertical: spacing.xl, alignItems: "center" },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: spacing.sm },
  prefRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs },
  prefChip: { paddingHorizontal: spacing.sm + 4, paddingVertical: spacing.xs + 2, borderRadius: radius.full },
  prefOn: { backgroundColor: colors.primary },
  prefOff: { backgroundColor: colors.surfaceMuted },
});
