import fs from "fs";
import http from "http";
import path from "path";
import { expect, test } from "@playwright/test";

const contentScriptPath = path.resolve(process.cwd(), "../extension/dist/content-script.js");
const publicDir = path.resolve(process.cwd(), "public");

let server: http.Server;
let baseUrl = "";

test.beforeAll(async () => {
  server = http.createServer((req, res) => {
    const reqPath = (req.url || "/").split("?")[0].replace(/^\/+/, "");
    const filePath = path.join(publicDir, reqPath);
    if (!fs.existsSync(filePath)) {
      res.writeHead(404);
      res.end("Not found");
      return;
    }
    res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    res.end(fs.readFileSync(filePath, "utf-8"));
  });
  await new Promise<void>((resolve) => {
    server.listen(0, "127.0.0.1", () => {
      const addr = server.address();
      if (addr && typeof addr === "object") {
        baseUrl = `http://127.0.0.1:${addr.port}`;
      }
      resolve();
    });
  });
});

test.afterAll(async () => {
  await new Promise<void>((resolve) => server.close(() => resolve()));
});

test.describe("Playwright E2E — Zoho Recruit & Mock Job Page", () => {
  test("detects Zoho Recruit visible labels, grouped controls, and ignores CAPTCHA/hidden fields in real Chrome", async ({
    page,
  }) => {
    await page.goto(`${baseUrl}/mock-zoho-recruit.html`);

    const scriptCode = fs.readFileSync(contentScriptPath, "utf-8");
    // Expose JobPilotContentScript by evaluating the IIFE or attaching window.chrome mock
    await page.addInitScript(() => {
      (window as unknown as { __pw?: boolean }).__pw = true;
    });

    const result = await page.evaluate((code) => {
      // Minimal chrome.runtime stub so the IIFE can register cleanly
      (window as unknown as Record<string, unknown>).chrome = {
        runtime: {
          onMessage: {
            addListener: (fn: unknown) => {
              (window as unknown as Record<string, unknown>).__jpHandler = fn;
            },
          },
        },
      };
      // Execute the built extension content-script IIFE
      // eslint-disable-next-line no-eval
      (0, eval)(code);
      const handler = (window as unknown as Record<string, (...args: unknown[]) => void>).__jpHandler;
      let extracted: unknown = null;
      handler({ type: "EXTRACT_PAGE" }, {}, (resp: { payload: unknown }) => {
        extracted = resp.payload;
      });
      return extracted as {
        fields: Array<{
          field_id: string;
          label: string;
          tag: string;
          group_role?: string;
          required: boolean;
        }>;
      };
    }, scriptCode);

    const byId = Object.fromEntries(result.fields.map((f) => [f.field_id, f]));

    expect(byId["rec-form_45468000000003148"].label).toBe("Salutation");
    expect(byId["rec-form_45468000000003148"].group_role).toBe("salutation");
    expect(byId["rec-form_45468000000003149"].label).toBe("First Name");
    expect(byId["rec-form_45468000000003149"].group_role).toBe("primary");
    expect(byId["rec-form_45468000000003149"].required).toBe(true);

    expect(byId["rec-form_45468000000003151"].label).toBe("Last Name");
    expect(byId["rec-form_45468000000003155"].label).toBe("Email");
    expect(byId["rec-form_45468000000003160"].label).toBe("Country Code");
    expect(byId["rec-form_45468000000003160"].group_role).toBe("country_code");
    expect(byId["inputId"].label).toBe("Mobile");
    expect(byId["inputId"].group_role).toBe("primary");
    expect(byId["rec-form_45468000000003161"].label).toBe("Current Company");
    expect(byId["custom-degree-combo"].tag).toBe("custom_select");
    expect(byId["custom-degree-combo"].label).toBe("Degree");

    // CAPTCHA & hidden row ignored
    expect(byId["captcha_input"]).toBeUndefined();
    expect(byId["hidden_zoho"]).toBeUndefined();
  });

  test("extracts mock-job.html, autofills supported fields, and never clicks submit in real Chrome", async ({
    page,
  }) => {
    await page.goto(`${baseUrl}/mock-job.html`);
    const scriptCode = fs.readFileSync(contentScriptPath, "utf-8");

    const autofillReport = await page.evaluate((code) => {
      (window as unknown as Record<string, unknown>).chrome = {
        runtime: {
          onMessage: {
            addListener: (fn: unknown) => {
              (window as unknown as Record<string, unknown>).__jpHandler = fn;
            },
          },
        },
      };
      // eslint-disable-next-line no-eval
      (0, eval)(code);
      const handler = (window as unknown as Record<string, (...args: unknown[]) => void>).__jpHandler;

      let report: unknown = null;
      handler(
        {
          type: "PERFORM_AUTOFILL",
          payload: {
            mappings: [
              { field_id: "full_name", value: "Alex Rivera" },
              { field_id: "email", value: "alex@example.com" },
              { field_id: "why_role", value: "Excited to build APIs.", skip: true },
              { field_id: "missing_id", value: "x" },
            ],
            needsUserInputIds: ["work_authorization"],
          },
        },
        {},
        (resp: { payload: unknown }) => {
          report = resp.payload;
        }
      );
      return report as {
        filled: string[];
        skipped: string[];
        failed: string[];
        needs_user_input: string[];
        resume_attachment: string;
        submission_performed: boolean;
      };
    }, scriptCode);

    expect(autofillReport.filled).toEqual(["full_name", "email"]);
    expect(autofillReport.skipped).toEqual(["why_role"]);
    expect(autofillReport.failed).toEqual(["missing_id"]);
    expect(autofillReport.needs_user_input).toEqual(["work_authorization"]);
    expect(autofillReport.resume_attachment).toBe("USER_ACTION_REQUIRED");
    expect(autofillReport.submission_performed).toBe(false);

    await expect(page.locator("#full_name")).toHaveValue("Alex Rivera");
    await expect(page.locator("#email")).toHaveValue("alex@example.com");
    const submitted = await page.evaluate(
      () => (window as unknown as { __submitted?: boolean }).__submitted === true
    );
    expect(submitted).toBe(false);
  });
});
