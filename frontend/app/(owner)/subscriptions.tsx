import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, spacing, typography } from "@/theme/tokens";

export interface OwnerBusinessSubscriptionOut {
  id: string;
  user_id: string;
  business_name: string;
  business_email: string | null;
  plan_name: string;
  billing_period: string;
  price_inr: number;
  status: string;
  auto_renew: boolean;
  started_at: string | null;
  expires_at: string | null;
  cancelled_at: string | null;
  days_remaining: number | null;
  requires_review: boolean;
  review_reason: string | null;
}

const FILTERS = [
  { key: "all", label: "All" },
  { key: "active_sandbox", label: "Active" },
  { key: "expired", label: "Expired" },
  { key: "cancelled", label: "Cancelled" },
  { key: "pending", label: "Pending" },
  { key: "requires_review", label: "Needs Review" },
];

function formatDate(iso: string | null): string {
  if (!iso) return "Missing — Requires Review";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 10);
  return d.toISOString().slice(0, 10);
}

function statusBadgeTone(status: string, requiresReview: boolean): "green" | "amber" | "red" | "neutral" {
  if (requiresReview) return "amber";
  if (status === "active" || status === "active_sandbox") return "green";
  if (status === "pending") return "amber";
  if (status === "expired" || status === "cancelled") return "red";
  return "neutral";
}

function formatDaysRemaining(sub: OwnerBusinessSubscriptionOut): string {
  if (sub.requires_review || sub.days_remaining === null) {
    return sub.status === "pending" ? "Pending activation" : "Requires Review";
  }
  if (sub.status === "cancelled") return "0 days (Cancelled)";
  if (sub.status === "expired" || sub.days_remaining <= 0) return "0 days (Expired)";
  return `${sub.days_remaining} day${sub.days_remaining === 1 ? "" : "s"} remaining`;
}

export default function OwnerSubscriptionsScreen() {
  const { accessToken } = useAuth();
  const router = useRouter();
  const [statusFilter, setStatusFilter] = useState("all");

  const subsQuery = useQuery({
    queryKey: ["owner", "business-subscriptions", statusFilter],
    queryFn: () =>
      apiRequest<OwnerBusinessSubscriptionOut[]>(
        `/owner/business-subscriptions${statusFilter !== "all" ? `?status_filter=${statusFilter}` : ""}`,
        { token: accessToken }
      ),
    enabled: Boolean(accessToken),
  });

  const rows = subsQuery.data || [];

  return (
    <RoleGuard allowedRole="owner">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>Business Subscriptions</Text>
        </View>

        <View style={styles.filterRow}>
          {FILTERS.map((f) => {
            const active = statusFilter === f.key;
            return (
              <Pressable
                key={f.key}
                onPress={() => setStatusFilter(f.key)}
                style={[styles.chip, active && styles.chipActive]}
              >
                <Text style={{ color: active ? colors.textOnPrimary : colors.text, fontWeight: "600", fontSize: 13 }}>
                  {f.label}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {subsQuery.isLoading ? (
          <ActivityIndicator color={colors.primary} />
        ) : subsQuery.isError ? (
          <ErrorState
            message="Could not fetch business subscriptions. Check your connection and retry."
            onRetry={() => subsQuery.refetch()}
          />
        ) : rows.length === 0 ? (
          <EmptyState
            icon="card-outline"
            title="No business subscriptions found"
            subtitle="B2B Pro monthly and annual subscriptions will appear here."
          />
        ) : (
          rows.map((sub) => (
            <Card key={sub.id} elevated style={{ gap: spacing.xs }}>
              <View style={styles.rowBetween}>
                <View style={{ flex: 1 }}>
                  <Text style={typography.heading}>{sub.business_name}</Text>
                  <Text style={typography.caption}>{sub.business_email || sub.user_id}</Text>
                </View>
                <Badge
                  label={sub.requires_review ? `${sub.status} (Review)` : sub.status}
                  tone={statusBadgeTone(sub.status, sub.requires_review)}
                />
              </View>

              <Text style={typography.body}>
                Plan: {sub.plan_name} (₹{sub.price_inr.toFixed(2)} / {sub.billing_period})
              </Text>
              <Text style={typography.body}>Start Date: {formatDate(sub.started_at)}</Text>
              <Text style={typography.body}>Expiry Date: {formatDate(sub.expires_at)}</Text>
              <Text
                style={[
                  typography.subheading,
                  { color: sub.requires_review ? colors.warning : colors.primary },
                ]}
              >
                Days Remaining: {formatDaysRemaining(sub)}
              </Text>

              {sub.requires_review && sub.review_reason ? (
                <Text style={[typography.caption, { color: colors.warning }]}>{sub.review_reason}</Text>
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
  container: { padding: spacing.lg, maxWidth: 900, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  filterRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs },
  chip: {
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 2,
    borderRadius: radius.full,
    backgroundColor: colors.surfaceMuted,
  },
  chipActive: { backgroundColor: colors.primary },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: spacing.sm },
});
