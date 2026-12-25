import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import React from "react";
import { ActivityIndicator, StyleSheet, Text, View } from "react-native";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { RoleDashboardShell } from "@/components/ui/RoleDashboardShell";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, spacing, typography } from "@/theme/tokens";

interface TrustSafetyFlagOut {
  flag_type: string;
  severity: string;
  entity_type: string;
  entity_id: string;
  summary: string;
  requires_human_review: boolean;
}

interface DeletionRequestOut {
  id: string;
  user_id: string;
  request_type: string;
  reason: string | null;
  status: string;
  retained_financial_records_count: number;
  created_at: string;
}

export default function OwnerTrustScreen() {
  const { accessToken } = useAuth();
  const queryClient = useQueryClient();

  const flagsQuery = useQuery({
    queryKey: ["owner", "trust-flags"],
    queryFn: () => apiRequest<TrustSafetyFlagOut[]>("/owner/trust-safety/flags", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const deletionsQuery = useQuery({
    queryKey: ["owner", "deletion-requests"],
    queryFn: () => apiRequest<DeletionRequestOut[]>("/owner/privacy/deletion-requests", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const reviewDeletionMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approved_anonymized" | "retained_for_legal_hold" | "rejected" }) =>
      apiRequest(`/owner/privacy/deletion-requests/${id}`, {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify({ decision }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["owner", "deletion-requests"] });
    },
  });

  return (
    <RoleGuard allowedRole="owner">
      <RoleDashboardShell
        title="Trust, Safety & Privacy"
        subtitle="Human-review marketplace protection flags and account deletion requests"
        roleLabel="Owner"
      >
        <Card elevated style={styles.card}>
          <Text style={typography.heading}>Marketplace Protection Flags</Text>
          {flagsQuery.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : (flagsQuery.data || []).length === 0 ? (
            <EmptyState icon="shield-checkmark-outline" title="No suspicious activity flagged" />
          ) : (
            (flagsQuery.data || []).map((flag, idx) => (
              <View key={`${flag.entity_id}-${idx}`} style={styles.row}>
                <View style={{ flex: 1, gap: 4 }}>
                  <Text style={typography.subheading}>{flag.flag_type.replace(/_/g, " ")}</Text>
                  <Text style={typography.caption}>{flag.summary}</Text>
                </View>
                <Badge
                  label={flag.severity.toUpperCase()}
                  tone={flag.severity === "high" ? "red" : flag.severity === "medium" ? "amber" : "blue"}
                />
              </View>
            ))
          )}
        </Card>

        <Card elevated style={styles.card}>
          <Text style={typography.heading}>Account Deletion & Anonymization Requests</Text>
          {deletionsQuery.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : (deletionsQuery.data || []).length === 0 ? (
            <EmptyState icon="person-remove-outline" title="No pending privacy deletion requests" />
          ) : (
            (deletionsQuery.data || []).map((req) => (
              <View key={req.id} style={styles.row}>
                <View style={{ flex: 1, gap: 4 }}>
                  <Text style={typography.subheading}>
                    {req.request_type} • User {req.user_id.slice(0, 8)}
                  </Text>
                  <Text style={typography.caption}>
                    Retained financial records: {req.retained_financial_records_count} • Reason: {req.reason || "—"}
                  </Text>
                  <Badge
                    label={req.status}
                    tone={req.status === "pending" ? "amber" : req.status === "approved_anonymized" ? "green" : "neutral"}
                  />
                </View>
                {req.status === "pending" ? (
                  <View style={styles.btnCol}>
                    <Button
                      title="Anonymize"
                      variant="secondary"
                      onPress={() => reviewDeletionMutation.mutate({ id: req.id, decision: "approved_anonymized" })}
                      loading={reviewDeletionMutation.isPending}
                    />
                    <Button
                      title="Legal Hold"
                      variant="outline"
                      onPress={() => reviewDeletionMutation.mutate({ id: req.id, decision: "retained_for_legal_hold" })}
                      loading={reviewDeletionMutation.isPending}
                    />
                  </View>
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
  card: { gap: spacing.sm },
  row: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.surfaceMuted,
    gap: spacing.sm,
  },
  btnCol: { gap: spacing.xs },
});
