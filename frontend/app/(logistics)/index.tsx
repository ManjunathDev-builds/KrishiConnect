import { Ionicons } from "@expo/vector-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { useTranslation } from "react-i18next";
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

interface AvailableJob {
  suborder_id: string;
  suborder_number: string;
  pickup_location: string;
  dropoff_location: string;
  estimated_distance_km: number;
  recommended_mode: string;
  estimated_earnings: number;
}

interface DeliveryOut {
  id: string;
  suborder_id: string;
  delivery_mode: string;
  pickup_location: string;
  dropoff_location: string;
  estimated_distance_km: number;
  partner_earnings: number;
  stage: string;
  tracking_note?: string;
}

const NEXT_STAGE: Record<string, { stage: string; label: string }> = {
  assigned: { stage: "picked_up", label: "Mark Picked Up" },
  picked_up: { stage: "at_collection_centre", label: "Arrived at Collection Centre" },
  at_collection_centre: { stage: "in_transit", label: "Start Transit" },
  in_transit: { stage: "out_for_delivery", label: "Out for Delivery" },
  out_for_delivery: { stage: "delivered", label: "Mark Delivered" },
};

export default function LogisticsDashboard() {
  const { t } = useTranslation();
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [isAvailable, setIsAvailable] = useState(true);

  const availabilityMutation = useMutation({
    mutationFn: (nextAvailable: boolean) =>
      apiRequest("/logistics/availability", {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify({ is_available: nextAvailable }),
      }),
    onSuccess: (_, nextAvailable) => {
      setIsAvailable(nextAvailable);
    },
  });

  const releaseMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/logistics/deliveries/${id}/release-for-reassignment`, {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ reason: "Released by partner from mobile dashboard" }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["logistics", "jobs"] });
      queryClient.invalidateQueries({ queryKey: ["logistics", "deliveries"] });
    },
  });

  const jobsQuery = useQuery({
    queryKey: ["logistics", "jobs"],
    queryFn: () => apiRequest<AvailableJob[]>("/logistics/available-jobs", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const deliveriesQuery = useQuery({
    queryKey: ["logistics", "deliveries"],
    queryFn: () => apiRequest<DeliveryOut[]>("/logistics/my-deliveries", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const claimMutation = useMutation({
    mutationFn: (suborder_id: string) =>
      apiRequest(`/logistics/jobs/${suborder_id}/claim`, {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({}),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["logistics", "jobs"] });
      queryClient.invalidateQueries({ queryKey: ["logistics", "deliveries"] });
    },
  });

  const stageMutation = useMutation({
    mutationFn: ({ id, stage }: { id: string; stage: string }) =>
      apiRequest(`/logistics/deliveries/${id}/stage`, {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify({ stage }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["logistics", "deliveries"] }),
  });

  const deliveries = deliveriesQuery.data || [];
  const totalEarnings = deliveries
    .filter((d) => d.stage === "delivered")
    .reduce((sum, d) => sum + d.partner_earnings, 0);

  return (
    <RoleGuard allowedRole="logistics">
      <RoleDashboardShell
        title={t("dashboard.logisticsTitle")}
        roleLabel={t("roles.logistics")}
        subtitle="Claim farm-to-hub or direct deliveries, update live transit stages, and manage your fleet."
      >
        <View style={styles.actionsRow}>
          <Button
            title={isAvailable ? "Status: Available" : "Status: Offline"}
            icon={isAvailable ? "radio-button-on-outline" : "radio-button-off-outline"}
            variant={isAvailable ? "primary" : "outline"}
            onPress={() => availabilityMutation.mutate(!isAvailable)}
            loading={availabilityMutation.isPending}
          />
          <Button
            title="Manage Vehicles"
            icon="car-outline"
            variant="secondary"
            onPress={() => router.push("/(logistics)/vehicles")}
          />
          <Button
            title="Delivery Analytics"
            icon="bar-chart-outline"
            variant="outline"
            onPress={() => router.push("/analytics")}
          />
        </View>

        <View style={styles.statsRow}>
          <Card style={styles.statCard}>
            <Ionicons name="navigate-outline" size={22} color={colors.primary} />
            <Text style={styles.statNum}>{deliveries.length}</Text>
            <Text style={typography.caption}>My Deliveries</Text>
          </Card>
          <Card style={styles.statCard}>
            <Ionicons name="wallet-outline" size={22} color={colors.accent} />
            <Text style={styles.statNum}>₹{totalEarnings.toFixed(0)}</Text>
            <Text style={typography.caption}>Completed Earnings</Text>
          </Card>
        </View>

        <Card elevated style={{ gap: spacing.sm }}>
          <Text style={typography.heading}>Available Pickup Requests</Text>
          {jobsQuery.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : (jobsQuery.data || []).length === 0 ? (
            <EmptyState
              icon="cube-outline"
              title="No open pickup jobs right now"
              subtitle="New jobs appear automatically once farmers accept incoming orders."
            />
          ) : (
            (jobsQuery.data || []).map((job) => (
              <View key={job.suborder_id} style={styles.rowCard}>
                <View style={{ flex: 1, gap: 4 }}>
                  <Text style={typography.subheading}>{job.suborder_number}</Text>
                  <Text style={typography.caption}>
                    {job.pickup_location} → {job.dropoff_location} ({job.estimated_distance_km} km)
                  </Text>
                  <View style={{ flexDirection: "row", gap: spacing.xs }}>
                    <Badge label={job.recommended_mode.replace("_", " ")} tone="blue" />
                    <Badge label={`Earn ₹${job.estimated_earnings}`} tone="green" />
                  </View>
                </View>
                <Button
                  title="Claim Job"
                  icon="checkmark-circle-outline"
                  onPress={() => claimMutation.mutate(job.suborder_id)}
                  loading={claimMutation.isPending}
                />
              </View>
            ))
          )}
        </Card>

        <Card elevated style={{ gap: spacing.sm }}>
          <Text style={typography.heading}>Active & Completed Deliveries</Text>
          {deliveriesQuery.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : deliveries.length === 0 ? (
            <EmptyState icon="car-outline" title="No claimed deliveries yet" />
          ) : (
            deliveries.map((d) => {
              const next = NEXT_STAGE[d.stage];
              return (
                <View key={d.id} style={styles.rowCard}>
                  <View style={{ flex: 1, gap: 4 }}>
                    <Text style={typography.subheading}>
                      {d.pickup_location} → {d.dropoff_location}
                    </Text>
                    <Text style={typography.caption}>
                      Mode: {d.delivery_mode} • Earnings: ₹{d.partner_earnings} •{" "}
                      {d.tracking_note || "Estimated / simulated tracking (live GPS not configured)"}
                    </Text>
                    <Badge
                      label={d.stage.replace(/_/g, " ")}
                      tone={d.stage === "delivered" ? "green" : d.stage === "failed" ? "red" : "amber"}
                    />
                  </View>
                  <View style={{ gap: spacing.xs }}>
                    {next ? (
                      <Button
                        title={next.label}
                        icon="arrow-forward-circle-outline"
                        variant="secondary"
                        onPress={() => stageMutation.mutate({ id: d.id, stage: next.stage })}
                        loading={stageMutation.isPending}
                      />
                    ) : null}
                    {d.stage === "assigned" ? (
                      <Button
                        title="Release Job"
                        variant="outline"
                        onPress={() => releaseMutation.mutate(d.id)}
                        loading={releaseMutation.isPending}
                      />
                    ) : null}
                    {d.stage !== "delivered" && d.stage !== "failed" ? (
                      <Button
                        title="Mark Failed"
                        variant="danger"
                        onPress={() => stageMutation.mutate({ id: d.id, stage: "failed" })}
                        loading={stageMutation.isPending}
                      />
                    ) : null}
                  </View>
                </View>
              );
            })
          )}
        </Card>
      </RoleDashboardShell>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  actionsRow: { flexDirection: "row", gap: spacing.sm },
  statsRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  statCard: { flexGrow: 1, flexBasis: 160, alignItems: "center", gap: 4 },
  statNum: { fontSize: 26, fontWeight: "800", color: colors.primary },
  rowCard: {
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
