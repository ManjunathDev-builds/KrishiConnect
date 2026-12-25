import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { ActivityIndicator, StyleSheet, Text, View } from "react-native";
import { z } from "zod";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Input } from "@/components/ui/Input";
import { RoleDashboardShell } from "@/components/ui/RoleDashboardShell";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, spacing, typography } from "@/theme/tokens";

interface BulkDemand {
  id: string;
  product_name: string;
  required_quantity: number;
  unit: string;
  delivery_location: string;
  status: string;
}

interface MatchSummary {
  demand_id: string;
  smart_match: {
    is_fully_matched: boolean;
    total_matched_quantity: number;
    grand_total: number;
    allocations: {
      listing_id: string;
      farmer_name: string;
      quantity: number;
      unit: string;
      asking_price: number;
    }[];
  };
}

interface BusinessSubscriptionOut {
  id: string;
  plan_name: string;
  monthly_price_inr: number;
  status: string;
  auto_renew: boolean;
  expires_at: string | null;
}

const bulkSchema = z.object({
  product_name: z.string().min(2, "Enter crop name"),
  required_quantity: z.coerce.number().positive("Quantity must be positive"),
  delivery_location: z.string().min(2, "Enter delivery city"),
});

type BulkForm = z.infer<typeof bulkSchema>;

export default function BusinessDashboard() {
  const { t } = useTranslation();
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [matchResult, setMatchResult] = useState<{ summary: MatchSummary; location: string } | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [orderNotice, setOrderNotice] = useState<string | null>(null);

  const demandsQuery = useQuery({
    queryKey: ["business", "demands"],
    queryFn: () => apiRequest<BulkDemand[]>("/business/demands", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const subPlanQuery = useQuery({
    queryKey: ["business", "subscription-plan"],
    queryFn: () =>
      apiRequest<{ plan_name: string; monthly_price_inr: number; features: string[] }>("/business/subscription/plan", {
        token: accessToken,
      }),
    enabled: Boolean(accessToken),
  });

  const mySubQuery = useQuery({
    queryKey: ["business", "subscription-me"],
    queryFn: () => apiRequest<BusinessSubscriptionOut | null>("/business/subscription/me", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const subscribeMutation = useMutation({
    mutationFn: () =>
      apiRequest<BusinessSubscriptionOut>("/business/subscription/subscribe-sandbox", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ approved: true, auto_renew: true }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["business", "subscription-me"] });
      setOrderNotice("Business Pro Monthly subscription activated (Sandbox).");
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Could not activate subscription."),
  });

  const cancelSubMutation = useMutation({
    mutationFn: () =>
      apiRequest<BusinessSubscriptionOut>("/business/subscription/cancel", {
        method: "POST",
        token: accessToken,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["business", "subscription-me"] });
      setOrderNotice("Business Pro subscription cancelled.");
    },
  });

  const renewSubMutation = useMutation({
    mutationFn: () =>
      apiRequest<BusinessSubscriptionOut>("/business/subscription/renew-sandbox", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ approved: true, auto_renew: true, billing_period: "monthly" }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["business", "subscription-me"] });
      setOrderNotice("Business Pro Monthly subscription renewed (Sandbox).");
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Could not renew subscription."),
  });

  const { control, handleSubmit, reset, formState: { errors } } = useForm<BulkForm>({
    resolver: zodResolver(bulkSchema),
    defaultValues: { product_name: "", required_quantity: 100, delivery_location: "Bengaluru" },
  });

  const createMutation = useMutation({
    mutationFn: (vals: BulkForm) =>
      apiRequest("/business/demands", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ ...vals, unit: "kg", urgency: "standard" }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["business", "demands"] });
      reset();
      setErrorMsg(null);
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Failed to submit bulk demand."),
  });

  const matchMutation = useMutation({
    mutationFn: async (demand: BulkDemand) => {
      const summary = await apiRequest<MatchSummary>(`/business/demands/${demand.id}/match`, {
        method: "POST",
        token: accessToken,
      });
      return { summary, location: demand.delivery_location };
    },
    onSuccess: (data) => {
      setMatchResult(data);
      setOrderNotice(null);
    },
  });

  const b2bOrderMutation = useMutation({
    mutationFn: async (data: { summary: MatchSummary; location: string }) => {
      await apiRequest("/matching/confirm-to-cart", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          demand_id: data.summary.demand_id,
          accept_split_delivery: true,
          items: data.summary.smart_match.allocations.map((a) => ({
            listing_id: a.listing_id,
            quantity: a.quantity,
          })),
        }),
      });
      return apiRequest<{ order_number: string }>("/orders/checkout", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          delivery_address: data.location,
          urgency: "standard",
          accept_split_delivery: true,
        }),
      });
    },
    onSuccess: (order) => {
      setMatchResult(null);
      setOrderNotice(`Purchase Order ${order.order_number} placed and split across farmers.`);
      queryClient.invalidateQueries({ queryKey: ["business", "demands"] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Could not place B2B order."),
  });

  return (
    <RoleGuard allowedRole="business">
      <RoleDashboardShell
        title={t("dashboard.businessTitle")}
        roleLabel={t("roles.business")}
        subtitle="Source bulk agricultural lots across Karnataka, generate multi-farmer quotations, and track Purchase Orders."
      >
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.xs + 2 }}>
          <Button
            title="My B2B Orders"
            icon="receipt-outline"
            variant="secondary"
            onPress={() => router.push("/(business)/orders")}
          />
          <Button
            title="Analytics"
            icon="bar-chart-outline"
            variant="outline"
            onPress={() => router.push("/analytics")}
          />
          <Button
            title="Business Profile"
            icon="business-outline"
            variant="outline"
            onPress={() => router.push("/(business)/profile")}
          />
        </View>

        {orderNotice ? (
          <Card style={{ backgroundColor: colors.primaryLight, borderColor: colors.primary }}>
            <Text style={{ color: colors.primaryDark, fontWeight: "700" }}>{orderNotice}</Text>
          </Card>
        ) : null}

        <Card elevated style={{ gap: spacing.xs }}>
          <Text style={typography.heading}>
            {subPlanQuery.data?.plan_name || "B2B Pro Monthly"} — ₹{subPlanQuery.data?.monthly_price_inr ?? 499}/month
          </Text>
          <Text style={typography.caption}>
            Unlock bulk ordering workflows, repeat procurement schedules, GST-ready summaries, and sourcing analytics.
          </Text>
          {mySubQuery.data && mySubQuery.data.status === "active_sandbox" ? (
            <View style={{ gap: spacing.xs }}>
              <Text style={{ color: colors.success, fontWeight: "700" }}>
                Active (Sandbox) • Expires: {mySubQuery.data.expires_at?.slice(0, 10) || "—"}
              </Text>
              <Button
                title="Cancel Subscription"
                variant="outline"
                onPress={() => cancelSubMutation.mutate()}
                loading={cancelSubMutation.isPending}
              />
            </View>
          ) : mySubQuery.data ? (
            <View style={{ gap: spacing.xs }}>
              <Text style={{ color: colors.warning, fontWeight: "700" }}>
                Status: {mySubQuery.data.status} • Expired/Ended: {mySubQuery.data.expires_at?.slice(0, 10) || "—"}
              </Text>
              <Button
                title={`Renew Subscription ₹${subPlanQuery.data?.monthly_price_inr ?? 499}/mo (Sandbox)`}
                variant="secondary"
                onPress={() => renewSubMutation.mutate()}
                loading={renewSubMutation.isPending}
              />
            </View>
          ) : (
            <Button
              title={`Approve & Subscribe ₹${subPlanQuery.data?.monthly_price_inr ?? 499}/mo (Sandbox)`}
              variant="secondary"
              onPress={() => subscribeMutation.mutate()}
              loading={subscribeMutation.isPending}
            />
          )}
        </Card>

        <Card elevated>
          <Text style={[typography.heading, { marginBottom: spacing.sm }]}>Submit Bulk Procurement Request</Text>
          {errorMsg ? <Text style={styles.errorBox}>{errorMsg}</Text> : null}

          <Controller
            control={control}
            name="product_name"
            render={({ field: { onChange, value } }) => (
              <Input
                label="Product (kg)"
                value={value}
                onChangeText={onChange}
                placeholder="Ragi, Tomatoes, Onions..."
                error={errors.product_name?.message}
              />
            )}
          />
          <Controller
            control={control}
            name="required_quantity"
            render={({ field: { onChange, value } }) => (
              <Input
                label="Bulk Quantity (kg)"
                value={String(value ?? "")}
                onChangeText={onChange}
                keyboardType="numeric"
                error={errors.required_quantity?.message}
              />
            )}
          />
          <Controller
            control={control}
            name="delivery_location"
            render={({ field: { onChange, value } }) => (
              <Input
                label="Delivery Hub / City"
                value={value}
                onChangeText={onChange}
                error={errors.delivery_location?.message}
              />
            )}
          />
          <Button
            title="Submit Bulk Requirement"
            icon="send-outline"
            onPress={handleSubmit((vals) => createMutation.mutate(vals))}
            loading={createMutation.isPending}
          />
        </Card>

        <Card elevated style={{ gap: spacing.sm }}>
          <Text style={typography.heading}>Bulk Procurement Requests</Text>
          {demandsQuery.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : (demandsQuery.data || []).length === 0 ? (
            <EmptyState
              icon="briefcase-outline"
              title="No bulk procurement requests yet"
              subtitle="Submit your first bulk requirement above to match with verified Karnataka farmers."
            />
          ) : (
            (demandsQuery.data || []).map((d) => (
              <View key={d.id} style={styles.row}>
                <View style={{ flex: 1, gap: 4 }}>
                  <Text style={typography.subheading}>
                    {d.product_name} • {d.required_quantity} {d.unit}
                  </Text>
                  <View style={{ flexDirection: "row", gap: spacing.xs, alignItems: "center" }}>
                    <Text style={typography.caption}>{d.delivery_location}</Text>
                    <Badge label={d.status} tone={d.status === "open" ? "blue" : "green"} />
                  </View>
                </View>
                <Button
                  title="Source Suppliers"
                  icon="git-network-outline"
                  variant="secondary"
                  onPress={() => matchMutation.mutate(d)}
                  loading={matchMutation.isPending}
                />
              </View>
            ))
          )}
        </Card>

        {matchResult ? (
          <Card elevated style={{ gap: spacing.xs, backgroundColor: colors.primaryLight, borderColor: colors.primary }}>
            <Text style={typography.heading}>Bulk Sourcing Quote</Text>
            <Text style={typography.body}>
              Matched Quantity: {matchResult.summary.smart_match.total_matched_quantity} kg • Est. Total: ₹
              {matchResult.summary.smart_match.grand_total}
            </Text>
            {matchResult.summary.smart_match.allocations.map((a, idx) => (
              <Text key={idx} style={typography.caption}>
                • {a.farmer_name}: {a.quantity} {a.unit} @ ₹{a.asking_price}/{a.unit}
              </Text>
            ))}
            {matchResult.summary.smart_match.allocations.length > 0 ? (
              <Button
                title="Place B2B Order (Sandbox)"
                icon="checkmark-circle-outline"
                onPress={() => b2bOrderMutation.mutate(matchResult)}
                loading={b2bOrderMutation.isPending}
              />
            ) : null}
          </Card>
        ) : null}
      </RoleDashboardShell>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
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
  errorBox: { backgroundColor: colors.dangerLight, color: colors.danger, padding: spacing.sm, borderRadius: 8 },
});
