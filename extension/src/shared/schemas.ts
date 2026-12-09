export interface ExtractedJobContent {
  page_url: string;
  page_title: string;
  job_title: string;
  company_name: string;
  location: string;
  employment_type: string;
  job_description: string;
  extraction_source: "json_ld" | "meta_tags" | "platform_adapter" | "generic_dom";
  extraction_confidence: number;
}

export interface DetectedField {
  field_id: string;
  tag: "input" | "textarea" | "select" | "custom_select";
  type: string;
  label: string;
  label_evidence: string;
  name: string;
  id: string;
  placeholder: string;
  autocomplete: string;
  required: boolean;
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
