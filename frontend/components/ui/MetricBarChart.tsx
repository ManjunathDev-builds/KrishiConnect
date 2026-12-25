import React from "react";
import { StyleSheet, Text, View } from "react-native";

import { colors, radius, spacing, typography } from "@/theme/tokens";

export interface MetricBarItem {
  label: string;
  value: number;
  valueLabel?: string;
}

export function MetricBarChart({
  title,
  items,
  barColor = colors.primary,
}: {
  title: string;
  items: MetricBarItem[];
  barColor?: string;
}) {
  if (items.length === 0) return null;
  const maxVal = Math.max(1, ...items.map((i) => Math.max(0, i.value)));

  return (
    <View style={styles.wrap}>
      <Text style={typography.subheading}>{title}</Text>
      {items.map((item, idx) => {
        const pct = Math.min(100, Math.max(4, Math.round((Math.max(0, item.value) / maxVal) * 100)));
        return (
          <View key={`${item.label}-${idx}`} style={styles.row}>
            <View style={styles.labelRow}>
              <Text style={typography.caption}>{item.label}</Text>
              <Text style={[typography.caption, { fontWeight: "700", color: colors.text }]}>
                {item.valueLabel ?? item.value.toFixed(2)}
              </Text>
            </View>
            <View style={styles.track}>
              <View style={[styles.fill, { width: `${pct}%`, backgroundColor: barColor }]} />
            </View>
          </View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs + 2 },
  row: { gap: 4 },
  labelRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  track: {
    height: 10,
    borderRadius: radius.full,
    backgroundColor: colors.surfaceMuted,
    overflow: "hidden",
  },
  fill: { height: 10, borderRadius: radius.full },
});
