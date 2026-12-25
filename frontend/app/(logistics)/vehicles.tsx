import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React from "react";
import { Controller, useForm } from "react-hook-form";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { z } from "zod";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, spacing, typography } from "@/theme/tokens";

interface VehicleOut {
  id: string;
  vehicle_type: string;
  registration_number: string;
  capacity_kg: number;
}

const vehicleSchema = z.object({
  vehicle_type: z.enum(["mini_truck", "pickup_van", "tempo", "two_wheeler", "refrigerated_van"]),
  registration_number: z.string().min(4, "Enter valid registration number"),
  capacity_kg: z.coerce.number().positive("Capacity must be positive"),
});

type VehicleForm = z.infer<typeof vehicleSchema>;

export default function LogisticsVehiclesScreen() {
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const vehiclesQuery = useQuery({
    queryKey: ["logistics", "vehicles"],
    queryFn: () => apiRequest<VehicleOut[]>("/logistics/vehicles", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const { control, handleSubmit, reset, formState: { errors } } = useForm<VehicleForm>({
    resolver: zodResolver(vehicleSchema),
    defaultValues: { vehicle_type: "pickup_van", registration_number: "", capacity_kg: 1000 },
  });

  const addMutation = useMutation({
    mutationFn: (vals: VehicleForm) =>
      apiRequest("/logistics/vehicles", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify(vals),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["logistics", "vehicles"] });
      reset();
    },
  });

  return (
    <RoleGuard allowedRole="logistics">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>My Vehicles</Text>
        </View>

        <Card>
          <Text style={styles.label}>Vehicle Type</Text>
          <Controller
            control={control}
            name="vehicle_type"
            render={({ field: { value, onChange } }) => (
              <View style={styles.pillRow}>
                {(["mini_truck", "pickup_van", "tempo", "two_wheeler", "refrigerated_van"] as const).map((vt) => (
                  <Pressable
                    key={vt}
                    onPress={() => onChange(vt)}
                    style={[styles.pill, value === vt && styles.pillActive]}
                  >
                    <Text style={[styles.pillText, value === vt && styles.pillTextActive]}>
                      {vt.replace("_", " ")}
                    </Text>
                  </Pressable>
                ))}
              </View>
            )}
          />

          <Controller
            control={control}
            name="registration_number"
            render={({ field: { onChange, value } }) => (
              <Input
                label="Registration Number"
                value={value}
                onChangeText={onChange}
                placeholder="KA09AB1234"
                error={errors.registration_number?.message}
              />
            )}
          />

          <Controller
            control={control}
            name="capacity_kg"
            render={({ field: { onChange, value } }) => (
              <Input
                label="Capacity (kg)"
                value={String(value ?? "")}
                onChangeText={onChange}
                keyboardType="numeric"
                error={errors.capacity_kg?.message}
              />
            )}
          />

          <Button
            title="Register Vehicle"
            onPress={handleSubmit((vals) => addMutation.mutate(vals))}
            loading={addMutation.isPending}
          />
        </Card>

        <Card style={{ gap: spacing.xs }}>
          <Text style={typography.heading}>Registered Fleet</Text>
          {(vehiclesQuery.data || []).map((v) => (
            <View key={v.id} style={styles.row}>
              <Text style={typography.subheading}>{v.registration_number}</Text>
              <Text style={typography.caption}>
                {v.vehicle_type.replace("_", " ")} • {v.capacity_kg} kg
              </Text>
            </View>
          ))}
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
    paddingVertical: spacing.xs + 3,
    borderRadius: radius.full,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surfaceMuted,
  },
  pillActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  pillText: { fontSize: 12, fontWeight: "600", color: colors.text, textTransform: "capitalize" },
  pillTextActive: { color: colors.textOnPrimary },
  row: {
    flexDirection: "row",
    justifyContent: "space-between",
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.surfaceMuted,
  },
});
