import React from "react";
import { StyleSheet, View, ViewStyle } from "react-native";

import { colors, radius, shadows, spacing } from "@/theme/tokens";

export function Card({
  children,
  style,
  elevated = false,
}: {
  children: React.ReactNode;
  style?: ViewStyle;
  elevated?: boolean;
}) {
  return <View style={[styles.card, elevated && shadows.elevated, style]}>{children}</View>;
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.md + 2,
    ...shadows.card,
  },
});
