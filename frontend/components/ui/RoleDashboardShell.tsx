import { Ionicons } from "@expo/vector-icons";
import { useRouter } from "expo-router";
import React from "react";
import { useTranslation } from "react-i18next";
import { ScrollView, StyleSheet, Text, View } from "react-native";

import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { LanguageSwitcher } from "@/components/ui/LanguageSwitcher";
import { useAuth } from "@/lib/auth";
import { useOnlineStatus } from "@/lib/offline";
import { colors, radius, shadows, spacing, typography } from "@/theme/tokens";

interface RoleDashboardShellProps {
  title: string;
  roleLabel: string;
  subtitle?: string;
  children?: React.ReactNode;
}

export function RoleDashboardShell({ title, roleLabel, subtitle, children }: RoleDashboardShellProps) {
  const { t } = useTranslation();
  const { user, signOut } = useAuth();
  const router = useRouter();
  const isOnline = useOnlineStatus();

  return (
    <View style={styles.root}>
      {/* Top Navigation Bar */}
      <View style={styles.navbar}>
        <View style={styles.navInner}>
          <View style={styles.brandRow}>
            <View style={styles.logoMark}>
              <Ionicons name="leaf" size={18} color={colors.textOnPrimary} />
            </View>
            <View>
              <Text style={styles.brandName}>KrishiConnect</Text>
              <Text style={styles.brandSub}>Karnataka Agricultural Pilot</Text>
            </View>
          </View>

          <View style={styles.navActions}>
            <LanguageSwitcher />
            <Button
              title={t("nav.alerts")}
              icon="notifications-outline"
              variant="secondary"
              onPress={() => router.push("/notifications" as never)}
            />
            <Button
              title={t("nav.support")}
              icon="help-circle-outline"
              variant="outline"
              onPress={() => router.push("/support" as never)}
            />
            <Button
              title="Privacy"
              icon="lock-closed-outline"
              variant="outline"
              onPress={() => router.push("/privacy" as never)}
            />
            <Button title={t("logout")} icon="log-out-outline" variant="outline" onPress={signOut} />
          </View>
        </View>
      </View>

      {!isOnline ? (
        <View
          accessibilityRole="alert"
          style={{ backgroundColor: colors.accentLight, paddingVertical: spacing.xs + 2, paddingHorizontal: spacing.md }}
        >
          <Text style={{ color: colors.warning, fontWeight: "700", textAlign: "center", fontSize: 13 }}>
            {t("offlineBanner")}
          </Text>
        </View>
      ) : null}

      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        {/* Hero Role Header */}
        <View style={styles.heroBanner}>
          <View style={styles.heroContent}>
            <Badge label={roleLabel} tone="green" icon="shield-checkmark-outline" />
            <Text style={styles.heroTitle}>{title}</Text>
            <Text style={styles.heroSubtitle}>
              {subtitle ||
                `${t("dashboard.welcome")}, ${user?.full_name || ""}${
                  user?.district ? ` • ${user.district}` : ""
                }`}
            </Text>
            {user?.role ? (
              <Text style={{ color: colors.primaryLight, fontSize: 12, marginTop: 4 }}>
                {t(`onboarding.${user.role}`)}
              </Text>
            ) : null}
          </View>
        </View>

        {children}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: colors.background,
  },
  navbar: {
    backgroundColor: colors.surface,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.sm + 4,
    ...shadows.card,
  },
  navInner: {
    maxWidth: 1140,
    width: "100%",
    alignSelf: "center",
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    alignItems: "center",
    gap: spacing.sm,
  },
  brandRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.sm,
  },
  logoMark: {
    width: 36,
    height: 36,
    borderRadius: radius.md,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  brandName: {
    fontSize: 18,
    fontWeight: "800",
    color: colors.primary,
    letterSpacing: -0.3,
  },
  brandSub: {
    fontSize: 11,
    color: colors.textMuted,
    fontWeight: "600",
  },
  navActions: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.xs + 2,
    flexShrink: 1,
    maxWidth: "100%",
  },
  screen: {
    flex: 1,
  },
  container: {
    padding: spacing.lg,
    maxWidth: 1140,
    width: "100%",
    alignSelf: "center",
    gap: spacing.md + 4,
    paddingBottom: spacing.xxl,
  },
  heroBanner: {
    backgroundColor: colors.primaryLight,
    borderRadius: radius.xl,
    borderWidth: 1,
    borderColor: colors.primarySoft,
    padding: spacing.lg,
  },
  heroContent: {
    gap: spacing.xs + 2,
  },
  heroTitle: {
    ...typography.title,
    color: colors.primaryDark,
  },
  heroSubtitle: {
    ...typography.body,
    color: colors.textSecondary,
  },
});
