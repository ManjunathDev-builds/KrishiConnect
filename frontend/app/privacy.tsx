import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Redirect, useRouter } from "expo-router";
import React, { useState } from "react";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";

import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, spacing, typography } from "@/theme/tokens";

interface PrivacyNotice {
  status: string;
  policy_versions: Record<string, string>;
  summary: string;
  retention_schedule: { category: string; retention: string; auto_delete: boolean }[];
}

interface AccountRequestOut {
  id: string;
  request_type: string;
  status: string;
  retained_financial_records_count: number;
  created_at: string;
}

export default function PrivacyGovernanceScreen() {
  const { user, accessToken, isLoading } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const noticeQuery = useQuery({
    queryKey: ["privacy", "notice"],
    queryFn: () => apiRequest<PrivacyNotice>("/privacy/notice"),
  });

  const myDataQuery = useQuery({
    queryKey: ["privacy", "my-data"],
    queryFn: () =>
      apiRequest<{
        profile: { full_name: string; email: string | null; phone: string | null; role: string };
        activity_counts: { orders_count: number; reviews_written_count: number; support_tickets_count: number };
        consents: { id: string; policy_type: string; policy_version: string; accepted: boolean }[];
      }>("/privacy/my-data", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const requestsQuery = useQuery({
    queryKey: ["privacy", "account-requests"],
    queryFn: () => apiRequest<AccountRequestOut[]>("/privacy/account-requests", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const consentMutation = useMutation({
    mutationFn: (policy_type: "privacy_policy" | "terms_of_service") =>
      apiRequest("/privacy/consent", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ policy_type, accepted: true }),
      }),
    onSuccess: () => {
      setFeedback("Consent recorded with policy version.");
      queryClient.invalidateQueries({ queryKey: ["privacy", "my-data"] });
    },
  });

  const deletionMutation = useMutation({
    mutationFn: (request_type: "deactivation" | "deletion") =>
      apiRequest<AccountRequestOut>("/privacy/account-request", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ request_type, reason }),
      }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setReason("");
      setFeedback(
        `Request submitted (${res.status}). ${res.retained_financial_records_count} financial/order records are preserved per retention rules.`
      );
      queryClient.invalidateQueries({ queryKey: ["privacy", "account-requests"] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Could not submit request."),
  });

  if (!isLoading && !user) {
    return <Redirect href="/(auth)/login" />;
  }

  const notice = noticeQuery.data;

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
      <View style={styles.topBar}>
        <Button title="← Back" variant="outline" onPress={() => router.back()} />
        <Text style={typography.title}>Privacy & Data Governance</Text>
      </View>

      {feedback ? (
        <Card style={{ backgroundColor: colors.primaryLight, borderColor: colors.primary }}>
          <Text style={{ color: colors.primaryDark, fontWeight: "700" }}>{feedback}</Text>
        </Card>
      ) : null}
      {errorMsg ? <Text style={styles.errorBox}>{errorMsg}</Text> : null}

      {notice ? (
        <Card style={{ gap: spacing.xs }}>
          <View style={styles.rowBetween}>
            <Text style={typography.heading}>Privacy Notice & Retention</Text>
            <Badge label="Draft — Legal Review Pending" tone="amber" />
          </View>
          <Text style={typography.body}>{notice.summary}</Text>
          {notice.retention_schedule.map((item) => (
            <Text key={item.category} style={typography.caption}>
              • {item.category}: {item.retention}
            </Text>
          ))}
          <View style={styles.actionsRow}>
            <Button
              title="Accept Privacy Policy"
              variant="secondary"
              onPress={() => consentMutation.mutate("privacy_policy")}
              loading={consentMutation.isPending}
            />
            <Button
              title="Accept Terms"
              variant="outline"
              onPress={() => consentMutation.mutate("terms_of_service")}
              loading={consentMutation.isPending}
            />
            <Button
              title="Comm Preferences"
              variant="outline"
              onPress={() => router.push("/notifications" as never)}
            />
          </View>
        </Card>
      ) : (
        <ActivityIndicator color={colors.primary} />
      )}

      {myDataQuery.data ? (
        <Card style={{ gap: spacing.xs }}>
          <Text style={typography.heading}>My Personal Data Summary</Text>
          <Text style={typography.body}>
            Name: {myDataQuery.data.profile.full_name} • Role: {myDataQuery.data.profile.role}
          </Text>
          <Text style={typography.caption}>
            Orders: {myDataQuery.data.activity_counts.orders_count} • Reviews:{" "}
            {myDataQuery.data.activity_counts.reviews_written_count} • Consents Recorded:{" "}
            {myDataQuery.data.consents.length}
          </Text>
        </Card>
      ) : null}

      <Card style={{ gap: spacing.xs }}>
        <Text style={typography.heading}>Account Deactivation or Deletion Request</Text>
        <Text style={typography.caption}>
          Requests are reviewed by the Platform Owner. Statutory orders and financial ledger entries are never automatically deleted.
        </Text>
        <Input
          label="Reason (optional)"
          value={reason}
          onChangeText={setReason}
          placeholder="No longer using the platform..."
        />
        <View style={styles.actionsRow}>
          <Button
            title="Request Deactivation"
            variant="outline"
            onPress={() => deletionMutation.mutate("deactivation")}
            loading={deletionMutation.isPending}
          />
          <Button
            title="Request Account Deletion"
            variant="danger"
            onPress={() => deletionMutation.mutate("deletion")}
            loading={deletionMutation.isPending}
          />
        </View>
        {(requestsQuery.data || []).map((r) => (
          <Text key={r.id} style={typography.caption}>
            • {r.request_type} — {r.status} (Retained records: {r.retained_financial_records_count})
          </Text>
        ))}
      </Card>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { padding: spacing.lg, maxWidth: 820, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: spacing.sm },
  actionsRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs, marginTop: spacing.xs },
  errorBox: { backgroundColor: colors.dangerLight, color: colors.danger, padding: spacing.sm, borderRadius: 8 },
});
