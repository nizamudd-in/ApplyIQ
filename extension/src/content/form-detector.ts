import type { DetectedField } from "../shared/schemas";
import { findMatchingAdapter } from "./adapters/adapter";

const IGNORED_INPUT_TYPES = new Set([
  "hidden",
  "password",
  "submit",
  "button",
  "reset",
  "image",
]);

const SENSITIVE_OR_CAPTCHA_RE =
  /\b(password|passcode|otp|one[- ]?time|pin|credit[- ]?card|card[- ]?number|cvv|cvc|ssn|social[- ]?security|passport|driver[- ]?license|national[- ]?id|captcha|recaptcha|hcaptcha|turnstile|security[- ]?verification)\b/i;

const GENERATED_ID_RE =
  /^(rec-form_[\w-]+|inputid|ember\d+|mui-\d+|:r[a-z0-9]+:|field-\d+|[0-9a-f]{8}-[0-9a-f-]{27,})$/i;

const SALUTATION_VALUES_RE = /\b(mr|mrs|ms|miss|dr|prof|mx)\b/i;
const COUNTRY_CODE_OPTIONS_RE = /(\+\d{1,4}|\bcountry\s*code\b|\bdial\s*code\b)/i;

export interface LabelResolution {
  label: string;
  evidence: string;
}

function escapeSelector(val: string): string {
  if (typeof CSS !== "undefined" && typeof CSS.escape === "function") {
    return CSS.escape(val);
  }
  return val.replace(/["\\]/g, "\\$&");
}

function cleanLabelText(raw: string | null | undefined): string {
  if (!raw) return "";
  return raw.replace(/\s+/g, " ").replace(/[\s*:]+$/, "").trim();
}

export function isGeneratedIdentifier(val: string): boolean {
  const trimmed = val.trim();
  if (!trimmed) return true;
  if (GENERATED_ID_RE.test(trimmed)) return true;
  if (/^\d+$/.test(trimmed)) return true;
  return false;
}

function isElementVisible(el: HTMLElement): boolean {
  let cur: HTMLElement | null = el;
  const view = el.ownerDocument.defaultView;
  while (cur) {
    if (cur.hasAttribute("hidden") || cur.getAttribute("aria-hidden") === "true") {
      return false;
    }
    const style = view?.getComputedStyle(cur);
    if (style && (style.display === "none" || style.visibility === "hidden")) {
      return false;
    }
    cur = cur.parentElement;
  }
  return true;
}

function extractNearbyContainerLabel(el: HTMLElement): string {
  const container = el.closest(
    ".rec-form-row, .rec-field-row, .cw-field-row, .form-group, .form-field, .field, [role='group'], tr, li"
  );
  const scope = container || el.parentElement;
  if (!scope) return "";

  const labelCandidates = Array.from(
    scope.querySelectorAll("label, legend, .label, [class*='label'], span, p, th, td:first-child")
  );
  for (const cand of labelCandidates) {
    if (cand.contains(el)) continue;
    if (cand.querySelector("input, select, textarea")) continue;
    const text = cleanLabelText(cand.textContent);
    if (text && text.length <= 140 && !isGeneratedIdentifier(text)) {
      return text;
    }
  }

  // Direct parent text fallback
  if (el.parentElement) {
    const clone = el.parentElement.cloneNode(true) as HTMLElement;
    clone.querySelectorAll("input, select, textarea, button").forEach((c) => c.remove());
    const text = cleanLabelText(clone.textContent);
    if (text && text.length <= 120 && !isGeneratedIdentifier(text)) {
      return text;
    }
  }
  return "";
}

export function resolveFieldLabel(
  el: HTMLElement,
  doc: Document,
  pageUrl = ""
): LabelResolution {
  // 1. Associated label using label[for]
  const id = el.getAttribute("id");
  if (id) {
    const explicitLabel = doc.querySelector(`label[for="${escapeSelector(id)}"]`);
    const text = cleanLabelText(explicitLabel?.textContent);
    if (text) return { label: text, evidence: "label[for]" };
  }

  // 2. Wrapping label element
  const wrappingLabel = el.closest("label");
  if (wrappingLabel) {
    const clone = wrappingLabel.cloneNode(true) as HTMLElement;
    clone.querySelectorAll("input, select, textarea, [role='combobox']").forEach((c) => c.remove());
    const text = cleanLabelText(clone.textContent);
    if (text) return { label: text, evidence: "wrapping_label" };
  }

  // 3. aria-labelledby
  const labelledBy = el.getAttribute("aria-labelledby");
  if (labelledBy) {
    const parts = labelledBy
      .split(/\s+/)
      .map((lid) => cleanLabelText(doc.getElementById(lid)?.textContent))
      .filter(Boolean);
    if (parts.length > 0) return { label: parts.join(" "), evidence: "aria-labelledby" };
  }

  // 4. aria-label
  const ariaLabel = cleanLabelText(el.getAttribute("aria-label"));
  if (ariaLabel && !isGeneratedIdentifier(ariaLabel)) {
    return { label: ariaLabel, evidence: "aria-label" };
  }

  // 5. Associated fieldset and legend
  const fieldset = el.closest("fieldset");
  const legend = cleanLabelText(fieldset?.querySelector("legend")?.textContent);
  if (legend) return { label: legend, evidence: "fieldset_legend" };

  // 6. Placeholder
  const placeholder = cleanLabelText(el.getAttribute("placeholder"));
  if (placeholder && !isGeneratedIdentifier(placeholder)) {
    return { label: placeholder, evidence: "placeholder" };
  }

  // 7. Semantic name and autocomplete attributes (never generated IDs)
  const autocomplete = cleanLabelText(el.getAttribute("autocomplete"));
  if (autocomplete && autocomplete !== "off" && autocomplete !== "on") {
    return { label: autocomplete.replace(/[-_]/g, " "), evidence: "autocomplete" };
  }
  const nameAttr = cleanLabelText(el.getAttribute("name"));
  if (nameAttr && !isGeneratedIdentifier(nameAttr)) {
    return { label: nameAttr.replace(/[-_]/g, " "), evidence: "name_attribute" };
  }

  // 8. Nearby visible text within field container
  const nearby = extractNearbyContainerLabel(el);
  if (nearby) return { label: nearby, evidence: "nearby_container_text" };

  // 9. Platform-specific DOM adapter
  const adapter = findMatchingAdapter(pageUrl, doc);
  const adapterLabel = adapter?.extractFieldLabel?.(el, doc);
  if (adapterLabel) return { label: cleanLabelText(adapterLabel), evidence: `adapter:${adapter?.name}` };

  return { label: "", evidence: "none" };
}

function classifyGroupRole(
  el: HTMLElement,
  tag: DetectedField["tag"],
  label: string,
  options: string[] | undefined
): "salutation" | "country_code" | "primary" | undefined {
  const container = el.closest(
    ".rec-form-row, .rec-field-row, .cw-field-row, .form-group, .field-group, [role='group'], .input-group"
  );
  if (!container) return undefined;

  const siblingControls = container.querySelectorAll(
    "input:not([type='hidden']), select, textarea, [role='combobox']"
  );
  if (siblingControls.length < 2) return undefined;

  const isDropdown = tag === "select" || tag === "custom_select";
  if (isDropdown && options && options.length > 0) {
    const joined = options.join(" ");
    if (SALUTATION_VALUES_RE.test(joined) || /\bsalutation\b/i.test(label)) {
      return "salutation";
    }
    if (COUNTRY_CODE_OPTIONS_RE.test(joined) || /\b(country\s*code|dial)\b/i.test(label)) {
      return "country_code";
    }
  }
  if (isDropdown && /\b(salutation|title|prefix)\b/i.test(label)) return "salutation";
  if (isDropdown && /\b(country\s*code|dial\s*code)\b/i.test(label)) return "country_code";
  return "primary";
}

export function detectFormFields(doc: Document, pageUrl = ""): DetectedField[] {
  const controls = Array.from(
    doc.querySelectorAll<HTMLElement>(
      "input, textarea, select, [role='combobox']:not(input):not(select)"
    )
  );

  const fields: DetectedField[] = [];
  const seenRadioGroups = new Set<string>();
  const containerGroupIds = new WeakMap<Element, string>();
  let fallbackIndex = 0;
  let groupCounter = 0;

  for (const el of controls) {
    if ((el as HTMLInputElement).disabled || !isElementVisible(el)) continue;

    const rawTag = el.tagName.toLowerCase();
    const tag: DetectedField["tag"] =
      rawTag === "input" || rawTag === "textarea" || rawTag === "select"
        ? (rawTag as "input" | "textarea" | "select")
        : "custom_select";

    const type =
      tag === "input"
        ? (el as HTMLInputElement).type.toLowerCase() || "text"
        : tag === "custom_select"
          ? "custom_select"
          : tag;

    if (tag === "input" && IGNORED_INPUT_TYPES.has(type)) continue;

    const { label, evidence } = resolveFieldLabel(el, doc, pageUrl);
    const name = el.getAttribute("name") || "";
    const id = el.getAttribute("id") || "";
    const placeholder = el.getAttribute("placeholder") || "";
    const autocomplete = el.getAttribute("autocomplete") || "";

    const combinedMeta = `${label} ${name} ${id} ${autocomplete}`;
    if (SENSITIVE_OR_CAPTCHA_RE.test(combinedMeta)) continue;

    if (tag === "input" && type === "radio") {
      const groupKey = name || id || `radio-${fallbackIndex}`;
      if (seenRadioGroups.has(groupKey)) continue;
      seenRadioGroups.add(groupKey);

      const radios = name
        ? Array.from(
            doc.querySelectorAll<HTMLInputElement>(
              `input[type="radio"][name="${escapeSelector(name)}"]`
            )
          )
        : [el as HTMLInputElement];

      const options = radios
        .map((r) => resolveFieldLabel(r, doc, pageUrl).label || r.value)
        .filter(Boolean);

      fields.push({
        field_id: id || name || `field-${fallbackIndex++}`,
        tag: "input",
        type: "radio",
        label,
        label_evidence: evidence,
        name,
        id,
        placeholder,
        autocomplete,
        required: (el as HTMLInputElement).required || el.getAttribute("aria-required") === "true",
        options,
      });
      continue;
    }

    const fieldId = id || name || `field-${fallbackIndex++}`;
    const options =
      tag === "select"
        ? Array.from((el as HTMLSelectElement).options)
            .map((o) => o.text.trim() || o.value)
            .filter(Boolean)
        : tag === "custom_select"
          ? Array.from(el.querySelectorAll("[role='option'], option, li"))
              .map((o) => o.textContent?.trim() || "")
              .filter(Boolean)
          : undefined;

    const groupRole = classifyGroupRole(el, tag, label, options);
    let groupId: string | undefined;
    if (groupRole) {
      const container = el.closest(
        ".rec-form-row, .rec-field-row, .cw-field-row, .form-group, .field-group, [role='group'], .input-group"
      );
      if (container) {
        if (!containerGroupIds.has(container)) {
          containerGroupIds.set(container, `group-${++groupCounter}`);
        }
        groupId = containerGroupIds.get(container);
      }
    }

    // Refine label if this control is a grouped salutation or country_code dropdown
    let finalLabel = label;
    if (groupRole === "salutation" && !/\bsalutation\b/i.test(label)) {
      finalLabel = "Salutation";
    } else if (groupRole === "country_code" && !/\b(country\s*code|dial)\b/i.test(label)) {
      finalLabel = "Country Code";
    }

    const hasExisting =
      tag === "input" || tag === "textarea"
        ? Boolean((el as HTMLInputElement | HTMLTextAreaElement).value.trim())
        : false;

    fields.push({
      field_id: fieldId,
      tag,
      type,
      label: finalLabel,
      label_evidence: evidence,
      name,
      id,
      placeholder,
      autocomplete,
      required:
        (el as HTMLInputElement).required ||
        el.getAttribute("aria-required") === "true" ||
        el.closest(".rec-form-row, .form-group")?.querySelector(".required, .mandatory") !== null,
      has_existing_value: hasExisting,
      group_id: groupId,
      group_role: groupRole,
      options,
      is_file_input: tag === "input" && type === "file",
    });
  }

  return fields;
}
