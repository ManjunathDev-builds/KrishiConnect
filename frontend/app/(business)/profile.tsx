import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useEffect, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";
import { z } from "zod";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, spacing, typography } from "@/theme/tokens";

interface BusinessProfile {
  business_name: string | null;
  business_type: string | null;
  gstin: string | null;
  city: string | null;
  pincode: string | null;
}

const schema = z.object({
  business_name: z.string().min(2, "Enter business name"),
  business_type: z.string().optional(),
  gstin: z.string().optional(),
  city: z.string().min(2, "Enter city"),
  pincode: z.string().optional(),
});

type FormValues = z.infer<typeof schema>;

export default function BusinessProfileScreen() {
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ["business", "profile"],
    queryFn: () => apiRequest<BusinessProfile>("/business/profile", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const { control, handleSubmit, reset, formState: { errors } } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { business_name: "", business_type: "", gstin: "", city: "", pincode: "" },
  });

  useEffect(() => {
    if (query.data) {
      reset({
        business_name: query.data.business_name || "",
        business_type: query.data.business_type || "",
        gstin: query.data.gstin || "",
        city: query.data.city || "",
        pincode: query.data.pincode || "",
      });
    }
  }, [query.data, reset]);

  const mutation = useMutation({
    mutationFn: (vals: FormValues) =>
      apiRequest("/business/profile", {
        method: "PATCH",
        token: accessToken,
        body: JSON.stringify(vals),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["business", "profile"] });
      setErrMsg(null);
      setSavedMsg("Business profile updated.");
    },
    onError: (err) => setErrMsg(err instanceof ApiError ? err.message : "Failed to save profile."),
  });

  return (
    <RoleGuard allowedRole="business">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>Business Buyer Profile</Text>
        </View>
        <Card>
          {query.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : (
            <>
              {savedMsg ? <Text style={styles.savedBox}>{savedMsg}</Text> : null}
              {errMsg ? <Text style={styles.errorBox}>{errMsg}</Text> : null}
              <Controller
                control={control}
                name="business_name"
                render={({ field: { onChange, value } }) => (
                  <Input
                    label="Business Name"
                    value={value}
                    onChangeText={onChange}
                    error={errors.business_name?.message}
                  />
                )}
              />
              <Controller
                control={control}
                name="business_type"
                render={({ field: { onChange, value } }) => (
                  <Input label="Business Type (Retail, HoReCa, Processor)" value={value} onChangeText={onChange} />
                )}
              />
              <Controller
                control={control}
                name="gstin"
                render={({ field: { onChange, value } }) => (
                  <Input label="GSTIN (Optional)" value={value} onChangeText={onChange} />
                )}
              />
              <Controller
                control={control}
                name="city"
                render={({ field: { onChange, value } }) => (
                  <Input label="City" value={value} onChangeText={onChange} error={errors.city?.message} />
                )}
              />
              <Controller
                control={control}
                name="pincode"
                render={({ field: { onChange, value } }) => (
                  <Input label="Pincode" value={value} onChangeText={onChange} keyboardType="number-pad" />
                )}
              />
              <Button
                title="Save Business Profile"
                onPress={handleSubmit((vals) => mutation.mutate(vals))}
                loading={mutation.isPending}
              />
            </>
          )}
        </Card>
      </ScrollView>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { padding: spacing.lg, maxWidth: 680, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  savedBox: { backgroundColor: colors.primaryLight, color: colors.primaryDark, padding: spacing.sm, borderRadius: 8, marginBottom: spacing.sm },
  errorBox: { backgroundColor: colors.dangerLight, color: colors.danger, padding: spacing.sm, borderRadius: 8, marginBottom: spacing.sm },
});
