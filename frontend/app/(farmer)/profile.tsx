import { Ionicons } from "@expo/vector-icons";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useEffect, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";
import { z } from "zod";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Input } from "@/components/ui/Input";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, spacing, typography } from "@/theme/tokens";

interface FarmerProfile {
  id: string;
  user_id: string;
  farm_name: string | null;
  village: string | null;
  taluk: string | null;
  district: string | null;
  pincode: string | null;
  bio: string | null;
}

interface ReputationSummary {
  user_id: string;
  average_rating: number | null;
  review_count: number;
}

interface FarmerReview {
  id: string;
  order_id: string;
  order_number: string | null;
  reviewer_id: string;
  reviewer_name: string | null;
  rating: number;
  comment: string | null;
  created_at: string;
}

const profileSchema = z.object({
  farm_name: z.string().min(2, "Farm name is required"),
  village: z.string().optional(),
  taluk: z.string().optional(),
  district: z.string().min(2, "District is required"),
  pincode: z.string().optional(),
  bio: z.string().optional(),
});

type ProfileForm = z.infer<typeof profileSchema>;

export default function FarmerProfileScreen() {
  const { accessToken, user } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const profileQuery = useQuery({
    queryKey: ["farmer", "profile"],
    queryFn: () => apiRequest<FarmerProfile>("/farmer/profile", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const reputationQuery = useQuery({
    queryKey: ["farmer", "reputation", user?.id],
    queryFn: () => apiRequest<ReputationSummary>(`/reviews/user/${user?.id}`, { token: accessToken }),
    enabled: Boolean(user?.id),
  });

  const reviewsQuery = useQuery({
    queryKey: ["farmer", "reviews", user?.id],
    queryFn: () => apiRequest<FarmerReview[]>(`/reviews/user/${user?.id}/list`, { token: accessToken }),
    enabled: Boolean(user?.id),
  });

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<ProfileForm>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      farm_name: "",
      village: "",
      taluk: "",
      district: "",
      pincode: "",
      bio: "",
    },
  });

  useEffect(() => {
    if (profileQuery.data) {
      reset({
        farm_name: profileQuery.data.farm_name || "",
        village: profileQuery.data.village || "",
        taluk: profileQuery.data.taluk || "",
        district: profileQuery.data.district || "",
        pincode: profileQuery.data.pincode || "",
        bio: profileQuery.data.bio || "",
      });
    }
  }, [profileQuery.data, reset]);

  const mutation = useMutation({
    mutationFn: (values: ProfileForm) =>
      apiRequest<FarmerProfile>("/farmer/profile", {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify(values),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["farmer", "profile"] });
      setErrorMessage(null);
      setStatusMessage("Farm profile saved successfully.");
    },
    onError: (err) => {
      setStatusMessage(null);
      setErrorMessage(err instanceof ApiError ? err.message : "Failed to save profile.");
    },
  });

  const avgRating = reputationQuery.data?.average_rating;
  const reviewCount = reputationQuery.data?.review_count ?? 0;
  const reviews = reviewsQuery.data || [];

  return (
    <RoleGuard allowedRole="farmer">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>Farm Profile</Text>
        </View>

        <Card elevated>
          {profileQuery.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : (
            <>
              {statusMessage ? <Text style={styles.successBox}>{statusMessage}</Text> : null}
              {errorMessage ? <Text style={styles.errorBox}>{errorMessage}</Text> : null}

              <Controller
                control={control}
                name="farm_name"
                render={({ field: { onChange, value } }) => (
                  <Input
                    label="Farm Name"
                    value={value}
                    onChangeText={onChange}
                    placeholder="Kaveri Organic Farm"
                    error={errors.farm_name?.message}
                  />
                )}
              />
              <Controller
                control={control}
                name="village"
                render={({ field: { onChange, value } }) => (
                  <Input label="Village" value={value} onChangeText={onChange} placeholder="Srirangapatna" />
                )}
              />
              <Controller
                control={control}
                name="taluk"
                render={({ field: { onChange, value } }) => (
                  <Input label="Taluk" value={value} onChangeText={onChange} placeholder="Srirangapatna" />
                )}
              />
              <Controller
                control={control}
                name="district"
                render={({ field: { onChange, value } }) => (
                  <Input
                    label="District"
                    value={value}
                    onChangeText={onChange}
                    placeholder="Mandya"
                    error={errors.district?.message}
                  />
                )}
              />
              <Controller
                control={control}
                name="pincode"
                render={({ field: { onChange, value } }) => (
                  <Input
                    label="Pincode"
                    value={value}
                    onChangeText={onChange}
                    keyboardType="number-pad"
                    placeholder="571438"
                  />
                )}
              />
              <Controller
                control={control}
                name="bio"
                render={({ field: { onChange, value } }) => (
                  <Input
                    label="About Your Farm"
                    value={value}
                    onChangeText={onChange}
                    multiline
                    placeholder="Describe your farming practices and crops"
                  />
                )}
              />

              <Button
                title="Save Farm Profile"
                icon="checkmark-circle-outline"
                onPress={handleSubmit((vals) => mutation.mutate(vals))}
                loading={mutation.isPending}
              />
            </>
          )}
        </Card>

        {/* Reviews & Reputation Section */}
        <Card elevated style={{ gap: spacing.md }}>
          <View style={styles.repHeader}>
            <View style={{ gap: 2 }}>
              <Text style={typography.heading}>Reviews & Reputation</Text>
              <Text style={typography.caption}>Verified buyer feedback from completed orders</Text>
            </View>
            <View style={styles.ratingSummaryBox}>
              <Ionicons name="star" size={20} color={colors.accent} />
              <Text style={styles.ratingNumber}>
                {avgRating !== null && avgRating !== undefined ? avgRating.toFixed(1) : "—"}
              </Text>
              <Text style={typography.caption}>
                ({reviewCount} {reviewCount === 1 ? "review" : "reviews"})
              </Text>
            </View>
          </View>

          {reputationQuery.isLoading || reviewsQuery.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : reviews.length === 0 ? (
            <EmptyState
              icon="star-outline"
              title="No reviews yet"
              subtitle="Buyer ratings and written reviews will appear here after orders are delivered."
            />
          ) : (
            reviews.map((rev) => (
              <View key={rev.id} style={styles.reviewItem}>
                <View style={styles.reviewTopRow}>
                  <Text style={styles.starsText}>
                    {"★".repeat(rev.rating)}
                    {"☆".repeat(Math.max(0, 5 - rev.rating))} ({rev.rating}/5)
                  </Text>
                  <Badge
                    label={rev.order_number ? `Order ${rev.order_number}` : "Completed Order"}
                    tone="green"
                  />
                </View>
                {rev.comment ? <Text style={typography.body}>{rev.comment}</Text> : null}
                <Text style={typography.caption}>
                  By {rev.reviewer_name || "Verified Buyer"} •{" "}
                  {new Date(rev.created_at).toLocaleDateString("en-IN", {
                    day: "2-digit",
                    month: "short",
                    year: "numeric",
                  })}
                </Text>
              </View>
            ))
          )}
        </Card>
      </ScrollView>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: {
    padding: spacing.lg,
    maxWidth: 720,
    width: "100%",
    alignSelf: "center",
    gap: spacing.md,
    paddingBottom: spacing.xxl,
  },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  successBox: {
    backgroundColor: colors.primaryLight,
    color: colors.primaryDark,
    padding: spacing.sm,
    borderRadius: radius.sm,
    marginBottom: spacing.sm,
  },
  errorBox: {
    backgroundColor: colors.dangerLight,
    color: colors.danger,
    padding: spacing.sm,
    borderRadius: radius.sm,
    marginBottom: spacing.sm,
  },
  repHeader: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    alignItems: "center",
    gap: spacing.sm,
  },
  ratingSummaryBox: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: colors.accentLight,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 2,
    borderRadius: radius.full,
  },
  ratingNumber: { fontSize: 18, fontWeight: "800", color: colors.text },
  reviewItem: {
    paddingTop: spacing.sm,
    borderTopWidth: 1,
    borderTopColor: colors.surfaceMuted,
    gap: 4,
  },
  reviewTopRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    alignItems: "center",
    gap: spacing.xs,
  },
  starsText: { fontSize: 14, fontWeight: "700", color: colors.accent },
});
