import { Ionicons } from "@expo/vector-icons";
import { zodResolver } from "@hookform/resolvers/zod";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { Link, useRouter } from "expo-router";
import React, { useEffect, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { z } from "zod";

import { roleToRoute } from "@/app/index";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LanguageSwitcher } from "@/components/ui/LanguageSwitcher";
import { ApiError, API_BASE_URL, LanguageCode, UserRole } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, spacing, typography } from "@/theme/tokens";

const DRAFT_KEY = "kc_register_draft_v1";

type PublicRole = Exclude<UserRole, "owner">;

const registerSchema = z
  .object({
    full_name: z.string().min(2, "Name must be at least 2 characters"),
    email: z.string().email("Invalid email").optional().or(z.literal("")),
    phone: z.string().min(8, "Enter a valid phone number").optional().or(z.literal("")),
    password: z.string().min(8, "Password must be at least 8 characters"),
    district: z.string().optional(),
    role: z.enum(["farmer", "consumer", "business", "logistics"]),
  })
  .refine((data) => Boolean(data.email?.trim() || data.phone?.trim()), {
    message: "Provide at least an email or phone number",
    path: ["phone"],
  });

type RegisterForm = z.infer<typeof registerSchema>;

const ROLE_OPTIONS: { key: PublicRole; icon: keyof typeof Ionicons.glyphMap }[] = [
  { key: "farmer", icon: "leaf-outline" },
  { key: "consumer", icon: "basket-outline" },
  { key: "business", icon: "business-outline" },
  { key: "logistics", icon: "car-outline" },
];

export default function RegisterScreen() {
  const { t, i18n } = useTranslation();
  const { signUp } = useAuth();
  const router = useRouter();
  const [serverError, setServerError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const {
    control,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      full_name: "",
      email: "",
      phone: "",
      password: "",
      district: "",
      role: "farmer",
    },
  });

  useEffect(() => {
    AsyncStorage.getItem(DRAFT_KEY).then((raw) => {
      if (!raw) return;
      try {
        const draft = JSON.parse(raw) as Partial<RegisterForm>;
        if (draft.full_name) setValue("full_name", draft.full_name);
        if (draft.email) setValue("email", draft.email);
        if (draft.phone) setValue("phone", draft.phone);
        if (draft.district) setValue("district", draft.district);
        if (draft.role && ROLE_OPTIONS.some((r) => r.key === draft.role)) setValue("role", draft.role);
      } catch {
        // ignore corrupt draft
      }
    });
  }, [setValue]);

  const watched = watch();
  useEffect(() => {
    const safeDraft = {
      full_name: watched.full_name,
      email: watched.email,
      phone: watched.phone,
      district: watched.district,
      role: watched.role,
    };
    AsyncStorage.setItem(DRAFT_KEY, JSON.stringify(safeDraft)).catch(() => {});
  }, [watched.full_name, watched.email, watched.phone, watched.district, watched.role]);

  const onSubmit = async (values: RegisterForm) => {
    if (isSubmitting) return;
    setServerError(null);
    setSuccessMessage(null);
    try {
      const user = await signUp({
        full_name: values.full_name,
        email: values.email?.trim() || undefined,
        phone: values.phone?.trim() || undefined,
        password: values.password,
        district: values.district?.trim() || undefined,
        role: values.role,
        preferred_language: (i18n.language as LanguageCode) || "en",
      });
      await AsyncStorage.removeItem(DRAFT_KEY);
      setSuccessMessage("Account created! Opening your dashboard...");
      router.replace(roleToRoute(user.role) as never);
    } catch (err) {
      if (err instanceof ApiError) {
        setServerError(err.message);
      } else {
        const detail = err instanceof Error ? err.message : "Network error";
        setServerError(`Registration failed (${detail}) at ${API_BASE_URL}. Your draft is saved.`);
      }
    }
  };

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
      <View style={styles.topRow}>
        <Button title="← Home" variant="outline" onPress={() => router.replace("/")} />
        <LanguageSwitcher />
      </View>

      <Card elevated>
        <Text style={[typography.title, { marginBottom: spacing.xs }]}>{t("register")}</Text>
        <Text style={[typography.caption, { marginBottom: spacing.md }]}>{t("tagline")}</Text>

        {successMessage ? <Text style={styles.successBox}>{successMessage}</Text> : null}
        {serverError ? <Text style={styles.serverError}>{serverError}</Text> : null}

        <Text style={styles.sectionLabel}>{t("selectRole")}</Text>
        <Controller
          control={control}
          name="role"
          render={({ field: { value, onChange } }) => (
            <View style={styles.roleGrid}>
              {ROLE_OPTIONS.map(({ key, icon }) => {
                const selected = value === key;
                return (
                  <Pressable
                    key={key}
                    onPress={() => onChange(key)}
                    style={[styles.roleCard, selected && styles.roleCardSelected]}
                  >
                    <Ionicons
                      name={icon}
                      size={20}
                      color={selected ? colors.primary : colors.textSecondary}
                      style={{ marginBottom: 4 }}
                    />
                    <Text style={[styles.roleTitle, selected && styles.roleTitleSelected]}>
                      {t(`roles.${key}`)}
                    </Text>
                    <Text style={styles.roleDesc}>{t(`roles.${key}Desc`)}</Text>
                  </Pressable>
                );
              })}
            </View>
          )}
        />

        <Controller
          control={control}
          name="full_name"
          render={({ field: { onChange, value } }) => (
            <Input
              label={t("fullName")}
              value={value}
              onChangeText={onChange}
              placeholder="Ramesh Gowda"
              error={errors.full_name?.message}
            />
          )}
        />

        <Controller
          control={control}
          name="phone"
          render={({ field: { onChange, value } }) => (
            <Input
              label={t("phoneOptional")}
              value={value}
              onChangeText={onChange}
              keyboardType="phone-pad"
              placeholder="+919876543210"
              error={errors.phone?.message}
            />
          )}
        />

        <Controller
          control={control}
          name="email"
          render={({ field: { onChange, value } }) => (
            <Input
              label={t("emailOptional")}
              value={value}
              onChangeText={onChange}
              autoCapitalize="none"
              keyboardType="email-address"
              placeholder="name@example.com"
              error={errors.email?.message}
            />
          )}
        />

        <Controller
          control={control}
          name="district"
          render={({ field: { onChange, value } }) => (
            <Input
              label={t("district")}
              value={value}
              onChangeText={onChange}
              placeholder="Mandya"
              error={errors.district?.message}
            />
          )}
        />

        <Controller
          control={control}
          name="password"
          render={({ field: { onChange, value } }) => (
            <Input
              label={t("password")}
              value={value}
              onChangeText={onChange}
              secureTextEntry
              placeholder="Min 8 characters"
              error={errors.password?.message}
            />
          )}
        />

        <Button
          title={t("register")}
          icon="checkmark-circle-outline"
          onPress={handleSubmit(onSubmit)}
          loading={isSubmitting}
        />

        <View style={styles.footerLinkRow}>
          <Link href="/(auth)/login" style={styles.link}>
            Already have an account? {t("login")} →
          </Link>
        </View>
      </Card>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: {
    padding: spacing.lg,
    maxWidth: 580,
    width: "100%",
    alignSelf: "center",
    paddingBottom: spacing.xxl,
  },
  topRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: spacing.md },
  sectionLabel: { fontSize: 14, fontWeight: "700", color: colors.text, marginBottom: spacing.sm },
  roleGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: spacing.sm,
    marginBottom: spacing.md,
  },
  roleCard: {
    flexGrow: 1,
    flexBasis: "47%",
    padding: spacing.sm + 4,
    borderRadius: radius.md,
    borderWidth: 1.5,
    borderColor: colors.border,
    backgroundColor: colors.surfaceMuted,
  },
  roleCardSelected: {
    borderColor: colors.primary,
    backgroundColor: colors.primaryLight,
  },
  roleTitle: { fontSize: 15, fontWeight: "700", color: colors.text, marginBottom: 2 },
  roleTitleSelected: { color: colors.primaryDark },
  roleDesc: { fontSize: 12, color: colors.textSecondary },
  serverError: {
    backgroundColor: colors.dangerLight,
    color: colors.danger,
    padding: spacing.sm,
    borderRadius: radius.sm,
    marginBottom: spacing.sm,
    fontSize: 13,
  },
  successBox: {
    backgroundColor: colors.primaryLight,
    color: colors.primaryDark,
    padding: spacing.sm,
    borderRadius: radius.sm,
    marginBottom: spacing.sm,
    fontSize: 13,
    fontWeight: "600",
  },
  footerLinkRow: { marginTop: spacing.md, alignItems: "center" },
  link: { color: colors.primary, fontWeight: "700", fontSize: 14 },
});
