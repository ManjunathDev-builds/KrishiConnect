"""Provider-independent AI Crop Doctor service.

Uses an abstract provider interface so Gemini, OpenAI, or other providers can be
configured via AI_PROVIDER / AI_API_KEY without changing API or frontend contracts.
"""
from abc import ABC, abstractmethod
from typing import List, Optional

from pydantic import BaseModel, Field

from app.core.config import get_settings


class CropDoctorQuery(BaseModel):
    crop_name: str = Field(min_length=1, max_length=100)
    question: str = Field(min_length=3, max_length=1500)
    symptoms: Optional[str] = Field(default=None, max_length=1000)
    district: Optional[str] = Field(default="Karnataka", max_length=100)
    language: str = Field(default="en", pattern="^(en|kn|hi)$")
    has_image: bool = False


class CropDoctorResponse(BaseModel):
    answer: str
    preventive_steps: List[str]
    confidence_note: str
    disclaimer: str
    language: str
    provider: str
    service_status: str = "local_advisory"
    is_external_ai_configured: bool
    expert_referral_recommended: bool = True


DISCLAIMERS = {
    "en": (
        "Advisory only: AI suggestions may contain uncertainty and are not a guaranteed agricultural "
        "or laboratory diagnosis. Consult your local Krishi Vigyan Kendra (KVK) or agronomist before applying treatments."
    ),
    "kn": (
        "ಸಲಹೆ ಮಾತ್ರ: AI ಸಲಹೆಗಳಲ್ಲಿ ಅನಿಶ್ಚಿತತೆ ಇರಬಹುದು ಮತ್ತು ಇದು ಖಚಿತ ಪ್ರಯೋಗಾಲಯ ರೋಗನಿರ್ಣಯವಲ್ಲ. "
        "ಚಿಕಿತ್ಸೆ ನೀಡುವ ಮೊದಲು ಹತ್ತಿರದ ಕೃಷಿ ವಿಜ್ಞಾನ ಕೇಂದ್ರ (KVK) ಅಥವಾ ಕೃಷಿ ತಜ್ಞರನ್ನು ಸಂಪರ್ಕಿಸಿ."
    ),
    "hi": (
        "केवल सलाह: AI सुझावों में अनिश्चितता हो सकती है और यह गारंटीकृत प्रयोगशाला निदान नहीं है। "
        "उपचार करने से पहले अपने नजदीकी कृषि विज्ञान केंद्र (KVK) या कृषि विशेषज्ञ से परामर्श लें।"
    ),
}


class BaseAIProvider(ABC):
    @abstractmethod
    def analyze(self, query: CropDoctorQuery) -> CropDoctorResponse:
        ...


class LocalAdvisoryAIProvider(BaseAIProvider):
    """Deterministic local agricultural advisory fallback when no external AI key is set."""

    def analyze(self, query: CropDoctorQuery) -> CropDoctorResponse:
        text = f"{query.question} {query.symptoms or ''}".lower()
        crop = query.crop_name.strip()

        if any(k in text for k in ("yellow", "blight", "spot", "fungus", "rot", "wilt", "leaf")):
            if query.language == "kn":
                answer = (
                    f"{crop} ಬೆಳೆಯಲ್ಲಿ ಎಲೆ ಚುಕ್ಕೆ ಅಥವಾ ಶಿಲೀಂಧ್ರ ರೋಗದ ಲಕ್ಷಣಗಳು ಕಾಣಿಸುತ್ತಿರಬಹುದು. "
                    "ಹೆಚ್ಚಿನ ತೇವಾಂಶ ಮತ್ತು ಗಾಳಿಯ ಕೊರತೆಯಿಂದ ಇದು ಹರಡಬಹುದು."
                )
                steps = [
                    "ರೋಗಪೀಡಿತ ಎಲೆಗಳನ್ನು ತೆಗೆದು ನಾಶಪಡಿಸಿ.",
                    "ಸಂಜೆಯ ಸಮಯದಲ್ಲಿ ನೀರು ಹಾಯಿಸುವುದನ್ನು ತಪ್ಪಿಸಿ, ಬೇರಿಗೆ ಮಾತ್ರ ನೀರು ನೀಡಿ.",
                    "ಬೇವಿನ ಎಣ್ಣೆ (Neem oil) ಅಥವಾ ತಜ್ಞರ ಸಲಹೆಯಂತೆ ಶಿಲೀಂಧ್ರನಾಶಕ ಬಳಸಿ.",
                ]
            elif query.language == "hi":
                answer = (
                    f"{crop} की फसल में पत्ती धब्बा या फफूंद रोग के शुरुआती लक्षण हो सकते हैं। "
                    "अधिक नमी से यह तेजी से फैल सकता है।"
                )
                steps = [
                    "संक्रमित पत्तियों को सावधानी से हटा दें।",
                    "पत्तियों पर पानी छिड़कने के बजाय जड़ों के पास सिंचाई करें।",
                    "नीम तेल का छिड़काव करें या KVK से अनुमोदित फफूंदनाशी पूछें।",
                ]
            else:
                answer = (
                    f"Possible fungal leaf spot or early blight symptoms on {crop}. "
                    "High humidity and overhead watering often accelerate spread."
                )
                steps = [
                    "Remove and dispose of heavily affected leaves away from the field.",
                    "Avoid overhead irrigation; water at the root zone in the morning.",
                    "Consider preventive neem oil spray or consult KVK for targeted fungicide.",
                ]
        elif any(k in text for k in ("pest", "aphid", "worm", "borer", "mite", "insect", "whitefly")):
            if query.language == "kn":
                answer = f"{crop} ಬೆಳೆಯಲ್ಲಿ ಕೀಟ ಬಾಧೆ (ರಸ ಹೀರುವ ಕೀಟಗಳು ಅಥವಾ ಹುಳು) ಇರಬಹುದು."
                steps = [
                    "ಹಳದಿ ಅಂಟು ಬಲೆಗಳನ್ನು (Yellow sticky traps) ಎಕರೆಗೆ 8-10 ಅಳವಡಿಸಿ.",
                    "ಬೇವಿನ ಬೀಜದ ಕಷಾಯ (NSKE 5%) ಸಿಂಪಡಿಸಿ.",
                ]
            elif query.language == "hi":
                answer = f"{crop} में कीट प्रकोप (रस चूसने वाले कीट या इल्ली) के संकेत हो सकते हैं।"
                steps = [
                    "खेत में पीले चिपचिपे जाल (Yellow sticky traps) लगाएं।",
                    "नीम आधारित जैविक कीटनाशक (NSKE 5%) का छिड़काव करें।",
                ]
            else:
                answer = f"Symptoms suggest potential pest activity (such as aphids, whiteflies, or borers) on {crop}."
                steps = [
                    "Install yellow/blue sticky traps to monitor and reduce adult pests.",
                    "Apply 5% Neem Seed Kernel Extract (NSKE) as an initial low-risk measure.",
                    "Inspect the underside of leaves early morning before deciding on targeted sprays.",
                ]
        else:
            if query.language == "kn":
                answer = f"{crop} ಬೆಳೆ ಆರೈಕೆಗಾಗಿ ಮಣ್ಣಿನ ತೇವಾಂಶ, ಸಮತೋಲಿತ ಪೋಷಕಾಂಶ ಮತ್ತು ನಿಯಮಿತ ಪರಿಶೀಲನೆ ಅಗತ್ಯ."
                steps = [
                    "ಮಣ್ಣಿನ ಪರೀಕ್ಷೆಯ ಆಧಾರದ ಮೇಲೆ ಗೊಬ್ಬರ ನೀಡಿ.",
                    "ಕಳೆ ನಿರ್ವಹಣೆ ಮತ್ತು ಸರಿಯಾದ ನೀರು ಹರಿದುಹೋಗುವ ವ್ಯವಸ್ಥೆ ಮಾಡಿ.",
                ]
            elif query.language == "hi":
                answer = f"{crop} की स्वस्थ बढ़वार के लिए संतुलित पोषण, जल निकासी और नियमित निगरानी जरूरी है।"
                steps = [
                    "मिट्टी जांच के अनुसार खाद और सूक्ष्म पोषक तत्व दें।",
                    "खेत में जलभराव न होने दें और खरपतवार नियंत्रण रखें।",
                ]
            else:
                answer = (
                    f"General crop care for {crop} in {query.district or 'Karnataka'}: "
                    "maintain balanced soil moisture, drainage, and weekly pest/leaf scouting."
                )
                steps = [
                    "Verify soil moisture before irrigation to prevent root stress.",
                    "Use balanced NPK and organic compost based on a recent soil health card.",
                    "Scout 10–15 plants weekly for early pest or nutrient-deficiency signs.",
                ]

        conf_note = (
            "Preliminary local-advisory match (no external vision/LLM API key configured)."
            if not query.has_image
            else "Image noted; external vision model is not configured, so guidance is based on text symptoms."
        )

        return CropDoctorResponse(
            answer=answer,
            preventive_steps=steps,
            confidence_note=conf_note,
            disclaimer=DISCLAIMERS[query.language],
            language=query.language,
            provider="local_advisory",
            service_status="local_advisory",
            is_external_ai_configured=False,
            expert_referral_recommended=True,
        )


class ExternalUnavailableAIProvider(BaseAIProvider):
    """Honest fallback when an external AI_PROVIDER is selected without AI_API_KEY."""

    def __init__(self, provider_name: str) -> None:
        self.provider_name = provider_name

    def analyze(self, query: CropDoctorQuery) -> CropDoctorResponse:
        return CropDoctorResponse(
            answer=(
                f"External AI provider '{self.provider_name}' is not configured with an API key on the server. "
                "Please consult your local Krishi Vigyan Kendra (KVK) or agricultural officer for diagnosis."
            ),
            preventive_steps=[
                "Inspect affected plants closely and isolate severely diseased leaves.",
                "Contact your nearest Krishi Vigyan Kendra (KVK) or state agriculture helpline.",
            ],
            confidence_note="External AI service unavailable (missing backend API key); no automated diagnosis generated.",
            disclaimer=DISCLAIMERS[query.language],
            language=query.language,
            provider=self.provider_name,
            service_status="external_unavailable",
            is_external_ai_configured=False,
            expert_referral_recommended=True,
        )


def get_ai_provider() -> BaseAIProvider:
    settings = get_settings()
    if settings.AI_PROVIDER != "local" and not settings.AI_API_KEY:
        return ExternalUnavailableAIProvider(settings.AI_PROVIDER)
    return LocalAdvisoryAIProvider()
