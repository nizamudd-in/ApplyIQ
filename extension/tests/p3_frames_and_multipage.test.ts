import { describe, expect, it } from "vitest";
import {
  decodeFrameFieldId,
  encodeFrameFieldId,
  groupMappingsByFrame,
  mergeAutofillReports,
  mergeUndoReports,
} from "../src/shared/frame-router";
import type { PageExtractionResult } from "../src/shared/schemas";
import { createEmptyTabState, mergeExtractionIntoTabState } from "../src/sidepanel/panel-state";

describe("P3: Cross-frame routing and multi-page step continuity", () => {
  it("encodes, decodes, and groups mappings by frameId", () => {
    expect(encodeFrameFieldId(0, "email")).toBe("email");
    expect(encodeFrameFieldId(5, "first_name")).toBe("f5::first_name");
    expect(decodeFrameFieldId("email")).toEqual({ frameId: 0, rawFieldId: "email" });
    expect(decodeFrameFieldId("f5::first_name")).toEqual({
      frameId: 5,
      rawFieldId: "first_name",
    });

    const grouped = groupMappingsByFrame([
      { field_id: "email", value: "a@b.com" },
      { field_id: "f5::first_name", value: "Mohammed" },
      { field_id: "f5::last_name", value: "Nizamuddin" },
    ]);

    expect(grouped.get(0)).toEqual([{ field_id: "email", value: "a@b.com" }]);
    expect(grouped.get(5)).toEqual([
      { field_id: "first_name", value: "Mohammed" },
      { field_id: "last_name", value: "Nizamuddin" },
    ]);
  });

  it("merges autofill and undo reports across frames with attachment priority", () => {
    const merged = mergeAutofillReports(
      [
        {
          frameId: 0,
          report: {
            filled: ["email"],
            skipped: [],
            failed: [],
            needs_user_input: [],
            resume_attachment: "NOT_PRESENT",
            submission_performed: false,
          },
        },
        {
          frameId: 7,
          report: {
            filled: ["first_name", "resume_file"],
            skipped: ["opt_out"],
            failed: [],
            needs_user_input: [],
            resume_attachment: "ATTACHED",
            submission_performed: false,
          },
        },
      ],
      ["eeo_1"]
    );

    expect(merged.filled).toEqual(["email", "f7::first_name", "f7::resume_file"]);
    expect(merged.skipped).toEqual(["f7::opt_out"]);
    expect(merged.resume_attachment).toBe("ATTACHED");
    expect(merged.needs_user_input).toEqual(["eeo_1"]);
    expect(merged.submission_performed).toBe(false);

    const mergedUndo = mergeUndoReports([
      { frameId: 0, report: { restored: ["email"], failed: [] } },
      { frameId: 7, report: { restored: ["first_name"], failed: [] } },
    ]);
    expect(mergedUndo.restored).toEqual(["email", "f7::first_name"]);
  });

  it("preserves JD context and records stepHistory across multi-page transitions", () => {
    const base = createEmptyTabState(11, "https://acme.wd1.myworkdayjobs.com/job/1", "Job");
    const step1: PageExtractionResult = {
      job: {
        page_url: "https://acme.wd1.myworkdayjobs.com/job/1",
        page_title: "Backend Engineer",
        job_title: "Backend Engineer",
        company_name: "Acme",
        location: "Hyderabad",
        employment_type: "Full-time",
        work_mode: "Hybrid",
        salary: "",
        experience_requirements: "",
        application_url: "",
        job_description: "Build FastAPI and PostgreSQL services for Acme.",
        responsibilities: [],
        required_skills: ["Python", "FastAPI"],
        preferred_skills: [],
        qualifications: [],
        extraction_source: "platform_adapter",
        extraction_strategy: "adapter:workday",
        extraction_confidence: 0.9,
        completeness_score: 0.9,
        source_reliability: 0.9,
        jd_status: "EXTRACTED",
        extraction_timestamp: "",
        original_source_url: "",
        field_evidence: {},
      },
      fields: [
        {
          field_id: "fn",
          tag: "input",
          type: "text",
          label: "First Name",
          label_evidence: "label",
          name: "fn",
          id: "fn",
          placeholder: "",
          autocomplete: "",
          required: true,
        },
      ],
      warnings: [],
    };
    const afterStep1 = mergeExtractionIntoTabState(base, step1);
    expect(afterStep1.stepHistory?.length).toBe(1);

    const step2: PageExtractionResult = {
      ...step1,
      job: {
        ...step1.job,
        page_url: "https://acme.wd1.myworkdayjobs.com/job/1/step2",
        job_description: "",
        jd_status: "NOT_FOUND",
      },
      fields: [
        ...step1.fields,
        {
          field_id: "uni",
          tag: "input",
          type: "text",
          label: "University",
          label_evidence: "label",
          name: "uni",
          id: "uni",
          placeholder: "",
          autocomplete: "",
          required: false,
        },
      ],
    };
    const afterStep2 = mergeExtractionIntoTabState(afterStep1, step2);
    expect(afterStep2.lastExtraction?.job.job_description).toContain("FastAPI");
    expect(afterStep2.stepHistory?.length).toBe(2);
    expect(afterStep2.stepHistory?.[1].fieldCount).toBe(2);
  });
});
