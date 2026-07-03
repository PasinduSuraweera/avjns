// TypeScript mirrors of the backend Pydantic models (backend/app/state.py).
// Keep these in sync with the API contract.

export type Language = "en" | "si";

export type Category =
  | "child_protection"
  | "womens_rights"
  | "family_law"
  | "unknown";

export type RiskLevel = "low" | "medium" | "high" | "critical";

export interface Message {
  role: "user" | "assistant";
  content: string;
}

export interface Classification {
  primary_category: Category;
  secondary_category: string | null;
  victim_age_band: "under_18" | "adult" | "unknown";
  offender_relationship: string | null;
  confidence: "low" | "medium" | "high";
}

export interface RiskAssessment {
  level: RiskLevel;
  reasons: string[];
}

export interface FinalGuidance {
  situation_plain: string;
  category_focus: string;
  risk: RiskAssessment;
  rights_info: string[];
  evidence_do: string[];
  evidence_dont: string[];
  support_routes: string[];
  // keys: "now", "24_72h", "weeks", "long_term"
  action_plan: Record<string, string[]>;
  reporting_explanation: string[];
  requires_lawyer: string[];
  safety_reminder: string;
  disclaimer: string;
  sources: Array<{ id?: string; instrument?: string; [k: string]: unknown }>;
}

// Interactive intake (the agent asks back with tap-able options + free text).
export interface IntakeQuestion {
  question: string;
  options: string[];
  allow_free_text: boolean;
  gap_key: string;
}

// A post-output next-step the user can pick (the navigation menu).
export interface ActionOption {
  id: string;
  label: string;
}

// One step of the guided "if you choose to report" walkthrough.
export interface ReportingStep {
  step: number;
  total: number;
  title: string;
  body: string;
  can_ask: boolean;
}

// A complaint letter the agent autonomously drafts; the USER submits it.
export interface ComplaintDraft {
  addressed_to: string;
  subject: string;
  body: string;
  includes_personal_details: boolean;
  disclaimer: string;
  offered_details: boolean;
}

// The JSON object carried in the streaming `__AVJNS_META__` trailer.
export interface ChatMeta {
  classification: Classification;
  risk: RiskAssessment;
  final_guidance: FinalGuidance | null;
  trace: string[];
  // agentic UI additions (optional — older servers omit them)
  intake_question?: IntakeQuestion | null;
  action_menu?: ActionOption[];
  reporting_step?: ReportingStep | null;
  complaint?: ComplaintDraft | null;
  phase?: string | null;
}

export interface ChatRequest {
  messages: Message[];
  language: Language;
  action?: string | null;
}
