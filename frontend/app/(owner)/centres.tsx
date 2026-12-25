import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import React, { useState } from "react";
import { ActivityIndicator, StyleSheet, Switch, Text, View } from "react-native";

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

interface CollectionCentreOut {
  id: string;
  name: string;
  village_or_town: string;
  district: string;
  state: string;
  storage_capacity_kg: number;
  supported_categories: string;
  operating_status: string;
  is_regional_hub: boolean;
}

interface CategoryOut {
  id: string;
  name: string;
  slug: string;
}

export default function OwnerCentresScreen() {
  const { accessToken } = useAuth();
  const queryClient = useQueryClient();

  const [name, setName] = useState("");
  const [village, setVillage] = useState("");
  const [district, setDistrict] = useState("");
  const [capacity, setCapacity] = useState("5000");
  const [isHub, setIsHub] = useState(false);

  const [catName, setCatName] = useState("");
  const [catSlug, setCatSlug] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const centresQuery = useQuery({
    queryKey: ["owner", "centres"],
    queryFn: () => apiRequest<CollectionCentreOut[]>("/logistics/centres", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const categoriesQuery = useQuery({
    queryKey: ["owner", "categories"],
    queryFn: () => apiRequest<CategoryOut[]>("/categories", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const createCentreMutation = useMutation({
    mutationFn: () =>
      apiRequest<CollectionCentreOut>("/logistics/centres", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          name: name.trim(),
          village_or_town: village.trim(),
          district: district.trim(),
          state: "Karnataka",
          storage_capacity_kg: Number(capacity) || 1000,
          supported_categories: "all",
          is_regional_hub: isHub,
        }),
      }),
    onSuccess: (created) => {
      setName("");
      setVillage("");
      setDistrict("");
      setErrorMsg(null);
      setNotice(`Registered ${created.is_regional_hub ? "Regional Hub" : "Collection Centre"}: ${created.name}`);
      queryClient.invalidateQueries({ queryKey: ["owner", "centres"] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Could not register centre."),
  });

  const createCategoryMutation = useMutation({
    mutationFn: () =>
      apiRequest<CategoryOut>("/owner/categories", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          name: catName.trim(),
          slug: catSlug.trim().toLowerCase().replace(/\s+/g, "-"),
        }),
      }),
    onSuccess: (created) => {
      setCatName("");
      setCatSlug("");
      setErrorMsg(null);
      setNotice(`Added category: ${created.name}`);
      queryClient.invalidateQueries({ queryKey: ["owner", "categories"] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Could not add category."),
  });

  return (
    <RoleGuard allowedRole="owner">
      <RoleDashboardShell
        title="Centres, Hubs & Categories"
        subtitle="Configure Karnataka village collection points, regional hubs, and marketplace categories"
        roleLabel="Owner"
      >
        {notice ? (
          <Card style={styles.noticeCard}>
            <Text style={styles.noticeText}>{notice}</Text>
          </Card>
        ) : null}
        {errorMsg ? <Text style={styles.errorText}>{errorMsg}</Text> : null}

        <Card elevated style={styles.card}>
          <Text style={typography.heading}>Register Collection Centre / Hub</Text>
          <Input label="Centre Name" value={name} onChangeText={setName} placeholder="Mandya Farmers Hub" />
          <Input label="Village / Town" value={village} onChangeText={setVillage} placeholder="Maddur" />
          <Input label="District" value={district} onChangeText={setDistrict} placeholder="Mandya" />
          <Input label="Storage Capacity (kg)" value={capacity} onChangeText={setCapacity} keyboardType="numeric" />
          <View style={styles.switchRow}>
            <Text style={typography.body}>Regional Distribution Hub?</Text>
            <Switch value={isHub} onValueChange={setIsHub} />
          </View>
          <Button
            title="Register Centre"
            icon="add-circle-outline"
            disabled={!name.trim() || !village.trim() || !district.trim()}
            loading={createCentreMutation.isPending}
            onPress={() => createCentreMutation.mutate()}
          />
        </Card>

        <Card elevated style={styles.card}>
          <Text style={typography.heading}>Active Centres & Hubs ({centresQuery.data?.length ?? 0})</Text>
          {centresQuery.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : (centresQuery.data || []).length === 0 ? (
            <EmptyState icon="business-outline" title="No collection centres configured yet" />
          ) : (
            (centresQuery.data || []).map((c) => (
              <View key={c.id} style={styles.row}>
                <View style={{ flex: 1, gap: 2 }}>
                  <Text style={typography.subheading}>{c.name}</Text>
                  <Text style={typography.caption}>
                    {c.village_or_town}, {c.district} • Capacity: {c.storage_capacity_kg} kg
                  </Text>
                </View>
                <Badge label={c.is_regional_hub ? "Regional Hub" : "Village Centre"} tone={c.is_regional_hub ? "blue" : "green"} />
              </View>
            ))
          )}
        </Card>

        <Card elevated style={styles.card}>
          <Text style={typography.heading}>Product Categories ({categoriesQuery.data?.length ?? 0})</Text>
          <Input label="Category Name" value={catName} onChangeText={setCatName} placeholder="Millets & Grains" />
          <Input label="Category Slug" value={catSlug} onChangeText={setCatSlug} placeholder="millets-grains" />
          <Button
            title="Add Category"
            icon="pricetag-outline"
            variant="secondary"
            disabled={!catName.trim() || !catSlug.trim()}
            loading={createCategoryMutation.isPending}
            onPress={() => createCategoryMutation.mutate()}
          />
          <View style={styles.chips}>
            {(categoriesQuery.data || []).map((cat) => (
              <Badge key={cat.id} label={cat.name} tone="neutral" />
            ))}
          </View>
        </Card>
      </RoleDashboardShell>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.sm },
  switchRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  row: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: spacing.xs,
    borderBottomWidth: 1,
    borderBottomColor: colors.surfaceMuted,
    gap: spacing.sm,
  },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs, marginTop: spacing.xs },
  noticeCard: { backgroundColor: colors.primaryLight, borderColor: colors.primary },
  noticeText: { color: colors.primaryDark, fontWeight: "700" },
  errorText: { color: colors.danger, fontWeight: "600" },
});
