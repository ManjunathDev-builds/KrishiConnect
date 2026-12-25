import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React from "react";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, spacing, typography } from "@/theme/tokens";

interface SupportTicket {
  id: string;
  user_id: string;
  subject: string;
  description: string;
  status: string;
  resolution_notes: string | null;
}

export default function OwnerSupportScreen() {
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const ticketsQuery = useQuery({
    queryKey: ["owner", "support-tickets"],
    queryFn: () => apiRequest<SupportTicket[]>("/owner/support-tickets", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const resolveMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/owner/support-tickets/${id}`, {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify({ status: "resolved", resolution_notes: "Resolved by Platform Owner" }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["owner", "support-tickets"] }),
  });

  return (
    <RoleGuard allowedRole="owner">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>Support & Disputes</Text>
        </View>

        {ticketsQuery.isLoading ? (
          <ActivityIndicator color={colors.primary} />
        ) : (ticketsQuery.data || []).length === 0 ? (
          <Card>
            <Text style={typography.body}>No support tickets submitted.</Text>
          </Card>
        ) : (
          (ticketsQuery.data || []).map((t) => (
            <Card key={t.id} style={{ gap: spacing.xs }}>
              <View style={styles.rowBetween}>
                <Text style={typography.heading}>{t.subject}</Text>
                <Text style={styles.badge}>{t.status}</Text>
              </View>
              <Text style={typography.body}>{t.description}</Text>
              {t.status !== "resolved" && t.status !== "closed" ? (
                <Button
                  title="Mark Resolved"
                  variant="secondary"
                  onPress={() => resolveMutation.mutate(t.id)}
                  loading={resolveMutation.isPending}
                />
              ) : null}
            </Card>
          ))
        )}
      </ScrollView>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { padding: spacing.lg, maxWidth: 820, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  badge: {
    fontSize: 11,
    fontWeight: "700",
    color: colors.primaryDark,
    backgroundColor: colors.primaryLight,
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: radius.full,
    textTransform: "uppercase",
  },
});
