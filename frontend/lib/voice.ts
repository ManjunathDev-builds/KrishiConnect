import { Platform } from "react-native";

import { LanguageCode } from "@/lib/api";

const LANG_TO_LOCALE: Record<LanguageCode, string> = {
  en: "en-IN",
  kn: "kn-IN",
  hi: "hi-IN",
};

export function speakText(text: string, language: LanguageCode): boolean {
  if (Platform.OS === "web" && typeof window !== "undefined" && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = LANG_TO_LOCALE[language] || "en-IN";
    window.speechSynthesis.speak(utterance);
    return true;
  }
  return false;
}

export function startVoiceRecognition(
  language: LanguageCode,
  onResult: (transcript: string) => void,
  onError: (msg: string) => void
): boolean {
  if (Platform.OS !== "web" || typeof window === "undefined") {
    onError("Voice recognition requires a supported web browser or native speech module.");
    return false;
  }

  const win = window as unknown as {
    SpeechRecognition?: new () => {
      lang: string;
      interimResults: boolean;
      onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
      onerror: (() => void) | null;
      start: () => void;
    };
    webkitSpeechRecognition?: new () => {
      lang: string;
      interimResults: boolean;
      onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
      onerror: (() => void) | null;
      start: () => void;
    };
  };

  const RecognitionCtor = win.SpeechRecognition || win.webkitSpeechRecognition;
  if (!RecognitionCtor) {
    onError("Speech recognition is not supported in this browser.");
    return false;
  }

  const recognition = new RecognitionCtor();
  recognition.lang = LANG_TO_LOCALE[language] || "en-IN";
  recognition.interimResults = false;
  recognition.onresult = (event) => {
    const transcript = event.results?.[0]?.[0]?.transcript;
    if (transcript) {
      onResult(transcript);
    }
  };
  recognition.onerror = () => onError("Could not capture voice input. Please try typing.");
  recognition.start();
  return true;
}
