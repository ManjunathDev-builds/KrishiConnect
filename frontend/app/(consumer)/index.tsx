import { Ionicons } from "@expo/vector-icons";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { useTranslation } from "react-i18next";
import { ActivityIndicator, Image, Pressable, StyleSheet, Text, View } from "react-native";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Input } from "@/components/ui/Input";
import { RoleDashboardShell } from "@/components/ui/RoleDashboardShell";
import { apiRequest, ApiError, LanguageCode, resolveMediaUrl } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cacheMarketplaceListings, loadCachedMarketplaceListings } from "@/lib/offline";
import { startVoiceRecognition } from "@/lib/voice";
import { colors, radius, spacing, typography } from "@/theme/tokens";

interface Category {
  id: string;
  slug: string;
  name_en: string;
}

interface MarketplaceListing {
  id: string;
  farmer_name: string;
  farmer_district: string | null;
  category_name: string | null;
  product_name: string;
  description: string | null;
  photo_urls: string[];
  available_quantity: number;
  unit: string;
  asking_price: number;
  quality_grade: string;
  farm_location: string;
  verification_status: string;
}

interface CartSummary {
  total_items: number;
  grand_total: number;
}

export default function ConsumerDashboard() {
  const { t, i18n } = useTranslation();
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const [search, setSearch] = useState("");
  const [locationFilter, setLocationFilter] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<string>("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const categoriesQuery = useQuery({
    queryKey: ["categories"],
    queryFn: () => apiRequest<Category[]>("/categories"),
  });

  const listingsQuery = useQuery({
    queryKey: ["marketplace", search, locationFilter, selectedCategory],
    queryFn: async () => {
      const params = new URLSearchParams();
      if (search.trim()) params.set("q", search.trim());
      if (locationFilter.trim()) params.set("location", locationFilter.trim());
      if (selectedCategory) params.set("category_id", selectedCategory);
      const qs = params.toString();
      try {
        const res = await apiRequest<MarketplaceListing[]>(`/marketplace/listings${qs ? `?${qs}` : ""}`);
        if (!qs) {
          await cacheMarketplaceListings(res);
        }
        return res;
      } catch (err) {
        const cached = await loadCachedMarketplaceListings<MarketplaceListing>();
        if (cached.listings.length > 0) {
          setFeedback("Showing cached marketplace listings (offline / slow network).");
          return cached.listings;
        }
        throw err;
      }
    },
  });

  const cartQuery = useQuery({
    queryKey: ["consumer", "cart"],
    queryFn: () => apiRequest<CartSummary>("/consumer/cart", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const addToCartMutation = useMutation({
    mutationFn: (listing_id: string) =>
      apiRequest<CartSummary>("/consumer/cart", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ listing_id, quantity: 1 }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["consumer", "cart"] });
      setFeedback("Added 1 unit to your multi-farmer cart.");
    },
    onError: (err) => {
      setFeedback(err instanceof ApiError ? err.message : "Could not add to cart.");
    },
  });

  const listings = listingsQuery.data || [];

  return (
    <RoleGuard allowedRole="consumer">
      <RoleDashboardShell
        title={t("dashboard.consumerTitle")}
        roleLabel={t("roles.consumer")}
        subtitle="Browse fresh Karnataka harvests, post demand for Smart Match, and control every farmer selection."
      >
        <View style={styles.actionsRow}>
          <Button
            title="Post Demand & Match"
            icon="sparkles-outline"
            onPress={() => router.push("/(consumer)/demand")}
          />
          <Button
            title={`Cart (${cartQuery.data?.total_items ?? 0})`}
            icon="cart-outline"
            variant="secondary"
            onPress={() => router.push("/(consumer)/cart")}
          />
          <Button
            title="My Orders"
            icon="receipt-outline"
            variant="outline"
            onPress={() => router.push("/(consumer)/orders")}
          />
          <Button
            title="Premium"
            icon="star-outline"
            variant="outline"
            onPress={() => router.push("/(consumer)/premium")}
          />
          <Button
            title="Analytics"
            icon="bar-chart-outline"
            variant="outline"
            onPress={() => router.push("/analytics")}
          />
          <Button
            title="Profile"
            icon="person-outline"
            variant="outline"
            onPress={() => router.push("/(consumer)/profile")}
          />
        </View>

        {feedback ? (
          <Card style={styles.feedbackCard}>
            <Text style={{ color: colors.primaryDark, fontWeight: "700" }}>{feedback}</Text>
          </Card>
        ) : null}

        <Card elevated style={{ gap: spacing.xs }}>
          <View style={styles.filterRow}>
            <View style={{ flex: 2, minWidth: 200 }}>
              <Input
                label="Search Fresh Produce"
                value={search}
                onChangeText={setSearch}
                placeholder="Tomatoes, Ragi, Mangoes..."
              />
              <Button
                title="🎤 Voice Search"
                variant="outline"
                onPress={() =>
                  startVoiceRecognition(
                    ((i18n.language as LanguageCode) || "en"),
                    (text) => setSearch(text),
                    (msg) => setFeedback(msg)
                  )
                }
              />
            </View>
            <View style={{ flex: 1, minWidth: 160 }}>
              <Input
                label="District / Location"
                value={locationFilter}
                onChangeText={setLocationFilter}
                placeholder="Mandya, Mysuru..."
              />
            </View>
          </View>

          <View style={styles.pillRow}>
            <Pressable
              onPress={() => setSelectedCategory("")}
              style={[styles.pill, selectedCategory === "" && styles.pillActive]}
            >
              <Text style={[styles.pillText, selectedCategory === "" && styles.pillTextActive]}>All</Text>
            </Pressable>
            {(categoriesQuery.data || []).map((cat) => {
              const active = selectedCategory === cat.id;
              return (
                <Pressable
                  key={cat.id}
                  onPress={() => setSelectedCategory(cat.id)}
                  style={[styles.pill, active && styles.pillActive]}
                >
                  <Text style={[styles.pillText, active && styles.pillTextActive]}>{cat.name_en}</Text>
                </Pressable>
              );
            })}
          </View>
        </Card>

        {listingsQuery.isLoading ? (
          <ActivityIndicator size="large" color={colors.primary} style={{ marginVertical: spacing.lg }} />
        ) : listings.length === 0 ? (
          <Card>
            <EmptyState
              icon="basket-outline"
              title="No matching produce right now"
              subtitle="Try clearing your filters or post a product demand to let KrishiConnect match you with farmers."
              action={
                <Button title="Post a Demand" onPress={() => router.push("/(consumer)/demand")} />
              }
            />
          </Card>
        ) : (
          <View style={styles.grid}>
            {listings.map((item) => {
              const isVerified = item.verification_status === "verified";
              return (
                <Card key={item.id} style={styles.productCard}>
                  {item.photo_urls?.length > 0 ? (
                    <Image
                      source={{ uri: resolveMediaUrl(item.photo_urls[0]) }}
                      style={styles.productImage}
                      resizeMode="cover"
                    />
                  ) : (
                    <View style={styles.imagePlaceholder}>
                      <Ionicons name="leaf-outline" size={32} color={colors.primary} />
                      <Text style={styles.placeholderLabel}>{item.category_name || "Fresh Produce"}</Text>
                    </View>
                  )}

                  <View style={styles.cardTop}>
                    <Text style={[typography.subheading, { flex: 1 }]}>{item.product_name}</Text>
                    <Text style={styles.priceText}>
                      ₹{item.asking_price}/{item.unit}
                    </Text>
                  </View>

                  <Text style={typography.caption}>
                    Farmer: {item.farmer_name} • {item.farm_location}
                  </Text>
                  <Text style={typography.caption}>
                    Stock: {item.available_quantity} {item.unit} • Grade: {item.quality_grade.toUpperCase()}
                  </Text>

                  <View style={{ marginVertical: 4 }}>
                    <Badge
                      label={isVerified ? "FarmTrust Verified" : `FarmTrust: ${item.verification_status.replace("_", " ")}`}
                      tone={isVerified ? "green" : "neutral"}
                      icon={isVerified ? "shield-checkmark" : "shield-outline"}
                    />
                  </View>

                  <Button
                    title="Add to Cart"
                    icon="add-circle-outline"
                    onPress={() => addToCartMutation.mutate(item.id)}
                    loading={addToCartMutation.isPending}
                  />
                </Card>
              );
            })}
          </View>
        )}
      </RoleDashboardShell>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  actionsRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs + 2 },
  feedbackCard: { backgroundColor: colors.primaryLight, borderColor: colors.primary },
  filterRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  pillRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs },
  pill: {
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 4,
    borderRadius: radius.full,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surfaceMuted,
  },
  pillActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  pillText: { fontSize: 12, fontWeight: "700", color: colors.text },
  pillTextActive: { color: colors.textOnPrimary },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: spacing.md },
  productCard: { flexGrow: 1, flexBasis: 280, maxWidth: 370, gap: spacing.xs },
  productImage: { width: "100%", height: 150, borderRadius: radius.md, marginBottom: 4 },
  imagePlaceholder: {
    width: "100%",
    height: 120,
    borderRadius: radius.md,
    backgroundColor: colors.primaryLight,
    alignItems: "center",
    justifyContent: "center",
    gap: 4,
    marginBottom: 4,
  },
  placeholderLabel: { fontSize: 12, fontWeight: "600", color: colors.primaryDark },
  cardTop: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: spacing.xs },
  priceText: { fontSize: 17, fontWeight: "800", color: colors.primary },
});
