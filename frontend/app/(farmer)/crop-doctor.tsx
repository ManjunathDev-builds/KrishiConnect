import * as ImagePicker from "expo-image-picker";
import { useMutation } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { useTranslation } from "react-i18next";
import { ScrollView, StyleSheet, Text, View } from "react-native";

import { RoleGuard } from "@/components/auth/RoleGuard";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LanguageSwitcher } from "@/components/ui/LanguageSwitcher";
import { apiRequest, ApiError, LanguageCode } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { speakText, startVoiceRecognition } from "@/lib/voice";
import { colors, spacing, typography } from "@/theme/tokens";

interface CropDoctorResponse {
  answer: string;
  preventive_steps: string[];
  confidence_note: string;
  disclaimer: string;
  language: LanguageCode;
  provider: string;
  service_status?: string;
  is_external_ai_configured: boolean;
  expert_referral_recommended?: boolean;
}

export default function CropDoctorScreen() {
  const { i18n } = useTranslation();
  const { accessToken, user } = useAuth();
  const router = useRouter();

  const [cropName, setCropName] = useState("Tomato");
  const [question, setQuestion] = useState("");
  const [attachedImageName, setAttachedImageName] = useState<string | null>(null);
  const [voiceMessage, setVoiceMessage] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const lang = ((i18n.language as LanguageCode) || "en") as LanguageCode;

  const askMutation = useMutation({
    mutationFn: () =>
      apiRequest<CropDoctorResponse>("/ai/crop-doctor", {
        method: "POST",
        token: accessToken,
        body: JSON.stringify({
          crop_name: cropName,
          question,
          district: user?.district || "Karnataka",
          language: lang,
          has_image: Boolean(attachedImageName),
        }),
      }),
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Failed to reach AI Crop Doctor."),
  });

  const handleAttachPhoto = async () => {
    const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ["images"], quality: 0.7 });
    if (!res.canceled && res.assets[0]) {
      setAttachedImageName(res.assets[0].fileName || "plant-sample.jpg");
    }
  };

  const handleVoiceInput = () => {
    setVoiceMessage(null);
    startVoiceRecognition(
      lang,
      (transcript) => setQuestion((prev) => (prev ? `${prev} ${transcript}` : transcript)),
      (msg) => setVoiceMessage(msg)
    );
  };

  return (
    <RoleGuard allowedRole="farmer">
      <ScrollView style={styles.screen} contentContainerStyle={styles.container}>
        <View style={styles.topBar}>
          <Button title="← Back" variant="outline" onPress={() => router.back()} />
          <Text style={typography.title}>AI Crop Doctor</Text>
          <LanguageSwitcher />
        </View>

        <Card style={{ gap: spacing.xs }}>
          {errorMsg ? <Text style={styles.errorBox}>{errorMsg}</Text> : null}
          {voiceMessage ? <Text style={typography.caption}>{voiceMessage}</Text> : null}

          <Input label="Crop Name" value={cropName} onChangeText={setCropName} placeholder="Tomato, Ragi, Paddy..." />
          <Input
            label="Describe symptoms or ask a question"
            value={question}
            onChangeText={setQuestion}
            multiline
            placeholder="Yellow spots on leaves, pest activity, watering advice..."
          />

          <View style={styles.actionsRow}>
            <Button title="🎤 Voice Input" variant="secondary" onPress={handleVoiceInput} />
            <Button
              title={attachedImageName ? `📷 ${attachedImageName}` : "📷 Attach Photo"}
              variant="outline"
              onPress={handleAttachPhoto}
            />
            <Button
              title="Ask Crop Doctor"
              onPress={() => {
                setErrorMsg(null);
                askMutation.mutate();
              }}
              loading={askMutation.isPending}
              disabled={question.trim().length < 3}
            />
          </View>
        </Card>

        {askMutation.data ? (
          <Card style={{ gap: spacing.sm }}>
            <View style={styles.rowBetween}>
              <Text style={typography.heading}>Advisory Guidance</Text>
              <Button
                title="🔊 Listen"
                variant="outline"
                onPress={() => {
                  const ok = speakText(askMutation.data.answer, askMutation.data.language);
                  if (!ok) setVoiceMessage("Spoken playback is available on supported web browsers; full text is shown below.");
                }}
              />
            </View>
            <Text style={typography.body}>{askMutation.data.answer}</Text>

            <Text style={typography.subheading}>Recommended Preventive Steps</Text>
            {askMutation.data.preventive_steps.map((step, idx) => (
              <Text key={idx} style={typography.body}>
                {idx + 1}. {step}
              </Text>
            ))}

            <Text style={typography.caption}>{askMutation.data.confidence_note}</Text>
            <View style={styles.disclaimerBox}>
              <Text style={styles.disclaimerText}>{askMutation.data.disclaimer}</Text>
            </View>
          </Card>
        ) : null}
      </ScrollView>
    </RoleGuard>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { padding: spacing.lg, maxWidth: 820, width: "100%", alignSelf: "center", gap: spacing.md },
  topBar: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: spacing.sm },
  actionsRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  errorBox: { backgroundColor: colors.dangerLight, color: colors.danger, padding: spacing.sm, borderRadius: 8 },
  disclaimerBox: { backgroundColor: colors.accentLight, padding: spacing.sm, borderRadius: 8 },
  disclaimerText: { fontSize: 12, color: colors.warning, fontWeight: "600" },
});
