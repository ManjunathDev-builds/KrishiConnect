import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, spacing, typography } from "@/theme/tokens";

interface OrderItemOut {
  id: string;
  product_name: string;
  unit: string;
  quantity: number;
  unit_price: number;
  line_total: number;
}

interface FarmerSuborderOut {
  id: string;
  suborder_number: string;
  farmer_id: string;
  pickup_location: string;
  items_subtotal: number;
  delivery_fee: number;
  suborder_total: number;
  status: string;
  rejection_reason: string | null;
  items: OrderItemOut[];
}

interface ParentOrderOut {
  id: string;
  order_number: string;
  delivery_address: string;
  items_subtotal: number;
  delivery_total: number;
  premium_discount: number;
  grand_total: number;
  status: string;
  payment_status: string;
  suborders: FarmerSuborderOut[];
}

export function OrderListView({ title }: { title: string }) {
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const [activeReviewKey, setActiveReviewKey] = useState<string | null>(null);
  const [rating, setRating] = useState<number>(5);
  const [comment, setComment] = useState<string>("");
  const [ratedKeys, setRatedKeys] = useState<Record<string, boolean>>({});
  const [reviewError, setReviewError] = useState<string | null>(null);

  const ordersQuery = useQuery({
    queryKey: ["buyer", "orders"],
    queryFn: () => apiRequest<ParentOrderOut[]>("/orders", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const cancelMutation = useMutation({
    mutationFn: (orderId: string) =>
      apiRequest(`/orders/${orderId}/cancel`, { method: "POST", token: accessToken }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["buyer", "orders"] }),
  });

  const reviewMutation = useMutation({
    mutationFn: (payload: { order_id: string; target_user_id: string; rating: number; comment?: string }) =>
      apiRequest("/reviews", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify(payload),
      }),
    onSuccess: (_, vars) => {
      const key = `${vars.order_id}:${vars.target_user_id}`;
      setRatedKeys((prev) => ({ ...prev, [key]: true }));
      setActiveReviewKey(null);
      setComment("");
      setRating(5);
      setReviewError(null);
    },
    onError: (err, vars) => {
      if (err instanceof ApiError && err.status === 409) {
        setRatedKeys((prev) => ({ ...prev, [`${vars.order_id}:${vars.target_user_id}`]: true }));
        setActiveReviewKey(null);
      } else {
        setReviewError(err instanceof ApiError ? err.message : "Could not submit review.");
      }
    },
  });

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
      <View style={styles.topBar}>
        <Button title="← Back" variant="outline" onPress={() => router.back()} />
        <Text style={typography.title}>{title}</Text>
      </View>

      {ordersQuery.isLoading ? (
        <ActivityIndicator color={colors.primary} />
      ) : (ordersQuery.data || []).length === 0 ? (
        <Card style={styles.emptyState}>
          <Text style={typography.body}>No orders placed yet.</Text>
        </Card>
      ) : (
        (ordersQuery.data || []).map((order) => (
          <Card key={order.id} style={{ gap: spacing.sm }}>
            <View style={styles.rowBetween}>
              <Text style={typography.heading}>{order.order_number}</Text>
              <Text style={styles.badge}>{order.status}</Text>
            </View>
            <Text style={typography.caption}>
              Delivery: {order.delivery_address} • Payment: {order.payment_status}
            </Text>

            {order.suborders.map((sub) => {
              const reviewKey = `${order.id}:${sub.farmer_id}`;
              const isReviewOpen = activeReviewKey === reviewKey;
              const isRated = ratedKeys[reviewKey];

              return (
                <View key={sub.id} style={styles.subCard}>
                  <View style={styles.rowBetween}>
                    <Text style={typography.subheading}>{sub.suborder_number}</Text>
                    <Text style={styles.subBadge}>{sub.status}</Text>
                  </View>
                  {sub.items.map((item) => (
                    <Text key={item.id} style={typography.caption}>
                      • {item.product_name}: {item.quantity} {item.unit} × ₹{item.unit_price} = ₹{item.line_total}
                    </Text>
                  ))}
                  {sub.rejection_reason ? (
                    <Text style={{ color: colors.danger, fontSize: 12 }}>Reason: {sub.rejection_reason}</Text>
                  ) : null}
                  <Text style={typography.caption}>
                    Subtotal: ₹{sub.items_subtotal} + Delivery: ₹{sub.delivery_fee} = ₹{sub.suborder_total}
                  </Text>

                  {sub.status === "delivered" ? (
                    isRated ? (
                      <Text style={{ color: colors.success, fontSize: 12, fontWeight: "700" }}>
                        ✓ Review submitted
                      </Text>
                    ) : isReviewOpen ? (
                      <View style={styles.reviewBox}>
                        {reviewError ? <Text style={{ color: colors.danger, fontSize: 12 }}>{reviewError}</Text> : null}
                        <Text style={typography.caption}>Select Rating (1–5):</Text>
                        <View style={styles.starRow}>
                          {[1, 2, 3, 4, 5].map((star) => (
                            <Pressable
                              key={star}
                              onPress={() => setRating(star)}
                              style={[styles.starPill, rating === star && styles.starPillActive]}
                            >
                              <Text style={[styles.starText, rating === star && styles.starTextActive]}>
                                {star}★
                              </Text>
                            </Pressable>
                          ))}
                        </View>
                        <Input
                          label="Written Review (optional)"
                          value={comment}
                          onChangeText={setComment}
                          placeholder="Share feedback on produce quality and timeliness"
                        />
                        <View style={{ flexDirection: "row", gap: spacing.xs }}>
                          <Button
                            title="Submit Review"
                            onPress={() =>
                              reviewMutation.mutate({
                                order_id: order.id,
                                target_user_id: sub.farmer_id,
                                rating,
                                comment: comment.trim() || undefined,
                              })
                            }
                            loading={reviewMutation.isPending}
                          />
                          <Button title="Cancel" variant="outline" onPress={() => setActiveReviewKey(null)} />
                        </View>
                      </View>
                    ) : (
                      <Button
                        title="Rate Farmer"
                        variant="secondary"
                        onPress={() => {
                          setReviewError(null);
                          setActiveReviewKey(reviewKey);
                        }}
                      />
                    )
                  ) : null}
                </View>
              );
            })}

            <View style={styles.rowBetween}>
              <View>
                {order.premium_discount > 0 ? (
                  <Text style={{ color: colors.success, fontSize: 12, fontWeight: "600" }}>
                    Premium Discount Applied: -₹{order.premium_discount}
                  </Text>
                ) : null}
                <Text style={[typography.heading, { color: colors.primary }]}>
                  Grand Total: ₹{order.grand_total}
                </Text>
              </View>
              {order.status === "placed" || order.status === "accepted" || order.status === "partially_accepted" ? (
                <Button
                  title="Cancel Order"
                  variant="danger"
                  onPress={() => cancelMutation.mutate(order.id)}
                  loading={cancelMutation.isPending}
                />
              ) : null}
            </View>
          </Card>
        ))
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { padding: spacing.lg, maxWidth: 840, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  emptyState: { paddingVertical: spacing.xl, alignItems: "center" },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: spacing.sm },
  badge: {
    fontSize: 12,
    fontWeight: "700",
    color: colors.primaryDark,
    backgroundColor: colors.primaryLight,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: radius.full,
    textTransform: "uppercase",
  },
  subCard: { backgroundColor: colors.surfaceMuted, padding: spacing.sm, borderRadius: radius.sm, gap: 4 },
  subBadge: { fontSize: 11, fontWeight: "700", color: colors.textSecondary, textTransform: "uppercase" },
  reviewBox: { marginTop: spacing.xs, padding: spacing.sm, backgroundColor: colors.surface, borderRadius: radius.sm, gap: spacing.xs },
  starRow: { flexDirection: "row", gap: spacing.xs },
  starPill: {
    paddingHorizontal: spacing.sm + 2,
    paddingVertical: 6,
    borderRadius: radius.full,
    borderWidth: 1,
    borderColor: colors.border,
  },
  starPillActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  starText: { fontSize: 13, fontWeight: "700", color: colors.text },
  starTextActive: { color: colors.textOnPrimary },
});
