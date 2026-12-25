import { Ionicons } from "@expo/vector-icons";
import { Redirect, useRouter } from "expo-router";
import React from "react";
import { useTranslation } from "react-i18next";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";

import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { LanguageSwitcher } from "@/components/ui/LanguageSwitcher";
import { UserRole } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, shadows, spacing, typography } from "@/theme/tokens";

export function roleToRoute(role: UserRole): string {
  switch (role) {
    case "farmer":
      return "/(farmer)";
    case "consumer":
      return "/(consumer)";
    case "business":
      return "/(business)";
    case "logistics":
      return "/(logistics)";
    case "owner":
      return "/(owner)";
  }
}

const PILLARS: { icon: keyof typeof Ionicons.glyphMap; title: string; desc: string }[] = [
  {
    icon: "git-network-outline",
    title: "Smart Demand-Supply Matching",
    desc: "Compare verified farmers by landed cost, quality grade, and distance — choose Smart Match, Choose Your Farmer, or Custom Mix.",
  },
  {
    icon: "shield-checkmark-outline",
    title: "FarmTrust Lot Verification",
    desc: "Independent product-lot inspection records with transparent quality scores, lot codes, and zero unverified claims.",
  },
  {
    icon: "car-outline",
    title: "Low-Cost Rural Logistics",
    desc: "Optimized direct farm pickups, Village Collection Centres, and Regional Hubs that minimize transport expenses.",
  },
];

const ROLES: { icon: keyof typeof Ionicons.glyphMap; title: string; desc: string }[] = [
  { icon: "leaf-outline", title: "Farmer", desc: "List harvests, manage stock, request FarmTrust & access AI Crop Doctor." },
  { icon: "basket-outline", title: "Consumer", desc: "Post crop needs, compare farmers & order with split-delivery control." },
  { icon: "business-outline", title: "Business Buyer", desc: "Submit bulk B2B requirements, source multi-farmer lots & track POs." },
  { icon: "cube-outline", title: "Logistics Partner", desc: "Claim farm-to-hub deliveries, update stages & track fleet earnings." },
];

export default function Index() {
  const { user, isLoading } = useAuth();
  const router = useRouter();
  const { t } = useTranslation();

  if (isLoading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color={colors.primary} />
      </View>
    );
  }

  if (user) {
    return <Redirect href={roleToRoute(user.role) as never} />;
  }

  return (
    <View style={styles.root}>
      {/* Top Navbar */}
      <View style={styles.navbar}>
        <View style={styles.navInner}>
          <View style={styles.brandRow}>
            <View style={styles.logoMark}>
              <Ionicons name="leaf" size={20} color={colors.textOnPrimary} />
            </View>
            <View>
              <Text style={styles.brandTitle}>{t("appName")}</Text>
              <Text style={styles.brandSub}>Demand-Driven AgriTech • Karnataka Pilot</Text>
            </View>
          </View>
          <View style={styles.navActions}>
            <LanguageSwitcher />
            <Button title={t("login")} variant="outline" onPress={() => router.push("/(auth)/login")} />
            <Button title={t("register")} icon="arrow-forward" onPress={() => router.push("/(auth)/register")} />
          </View>
        </View>
      </View>

      <ScrollView contentContainerStyle={styles.scrollContent}>
        {/* Hero Banner */}
        <View style={styles.hero}>
          <Badge label="Karnataka Pilot Live • Multi-Role Platform" tone="green" icon="sparkles-outline" />
          <Text style={styles.heroTitle}>
            Connecting Indian Farmers Directly to Real Demand.
          </Text>
          <Text style={styles.heroSubtitle}>
            {t("tagline")}. Farmers list harvests, buyers specify exact needs, FarmTrust verifies every lot, and smart logistics keeps delivery affordable.
          </Text>
          <View style={styles.heroCtas}>
            <Button
              title="Get Started Free"
              icon="rocket-outline"
              onPress={() => router.push("/(auth)/register")}
            />
            <Button
              title="Sign In to Dashboard"
              icon="log-in-outline"
              variant="outline"
              onPress={() => router.push("/(auth)/login")}
            />
          </View>
        </View>

        {/* Core Pillars */}
        <View style={styles.section}>
          <Text style={typography.title}>Built for Transparency & Control</Text>
          <View style={styles.grid}>
            {PILLARS.map((p) => (
              <Card key={p.title} style={styles.pillarCard}>
                <View style={styles.iconBox}>
                  <Ionicons name={p.icon} size={22} color={colors.primary} />
                </View>
                <Text style={typography.heading}>{p.title}</Text>
                <Text style={typography.caption}>{p.desc}</Text>
              </Card>
            ))}
          </View>
        </View>

        {/* Role Experiences */}
        <View style={styles.section}>
          <Text style={typography.title}>Dedicated Experience for Every Role</Text>
          <View style={styles.grid}>
            {ROLES.map((r) => (
              <Card key={r.title} style={styles.roleCard}>
                <View style={styles.roleHeader}>
                  <View style={styles.iconBoxWarm}>
                    <Ionicons name={r.icon} size={20} color={colors.accent} />
                  </View>
                  <Text style={typography.subheading}>{r.title}</Text>
                </View>
                <Text style={typography.caption}>{r.desc}</Text>
              </Card>
            ))}
          </View>
        </View>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: colors.background },
  root: { flex: 1, backgroundColor: colors.background },
  navbar: {
    backgroundColor: colors.surface,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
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
  brandRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  logoMark: {
    width: 40,
    height: 40,
    borderRadius: radius.md,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  brandTitle: { fontSize: 19, fontWeight: "800", color: colors.primary },
  brandSub: { fontSize: 11, color: colors.textMuted, fontWeight: "600" },
  navActions: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.xs + 2,
    flexShrink: 1,
    maxWidth: "100%",
  },
  scrollContent: {
    padding: spacing.lg,
    maxWidth: 1140,
    width: "100%",
    alignSelf: "center",
    gap: spacing.xl,
    paddingBottom: spacing.xxl,
  },
  hero: {
    backgroundColor: colors.primaryLight,
    borderRadius: radius.xl,
    borderWidth: 1,
    borderColor: colors.primarySoft,
    padding: spacing.xl,
    gap: spacing.md,
    ...shadows.elevated,
  },
  heroTitle: { ...typography.hero, color: colors.primaryDark, maxWidth: 720 },
  heroSubtitle: { ...typography.body, color: colors.textSecondary, maxWidth: 680, fontSize: 16 },
  heroCtas: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm, marginTop: spacing.xs },
  section: { gap: spacing.md },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: spacing.md },
  pillarCard: { flexGrow: 1, flexBasis: 280, gap: spacing.sm },
  roleCard: { flexGrow: 1, flexBasis: 230, gap: spacing.xs + 2 },
  roleHeader: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  iconBox: {
    width: 44,
    height: 44,
    borderRadius: radius.md,
    backgroundColor: colors.primaryLight,
    alignItems: "center",
    justifyContent: "center",
  },
  iconBoxWarm: {
    width: 38,
    height: 38,
    borderRadius: radius.md,
    backgroundColor: colors.accentLight,
    alignItems: "center",
    justifyContent: "center",
  },
});
