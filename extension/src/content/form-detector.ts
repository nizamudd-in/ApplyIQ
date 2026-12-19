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
  /^(rec-form_[\w-]+|inputid|ember\d+|mui-\d+|:r[a-z0-9]+:|field-\d+|ng-untouched|mat-input-\d+|input[-_]?\d+|[0-9a-f]{8}-[0-9a-f-]{27,})$/i;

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

const NON_LABEL_UI_TOKENS_RE =
  /^(-?\s*none\s*-?|--\s*select\s*--|select|choose|clear|false|true|off|on|n\/a|\(\+\d{1,4}\)|[₹$€£¥]+)$/i;

function isNonLabelUiToken(text: string): boolean {
  return !text || NON_LABEL_UI_TOKENS_RE.test(text.trim());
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

export function deepQueryAll<T extends Element = HTMLElement>(
  root: Document | ShadowRoot | Element,
  selector: string
): T[] {
  const results: T[] = [];
  const seen = new Set<Element>();

  const walk = (node: Document | ShadowRoot | Element) => {
    try {
      const matched = node.querySelectorAll<T>(selector);
      for (const el of Array.from(matched)) {
        if (!seen.has(el)) {
          seen.add(el);
          results.push(el);
        }
      }
    } catch {
      // Ignore invalid selectors on specific nodes
    }
    const all = node.querySelectorAll("*");
    for (const el of Array.from(all)) {
      if (el.shadowRoot) {
        walk(el.shadowRoot);
      }
    }
  };

  walk(root);
  return results;
}

export function deepQueryOne<T extends Element = HTMLElement>(
  root: Document | ShadowRoot | Element,
  selector: string
): T | null {
  try {
    const direct = root.querySelector<T>(selector);
    if (direct) return direct;
  } catch {
    return null;
  }
  const all = root.querySelectorAll("*");
  for (const el of Array.from(all)) {
    if (el.shadowRoot) {
      const nested = deepQueryOne<T>(el.shadowRoot, selector);
      if (nested) return nested;
    }
  }
  return null;
}

export function isPeripheralWidgetOrNav(el: HTMLElement): boolean {
  if (
    el.closest(
      "[role='search'], .search-bar, .navbar-search, #intercom-container, .intercom-lightweight-app, #hubspot-messages-iframe-container, .drift-widget-container, .zopim, [id*='zendesk'], [class*='tawk-'], [class*='crisp-client'], [class*='cookie-banner'], [class*='newsletter']"
    )
  ) {
    return true;
  }
  if (
    el.closest("nav, footer, [role='navigation'], [role='contentinfo'], [role='banner']") &&
    !el.closest("[role='dialog'], [aria-modal='true']")
  ) {
    return true;
  }
  if (el instanceof HTMLInputElement && el.type.toLowerCase() === "search" && !el.closest("form")) {
    return true;
  }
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
    if (cur.parentElement) {
      cur = cur.parentElement;
    } else {
      const rootNode = cur.getRootNode();
      cur = rootNode && "host" in rootNode ? ((rootNode as ShadowRoot).host as HTMLElement) : null;
    }
  }
  return true;
}

function formatControlType(tag: DetectedField["tag"], type: string): string {
  if (tag === "textarea") return "Textarea";
  if (tag === "select") return "Select dropdown";
  if (tag === "custom_select") return "Custom dropdown";
  if (tag === "checkbox_group") return "Checkbox group";
  if (tag === "radio_group") return "Radio group";
  if (type === "email") return "Email input";
  if (type === "tel") return "Phone input";
  if (type === "url") return "URL input";
  if (type === "number") return "Number input";
  if (type === "checkbox") return "Checkbox";
  if (type === "radio") return "Radio group";
  if (type === "file") return "File upload";
  return "Text input";
}

const REPEATED_ENTRY_SELECTOR =
  ".education, .employment, [class*='repeatableEducationEntry'], [class*='repeatableWorkEntry'], [data-automation-id^='workExperience-'], [data-automation-id^='education-'], oc-experience-edit-form, oc-education-edit-form, .experience-item, .education-item, .work-entry, .education-entry";

const WORKDAY_FKIT_RE = /^(workExperience|education)-(\d+)--/;

function getWorkdaySectionIndex(
  doc: Document,
  prefix: "workExperience" | "education",
  instanceId: string
): number {
  const seen: string[] = [];
  const nodes = doc.querySelectorAll<HTMLElement>(
    `[id^="${prefix}-"], [data-fkit-id^="${prefix}-"]`
  );
  for (const node of Array.from(nodes)) {
    const raw = node.getAttribute("id") || node.getAttribute("data-fkit-id") || "";
    const m = WORKDAY_FKIT_RE.exec(raw);
    if (m && m[1] === prefix && !seen.includes(m[2])) {
      seen.push(m[2]);
    }
  }
  const idx = seen.indexOf(instanceId);
  return idx >= 0 ? idx : 0;
}

function extractRepeatedSectionContext(
  el: HTMLElement,
  sectionHeading: string,
  doc: Document
): { section_kind?: "experience" | "education"; section_index?: number } {
  const fkitVal =
    el.getAttribute("id") ||
    el.closest<HTMLElement>("[data-fkit-id]")?.getAttribute("data-fkit-id") ||
    "";
  const fkitMatch = WORKDAY_FKIT_RE.exec(fkitVal);
  if (fkitMatch) {
    const prefix = fkitMatch[1] as "workExperience" | "education";
    const kind: "experience" | "education" =
      prefix === "education" ? "education" : "experience";
    return {
      section_kind: kind,
      section_index: getWorkdaySectionIndex(doc, prefix, fkitMatch[2]),
    };
  }

  const entry = el.closest<HTMLElement>(REPEATED_ENTRY_SELECTOR);
  if (!entry) return {};

  const marker = `${entry.className || ""} ${entry.tagName} ${entry.getAttribute("data-automation-id") || ""} ${sectionHeading}`.toLowerCase();
  const kind: "experience" | "education" | undefined =
    /education|academic|school|university|degree/.test(marker)
      ? "education"
      : /experience|employment|work/.test(marker)
        ? "experience"
        : undefined;
  if (!kind) return {};

  const parent = entry.parentElement;
  if (!parent) return { section_kind: kind, section_index: 0 };
  const siblings = Array.from(parent.children).filter((ch) =>
    ch.matches(REPEATED_ENTRY_SELECTOR)
  );
  const idx = siblings.indexOf(entry);
  return { section_kind: kind, section_index: idx >= 0 ? idx : 0 };
}

function extractSectionHeading(el: HTMLElement): string {
  const fieldsetLegend = cleanLabelText(el.closest("fieldset")?.querySelector("legend")?.textContent);
  if (fieldsetLegend) return fieldsetLegend;

  const section = el.closest("section, [role='region'], .form-section, .rec-section");
  if (section) {
    const heading = cleanLabelText(section.querySelector("h1, h2, h3, h4, .section-title")?.textContent);
    if (heading) return heading;
  }

  // Look for nearest preceding heading in the form
  const form = el.closest("form") || el.ownerDocument.body;
  if (form) {
    const headings = Array.from(form.querySelectorAll<HTMLElement>("h2, h3, h4"));
    let nearest = "";
    for (const h of headings) {
      if (h.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING) {
        const txt = cleanLabelText(h.textContent);
        if (txt && txt.length <= 100) nearest = txt;
      }
    }
    if (nearest) return nearest;
  }
  return "";
}

function extractNearbyContainerLabel(el: HTMLElement): { text: string; evidence: string } {
  const container = el.closest(
    ".rec-form-row, .rec-field-row, .cw-field-row, .form-group, .form-field, .field, [role='group'], tr, li"
  );
  const scope = container || el.parentElement;
  if (scope) {
    const labelCandidates = Array.from(
      scope.querySelectorAll(
        "label, legend, .label, .rec-label, .cw-label, [class*='label'], span, p, th, td:first-child"
      )
    );
    for (const cand of labelCandidates) {
      if (cand.contains(el)) continue;
      if (cand.closest("lyte-dropdown, lyte-drop-box, button, [role='listbox']")) continue;
      if (cand.querySelector("input, select, textarea, [role='combobox']")) continue;
      const text = cleanLabelText(cand.textContent);
      if (text && text.length <= 140 && !isGeneratedIdentifier(text) && !isNonLabelUiToken(text)) {
        return { text, evidence: "nearby_visible_label" };
      }
    }
  }

  // Preceding sibling label column (e.g. <div>First Name</div><div><input></div>)
  let cur: HTMLElement | null = el;
  for (let depth = 0; depth < 3 && cur; depth++) {
    let prev = cur.previousElementSibling as HTMLElement | null;
    while (prev) {
      if (!prev.querySelector("input, select, textarea, [role='combobox']")) {
        const text = cleanLabelText(prev.textContent);
        if (text && text.length <= 120 && !isGeneratedIdentifier(text) && !isNonLabelUiToken(text)) {
          return { text, evidence: "nearby_sibling_text" };
        }
      }
      prev = prev.previousElementSibling as HTMLElement | null;
    }
    cur = cur.parentElement;
  }

  // Direct parent text fallback
  if (el.parentElement) {
    const clone = el.parentElement.cloneNode(true) as HTMLElement;
    clone.querySelectorAll("input, select, textarea, button, lyte-dropdown").forEach((c) => c.remove());
    const text = cleanLabelText(clone.textContent);
    if (text && text.length <= 120 && !isGeneratedIdentifier(text) && !isNonLabelUiToken(text)) {
      return { text, evidence: "nearby_parent_text" };
    }
  }
  return { text: "", evidence: "none" };
}

export function resolveFieldLabel(
  el: HTMLElement,
  doc: Document,
  pageUrl = ""
): LabelResolution {
  // 1. label[for] matching the input ID
  const id = el.getAttribute("id");
  if (id) {
    const explicitLabel = doc.querySelector(`label[for="${escapeSelector(id)}"]`);
    const text = cleanLabelText(explicitLabel?.textContent);
    if (text) return { label: text, evidence: "Associated HTML label" };
  }

  // 2. Parent or wrapping label
  const wrappingLabel = el.closest("label");
  if (wrappingLabel) {
    const clone = wrappingLabel.cloneNode(true) as HTMLElement;
    clone.querySelectorAll("input, select, textarea, [role='combobox']").forEach((c) => c.remove());
    const text = cleanLabelText(clone.textContent);
    if (text) return { label: text, evidence: "Wrapping HTML label" };
  }

  // 3. aria-labelledby references
  const labelledBy = el.getAttribute("aria-labelledby");
  if (labelledBy) {
    const parts = labelledBy
      .split(/\s+/)
      .map((lid) => cleanLabelText(doc.getElementById(lid)?.textContent))
      .filter(Boolean);
    if (parts.length > 0) return { label: parts.join(" "), evidence: "ARIA labelledby" };
  }

  // 4. aria-label (combine spinbutton Month/Day/Year with enclosing fieldset/formField label)
  const ariaLabel = cleanLabelText(el.getAttribute("aria-label"));
  if (ariaLabel && !isGeneratedIdentifier(ariaLabel)) {
    if (
      el.getAttribute("role") === "spinbutton" &&
      /^(month|day|year)$/i.test(ariaLabel)
    ) {
      const groupLabel = cleanLabelText(
        el.closest("fieldset")?.querySelector("legend")?.textContent ||
          el
            .closest('[data-automation-id^="formField"]')
            ?.querySelector("label, legend")?.textContent
      );
      if (groupLabel && !isNonLabelUiToken(groupLabel)) {
        return {
          label: `${groupLabel.replace(/\*/g, "").trim()} ${ariaLabel}`,
          evidence: "Spinbutton group label",
        };
      }
    }
    return { label: ariaLabel, evidence: "ARIA label" };
  }

  // 5. Fieldset legend
  const fieldset = el.closest("fieldset");
  const legend = cleanLabelText(fieldset?.querySelector("legend")?.textContent);
  if (legend && !isNonLabelUiToken(legend)) return { label: legend, evidence: "Fieldset legend" };

  // 6. Platform-specific DOM adapter (runs before generic nearby/placeholder/autocomplete fallbacks)
  const adapter = findMatchingAdapter(pageUrl, doc);
  const adapterLabel = adapter?.extractFieldLabel?.(el, doc);
  if (adapterLabel) {
    const cleanedAdapter = cleanLabelText(adapterLabel);
    if (cleanedAdapter && !isNonLabelUiToken(cleanedAdapter)) {
      return { label: cleanedAdapter, evidence: `ATS adapter (${adapter?.name})` };
    }
  }

  // 7. Nearby visible label text and form-group structure
  const nearby = extractNearbyContainerLabel(el);
  if (nearby.text) return { label: nearby.text, evidence: nearby.evidence };

  // 8. Placeholder
  const placeholder = cleanLabelText(el.getAttribute("placeholder"));
  if (placeholder && !isGeneratedIdentifier(placeholder) && !isNonLabelUiToken(placeholder)) {
    return { label: placeholder, evidence: "Placeholder" };
  }

  // 9. autocomplete attribute (ignore boolean/off/on tokens like autocomplete="false")
  const autocomplete = cleanLabelText(el.getAttribute("autocomplete"));
  if (
    autocomplete &&
    !["off", "on", "false", "true", "none", "nope", "new-password"].includes(
      autocomplete.toLowerCase()
    )
  ) {
    return { label: autocomplete.replace(/[-_]/g, " "), evidence: "Autocomplete attribute" };
  }

  // 10. Weak name / id (only if non-generated)
  const nameAttr = cleanLabelText(el.getAttribute("name"));
  if (nameAttr && !isGeneratedIdentifier(nameAttr) && !isNonLabelUiToken(nameAttr)) {
    return { label: nameAttr.replace(/[-_]/g, " "), evidence: "Name attribute" };
  }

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
    "input:not([type='hidden']), select, textarea, [role='combobox'], lyte-dropdown"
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

function allocateUniqueFieldId(
  el: HTMLElement,
  rawId: string,
  rawName: string,
  usedIds: Set<string>,
  fallbackCounter: { count: number }
): string {
  const base = rawId || rawName || `field-${fallbackCounter.count++}`;
  let candidate = base;
  let suffix = 2;
  while (usedIds.has(candidate)) {
    candidate = `${base}__${suffix++}`;
  }
  usedIds.add(candidate);
  el.setAttribute("data-jobpilot-field-id", candidate);
  return candidate;
}

export function detectFormFields(doc: Document, pageUrl = ""): DetectedField[] {
  const fields: DetectedField[] = [];
  const seenElements = new Set<HTMLElement>();
  const seenRadioGroups = new Set<string>();
  const seenCheckboxGroups = new Set<string>();
  const usedFieldIds = new Set<string>();
  const containerGroupIds = new WeakMap<Element, string>();
  const fallbackCounter = { count: 0 };
  let groupCounter = 0;

  // 1. Detect ARIA radio groups & checkbox lists (Google Forms, React/MUI/Radix, Shadow DOM)
  const ariaGroups = deepQueryAll<HTMLElement>(doc, "[role='radiogroup'], [role='list']");
  for (const grp of ariaGroups) {
    if (!isElementVisible(grp) || isPeripheralWidgetOrNav(grp)) continue;
    const role = grp.getAttribute("role");
    const isRadioGrp = role === "radiogroup";
    const itemSelector = isRadioGrp ? "[role='radio']" : "[role='checkbox']";
    const items = Array.from(grp.querySelectorAll<HTMLElement>(itemSelector)).filter(
      (it) => isElementVisible(it) && it.getAttribute("aria-disabled") !== "true"
    );
    if (items.length === 0) continue;

    // Resolve group question label from aria-labelledby / aria-label / Google Forms heading
    let { label, evidence } = resolveFieldLabel(grp, doc, pageUrl);
    if (!label) {
      const qContainer = grp.closest("[role='listitem'], .Qr7Oae, fieldset, .form-group");
      if (qContainer) {
        const headingEl = qContainer.querySelector<HTMLElement>(
          "[role='heading'], .M7eMe, legend, h2, h3, h4"
        );
        const hTxt = cleanLabelText(headingEl?.textContent);
        if (hTxt) {
          label = hTxt;
          evidence = "ARIA group heading";
        }
      }
    }
    if (!label || SENSITIVE_OR_CAPTCHA_RE.test(label)) continue;

    const options = items
      .map((it) =>
        cleanLabelText(
          it.getAttribute("data-value") ||
            it.getAttribute("aria-label") ||
            it.textContent
        )
      )
      .filter((opt) => Boolean(opt) && !/^other:?$/i.test(opt));

    const fieldId = allocateUniqueFieldId(
      grp,
      grp.getAttribute("id") || "",
      "",
      usedFieldIds,
      fallbackCounter
    );
    const tag: DetectedField["tag"] = isRadioGrp ? "radio_group" : "checkbox_group";
    fields.push({
      field_id: fieldId,
      tag,
      type: isRadioGrp ? "radio" : "checkbox",
      control_type: formatControlType(tag, isRadioGrp ? "radio" : "checkbox"),
      label,
      label_evidence: evidence,
      name: "",
      id: grp.getAttribute("id") || "",
      placeholder: "",
      autocomplete: "",
      section_heading: extractSectionHeading(grp),
      nearby_text: "",
      required:
        grp.getAttribute("aria-required") === "true" ||
        grp.closest("[role='listitem']")?.querySelector("[aria-label*='Required']") !== null,
      is_visible: true,
      is_enabled: true,
      options,
    });
    for (const it of items) seenElements.add(it);
    // Mark "Other response" text inputs inside Google Forms choice groups so they aren't misclassified
    grp
      .querySelectorAll<HTMLElement>("input[aria-label='Other response'], input[aria-label*='Other']")
      .forEach((otherInp) => seenElements.add(otherInp));
  }

  const controls = deepQueryAll<HTMLElement>(
    doc,
    "input, textarea, select, [role='combobox']:not(input):not(select), [role='listbox']:not(input):not(select):not([role='combobox']), [contenteditable='true'][role='textbox'], lyte-dropdown, [aria-haspopup='listbox']:not(input):not(select)"
  );

  for (const el of controls) {
    if (seenElements.has(el)) continue;
    seenElements.add(el);

    const isDisabled = Boolean((el as HTMLInputElement).disabled) || el.getAttribute("aria-disabled") === "true";
    const isVisible = isElementVisible(el);
    if (isDisabled || !isVisible || isPeripheralWidgetOrNav(el)) continue;

    const rawTag = el.tagName.toLowerCase();
    const isContentEditable = el.getAttribute("contenteditable") === "true";
    // Skip custom container if it wraps a native select/input that will be scanned directly
    if (
      rawTag !== "input" &&
      rawTag !== "textarea" &&
      rawTag !== "select" &&
      !isContentEditable &&
      el.querySelector("select, input:not([type='hidden'])")
    ) {
      continue;
    }

    const tag: DetectedField["tag"] =
      rawTag === "input" || rawTag === "textarea" || rawTag === "select"
        ? (rawTag as "input" | "textarea" | "select")
        : isContentEditable
          ? "textarea"
          : "custom_select";

    const type =
      tag === "input"
        ? (el as HTMLInputElement).type.toLowerCase() || "text"
        : tag === "custom_select"
          ? "custom_select"
          : tag;

    if (tag === "input" && IGNORED_INPUT_TYPES.has(type)) continue;

    // Skip Workday ghost companion <input type="text"> sitting next to button[aria-haspopup="listbox"]
    if (
      tag === "input" &&
      type === "text" &&
      !el.getAttribute("id") &&
      !el.getAttribute("name") &&
      !el.getAttribute("aria-label") &&
      !el.getAttribute("placeholder") &&
      (el.parentElement?.querySelector('button[aria-haspopup="listbox"]') ||
        el.closest('[data-automation-id^="formField"]')?.querySelector('button[aria-haspopup="listbox"]'))
    ) {
      continue;
    }

    const { label, evidence } = resolveFieldLabel(el, doc, pageUrl);
    const name = el.getAttribute("name") || "";
    const id = el.getAttribute("id") || "";
    const placeholder = el.getAttribute("placeholder") || "";
    const autocomplete = el.getAttribute("autocomplete") || "";
    const sectionHeading = extractSectionHeading(el);
    const repeatedCtx = extractRepeatedSectionContext(el, sectionHeading, doc);
    const nearbyText = extractNearbyContainerLabel(el).text;

    const combinedMeta = `${label} ${name} ${id} ${autocomplete}`;
    if (SENSITIVE_OR_CAPTCHA_RE.test(combinedMeta)) continue;

    if (tag === "input" && type === "checkbox" && name) {
      const namedBoxes = Array.from(
        doc.querySelectorAll<HTMLInputElement>(
          `input[type="checkbox"][name="${escapeSelector(name)}"]`
        )
      ).filter((cb) => isElementVisible(cb) && !cb.disabled);
      if (namedBoxes.length > 1) {
        if (seenCheckboxGroups.has(name)) continue;
        seenCheckboxGroups.add(name);
        for (const cb of namedBoxes) seenElements.add(cb);

        const container =
          el.closest(
            ".application-question, .application-field, .ashby-application-form-field-entry, [data-automation-id^='formField'], fieldset, [role='group'], .form-group"
          ) || el.parentElement;
        const grpLabel =
          cleanLabelText(
            container?.querySelector(
              ".application-label, .text, .ashby-application-form-question-title, legend, h2, h3, h4, .label"
            )?.textContent
          ) || label;
        const options = namedBoxes
          .map((cb) => resolveFieldLabel(cb, doc, pageUrl).label || cb.value)
          .filter(Boolean);
        const fieldId = allocateUniqueFieldId(el, id, name, usedFieldIds, fallbackCounter);
        fields.push({
          field_id: fieldId,
          tag: "checkbox_group",
          type: "checkbox",
          control_type: formatControlType("checkbox_group", "checkbox"),
          label: grpLabel,
          label_evidence: evidence,
          name,
          id,
          placeholder,
          autocomplete,
          section_heading: sectionHeading,
          nearby_text: nearbyText,
          required: (el as HTMLInputElement).required || el.getAttribute("aria-required") === "true",
          is_visible: isVisible,
          is_enabled: !isDisabled,
          options,
        });
        continue;
      }
    }

    if (tag === "input" && type === "radio") {
      const groupKey = name || id || `radio-${fallbackCounter.count}`;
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

      const radioContainer = el.closest(
        ".application-question, .application-field, .ashby-application-form-field-entry, [data-automation-id^='formField'], fieldset, [role='radiogroup']"
      );
      const radioGroupLabel =
        cleanLabelText(
          radioContainer?.querySelector(
            ".application-label, .text, .ashby-application-form-question-title, legend"
          )?.textContent
        ) ||
        cleanLabelText(el.closest("[role='radiogroup']")?.getAttribute("aria-label")) ||
        sectionHeading ||
        nearbyText ||
        label;

      const fieldId = allocateUniqueFieldId(el, id, name, usedFieldIds, fallbackCounter);
      fields.push({
        field_id: fieldId,
        tag: "input",
        type: "radio",
        control_type: formatControlType("input", "radio"),
        label: radioGroupLabel,
        label_evidence: radioGroupLabel !== label ? "Fieldset/group heading" : evidence,
        name,
        id,
        placeholder,
        autocomplete,
        section_heading: sectionHeading,
        nearby_text: nearbyText,
        required: (el as HTMLInputElement).required || el.getAttribute("aria-required") === "true",
        is_visible: isVisible,
        is_enabled: !isDisabled,
        options,
      });
      continue;
    }

    const fieldId = allocateUniqueFieldId(el, id, name, usedFieldIds, fallbackCounter);
    const options =
      tag === "select"
        ? Array.from((el as HTMLSelectElement).options)
            .map((o) => o.text.trim() || o.value)
            .filter(Boolean)
        : tag === "custom_select"
          ? Array.from(
              el.querySelectorAll("[role='option'], option, li, lyte-drop-item, [data-value]")
            )
              .map((o) =>
                cleanLabelText(o.getAttribute("data-value") || o.textContent)
              )
              .filter((txt) => Boolean(txt) && !/^choose$/i.test(txt))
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

    let finalLabel = label;
    if (groupRole === "salutation" && !/\bsalutation\b/i.test(label)) {
      finalLabel = "Salutation";
    } else if (groupRole === "country_code" && !/\b(country\s*code|dial)\b/i.test(label)) {
      finalLabel = "Country Code";
    }

    const hasExisting = isContentEditable
      ? Boolean((el.textContent || "").trim())
      : tag === "input" || tag === "textarea"
        ? Boolean(((el as HTMLInputElement | HTMLTextAreaElement).value || "").trim())
        : false;

    fields.push({
      field_id: fieldId,
      tag,
      type,
      control_type: formatControlType(tag, type),
      label: finalLabel,
      label_evidence: evidence,
      name,
      id,
      placeholder,
      autocomplete,
      section_heading: sectionHeading,
      section_kind: repeatedCtx.section_kind,
      section_index: repeatedCtx.section_index,
      nearby_text: nearbyText,
      required:
        (el as HTMLInputElement).required ||
        el.getAttribute("aria-required") === "true" ||
        el.closest(".rec-form-row, .form-group")?.querySelector(".required, .mandatory") !== null,
      is_visible: isVisible,
      is_enabled: !isDisabled,
      has_existing_value: hasExisting,
      group_id: groupId,
      group_role: groupRole,
      options,
      is_file_input: tag === "input" && type === "file",
    });
  }

  return fields;
}
