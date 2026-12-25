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
  pickup_location: string;
  items_subtotal: number;
  delivery_fee: number;
  suborder_total: number;
  delivery_mode: string;
  commission_rate: number;
  commission_amount: number;
  farmer_payable_amount: number;
  refunded_amount: number;
  status: string;
  items: OrderItemOut[];
}

export default function FarmerOrdersScreen() {
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const ordersQuery = useQuery({
    queryKey: ["farmer", "suborders"],
    queryFn: () => apiRequest<FarmerSuborderOut[]>("/orders/farmer/suborders", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const respondMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "accept" | "reject" }) =>
      apiRequest(`/orders/farmer/suborders/${id}/respond`, {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ action }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["farmer", "suborders"] });
      queryClient.invalidateQueries({ queryKey: ["farmer", "listings"] });
    },
  });

  const stageMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/orders/farmer/suborders/${id}/stage`, {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify({ status: "preparing_for_pickup" }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["farmer", "suborders"] }),
  });

  return (
    <RoleGuard allowedRole="farmer">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>Incoming Farmer Orders</Text>
        </View>

        {ordersQuery.isLoading ? (
          <ActivityIndicator color={colors.primary} />
        ) : (ordersQuery.data || []).length === 0 ? (
          <Card style={styles.emptyState}>
            <Text style={typography.body}>No incoming orders yet.</Text>
          </Card>
        ) : (
          (ordersQuery.data || []).map((sub) => (
            <Card key={sub.id} style={{ gap: spacing.sm }}>
              <View style={styles.rowBetween}>
                <Text style={typography.heading}>{sub.suborder_number}</Text>
                <Text style={styles.badge}>{sub.status}</Text>
              </View>
              <Text style={typography.caption}>Pickup: {sub.pickup_location}</Text>

              {sub.items.map((item) => (
                <Text key={item.id} style={typography.body}>
                  • {item.product_name}: {item.quantity} {item.unit} @ ₹{item.unit_price} = ₹{item.line_total}
                </Text>
              ))}

              <Text style={[typography.subheading, { color: colors.primary }]}>
                Gross Produce Subtotal: ₹{sub.items_subtotal.toFixed(2)}
              </Text>
              <Text style={typography.caption}>
                Platform Commission ({(sub.commission_rate * 100).toFixed(1)}%):{" "}
                {sub.status === "delivered"
                  ? `-₹${sub.commission_amount.toFixed(2)}`
                  : `Est. -₹${(sub.items_subtotal * sub.commission_rate).toFixed(2)} (on delivery)`}
              </Text>
              <Text style={[typography.subheading, { color: colors.success }]}>
                Net Farmer Payable:{" "}
                {sub.status === "delivered"
                  ? `₹${sub.farmer_payable_amount.toFixed(2)}`
                  : `Est. ₹${(sub.items_subtotal * (1 - sub.commission_rate)).toFixed(2)}`}
              </Text>
              {sub.refunded_amount > 0 ? (
                <Text style={[typography.caption, { color: colors.danger }]}>
                  Refunded: ₹{sub.refunded_amount.toFixed(2)}
                </Text>
              ) : null}

              {sub.status === "awaiting_farmer_acceptance" ? (
                <View style={styles.actionsRow}>
                  <Button
                    title="Accept Order"
                    onPress={() => respondMutation.mutate({ id: sub.id, action: "accept" })}
                    loading={respondMutation.isPending}
                  />
                  <Button
                    title="Reject"
                    variant="danger"
                    onPress={() => respondMutation.mutate({ id: sub.id, action: "reject" })}
                    loading={respondMutation.isPending}
                  />
                </View>
              ) : null}

              {sub.status === "farmer_accepted" ? (
                <Button
                  title="Mark Preparing for Pickup"
                  variant="secondary"
                  onPress={() => stageMutation.mutate(sub.id)}
                  loading={stageMutation.isPending}
                />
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
  container: { padding: spacing.lg, maxWidth: 820, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  emptyState: { paddingVertical: spacing.xl, alignItems: "center" },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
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
  actionsRow: { flexDirection: "row", gap: spacing.sm },
});
