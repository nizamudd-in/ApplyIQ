# Testing Strategy

## Test layers

### Backend unit tests
- OpenRouter request construction
- Retry and timeout behavior
- Pydantic schema validation
- Job normalization
- Candidate evidence matching
- Resume claim validation
- Answer resolution
- Field mapping confidence
- DOCX generation
- File validation

### Backend integration tests
- Registration/login
- User profile CRUD
- User ownership isolation
- Resume upload/extraction
- Job creation and analysis
- Preparation orchestration
- Tailored resume storage/download
- Application answer approval
- Autofill result recording

### Frontend tests
- Authentication screens
- Profile editing and verification
- Resume upload and extraction review
- Job analysis display
- Resume preview and download
- Answer editing/approval
- Job tracker states
- Error and loading states

### Extension tests
- JSON-LD extraction
- Generic visible DOM extraction
- Platform adapter behavior
- Form field detection
- Label/ARIA mapping
- Dynamic form mutation
- React-controlled inputs
- Textarea/select/radio/checkbox handling
- Preview edit and skip
- User-triggered fill
- Failed-field reporting
- No-submit invariant

## Mock application fixture

Create a local test page with:
- Job title and company
- Full job description
- Required and preferred skills
- Name/email/phone fields
- LinkedIn/GitHub fields
- Education fields
- Project/experience questions
- Why-this-role question
- Work authorization question
- Resume file input
- Submit button

## End-to-end acceptance test

1. Open mock job page.
2. Click extension one-click action.
3. Verify JD extraction.
4. Verify normalized job saved.
5. Verify job analysis.
6. Verify tailored resume created and saved.
7. Verify every resume claim has evidence.
8. Verify missing answer is generated only when supported by facts.
9. Verify legal/unknown field is marked for user input.
10. Verify fields are previewed before filling.
11. Confirm supported fields are filled.
12. Confirm failed/unmatched fields are reported.
13. Confirm resume attachment is honestly reported.
14. Confirm submit button was not clicked.

## Definition of done

A feature is done only when:
- implementation exists
- validation exists
- tests pass
- errors are handled
- docs are updated
- no fake success states remain
