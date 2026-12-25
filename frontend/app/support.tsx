import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Redirect, useRouter } from "expo-router";
import React, { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Pressable, ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";
import { z } from "zod";

import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { apiRequest, LanguageCode } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { startVoiceRecognition } from "@/lib/voice";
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

const CATEGORIES = ["general", "order_issue", "payment_refund", "delivery", "farmtrust"] as const;
const PRIORITIES = ["low", "medium", "high"] as const;

export default function SharedSupportScreen() {
  const { user, accessToken, isLoading } = useAuth();
  const { i18n } = useTranslation();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [voiceNote, setVoiceNote] = useState<string | null>(null);
  const [category, setCategory] = useState<(typeof CATEGORIES)[number]>("general");
  const [priority, setPriority] = useState<(typeof PRIORITIES)[number]>("medium");

  const ticketsQuery = useQuery({
    queryKey: ["support", "my-tickets"],
    queryFn: () => apiRequest<SupportTicket[]>("/support/my-tickets", { token: accessToken }),
    enabled: Boolean(accessToken),
  });

  const { control, handleSubmit, reset, setValue, getValues, formState: { errors } } = useForm<TicketForm>({
    resolver: zodResolver(ticketSchema),
    defaultValues: { subject: "", description: "" },
  });

  const handleVoiceDescription = () => {
    setVoiceNote(null);
    const lang = ((i18n.language as LanguageCode) || "en") as LanguageCode;
    startVoiceRecognition(
      lang,
      (transcript) => {
        const cur = getValues("description");
        setValue("description", cur ? `${cur} ${transcript}` : transcript);
      },
      (msg) => setVoiceNote(msg)
    );
  };

  const createMutation = useMutation({
    mutationFn: (vals: TicketForm) =>
      apiRequest("/support/tickets", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({ ...vals, category, priority }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["support", "my-tickets"] });
      reset();
    },
  });

  if (!isLoading && !user) {
    return <Redirect href="/(auth)/login" />;
  }

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
      <View style={styles.topBar}>
        <Button title="← Back" variant="outline" onPress={() => router.back()} />
        <Text style={typography.title}>Support & Disputes</Text>
      </View>

      <Card>
        <Text style={[typography.caption, { fontWeight: "700", marginBottom: 4 }]}>Category & Priority</Text>
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6, marginBottom: spacing.sm }}>
          {CATEGORIES.map((c) => (
            <Pressable
              key={c}
              onPress={() => setCategory(c)}
              style={{
                paddingHorizontal: 10,
                paddingVertical: 6,
                borderRadius: radius.full,
                backgroundColor: category === c ? colors.primary : colors.surfaceMuted,
              }}
            >
              <Text style={{ color: category === c ? colors.textOnPrimary : colors.text, fontSize: 12, fontWeight: "600" }}>
                {c.replace("_", " ")}
              </Text>
            </Pressable>
          ))}
        </View>
        <View style={{ flexDirection: "row", gap: 6, marginBottom: spacing.sm }}>
          {PRIORITIES.map((p) => (
            <Pressable
              key={p}
              onPress={() => setPriority(p)}
              style={{
                paddingHorizontal: 10,
                paddingVertical: 6,
                borderRadius: radius.full,
                backgroundColor: priority === p ? colors.primaryDark : colors.surfaceMuted,
              }}
            >
              <Text style={{ color: priority === p ? colors.textOnPrimary : colors.text, fontSize: 12, fontWeight: "600" }}>
                Priority: {p}
              </Text>
            </Pressable>
          ))}
        </View>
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
        {voiceNote ? <Text style={[typography.caption, { marginBottom: spacing.xs }]}>{voiceNote}</Text> : null}
        <View style={{ marginBottom: spacing.xs }}>
          <Button title="🎤 Voice Describe Issue" variant="outline" onPress={handleVoiceDescription} />
        </View>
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
