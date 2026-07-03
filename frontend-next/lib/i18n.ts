// EN / සිංහල UI strings. The `language` value is also sent to the API so the
// agents respond in the chosen language.

import type { Language } from "./types";

export interface Strings {
  brand: string;
  tagline: string;
  anonymousPill: string;
  leaveQuickly: string;
  banner: string;
  subtitle: string;
  placeholder: string;
  send: string;
  thinking: string[]; // cycled while the (~90s) turn runs
  // empty-state agent presence
  presenceTitle: string;
  presenceSub: string;
  agentOpening: string;
  inputReassure: string;
  // insight panel
  panelTitle: string;
  panelSub: string;
  panelPreview: string;
  panelHide: string;
  areaDetected: string;
  areaNote: string;
  riskLevel: string;
  riskNote: string;
  reasoning: string;
  boundary: string;
  riskScale: { low: string; medium: string; high: string; critical: string };
  // reasoning step labels (keyed loosely by trace token)
  steps: {
    safety: string;
    triage: string;
    risk: string;
    intake: string;
    retrieval: string;
    retrievalFallback: string;
    guidance: string;
    revise: string;
    critic: string;
    crisis: string;
    ready: string;
  };
  // guidance section headings
  g: {
    situation: string;
    rights: string;
    evidenceDo: string;
    evidenceDont: string;
    support: string;
    actionPlan: string;
    reporting: string;
    lawyer: string;
    safety: string;
    sources: string;
  };
  apKeys: Record<string, string>;
  apiError: string;
}

export const STRINGS: Record<Language, Strings> = {
  en: {
    brand: "AVJNS - Justice Navigation",
    tagline: "a private space to talk",
    anonymousPill: "Anonymous",
    leaveQuickly: "Leave quickly",
    banner:
      "If you are in immediate danger, contact your local emergency services or a trusted person now.",
    subtitle: "Anonymous · listening · leave anytime",
    placeholder: "Type what's on your mind…",
    send: "Send",
    thinking: [
      "Listening…",
      "Checking your safety first…",
      "Understanding the situation…",
      "Finding relevant information…",
      "Reviewing for safety before replying…",
    ],
    presenceTitle: "You're in a private space",
    presenceSub: "Anonymous · listening · leave anytime",
    agentOpening:
      "Take your time. You can tell me what's happening in your own words. There's no need to share your name or anything that identifies you.",
    inputReassure:
      "You can stop, leave, or change the subject anytime. You're in control here.",
    panelTitle: "What I'm noticing",
    panelSub: "Live as we talk. You can always correct me.",
    panelPreview: "Preview agent activity",
    panelHide: "Hide agent activity",
    areaDetected: "Area detected",
    areaNote: "Soft match, not a label you have to accept. Tell me if it's off.",
    riskLevel: "Risk level",
    riskNote:
      "Re-checked every message. If anything urgent comes up, safety guidance comes first.",
    reasoning: "Reasoning",
    boundary:
      "I share information, not legal advice. I'm not a lawyer, court, or the police, and I can't act for you. For anything official, I'll point you to verified sources.",
    riskScale: { low: "Low", medium: "Medium", high: "High", critical: "Critical" },
    steps: {
      safety: "Scanned for immediate danger",
      triage: "Read your situation",
      risk: "Assessed risk level",
      intake: "Working out what to ask",
      retrieval: "Searched the knowledge base",
      retrievalFallback: "Broadened the search",
      guidance: "Preparing rights & safe next steps",
      revise: "Revising for safety",
      critic: "Cross-checked the sources",
      crisis: "Preparing a safe response",
      ready: "Ready",
    },
    g: {
      situation: "Situation",
      rights: "What this may involve",
      evidenceDo: "Evidence to keep",
      evidenceDont: "Evidence to avoid",
      support: "Support routes (verify contacts)",
      actionPlan: "Action plan",
      reporting: "If you report",
      lawyer: "Needs a lawyer",
      safety: "Safety reminder",
      sources: "Sources",
    },
    apKeys: {
      now: "Now",
      "24_72h": "Next 24–72 hours",
      weeks: "Coming weeks",
      long_term: "Longer term",
    },
    apiError:
      "Could not reach the assistant. Make sure the backend is running on :8000.",
  },
  si: {
    brand: "AVJNS - Justice Navigation",
    tagline: "කතා කිරීමට පෞද්ගලික ඉඩක්",
    anonymousPill: "නිර්නාමික",
    leaveQuickly: "ඉක්මනින් පිටවන්න",
    banner:
      "ඔබ ක්ෂණික අනතුරක සිටී නම්, දැන්ම ඔබේ ප්‍රදේශයේ හදිසි සේවා හෝ විශ්වාසවන්ත අයෙකු සම්බන්ධ කරගන්න.",
    subtitle: "නිර්නාමික · අසා සිටිමි · ඕනෑම විට පිටවන්න",
    placeholder: "ඔබේ සිතේ ඇති දේ ලියන්න…",
    send: "යවන්න",
    thinking: [
      "අසා සිටිමි…",
      "මුලින්ම ඔබේ ආරක්ෂාව පරීක්ෂා කරමි…",
      "තත්ත්වය තේරුම් ගනිමි…",
      "අදාළ තොරතුරු සොයමි…",
      "පිළිතුරට පෙර ආරක්ෂාව සමාලෝචනය කරමි…",
    ],
    presenceTitle: "ඔබ පෞද්ගලික ඉඩක සිටී",
    presenceSub: "නිර්නාමික · අසා සිටිමි · ඕනෑම විට පිටවන්න",
    agentOpening:
      "ඔබට කාලය ගන්න. සිදුවන්නේ කුමක්දැයි ඔබේම වචනවලින් කියන්න පුළුවන්. ඔබේ නම හෝ ඔබව හඳුනාගත හැකි කිසිවක් බෙදාගත යුතු නැත.",
    inputReassure:
      "ඔබට ඕනෑම විට නැවැත්විය, පිටවිය, හෝ මාතෘකාව වෙනස් කළ හැක. මෙහි පාලනය ඔබ සතුය.",
    panelTitle: "මම දකින දේ",
    panelSub: "අප කතා කරන විට සජීවීව. ඔබට සෑම විටම මා නිවැරදි කළ හැක.",
    panelPreview: "නියෝජිත ක්‍රියාකාරකම් පෙරදසුන",
    panelHide: "නියෝජිත ක්‍රියාකාරකම් සඟවන්න",
    areaDetected: "හඳුනාගත් ක්ෂේත්‍රය",
    areaNote: "මෘදු ගැළපීමක්, ඔබ පිළිගත යුතු ලේබලයක් නොවේ. වැරදි නම් කියන්න.",
    riskLevel: "අවදානම් මට්ටම",
    riskNote:
      "සෑම පණිවිඩයකම නැවත පරීක්ෂා කෙරේ. හදිසි යමක් ඇති වුවහොත්, ආරක්ෂණ මඟපෙන්වීම මුලින්ම.",
    reasoning: "තර්කනය",
    boundary:
      "මම තොරතුරු බෙදමි, නීති උපදෙස් නොවේ. මම නීතිඥයෙක්, උසාවියක් හෝ පොලිසියක් නොවේ, ඔබ වෙනුවෙන් ක්‍රියා කළ නොහැක. නිල දේ සඳහා, සත්‍යාපිත මූලාශ්‍ර වෙත යොමු කරමි.",
    riskScale: { low: "අඩු", medium: "මධ්‍යම", high: "ඉහළ", critical: "තීරණාත්මක" },
    steps: {
      safety: "ක්ෂණික අනතුර සඳහා පරීක්ෂා කළා",
      triage: "ඔබේ තත්ත්වය කියෙව්වා",
      risk: "අවදානම් මට්ටම තක්සේරු කළා",
      intake: "අසන්නේ කුමක්දැයි තීරණය කරමි",
      retrieval: "දැනුම් පදනම සෙව්වා",
      retrievalFallback: "සෙවීම පුළුල් කළා",
      guidance: "අයිතිවාසිකම් සහ ආරක්ෂිත පියවර සූදානම් කරමි",
      revise: "ආරක්ෂාව සඳහා සංශෝධනය කරමි",
      critic: "මූලාශ්‍ර හරස් පරීක්ෂා කළා",
      crisis: "ආරක්ෂිත පිළිතුරක් සූදානම් කරමි",
      ready: "සූදානම්",
    },
    g: {
      situation: "තත්ත්වය",
      rights: "මෙයට සම්බන්ධ විය හැකි දේ",
      evidenceDo: "තබාගත යුතු සාක්ෂි",
      evidenceDont: "වළක්වා ගත යුතු සාක්ෂි",
      support: "සහාය මාර්ග (සම්බන්ධතා සත්‍යාපනය කරන්න)",
      actionPlan: "ක්‍රියා සැලැස්ම",
      reporting: "ඔබ වාර්තා කරන්නේ නම්",
      lawyer: "නීතිඥයෙකු අවශ්‍යයි",
      safety: "ආරක්ෂණ සිහිකැඳවීම",
      sources: "මූලාශ්‍ර",
    },
    apKeys: {
      now: "දැන්",
      "24_72h": "පැය 24–72 තුළ",
      weeks: "එන සති",
      long_term: "දිගුකාලීන",
    },
    apiError:
      "සහායක වෙත ළඟා විය නොහැකි විය. පසුබිම් සේවාව :8000 හි ක්‍රියාත්මක දැයි පරීක්ෂා කරන්න.",
  },
};
