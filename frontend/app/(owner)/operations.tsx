import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import React from "react";
import { ActivityIndicator, StyleSheet, Text, View } from "react-native";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { RoleDashboardShell } from "@/components/ui/RoleDashboardShell";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, spacing, typography } from "@/theme/tokens";

interface OperationsOverview {
  service_health: {
    api_status: string;
    database_status: string;
    total_requests: number;
    server_errors: number;
    error_rate_pct: number;
    avg_latency_ms: number;
  };
  business_signals: {
    failed_deliveries: number;
    stuck_deliveries: number;
    failed_payments: number;
    cancelled_or_rejected_orders: number;
    refunded_orders: number;
    ledger_discrepancy_inr: number;
    has_ledger_discrepancy: boolean;
    anomalies: string[];
  };
  integrations: {
    service: string;
    status: string;
    detail: string;
  }[];
  recent_client_errors: {
    id: string;
    timestamp: string;
    screen: string;
    platform: string;
    message: string;
  }[];
  recent_alerts: {
    id: string;
    severity: string;
    title: string;
    message: string;
    provider: string;
    delivered: boolean;
    created_at: string;
  }[];
}

export default function OwnerOperationsScreen() {
  const { accessToken } = useAuth();
  const queryClient = useQueryClient();

  const overviewQuery = useQuery({
    queryKey: ["owner-operations-overview"],
    queryFn: () => apiRequest<OperationsOverview>("/owner/operations/overview", { token: accessToken }),
    enabled: !!accessToken,
  });

  const testAlertMutation = useMutation({
    mutationFn: () =>
      apiRequest("/owner/operations/test-alert", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          severity: "info",
          title: "Owner Operational Check",
          message: "Manual test alert triggered from Owner Operations Dashboard.",
        }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["owner-operations-overview"] });
    },
  });

  const data = overviewQuery.data;

  return (
    <RoleGuard allowedRole="owner">
      <RoleDashboardShell
        title="Operations & Health"
        subtitle="Service health, business anomalies & recovery signals"
        roleLabel="Owner"
      >
        <View style={styles.actionsRow}>
          <Button
            title="Refresh Health"
            icon="refresh-outline"
            variant="secondary"
            onPress={() => overviewQuery.refetch()}
          />
          <Button
            title={testAlertMutation.isPending ? "Sending..." : "Send Test Alert"}
            icon="notifications-outline"
            disabled={testAlertMutation.isPending}
            onPress={() => testAlertMutation.mutate()}
          />
        </View>

        {overviewQuery.isLoading ? (
          <ActivityIndicator color={colors.primary} />
        ) : overviewQuery.isError ? (
          <Card>
            <Text style={styles.errorText}>Unable to load operational metrics. Please retry.</Text>
          </Card>
        ) : data ? (
          <View style={styles.sectionGap}>
            <Card style={styles.card}>
              <Text style={styles.sectionTitle}>Service & Database Health</Text>
              <View style={styles.rowBetween}>
                <Text style={styles.label}>API Status</Text>
                <Badge
                  label={data.service_health.api_status.toUpperCase()}
                  tone={data.service_health.api_status === "healthy" ? "green" : "red"}
                />
              </View>
              <View style={styles.rowBetween}>
                <Text style={styles.label}>Database</Text>
                <Badge
                  label={data.service_health.database_status.toUpperCase()}
                  tone={data.service_health.database_status === "connected" ? "green" : "red"}
                />
              </View>
              <Text style={styles.meta}>
                Requests: {data.service_health.total_requests} | 5xx Errors: {data.service_health.server_errors} (
                {data.service_health.error_rate_pct}%) | Avg Latency: {data.service_health.avg_latency_ms} ms
              </Text>
            </Card>

            <Card style={styles.card}>
              <Text style={styles.sectionTitle}>Business & Ledger Monitoring</Text>
              <Text style={styles.meta}>
                Failed Deliveries: {data.business_signals.failed_deliveries} | Stuck (&gt;48h):{" "}
                {data.business_signals.stuck_deliveries}
              </Text>
              <Text style={styles.meta}>
                Failed Payments: {data.business_signals.failed_payments} | Refunds:{" "}
                {data.business_signals.refunded_orders} | Cancelled/Rejected:{" "}
                {data.business_signals.cancelled_or_rejected_orders}
              </Text>
              <Text style={styles.meta}>
                Ledger Commission Drift: ₹{data.business_signals.ledger_discrepancy_inr.toFixed(2)}
              </Text>
              {data.business_signals.anomalies.length === 0 ? (
                <Badge label="No active business anomalies" tone="green" />
              ) : (
                data.business_signals.anomalies.map((item, idx) => (
                  <Text key={idx} style={styles.warningText}>
                    • {item}
                  </Text>
                ))
              )}
            </Card>

            <Card style={styles.card}>
              <Text style={styles.sectionTitle}>External Integrations</Text>
              {data.integrations.map((integ) => (
                <View key={integ.service} style={styles.rowBetween}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.label}>{integ.service}</Text>
                    <Text style={styles.caption}>{integ.detail}</Text>
                  </View>
                  <Badge
                    label={integ.status.toUpperCase()}
                    tone={integ.status === "configured" ? "green" : "amber"}
                  />
                </View>
              ))}
            </Card>

            <Card style={styles.card}>
              <Text style={styles.sectionTitle}>Recent Sanitized Client Errors ({data.recent_client_errors.length})</Text>
              {data.recent_client_errors.length === 0 ? (
                <Text style={styles.caption}>No frontend or Android crashes reported in this runtime.</Text>
              ) : (
                data.recent_client_errors.map((err) => (
                  <View key={err.id} style={styles.itemBox}>
                    <Text style={styles.label}>
                      [{err.platform}] {err.screen}
                    </Text>
                    <Text style={styles.caption}>{err.message}</Text>
                  </View>
                ))
              )}
            </Card>

            <Card style={styles.card}>
              <Text style={styles.sectionTitle}>Recent Alerts ({data.recent_alerts.length})</Text>
              {data.recent_alerts.length === 0 ? (
                <Text style={styles.caption}>No alerts dispatched yet.</Text>
              ) : (
                data.recent_alerts.map((al) => (
                  <View key={al.id} style={styles.itemBox}>
                    <Text style={styles.label}>
                      [{al.severity.toUpperCase()}] {al.title} ({al.provider})
                    </Text>
                    <Text style={styles.caption}>{al.message}</Text>
                  </View>
                ))
              )}
            </Card>
          </View>
        ) : null}
      </RoleDashboardShell>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  actionsRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: spacing.sm,
    marginBottom: spacing.md,
  },
  sectionGap: {
    gap: spacing.md,
  },
  card: {
    gap: spacing.sm,
  },
  sectionTitle: {
    ...typography.heading,
    color: colors.text,
  },
  rowBetween: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: spacing.sm,
  },
  label: {
    ...typography.subheading,
    color: colors.text,
  },
  meta: {
    ...typography.body,
    color: colors.text,
  },
  caption: {
    ...typography.caption,
    color: colors.textMuted,
  },
  warningText: {
    ...typography.caption,
    color: colors.warning,
  },
  errorText: {
    ...typography.body,
    color: colors.danger,
  },
  itemBox: {
    paddingTop: spacing.xs,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
});
