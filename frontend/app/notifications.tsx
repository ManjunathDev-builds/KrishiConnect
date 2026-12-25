import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Redirect, useRouter } from "expo-router";
import React from "react";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";

import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, spacing, typography } from "@/theme/tokens";

interface NotificationOut {
  id: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export default function NotificationsScreen() {
  const { user, accessToken, isLoading } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const query = useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiRequest<NotificationOut[]>("/orders/notifications", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const markReadMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/orders/notifications/${id}/read`, { method: "PATCH", token: accessToken }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });

  if (!isLoading && !user) {
    return <Redirect href="/(auth)/login" />;
  }

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
      <View style={styles.topBar}>
        <Button title="← Back" variant="outline" onPress={() => router.back()} />
        <Text style={typography.title}>Notifications</Text>
      </View>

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
                <Button
                  title="Mark Read"
                  variant="outline"
                  onPress={() => markReadMutation.mutate(n.id)}
                />
              ) : (
                <Text style={typography.caption}>Read</Text>
              )}
            </View>
            <Text style={typography.body}>{n.message}</Text>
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
});
