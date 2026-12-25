import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React from "react";
import { Controller, useForm } from "react-hook-form";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";
import { z } from "zod";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { colors, radius, spacing, typography } from "@/theme/tokens";

interface SupportTicket {
  id: string;
  subject: string;
  description: string;
  status: string;
  resolution_notes: string | null;
}

const ticketSchema = z.object({
  subject: z.string().min(3, "Enter a subject"),
  description: z.string().min(5, "Describe your issue"),
});

type TicketForm = z.infer<typeof ticketSchema>;

export default function ConsumerSupportScreen() {
  const { accessToken } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();

  const ticketsQuery = useQuery({
    queryKey: ["support", "my-tickets"],
    queryFn: () => apiRequest<SupportTicket[]>("/support/my-tickets", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const { control, handleSubmit, reset, formState: { errors } } = useForm<TicketForm>({
    resolver: zodResolver(ticketSchema),
    defaultValues: { subject: "", description: "" },
  });

  const createMutation = useMutation({
    mutationFn: (vals: TicketForm) =>
      apiRequest("/support/tickets", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify(vals),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["support", "my-tickets"] });
      reset();
    },
  });

  return (
    <RoleGuard allowedRole="consumer">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>Support & Disputes</Text>
        </View>

        <Card>
          <Controller
            control={control}
            name="subject"
            render={({ field: { onChange, value } }) => (
              <Input label="Subject" value={value} onChangeText={onChange} error={errors.subject?.message} />
            )}
          />
          <Controller
            control={control}
            name="description"
            render={({ field: { onChange, value } }) => (
              <Input
                label="Description"
                value={value}
                onChangeText={onChange}
                multiline
                error={errors.description?.message}
              />
            )}
          />
          <Button
            title="Submit Support Ticket"
            onPress={handleSubmit((vals) => createMutation.mutate(vals))}
            loading={createMutation.isPending}
          />
        </Card>

        <Card style={{ gap: spacing.sm }}>
          <Text style={typography.heading}>My Tickets</Text>
          {ticketsQuery.isLoading ? (
            <ActivityIndicator color={colors.primary} />
          ) : (
            (ticketsQuery.data || []).map((t) => (
              <View key={t.id} style={styles.row}>
                <View style={styles.rowBetween}>
                  <Text style={typography.subheading}>{t.subject}</Text>
                  <Text style={styles.badge}>{t.status}</Text>
                </View>
                <Text style={typography.caption}>{t.description}</Text>
                {t.resolution_notes ? (
                  <Text style={{ color: colors.primaryDark, fontSize: 12 }}>Resolution: {t.resolution_notes}</Text>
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
  row: { paddingVertical: spacing.sm, borderBottomWidth: 1, borderBottomColor: colors.surfaceMuted, gap: 4 },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  badge: {
    fontSize: 11,
    fontWeight: "700",
    color: colors.primaryDark,
    backgroundColor: colors.primaryLight,
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: radius.full,
    textTransform: "uppercase",
  },
});
