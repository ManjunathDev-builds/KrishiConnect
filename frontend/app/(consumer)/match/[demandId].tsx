import { Ionicons } from "@expo/vector-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import React, { useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, spacing, typography } from "@/theme/tokens";

type PurchasingMode = "smart" | "choose" | "custom";

interface SmartMatchAllocation {
  listing_id: string;
  farmer_id: string;
  farmer_name: string;
  product_name: string;
  unit: string;
  quality_grade: string;
  verification_status: string;
  quantity: number;
  asking_price: number;
  items_cost: number;
  estimated_distance_km: number;
  estimated_delivery_fee: number;
  meets_deadline?: boolean;
  match_reason?: string;
}

interface FarmerMatchOption {
  listing_id: string;
  farmer_id: string;
  farmer_name: string;
  farm_location: string;
  product_name: string;
  unit: string;
  asking_price: number;
  available_quantity: number;
  quality_grade: string;
  verification_status: string;
  estimated_distance_km: number;
  estimated_delivery_fee: number;
  suggested_quantity: number;
  items_cost: number;
  total_cost: number;
  can_fulfill_full_quantity: boolean;
  meets_deadline?: boolean;
  match_reason?: string;
}

interface DemandMatchResponse {
  demand_id: string;
  product_name: string;
  required_quantity: number;
  unit: string;
  max_budget: number | null;
  smart_match: {
    is_fully_matched: boolean;
    requires_split_delivery: boolean;
    total_matched_quantity: number;
    shortfall_quantity: number;
    items_subtotal: number;
    delivery_total: number;
    grand_total: number;
    within_budget: boolean | null;
    allocations: SmartMatchAllocation[];
  };
  choose_farmer_options: FarmerMatchOption[];
  alternatives?: FarmerMatchOption[];
  warnings: string[];
}

export default function DemandMatchScreen() {
  const { demandId } = useLocalSearchParams<{ demandId: string }>();
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const [mode, setMode] = useState<PurchasingMode>("smart");
  const [acceptSplit, setAcceptSplit] = useState(true);
  const [customQuantities, setCustomQuantities] = useState<Record<string, string>>({});
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const matchQuery = useQuery({
    queryKey: ["matching", demandId],
    queryFn: () =>
      apiRequest<DemandMatchResponse>(`/matching/demands/${demandId}/run`, {
        method: "POST",
        token: accessToken,
      }),
    enabled: Boolean(accessToken && demandId),
  });

  const confirmMutation = useMutation({
    mutationFn: (items: { listing_id: string; quantity: number }[]) =>
      apiRequest("/matching/confirm-to-cart", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          demand_id: demandId,
          accept_split_delivery: acceptSplit,
          items,
        }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["consumer", "cart"] });
      queryClient.invalidateQueries({ queryKey: ["consumer", "demands"] });
      router.replace("/(consumer)/cart");
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Unable to add match to cart."),
  });

  const data = matchQuery.data;

  const handleConfirmCustom = () => {
    const items = Object.entries(customQuantities)
      .map(([listing_id, val]) => ({ listing_id, quantity: Number(val) }))
      .filter((x) => Number.isFinite(x.quantity) && x.quantity > 0);
    if (items.length === 0) {
      setErrorMsg("Enter a quantity for at least one farmer.");
      return;
    }
    setErrorMsg(null);
    confirmMutation.mutate(items);
  };

  return (
    <RoleGuard allowedRole="consumer">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>Demand-Supply Matches</Text>
        </View>

        {matchQuery.isLoading ? (
          <ActivityIndicator size="large" color={colors.primary} />
        ) : !data ? (
          <Card>
            <Text style={typography.body}>Could not load matches for this demand.</Text>
          </Card>
        ) : (
          <>
            <Card elevated style={{ gap: spacing.xs, backgroundColor: colors.primaryLight, borderColor: colors.primarySoft }}>
              <View style={styles.rowBetween}>
                <Text style={typography.heading}>
                  {data.product_name} • {data.required_quantity} {data.unit}
                </Text>
                {data.max_budget ? <Badge label={`Budget ≤ ₹${data.max_budget}`} tone="amber" /> : null}
              </View>
              {data.warnings.map((w, idx) => (
                <Text key={idx} style={styles.warningText}>
                  • {w}
                </Text>
              ))}
            </Card>

            <View style={styles.modeTabs}>
              {(
                [
                  { id: "smart", label: "1. Smart Match", icon: "sparkles-outline" },
                  { id: "choose", label: "2. Choose Farmer", icon: "person-outline" },
                  { id: "custom", label: "3. Custom Mix", icon: "options-outline" },
                ] as const
              ).map((tab) => {
                const active = mode === tab.id;
                return (
                  <Pressable
                    key={tab.id}
                    onPress={() => setMode(tab.id)}
                    style={[styles.tab, active && styles.tabActive]}
                  >
                    <Ionicons
                      name={tab.icon}
                      size={16}
                      color={active ? colors.textOnPrimary : colors.text}
                      style={{ marginBottom: 2 }}
                    />
                    <Text style={[styles.tabText, active && styles.tabTextActive]}>{tab.label}</Text>
                  </Pressable>
                );
              })}
            </View>

            {errorMsg ? <Text style={styles.errorBox}>{errorMsg}</Text> : null}

            {mode === "smart" ? (
              <Card elevated style={{ gap: spacing.sm }}>
                <Text style={typography.heading}>Smart Match Recommendation</Text>
                {data.smart_match.allocations.length === 0 ? (
                  <View style={{ gap: spacing.xs }}>
                    <Text style={typography.caption}>No exact matching farmer listings found.</Text>
                    {(data.alternatives || []).length > 0 ? (
                      <View style={{ gap: spacing.xs, marginTop: spacing.xs }}>
                        <Text style={typography.subheading}>Suggested Alternatives</Text>
                        {(data.alternatives || []).map((alt) => (
                          <View key={alt.listing_id} style={styles.allocRow}>
                            <Text style={typography.subheading}>
                              {alt.product_name} — {alt.farmer_name} (₹{alt.asking_price}/{alt.unit})
                            </Text>
                            <Text style={typography.caption}>
                              {alt.quality_grade.toUpperCase()} • {alt.available_quantity} {alt.unit} • {alt.match_reason}
                            </Text>
                            <Button
                              title={`Select Alternative (${alt.suggested_quantity} ${alt.unit})`}
                              variant="outline"
                              onPress={() =>
                                confirmMutation.mutate([{ listing_id: alt.listing_id, quantity: alt.suggested_quantity }])
                              }
                            />
                          </View>
                        ))}
                      </View>
                    ) : null}
                  </View>
                ) : (
                  <>
                    {data.smart_match.allocations.map((alloc) => (
                      <View key={alloc.listing_id} style={styles.allocRow}>
                        <View style={styles.rowBetween}>
                          <Text style={typography.subheading}>
                            {alloc.farmer_name} — {alloc.quantity} {alloc.unit}
                          </Text>
                          <Badge
                            label={alloc.verification_status === "verified" ? "FarmTrust Verified" : alloc.quality_grade}
                            tone={alloc.verification_status === "verified" ? "green" : "neutral"}
                          />
                        </View>
                        <Text style={typography.caption}>
                          ₹{alloc.asking_price}/{alloc.unit} • Items: ₹{alloc.items_cost} • Est. Distance:{" "}
                          {alloc.estimated_distance_km} km • Est. Delivery: ₹{alloc.estimated_delivery_fee}
                        </Text>
                        {alloc.match_reason ? (
                          <Text style={[typography.caption, { color: colors.primaryDark }]}>
                            Why recommended: {alloc.match_reason}
                          </Text>
                        ) : null}
                      </View>
                    ))}

                    {data.smart_match.requires_split_delivery ? (
                      <Pressable onPress={() => setAcceptSplit((v) => !v)} style={styles.splitToggle}>
                        <Text style={styles.splitToggleText}>
                          {acceptSplit ? "☑" : "☐"} Accept split delivery across{" "}
                          {data.smart_match.allocations.length} farmers
                        </Text>
                      </Pressable>
                    ) : null}

                    <View style={styles.totalsBox}>
                      <Text style={typography.body}>Items Subtotal: ₹{data.smart_match.items_subtotal}</Text>
                      <Text style={typography.body}>Delivery Estimate: ₹{data.smart_match.delivery_total}</Text>
                      <Text style={[typography.title, { color: colors.primary }]}>
                        Total: ₹{data.smart_match.grand_total}
                      </Text>
                    </View>

                    <Button
                      title="Confirm Smart Match & Add to Cart"
                      icon="checkmark-circle-outline"
                      onPress={() =>
                        confirmMutation.mutate(
                          data.smart_match.allocations.map((a) => ({
                            listing_id: a.listing_id,
                            quantity: a.quantity,
                          }))
                        )
                      }
                      loading={confirmMutation.isPending}
                    />
                  </>
                )}
              </Card>
            ) : null}

            {mode === "choose" ? (
              <View style={{ gap: spacing.sm }}>
                {data.choose_farmer_options.map((opt) => (
                  <Card key={opt.listing_id} style={{ gap: spacing.xs }}>
                    <View style={styles.rowBetween}>
                      <Text style={typography.subheading}>{opt.farmer_name}</Text>
                      <Text style={styles.priceText}>
                        ₹{opt.asking_price}/{opt.unit}
                      </Text>
                    </View>
                    <Text style={typography.caption}>
                      {opt.farm_location} • Available: {opt.available_quantity} {opt.unit} •{" "}
                      {opt.quality_grade.toUpperCase()}
                    </Text>
                    <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.xs, marginVertical: 2 }}>
                      <Badge label={`${opt.estimated_distance_km} km`} tone="blue" icon="location-outline" />
                      <Badge label={`Delivery ₹${opt.estimated_delivery_fee}`} tone="amber" />
                      <Badge
                        label={opt.verification_status === "verified" ? "Verified" : opt.verification_status}
                        tone={opt.verification_status === "verified" ? "green" : "neutral"}
                      />
                    </View>
                    <Text style={typography.body}>
                      For {opt.suggested_quantity} {opt.unit}: Total ₹{opt.total_cost}
                    </Text>
                    {opt.match_reason ? (
                      <Text style={[typography.caption, { color: colors.primaryDark }]}>{opt.match_reason}</Text>
                    ) : null}
                    <Button
                      title={`Select ${opt.farmer_name} (${opt.suggested_quantity} ${opt.unit})`}
                      icon="person-add-outline"
                      onPress={() =>
                        confirmMutation.mutate([{ listing_id: opt.listing_id, quantity: opt.suggested_quantity }])
                      }
                      loading={confirmMutation.isPending}
                    />
                  </Card>
                ))}
              </View>
            ) : null}

            {mode === "custom" ? (
              <Card elevated style={{ gap: spacing.sm }}>
                <Text style={typography.heading}>Custom Multi-Farmer Combination</Text>
                {data.choose_farmer_options.map((opt) => (
                  <View key={opt.listing_id} style={styles.allocRow}>
                    <Text style={typography.subheading}>
                      {opt.farmer_name} (Max {opt.available_quantity} {opt.unit} @ ₹{opt.asking_price}/{opt.unit})
                    </Text>
                    <Input
                      label={`Quantity (${opt.unit})`}
                      value={customQuantities[opt.listing_id] || ""}
                      onChangeText={(txt) =>
                        setCustomQuantities((prev) => ({ ...prev, [opt.listing_id]: txt }))
                      }
                      keyboardType="numeric"
                      placeholder="0"
                    />
                  </View>
                ))}
                <Button
                  title="Confirm Custom Mix & Add to Cart"
                  icon="checkmark-done-outline"
                  onPress={handleConfirmCustom}
                  loading={confirmMutation.isPending}
                />
              </Card>
            ) : null}
          </>
        )}
      </ScrollView>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { padding: spacing.lg, maxWidth: 860, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  warningText: { color: colors.warning, fontSize: 13, fontWeight: "600" },
  modeTabs: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs },
  tab: {
    flexGrow: 1,
    paddingVertical: spacing.sm + 2,
    paddingHorizontal: spacing.md,
    borderRadius: radius.md,
    borderWidth: 1.5,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    alignItems: "center",
  },
  tabActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  tabText: { fontSize: 13, fontWeight: "700", color: colors.text },
  tabTextActive: { color: colors.textOnPrimary },
  allocRow: { paddingVertical: spacing.sm, borderBottomWidth: 1, borderBottomColor: colors.surfaceMuted, gap: 4 },
  splitToggle: { padding: spacing.sm, backgroundColor: colors.accentLight, borderRadius: radius.sm },
  splitToggleText: { fontSize: 13, fontWeight: "700", color: colors.text },
  totalsBox: { alignItems: "flex-end", gap: 2, paddingTop: spacing.xs },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: spacing.xs },
  priceText: { fontSize: 17, fontWeight: "800", color: colors.primary },
  errorBox: { backgroundColor: colors.dangerLight, color: colors.danger, padding: spacing.sm, borderRadius: radius.sm },
});
