import { Ionicons } from "@expo/vector-icons";
import { zodResolver } from "@hookform/resolvers/zod";
import { Link, useRouter } from "expo-router";
import React, { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import { z } from "zod";

import { roleToRoute } from "@/app/index";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LanguageSwitcher } from "@/components/ui/LanguageSwitcher";
import { ApiError, API_BASE_URL } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, spacing, typography } from "@/theme/tokens";

const loginSchema = z.object({
  identifier: z.string().min(3, "Enter your email or phone number"),
  password: z.string().min(1, "Enter your password"),
});

type LoginForm = z.infer<typeof loginSchema>;

export default function LoginScreen() {
  const { t } = useTranslation();
  const { signIn } = useAuth();
  const router = useRouter();
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    control,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
    defaultValues: { identifier: "", password: "" },
  });

  const onSubmit = async (values: LoginForm) => {
    setServerError(null);
    try {
      const user = await signIn(values.identifier, values.password);
      router.replace(roleToRoute(user.role) as never);
    } catch (err) {
      if (err instanceof ApiError) {
        setServerError(err.message);
      } else {
        const detail = err instanceof Error ? err.message : "Network error";
        setServerError(`Sign in failed (${detail}) at ${API_BASE_URL}.`);
      }
    }
  };

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
      <View style={styles.topRow}>
        <Button title="← Home" variant="outline" onPress={() => router.replace("/")} />
        <LanguageSwitcher />
      </View>

      <View style={styles.brand}>
        <View style={styles.logoMark}>
          <Ionicons name="leaf" size={26} color={colors.textOnPrimary} />
        </View>
        <Text style={styles.brandTitle}>{t("appName")}</Text>
        <Text style={typography.caption}>{t("tagline")}</Text>
      </View>

      <Card elevated style={styles.card}>
        <Text style={[typography.heading, styles.cardTitle]}>{t("login")}</Text>

        {serverError ? <Text style={styles.serverError}>{serverError}</Text> : null}

        <Controller
          control={control}
          name="identifier"
          render={({ field: { onChange, value } }) => (
            <Input
              label={t("emailOrPhone")}
              value={value}
              onChangeText={onChange}
              autoCapitalize="none"
              placeholder="farmer@example.com or +919876543210"
              error={errors.identifier?.message}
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
              placeholder="••••••••"
              error={errors.password?.message}
            />
          )}
        />

        <Button
          title={t("login")}
          icon="log-in-outline"
          onPress={handleSubmit(onSubmit)}
          loading={isSubmitting}
        />

        <View style={styles.footerLinkRow}>
          <Link href="/(auth)/register" style={styles.link}>
            New to KrishiConnect? {t("register")} →
          </Link>
        </View>
      </Card>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: {
    flexGrow: 1,
    justifyContent: "center",
    padding: spacing.lg,
    maxWidth: 480,
    width: "100%",
    alignSelf: "center",
  },
  topRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: spacing.md },
  brand: { alignItems: "center", marginBottom: spacing.lg, gap: spacing.xs },
  logoMark: {
    width: 52,
    height: 52,
    borderRadius: radius.lg,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  brandTitle: { fontSize: 26, fontWeight: "800", color: colors.primary },
  card: { gap: spacing.xs },
  cardTitle: { marginBottom: spacing.sm },
  serverError: {
    backgroundColor: colors.dangerLight,
    color: colors.danger,
    padding: spacing.sm,
    borderRadius: radius.sm,
    marginBottom: spacing.sm,
    fontSize: 13,
  },
  footerLinkRow: { marginTop: spacing.md, alignItems: "center" },
  link: { color: colors.primary, fontWeight: "700", fontSize: 14 },
});
