import { describe, expect, it } from "vitest";
import { performAutofillAsync, undoLastAutofill } from "../src/content/autofill-engine";

describe("P1: React tracker, searchable combobox, safety guards, file upload & undo", () => {
  it("resets React _valueTracker and dispatches input/change events", async () => {
    document.body.innerHTML = `<input id="react-name" type="text" value="" />`;
    const inp = document.getElementById("react-name") as HTMLInputElement & {
      _valueTracker?: { setValue: (v: string) => void };
    };
    let trackerResetTo: string | null = null;
    inp._valueTracker = {
      setValue: (v: string) => {
        trackerResetTo = v;
      },
    };
    let inputEvents = 0;
    let changeEvents = 0;
    inp.addEventListener("input", () => inputEvents++);
    inp.addEventListener("change", () => changeEvents++);

    const report = await performAutofillAsync(document, [
      { field_id: "react-name", value: "Mohammed" },
    ]);

    expect(report.filled).toEqual(["react-name"]);
    expect(inp.value).toBe("Mohammed");
    expect(trackerResetTo).toBe("");
    expect(inputEvents).toBeGreaterThanOrEqual(1);
    expect(changeEvents).toBeGreaterThanOrEqual(1);
  });

  it("handles searchable comboboxes with aria-controls and async portal options", async () => {
    document.body.innerHTML = `
      <div>
        <input id="city-combo" role="combobox" aria-controls="city-menu" aria-expanded="false" />
        <ul id="city-menu" role="listbox"></ul>
      </div>
    `;
    const combo = document.getElementById("city-combo") as HTMLInputElement;
    const menu = document.getElementById("city-menu")!;
    combo.addEventListener("input", () => {
      setTimeout(() => {
        menu.innerHTML = `<li role="option" data-value="Hyderabad">Hyderabad</li><li role="option" data-value="Bengaluru">Bengaluru</li>`;
      }, 20);
    });

    let selectedText = "";
    menu.addEventListener("click", (e) => {
      selectedText = (e.target as HTMLElement).textContent || "";
    });

    const report = await performAutofillAsync(document, [
      { field_id: "city-combo", value: "Hyderabad" },
    ]);

    expect(report.filled).toEqual(["city-combo"]);
    expect(selectedText).toBe("Hyderabad");
  });

  it("prevents 'Male' from matching 'Female' in radio groups", async () => {
    document.body.innerHTML = `
      <div id="gender-grp" role="radiogroup">
        <div role="radio" aria-checked="false">Female</div>
        <div role="radio" aria-checked="false">Male</div>
      </div>
    `;
    const radios = document.querySelectorAll<HTMLElement>("[role='radio']");
    let clicked = "";
    radios.forEach((r) =>
      r.addEventListener("click", () => {
        clicked = r.textContent || "";
      })
    );

    const report = await performAutofillAsync(document, [
      { field_id: "gender-grp", value: "Male" },
    ]);
    expect(report.filled).toEqual(["gender-grp"]);
    expect(clicked).toBe("Male");
  });

  it("attaches resume file via DataTransfer when fileAttachment is provided", async () => {
    document.body.innerHTML = `<input id="resume-upload" type="file" />`;

    const report = await performAutofillAsync(document, [
      {
        field_id: "resume-upload",
        value: "",
        fileAttachment: {
          name: "Acme_Backend_Resume.pdf",
          mimeType: "application/pdf",
          bytes: [37, 80, 68, 70],
        },
      },
    ]);

    expect(report.filled).toEqual(["resume-upload"]);
    expect(report.resume_attachment).toBe("ATTACHED");
    const fileInput = document.getElementById("resume-upload") as HTMLInputElement;
    expect(fileInput.files?.length).toBe(1);
    expect(fileInput.files?.[0]?.name).toBe("Acme_Backend_Resume.pdf");
  });

  it("restores previous field values on undoLastAutofill", async () => {
    document.body.innerHTML = `
      <input id="fn" type="text" value="OldName" />
      <input id="agree" type="checkbox" />
    `;

    const report = await performAutofillAsync(document, [
      { field_id: "fn", value: "NewName", replaceExisting: true },
      { field_id: "agree", value: "true" },
    ]);
    expect(report.filled).toEqual(["fn", "agree"]);
    expect((document.getElementById("fn") as HTMLInputElement).value).toBe("NewName");
    expect((document.getElementById("agree") as HTMLInputElement).checked).toBe(true);

    const undo = undoLastAutofill(document);
    expect(undo.restored).toEqual(["agree", "fn"]);
    expect((document.getElementById("fn") as HTMLInputElement).value).toBe("OldName");
    expect((document.getElementById("agree") as HTMLInputElement).checked).toBe(false);
  });
});
