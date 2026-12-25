import { zodResolver } from "@hookform/resolvers/zod";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import * as ImagePicker from "expo-image-picker";
import { useRouter } from "expo-router";
import React, { useEffect, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { Image, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { z } from "zod";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { apiRequest, ApiError, LanguageCode, resolveMediaUrl, uploadProductImage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { speakText, startVoiceRecognition } from "@/lib/voice";
import { colors, radius, spacing, typography } from "@/theme/tokens";

const LISTING_DRAFT_KEY = "kc_farmer_listing_draft_v1";

interface ProductCategory {
  id: string;
  slug: string;
  name_en: string;
  name_kn: string | null;
  name_hi: string | null;
}

const listingSchema = z.object({
  category_id: z.string().min(1, "Select a category"),
  product_name: z.string().min(2, "Product name is required"),
  description: z.string().optional(),
  available_quantity: z.coerce.number().min(0, "Quantity cannot be negative"),
  unit: z.enum(["kg", "quintal", "ton", "liter", "dozen", "bundle", "piece"]),
  asking_price: z.coerce.number().positive("Price must be greater than 0"),
  quality_grade: z.enum(["grade_a", "grade_b", "organic", "standard"]),
  farm_location: z.string().min(2, "Farm location is required"),
  pickup_location: z.string().min(2, "Pickup location is required"),
});

type ListingForm = z.infer<typeof listingSchema>;

const UNITS: ListingForm["unit"][] = ["kg", "quintal", "ton", "liter", "dozen", "bundle", "piece"];
const GRADES: { value: ListingForm["quality_grade"]; label: string }[] = [
  { value: "organic", label: "Organic" },
  { value: "grade_a", label: "Grade A" },
  { value: "grade_b", label: "Grade B" },
  { value: "standard", label: "Standard" },
];

export default function NewFarmerListingScreen() {
  const { accessToken, user } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [serverError, setServerError] = useState<string | null>(null);
  const [photoUrls, setPhotoUrls] = useState<string[]>([]);
  const [uploadingPhoto, setUploadingPhoto] = useState(false);

  const handlePickPhoto = async () => {
    setServerError(null);
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ["images"],
      allowsEditing: true,
      quality: 0.8,
    });
    if (result.canceled || !result.assets?.length) return;
    const asset = result.assets[0];
    setUploadingPhoto(true);
    try {
      const uploaded = await uploadProductImage(
        asset.uri,
        asset.mimeType || "image/jpeg",
        asset.fileName || "product.jpg",
        accessToken
      );
      setPhotoUrls((prev) => [...prev, uploaded.url]);
    } catch (err) {
      setServerError(err instanceof ApiError ? err.message : "Failed to upload product photo.");
    } finally {
      setUploadingPhoto(false);
    }
  };

  const categoriesQuery = useQuery({
    queryKey: ["categories"],
    queryFn: () => apiRequest<ProductCategory[]>("/categories"),
  });

  const {
    control,
    handleSubmit,
    watch,
    setValue,
    formState: { errors },
  } = useForm<ListingForm>({
    resolver: zodResolver(listingSchema),
    defaultValues: {
      category_id: "",
      product_name: "",
      description: "",
      available_quantity: 50,
      unit: "kg",
      asking_price: 40,
      quality_grade: "standard",
      farm_location: user?.district || "",
      pickup_location: user?.district || "",
    },
  });

  // Restore offline draft
  useEffect(() => {
    AsyncStorage.getItem(LISTING_DRAFT_KEY).then((raw) => {
      if (!raw) return;
      try {
        const d = JSON.parse(raw) as Partial<ListingForm>;
        if (d.product_name) setValue("product_name", d.product_name);
        if (d.description) setValue("description", d.description);
        if (d.category_id) setValue("category_id", d.category_id);
        if (d.farm_location) setValue("farm_location", d.farm_location);
        if (d.pickup_location) setValue("pickup_location", d.pickup_location);
      } catch {
        // ignore
      }
    });
  }, [setValue]);

  // Default to first category once loaded
  useEffect(() => {
    if (categoriesQuery.data?.length && !watch("category_id")) {
      setValue("category_id", categoriesQuery.data[0].id);
    }
  }, [categoriesQuery.data, setValue, watch]);

  const watched = watch();
  useEffect(() => {
    AsyncStorage.setItem(LISTING_DRAFT_KEY, JSON.stringify(watched)).catch(() => {});
  }, [watched]);

  const mutation = useMutation({
    mutationFn: (values: ListingForm) =>
      apiRequest("/farmer/listings", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ ...values, photo_urls: photoUrls }),
      }),
    onSuccess: async () => {
      await AsyncStorage.removeItem(LISTING_DRAFT_KEY);
      queryClient.invalidateQueries({ queryKey: ["farmer", "listings"] });
      router.replace("/(farmer)");
    },
    onError: (err) => {
      setServerError(err instanceof ApiError ? err.message : "Failed to save listing. Draft kept locally.");
    },
  });

  return (
    <RoleGuard allowedRole="farmer">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>Add Product Listing</Text>
          <Button
            title="🔊 Guide"
            variant="secondary"
            onPress={() =>
              speakText(
                "Select a category, enter your crop name, available quantity, price, and farm location. Drafts are saved automatically.",
                (user?.preferred_language as LanguageCode) || "en"
              )
            }
          />
        </View>

        <Card>
          {serverError ? <Text style={styles.errorBox}>{serverError}</Text> : null}

          <Text style={styles.label}>Category</Text>
          <Controller
            control={control}
            name="category_id"
            render={({ field: { value, onChange } }) => (
              <View style={styles.pillRow}>
                {(categoriesQuery.data || []).map((cat) => {
                  const active = value === cat.id;
                  return (
                    <Pressable
                      key={cat.id}
                      onPress={() => onChange(cat.id)}
                      style={[styles.pill, active && styles.pillActive]}
                    >
                      <Text style={[styles.pillText, active && styles.pillTextActive]}>{cat.name_en}</Text>
                    </Pressable>
                  );
                })}
              </View>
            )}
          />
          {errors.category_id ? <Text style={styles.fieldError}>{errors.category_id.message}</Text> : null}

          <Controller
            control={control}
            name="product_name"
            render={({ field: { onChange, value } }) => (
              <View>
                <Input
                  label="Product Name"
                  value={value}
                  onChangeText={onChange}
                  placeholder="Nati Tomatoes, Ragi, Alphonso Mango..."
                  error={errors.product_name?.message}
                />
                <View style={{ marginBottom: spacing.sm }}>
                  <Button
                    title="🎤 Voice Crop Name"
                    variant="outline"
                    onPress={() =>
                      startVoiceRecognition(
                        (user?.preferred_language as LanguageCode) || "en",
                        (text) => onChange(text),
                        (msg) => setServerError(msg)
                      )
                    }
                  />
                </View>
              </View>
            )}
          />

          <Controller
            control={control}
            name="description"
            render={({ field: { onChange, value } }) => (
              <Input
                label="Description"
                value={value}
                onChangeText={onChange}
                multiline
                placeholder="Harvest freshness, farming method, packaging notes"
              />
            )}
          />

          <View style={styles.row}>
            <View style={{ flex: 1 }}>
              <Controller
                control={control}
                name="available_quantity"
                render={({ field: { onChange, value } }) => (
                  <Input
                    label="Available Quantity"
                    value={String(value ?? "")}
                    onChangeText={onChange}
                    keyboardType="numeric"
                    error={errors.available_quantity?.message}
                  />
                )}
              />
            </View>
            <View style={{ flex: 1 }}>
              <Controller
                control={control}
                name="asking_price"
                render={({ field: { onChange, value } }) => (
                  <Input
                    label="Asking Price (₹ per unit)"
                    value={String(value ?? "")}
                    onChangeText={onChange}
                    keyboardType="numeric"
                    error={errors.asking_price?.message}
                  />
                )}
              />
            </View>
          </View>

          <Text style={styles.label}>Unit</Text>
          <Controller
            control={control}
            name="unit"
            render={({ field: { value, onChange } }) => (
              <View style={styles.pillRow}>
                {UNITS.map((u) => {
                  const active = value === u;
                  return (
                    <Pressable key={u} onPress={() => onChange(u)} style={[styles.pill, active && styles.pillActive]}>
                      <Text style={[styles.pillText, active && styles.pillTextActive]}>{u}</Text>
                    </Pressable>
                  );
                })}
              </View>
            )}
          />

          <Text style={styles.label}>Quality Grade</Text>
          <Controller
            control={control}
            name="quality_grade"
            render={({ field: { value, onChange } }) => (
              <View style={styles.pillRow}>
                {GRADES.map((g) => {
                  const active = value === g.value;
                  return (
                    <Pressable
                      key={g.value}
                      onPress={() => onChange(g.value)}
                      style={[styles.pill, active && styles.pillActive]}
                    >
                      <Text style={[styles.pillText, active && styles.pillTextActive]}>{g.label}</Text>
                    </Pressable>
                  );
                })}
              </View>
            )}
          />

          <Controller
            control={control}
            name="farm_location"
            render={({ field: { onChange, value } }) => (
              <Input
                label="Farm Location"
                value={value}
                onChangeText={onChange}
                placeholder="Srirangapatna, Mandya"
                error={errors.farm_location?.message}
              />
            )}
          />

          <Controller
            control={control}
            name="pickup_location"
            render={({ field: { onChange, value } }) => (
              <Input
                label="Pickup / Collection Point"
                value={value}
                onChangeText={onChange}
                placeholder="Mandya Village Collection Centre"
                error={errors.pickup_location?.message}
              />
            )}
          />

          <View style={{ marginBottom: spacing.md, gap: spacing.xs }}>
            <Text style={styles.label}>Product Photos</Text>
            <Button
              title={uploadingPhoto ? "Uploading..." : "📷 Pick Product Photo"}
              variant="secondary"
              onPress={handlePickPhoto}
              loading={uploadingPhoto}
            />
            {photoUrls.length > 0 ? (
              <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.sm, marginTop: spacing.xs }}>
                {photoUrls.map((u) => (
                  <Image
                    key={u}
                    source={{ uri: resolveMediaUrl(u) }}
                    style={{ width: 72, height: 72, borderRadius: radius.sm }}
                  />
                ))}
              </View>
            ) : null}
          </View>

          <Button
            title="Publish Product Listing"
            onPress={handleSubmit((vals) => mutation.mutate(vals))}
            loading={mutation.isPending}
          />
        </Card>
      </ScrollView>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { padding: spacing.lg, maxWidth: 720, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  label: { fontSize: 14, fontWeight: "600", color: colors.text, marginBottom: spacing.xs },
  pillRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs, marginBottom: spacing.md },
  pill: {
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 4,
    borderRadius: radius.full,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surfaceMuted,
  },
  pillActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  pillText: { fontSize: 13, fontWeight: "600", color: colors.text },
  pillTextActive: { color: colors.textOnPrimary },
  row: { flexDirection: "row", gap: spacing.md },
  errorBox: {
    backgroundColor: colors.dangerLight,
    color: colors.danger,
    padding: spacing.sm,
    borderRadius: 8,
    marginBottom: spacing.sm,
  },
  fieldError: { color: colors.danger, fontSize: 12, marginBottom: spacing.sm },
});
