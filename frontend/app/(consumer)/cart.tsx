import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, spacing, typography } from "@/theme/tokens";

interface CartItemOut {
  id: string;
  listing_id: string;
  product_name: string;
  unit: string;
  asking_price: number;
  quantity: number;
  available_quantity: number;
  line_total: number;
}

interface FarmerCartGroup {
  farmer_id: string;
  farmer_name: string;
  pickup_location: string;
  items: CartItemOut[];
  items_subtotal: number;
  estimated_delivery_fee: number;
  group_total: number;
}

interface DeliveryOptionQuote {
  mode: string;
  label: string;
  estimated_distance_km: number;
  estimated_cost: number;
  coordination_fee: number;
  is_available: boolean;
  availability_note: string;
  is_recommended: boolean;
  is_estimate: boolean;
}

interface CartSummary {
  groups: FarmerCartGroup[];
  total_items: number;
  items_subtotal: number;
  estimated_delivery_total: number;
  premium_discount: number;
  grand_total: number;
}

export default function ConsumerCartScreen() {
  const { accessToken, user } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const [deliveryAddress, setDeliveryAddress] = useState(user?.district || "Bengaluru");
  const [deliveryMode, setDeliveryMode] = useState("direct");
  const [acceptSplit, setAcceptSplit] = useState(true);
  const [checkoutError, setCheckoutError] = useState<string | null>(null);
  const [checkoutIdemKey, setCheckoutIdemKey] = useState(() => `chk-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`);

  const cartQuery = useQuery({
    queryKey: ["consumer", "cart"],
    queryFn: () => apiRequest<CartSummary>("/consumer/cart", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const firstPickup = cartQuery.data?.groups?.[0]?.pickup_location || "Mandya";
  const totalQtyKg = Math.max(
    1,
    (cartQuery.data?.groups || []).reduce(
      (sum, g) => sum + g.items.reduce((s, i) => s + i.quantity, 0),
      0
    )
  );

  const deliveryQuotesQuery = useQuery({
    queryKey: ["logistics", "quote-delivery", firstPickup, deliveryAddress, totalQtyKg],
    queryFn: () =>
      apiRequest<DeliveryOptionQuote[]>("/logistics/quote-delivery", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          pickup_location: firstPickup,
          dropoff_location: deliveryAddress || "Bengaluru",
          quantity_kg: totalQtyKg,
          urgency: "standard",
        }),
      }),
    enabled: Boolean(accessToken && (cartQuery.data?.groups?.length || 0) > 0 && deliveryAddress.trim().length >= 2),
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, quantity }: { id: string; quantity: number }) =>
      apiRequest<CartSummary>(`/consumer/cart/${id}`, {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify({ quantity }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["consumer", "cart"] }),
  });

  const removeMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest<CartSummary>(`/consumer/cart/${id}`, { method: "DELETE", token: accessToken }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["consumer", "cart"] }),
  });

  const checkoutMutation = useMutation({
    mutationFn: () =>
      apiRequest("/orders/checkout", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          delivery_address: deliveryAddress,
          urgency: "standard",
          delivery_mode: deliveryMode,
          accept_split_delivery: acceptSplit,
          idempotency_key: checkoutIdemKey,
        }),
      }),
    onSuccess: () => {
      setCheckoutIdemKey(`chk-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`);
      queryClient.invalidateQueries({ queryKey: ["consumer", "cart"] });
      queryClient.invalidateQueries({ queryKey: ["consumer", "orders"] });
      router.replace("/(consumer)/orders");
    },
    onError: (err) => setCheckoutError(err instanceof ApiError ? err.message : "Checkout failed."),
  });

  const cart = cartQuery.data;
  const quotes = deliveryQuotesQuery.data || [];
  const selectedQuote = quotes.find((q) => q.mode === deliveryMode);
  const coordinationFee = selectedQuote?.coordination_fee || 0;

  return (
    <RoleGuard allowedRole="consumer">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>Multi-Farmer Cart</Text>
        </View>

        {cartQuery.isLoading ? (
          <ActivityIndicator color={colors.primary} />
        ) : !cart || cart.groups.length === 0 ? (
          <Card style={styles.emptyState}>
            <Text style={typography.body}>Your cart is empty.</Text>
            <Text style={typography.caption}>Browse fresh produce from Karnataka farmers to add items.</Text>
          </Card>
        ) : (
          <>
            {cart.groups.map((group) => (
              <Card key={group.farmer_id} style={{ gap: spacing.sm }}>
                <View style={styles.groupHeader}>
                  <Text style={typography.heading}>Farmer: {group.farmer_name}</Text>
                  <Text style={typography.caption}>Pickup: {group.pickup_location}</Text>
                </View>

                {group.items.map((item) => (
                  <View key={item.id} style={styles.itemRow}>
                    <View style={{ flex: 1 }}>
                      <Text style={typography.subheading}>{item.product_name}</Text>
                      <Text style={typography.caption}>
                        ₹{item.asking_price}/{item.unit} × {item.quantity} = ₹{item.line_total}
                      </Text>
                    </View>
                    <View style={styles.qtyActions}>
                      <Button
                        title="-"
                        variant="outline"
                        onPress={() =>
                          item.quantity > 1
                            ? updateMutation.mutate({ id: item.id, quantity: item.quantity - 1 })
                            : removeMutation.mutate(item.id)
                        }
                      />
                      <Button
                        title="+"
                        variant="secondary"
                        onPress={() =>
                          updateMutation.mutate({
                            id: item.id,
                            quantity: Math.min(item.available_quantity, item.quantity + 1),
                          })
                        }
                      />
                      <Button title="Remove" variant="danger" onPress={() => removeMutation.mutate(item.id)} />
                    </View>
                  </View>
                ))}

                <View style={styles.groupTotals}>
                  <Text style={typography.caption}>Items Subtotal: ₹{group.items_subtotal}</Text>
                  <Text style={typography.caption}>Est. Delivery: ₹{group.estimated_delivery_fee}</Text>
                  <Text style={typography.subheading}>Farmer Group Total: ₹{group.group_total}</Text>
                </View>
              </Card>
            ))}

            <Card style={styles.summaryCard}>
              <Text style={typography.heading}>Checkout & Order Splitting</Text>
              {checkoutError ? <Text style={styles.errorBox}>{checkoutError}</Text> : null}

              <Input
                label="Delivery Address"
                value={deliveryAddress}
                onChangeText={setDeliveryAddress}
                placeholder="12 MG Road, Bengaluru"
              />

              {quotes.length > 0 ? (
                <View style={{ gap: spacing.xs, marginVertical: spacing.xs }}>
                  <Text style={typography.subheading}>Hybrid Delivery Method (Customer Approval Required)</Text>
                  {quotes.map((q) => {
                    const selected = q.mode === deliveryMode;
                    return (
                      <Pressable
                        key={q.mode}
                        disabled={!q.is_available}
                        onPress={() => setDeliveryMode(q.mode)}
                        style={{
                          padding: spacing.sm,
                          borderRadius: radius.md,
                          borderWidth: 1,
                          borderColor: selected ? colors.primary : colors.border,
                          backgroundColor: selected ? colors.primaryLight : colors.surface,
                          opacity: q.is_available ? 1 : 0.55,
                        }}
                      >
                        <Text style={{ fontWeight: "700", color: colors.text }}>
                          {selected ? "● " : "○ "}
                          {q.label} — Est. ₹{q.estimated_cost} ({q.estimated_distance_km} km road est.)
                        </Text>
                        <Text style={typography.caption}>
                          {q.availability_note}
                          {q.coordination_fee > 0 ? ` • Coordination Fee: ₹${q.coordination_fee}` : ""}
                        </Text>
                      </Pressable>
                    );
                  })}
                </View>
              ) : null}

              {cart.groups.length > 1 ? (
                <Pressable onPress={() => setAcceptSplit((v) => !v)} style={styles.splitToggle}>
                  <Text style={{ fontWeight: "600", fontSize: 13 }}>
                    {acceptSplit ? "☑" : "☐"} Accept split order across {cart.groups.length} farmers
                  </Text>
                </Pressable>
              ) : null}

              <Text style={typography.body}>Items Subtotal: ₹{cart.items_subtotal}</Text>
              <Text style={typography.body}>
                Estimated Delivery ({selectedQuote ? selectedQuote.label : "Direct"}): ₹
                {selectedQuote ? selectedQuote.estimated_cost : cart.estimated_delivery_total}
              </Text>
              {coordinationFee > 0 ? (
                <Text style={typography.body}>Logistics Coordination Fee: ₹{coordinationFee}</Text>
              ) : null}
              {cart.premium_discount > 0 ? (
                <Text style={{ color: colors.success, fontWeight: "700", fontSize: 15 }}>
                  Consumer Premium Delivery Discount: -₹{cart.premium_discount}
                </Text>
              ) : null}
              <Text style={[typography.title, { color: colors.primary }]}>
                Grand Total: ₹
                {(
                  cart.items_subtotal +
                  (selectedQuote ? selectedQuote.estimated_cost : cart.estimated_delivery_total) +
                  coordinationFee -
                  cart.premium_discount
                ).toFixed(2)}
              </Text>

              <Button
                title="Place Order (Sandbox)"
                onPress={() => checkoutMutation.mutate()}
                loading={checkoutMutation.isPending}
              />
            </Card>
          </>
        )}
      </ScrollView>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { padding: spacing.lg, maxWidth: 820, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  emptyState: { paddingVertical: spacing.xl, alignItems: "center", gap: spacing.xs },
  groupHeader: { borderBottomWidth: 1, borderBottomColor: colors.surfaceMuted, paddingBottom: spacing.xs },
  itemRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: spacing.xs,
    gap: spacing.sm,
  },
  qtyActions: { flexDirection: "row", gap: spacing.xs },
  groupTotals: {
    borderTopWidth: 1,
    borderTopColor: colors.surfaceMuted,
    paddingTop: spacing.sm,
    alignItems: "flex-end",
    gap: 2,
  },
  summaryCard: { backgroundColor: colors.primaryLight, borderColor: colors.primary, gap: spacing.xs },
  splitToggle: { padding: spacing.sm, backgroundColor: colors.accentLight, borderRadius: radius.sm },
  errorBox: { backgroundColor: colors.dangerLight, color: colors.danger, padding: spacing.sm, borderRadius: 8 },
});
