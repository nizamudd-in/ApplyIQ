export type ExtractionSourceType =
  | "json_ld"
  | "meta_tags"
  | "platform_adapter"
  | "generic_dom"
  | "semantic_dom"
  | "visible_text"
  | "embedded_state"
  | "manual";

export type JdExtractionStatus = "EXTRACTED" | "PARTIAL" | "RECOVERED" | "NOT_FOUND" | "LOW_CONFIDENCE";

export interface ExtractedJobContent {
  page_url: string;
  page_title: string;
  job_title: string;
  company_name: string;
  location: string;
  employment_type: string;
  work_mode: string;
  salary: string;
  experience_requirements: string;
  application_url: string;
  job_description: string;
  responsibilities: string[];
  required_skills: string[];
  preferred_skills: string[];
  qualifications: string[];
  extraction_source: ExtractionSourceType;
  extraction_strategy: string;
  extraction_confidence: number;
  completeness_score: number;
  source_reliability: number;
  jd_status: JdExtractionStatus;
  extraction_timestamp: string;
  original_source_url: string;
  field_evidence: Record<string, string>;
}

export interface DetectedField {
  field_id: string;
  tag: "input" | "textarea" | "select" | "custom_select" | "checkbox_group" | "radio_group";
  type: string;
  control_type?: string;
  label: string;
  label_evidence: string;
  name: string;
  id: string;
  placeholder: string;
  autocomplete: string;
  section_heading?: string;
  section_kind?: "experience" | "education";
  section_index?: number;
  nearby_text?: string;
  required: boolean;
  is_visible?: boolean;
  is_enabled?: boolean;
  has_existing_value?: boolean;
  group_id?: string;
  group_role?: "salutation" | "country_code" | "primary";
  options?: string[];
  is_file_input?: boolean;
}

export interface PageExtractionResult {
  job: ExtractedJobContent;
  fields: DetectedField[];
  warnings: string[];
}
