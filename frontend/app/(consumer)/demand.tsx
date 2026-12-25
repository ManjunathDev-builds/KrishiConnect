import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { z } from "zod";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, spacing, typography } from "@/theme/tokens";

interface DemandOut {
  id: string;
  product_name: string;
  required_quantity: number;
  unit: string;
  max_budget: number | null;
  delivery_location: string;
  urgency: string;
  status: string;
}

const demandSchema = z.object({
  product_name: z.string().min(2, "Enter product name"),
  required_quantity: z.coerce.number().positive("Quantity must be positive"),
  unit: z.enum(["kg", "quintal", "ton", "liter", "dozen", "bundle", "piece"]),
  max_budget: z.coerce.number().positive().optional(),
  delivery_location: z.string().min(2, "Enter delivery location"),
  urgency: z.enum(["standard", "express", "flexible"]),
});

type DemandForm = z.infer<typeof demandSchema>;

export default function ConsumerDemandScreen() {
  const { accessToken, user } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const demandsQuery = useQuery({
    queryKey: ["consumer", "demands"],
    queryFn: () => apiRequest<DemandOut[]>("/consumer/demands", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<DemandForm>({
    resolver: zodResolver(demandSchema),
    defaultValues: {
      product_name: "",
      required_quantity: 10,
      unit: "kg",
      delivery_location: user?.district || "Bengaluru",
      urgency: "standard",
    },
  });

  const createMutation = useMutation({
    mutationFn: (values: DemandForm) =>
      apiRequest<DemandOut>("/consumer/demands", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify(values),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["consumer", "demands"] });
      setErrorMsg(null);
      reset();
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Failed to submit demand."),
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/consumer/demands/${id}`, { method: "DELETE", token: accessToken }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["consumer", "demands"] }),
  });

  return (
    <RoleGuard allowedRole="consumer">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>Post Product Demand</Text>
        </View>

        <Card>
          {errorMsg ? <Text style={styles.errorBox}>{errorMsg}</Text> : null}
          <Controller
            control={control}
            name="product_name"
            render={({ field: { onChange, value } }) => (
              <Input
                label="What do you need?"
                value={value}
                onChangeText={onChange}
                placeholder="Organic Tomatoes, Ragi, Coconuts..."
                error={errors.product_name?.message}
              />
            )}
          />
          <View style={styles.row}>
            <View style={{ flex: 1 }}>
              <Controller
                control={control}
                name="required_quantity"
                render={({ field: { onChange, value } }) => (
                  <Input
                    label="Quantity"
                    value={String(value ?? "")}
                    onChangeText={onChange}
                    keyboardType="numeric"
                    error={errors.required_quantity?.message}
                  />
                )}
              />
            </View>
            <View style={{ flex: 1 }}>
              <Controller
                control={control}
                name="max_budget"
                render={({ field: { onChange, value } }) => (
                  <Input
                    label="Max Budget (₹, optional)"
                    value={value ? String(value) : ""}
                    onChangeText={onChange}
                    keyboardType="numeric"
                  />
                )}
              />
            </View>
          </View>

          <Controller
            control={control}
            name="delivery_location"
            render={({ field: { onChange, value } }) => (
              <Input
                label="Delivery Location"
                value={value}
                onChangeText={onChange}
                placeholder="Indiranagar, Bengaluru"
                error={errors.delivery_location?.message}
              />
            )}
          />

          <Text style={styles.label}>Delivery Urgency</Text>
          <Controller
            control={control}
            name="urgency"
            render={({ field: { value, onChange } }) => (
              <View style={styles.pillRow}>
                {(["standard", "express", "flexible"] as const).map((u) => (
                  <Pressable
                    key={u}
                    onPress={() => onChange(u)}
                    style={[styles.pill, value === u && styles.pillActive]}
                  >
                    <Text style={[styles.pillText, value === u && styles.pillTextActive]}>{u}</Text>
                  </Pressable>
                ))}
              </View>
            )}
          />

          <Button
            title="Submit Demand"
            onPress={handleSubmit((vals) => createMutation.mutate(vals))}
            loading={createMutation.isPending}
          />
        </Card>

        <Card style={{ gap: spacing.sm }}>
          <Text style={typography.heading}>My Demand Requests</Text>
          {demandsQuery.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : (demandsQuery.data || []).length === 0 ? (
            <Text style={typography.caption}>No demands posted yet.</Text>
          ) : (
            (demandsQuery.data || []).map((d) => (
              <View key={d.id} style={styles.demandRow}>
                <View style={{ flex: 1 }}>
                  <Text style={typography.subheading}>
                    {d.product_name} • {d.required_quantity} {d.unit}
                  </Text>
                  <Text style={typography.caption}>
                    {d.delivery_location} • {d.urgency} • Status: {d.status}
                  </Text>
                </View>
                {d.status === "open" || d.status === "matched" ? (
                  <View style={{ flexDirection: "row", gap: 8 }}>
                    <Button
                      title="Find Matches"
                      variant="secondary"
                      onPress={() => router.push(`/(consumer)/match/${d.id}` as never)}
                    />
                    <Button title="Cancel" variant="outline" onPress={() => cancelMutation.mutate(d.id)} />
                  </View>
                ) : null}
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
  container: { padding: spacing.lg, maxWidth: 760, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  row: { flexDirection: "row", gap: spacing.md },
  label: { fontSize: 14, fontWeight: "600", color: colors.text, marginBottom: spacing.xs },
  pillRow: { flexDirection: "row", gap: spacing.xs, marginBottom: spacing.md },
  pill: {
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs + 3,
    borderRadius: radius.full,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surfaceMuted,
  },
  pillActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  pillText: { fontSize: 13, fontWeight: "600", color: colors.text, textTransform: "capitalize" },
  pillTextActive: { color: colors.textOnPrimary },
  errorBox: { backgroundColor: colors.dangerLight, color: colors.danger, padding: spacing.sm, borderRadius: 8 },
  demandRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.surfaceMuted,
    gap: spacing.sm,
  },
});
