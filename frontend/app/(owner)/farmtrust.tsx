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

interface VerificationRecord {
  id: string;
  lot_code: string;
  listing_id: string;
  status: string;
  farmer_notes: string | null;
  quality_score: number | null;
}

export default function OwnerFarmTrustScreen() {
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const recordsQuery = useQuery({
    queryKey: ["owner", "farmtrust"],
    queryFn: () => apiRequest<VerificationRecord[]>("/farmtrust/records", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const inspectMutation = useMutation({
    mutationFn: ({
      id,
      status,
    }: {
      id: string;
      status: "verified" | "correction_requested" | "verification_rejected";
    }) =>
      apiRequest(`/farmtrust/${id}/inspect`, {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify({
          status,
          quality_score: status === "verified" ? 90 : status === "correction_requested" ? 65 : 45,
          inspection_notes:
            status === "verified"
              ? "Verified by Owner console"
              : status === "correction_requested"
              ? "Correction requested by Owner console"
              : "Did not meet quality standard",
        }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["owner", "farmtrust"] }),
  });

  return (
    <RoleGuard allowedRole="owner">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>FarmTrust Lot Inspections</Text>
        </View>

        {recordsQuery.isLoading ? (
          <ActivityIndicator color={colors.primary} />
        ) : (recordsQuery.data || []).length === 0 ? (
          <Card>
            <Text style={typography.body}>No FarmTrust verification requests yet.</Text>
          </Card>
        ) : (
          (recordsQuery.data || []).map((rec) => (
            <Card key={rec.id} style={{ gap: spacing.xs }}>
              <View style={styles.rowBetween}>
                <Text style={typography.heading}>Lot {rec.lot_code}</Text>
                <Text style={styles.badge}>{rec.status}</Text>
              </View>
              {rec.farmer_notes ? <Text style={typography.caption}>Farmer Note: {rec.farmer_notes}</Text> : null}
              {rec.quality_score ? <Text style={typography.caption}>Quality Score: {rec.quality_score}/100</Text> : null}

              {rec.status === "verification_requested" || rec.status === "under_inspection" ? (
                <View style={styles.actionsRow}>
                  <Button
                    title="Verify Lot"
                    onPress={() => inspectMutation.mutate({ id: rec.id, status: "verified" })}
                    loading={inspectMutation.isPending}
                  />
                  <Button
                    title="Request Correction"
                    variant="outline"
                    onPress={() => inspectMutation.mutate({ id: rec.id, status: "correction_requested" })}
                    loading={inspectMutation.isPending}
                  />
                  <Button
                    title="Reject"
                    variant="danger"
                    onPress={() => inspectMutation.mutate({ id: rec.id, status: "verification_rejected" })}
                    loading={inspectMutation.isPending}
                  />
                </View>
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
  container: { padding: spacing.lg, maxWidth: 840, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  badge: {
    fontSize: 11,
    fontWeight: "700",
    color: colors.primaryDark,
    backgroundColor: colors.primaryLight,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: radius.full,
    textTransform: "uppercase",
  },
  actionsRow: { flexDirection: "row", gap: spacing.sm, marginTop: spacing.xs },
});
