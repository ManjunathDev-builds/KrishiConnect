import React from "react";
import { Platform, StyleSheet, Text, View } from "react-native";

import { apiRequest } from "@/lib/api";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { colors, spacing, typography } from "@/theme/tokens";

interface ErrorBoundaryProps {
  children: React.ReactNode;
  screenName?: string;
}

interface ErrorBoundaryState {
  hasError: boolean;
  errorMessage: string;
}

function sanitizeClientMessage(raw: string): string {
  return raw
    .replace(/(password|token|secret|authorization|api[_-]?key)\s*[:=]\s*[^\s,;]+/gi, "$1=[REDACTED]")
    .replace(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g, "[REDACTED_EMAIL]")
    .slice(0, 500);
}

export class ErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false, errorMessage: "" };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      errorMessage: sanitizeClientMessage(error?.message || "Unexpected rendering error"),
    };
  }

  componentDidCatch(error: Error): void {
    const safeMsg = sanitizeClientMessage(error?.message || "Unexpected rendering error");
    apiRequest("/monitoring/client-error", {
      method: "POST",
      body: JSON.stringify({
        message: safeMsg,
        screen: this.props.screenName || "root",
        platform: Platform.OS,
        app_version: "1.0.0",
      }),
    }).catch(() => {
      // Never throw from error reporting
    });
  }

  handleReset = (): void => {
    this.setState({ hasError: false, errorMessage: "" });
  };

  render(): React.ReactNode {
    if (this.state.hasError) {
      return (
        <View style={styles.container}>
          <Card style={styles.card}>
            <Text style={styles.title}>Something went wrong</Text>
            <Text style={styles.subtitle}>
              The issue has been logged without personal details. You can safely reload this screen.
            </Text>
            <Text style={styles.detail}>{this.state.errorMessage}</Text>
            <Button title="Reload Screen" icon="refresh-outline" onPress={this.handleReset} />
          </Card>
        </View>
      );
    }
    return this.props.children;
  }
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
    justifyContent: "center",
    padding: spacing.lg,
  },
  card: {
    gap: spacing.md,
  },
  title: {
    ...typography.heading,
    color: colors.text,
  },
  subtitle: {
    ...typography.body,
    color: colors.textMuted,
  },
  detail: {
    ...typography.caption,
    color: colors.danger,
  },
});
