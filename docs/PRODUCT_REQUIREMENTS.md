# Product Requirements — AI JobPilot

## 1. Product vision

Make applying to an individual job less repetitive without removing user oversight. The user should not need to copy a job description, manually create a tailored resume, or draft every ordinary application answer.

## 2. Primary user story

As a job seeker, I want to open a job application page and click one extension button so that JobPilot can understand the role, create a tailored resume, prepare answers and fill supported fields using my verified profile.

## 3. Functional requirements

### Candidate profile
- Personal/contact details and links
- Education, skills, experience, projects, certifications and languages
- Preferences such as roles, locations and work modes
- Source/provenance for extracted facts
- Per-field verification state
- User editing and deletion

### Master resume
- Upload PDF and DOCX
- Validate MIME type, extension and file size
- Extract text and structured candidate facts
- Show extracted information for correction
- Never mark extracted facts verified without user confirmation
- Preserve original master resume

### Page-aware job extraction
- Extract current page URL, job title, company and full job description where available
- Use visible DOM, accessible labels, structured metadata and JSON-LD JobPosting
- Support configurable platform adapters
- Store normalized job data and extraction confidence
- Avoid duplicate jobs using normalized URL and identifying attributes
- Clearly report incomplete extraction rather than inventing missing content

### Job analysis
- Extract required and preferred skills
- Extract responsibilities, experience and education requirements
- Compare requirements against verified candidate evidence
- Separate supported matches, missing requirements and unverified skills
- Provide evidence-based keyword coverage, not a hiring probability

### Tailored resume
- Generate a distinct resume for each job
- Keep master resume unchanged
- Tailor summary, skill ordering and relevant project/experience bullets
- Preserve factual meaning and source evidence
- Produce ATS-readable DOCX and PDF where conversion is available
- Store versions and associate each resume with its job
- Allow preview, editing and download

### Application answers
- First search verified profile and approved saved answers
- If no answer exists, generate using the question, job description and relevant verified candidate evidence
- Save generated answers as pending until approved for reuse
- Ask for missing information for factual/legal declarations
- Allow editing and approval

### Autofill
- Detect supported visible and enabled fields
- Map fields using deterministic rules first and AI only for ambiguity
- Show field-to-value preview and confidence
- Allow editing, skipping and selective fill
- Fill supported text, email, phone, URL, textarea, select, radio and checkbox controls
- Handle common framework-controlled inputs where possible
- Report filled, skipped, failed and unresolved fields
- Never click submit

### Resume attachment
- Prepare the tailored file and offer download/attach guidance
- Use only browser-supported, user-initiated file selection/attachment flows
- If silent attachment is blocked, clearly ask the user to attach the downloaded file manually
- Never report attachment success without confirmation

### Tracking
- Save job, company, URL, tailored resume and status
- Statuses: Saved, Preparing, Applied, Assessment, Interview, Offer, Rejected, Withdrawn
- User-controlled status updates and notes

## 4. Non-functional requirements

- Secure user data isolation
- API key confidentiality
- Responsive dashboard
- Accessible controls and clear error states
- Validated API contracts
- Retry/timeouts for external AI calls
- Observability without logging resume contents or secrets
- Automated tests for critical workflows
- Documented local setup and deployment

## 5. Out of scope

- Autonomous mass applying
- Automatic submission
- CAPTCHA solving
- Bypassing bot detection or site restrictions
- Scraping pages the user cannot access
- Guessing legally significant answers
- Guaranteed ATS ranking or interview outcomes
