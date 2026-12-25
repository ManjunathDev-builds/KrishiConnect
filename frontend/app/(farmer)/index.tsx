import { Ionicons } from "@expo/vector-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React from "react";
import { useTranslation } from "react-i18next";
import { ActivityIndicator, Image, StyleSheet, Text, View } from "react-native";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { RoleDashboardShell } from "@/components/ui/RoleDashboardShell";
import { apiRequest, resolveMediaUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, spacing, typography } from "@/theme/tokens";

interface FarmerListing {
  id: string;
  product_name: string;
  category_name: string | null;
  photo_urls: string[];
  available_quantity: number;
  unit: string;
  asking_price: number;
  quality_grade: string;
  farm_location: string;
  verification_status: string;
  listing_status: string;
}

export default function FarmerDashboard() {
  const { t } = useTranslation();
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const listingsQuery = useQuery({
    queryKey: ["farmer", "listings"],
    queryFn: () => apiRequest<FarmerListing[]>("/farmer/listings", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const updateQtyMutation = useMutation({
    mutationFn: ({ id, available_quantity }: { id: string; available_quantity: number }) =>
      apiRequest(`/farmer/listings/${id}`, {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify({ available_quantity: Math.max(0, available_quantity) }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["farmer", "listings"] }),
  });

  const toggleStatusMutation = useMutation({
    mutationFn: ({ id, listing_status }: { id: string; listing_status: string }) =>
      apiRequest(`/farmer/listings/${id}`, {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify({ listing_status }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["farmer", "listings"] }),
  });

  const farmTrustMutation = useMutation({
    mutationFn: (listing_id: string) =>
      apiRequest("/farmtrust/requests", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ listing_id }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["farmer", "listings"] }),
  });

  const listings = listingsQuery.data || [];
  const activeCount = listings.filter((l) => l.listing_status === "active").length;
  const verifiedCount = listings.filter((l) => l.verification_status === "verified").length;

  return (
    <RoleGuard allowedRole="farmer">
      <RoleDashboardShell
        title={t("dashboard.farmerTitle")}
        roleLabel={t("roles.farmer")}
        subtitle="Manage your harvests, inventory stock, incoming suborders, FarmTrust lot verification, and AI Crop Doctor."
      >
        <View style={styles.actionsRow}>
          <Button
            title="Add Product Listing"
            icon="add-circle-outline"
            onPress={() => router.push("/(farmer)/listings/new")}
          />
          <Button
            title="Incoming Orders"
            icon="receipt-outline"
            variant="secondary"
            onPress={() => router.push("/(farmer)/orders")}
          />
          <Button
            title="AI Crop Doctor"
            icon="medkit-outline"
            variant="secondary"
            onPress={() => router.push("/(farmer)/crop-doctor")}
          />
          <Button
            title="Analytics & Reports"
            icon="bar-chart-outline"
            variant="outline"
            onPress={() => router.push("/analytics")}
          />
          <Button
            title="Farm Profile"
            icon="person-outline"
            variant="outline"
            onPress={() => router.push("/(farmer)/profile")}
          />
        </View>

        <View style={styles.statsRow}>
          <Card style={styles.statCard}>
            <Ionicons name="cube-outline" size={22} color={colors.primary} />
            <Text style={styles.statNum}>{listings.length}</Text>
            <Text style={typography.caption}>Total Listings</Text>
          </Card>
          <Card style={styles.statCard}>
            <Ionicons name="checkmark-circle-outline" size={22} color={colors.primaryFresh} />
            <Text style={styles.statNum}>{activeCount}</Text>
            <Text style={typography.caption}>Active Stock</Text>
          </Card>
          <Card style={styles.statCard}>
            <Ionicons name="shield-checkmark-outline" size={22} color={colors.accent} />
            <Text style={styles.statNum}>{verifiedCount}</Text>
            <Text style={typography.caption}>FarmTrust Verified</Text>
          </Card>
        </View>

        <Card elevated style={{ gap: spacing.md }}>
          <Text style={typography.heading}>My Product Inventory</Text>
          {listingsQuery.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : listings.length === 0 ? (
            <EmptyState
              icon="leaf-outline"
              title="No products listed yet"
              subtitle="Add your first harvest with photos, quality grade, and asking price to start receiving orders."
              action={
                <Button
                  title="Add Product Listing"
                  icon="add-circle-outline"
                  onPress={() => router.push("/(farmer)/listings/new")}
                />
              }
            />
          ) : (
            listings.map((item) => (
              <View key={item.id} style={styles.listingRow}>
                {item.photo_urls?.length > 0 ? (
                  <Image
                    source={{ uri: resolveMediaUrl(item.photo_urls[0]) }}
                    style={{ width: 68, height: 68, borderRadius: radius.md }}
                  />
                ) : (
                  <View style={styles.thumbPlaceholder}>
                    <Ionicons name="leaf-outline" size={24} color={colors.primary} />
                  </View>
                )}

                <View style={styles.listingInfo}>
                  <Text style={typography.subheading}>
                    {item.product_name} {item.category_name ? `(${item.category_name})` : ""}
                  </Text>
                  <Text style={typography.caption}>
                    ₹{item.asking_price}/{item.unit} • Available: {item.available_quantity} {item.unit} •{" "}
                    {item.quality_grade.toUpperCase()}
                  </Text>
                  <View style={styles.badges}>
                    <Badge
                      label={item.listing_status}
                      tone={item.listing_status === "active" ? "green" : "amber"}
                    />
                    <Badge
                      label={`FarmTrust: ${item.verification_status.replace("_", " ")}`}
                      tone={item.verification_status === "verified" ? "green" : "neutral"}
                    />
                  </View>
                </View>

                <View style={styles.listingActions}>
                  <Button
                    title="+10"
                    variant="secondary"
                    onPress={() =>
                      updateQtyMutation.mutate({
                        id: item.id,
                        available_quantity: item.available_quantity + 10,
                      })
                    }
                  />
                  <Button
                    title="-10"
                    variant="outline"
                    onPress={() =>
                      updateQtyMutation.mutate({
                        id: item.id,
                        available_quantity: Math.max(0, item.available_quantity - 10),
                      })
                    }
                  />
                  <Button
                    title={item.listing_status === "paused" ? "Resume" : "Pause"}
                    variant="outline"
                    onPress={() =>
                      toggleStatusMutation.mutate({
                        id: item.id,
                        listing_status: item.listing_status === "paused" ? "active" : "paused",
                      })
                    }
                  />
                  {item.verification_status === "not_verified" ? (
                    <Button
                      title="Verify Lot"
                      icon="shield-checkmark-outline"
                      variant="secondary"
                      onPress={() => farmTrustMutation.mutate(item.id)}
                    />
                  ) : null}
                </View>
              </View>
            ))
          )}
        </Card>
      </RoleDashboardShell>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  actionsRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs + 2 },
  statsRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  statCard: { flexGrow: 1, flexBasis: 160, alignItems: "center", gap: 4 },
  statNum: { fontSize: 26, fontWeight: "800", color: colors.primary },
  thumbPlaceholder: {
    width: 68,
    height: 68,
    borderRadius: radius.md,
    backgroundColor: colors.primaryLight,
    alignItems: "center",
    justifyContent: "center",
  },
  listingRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: colors.surfaceMuted,
    gap: spacing.sm,
  },
  listingInfo: { flex: 1, minWidth: 220, gap: 4 },
  badges: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs, marginTop: 4 },
  listingActions: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs },
});
