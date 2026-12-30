from collections.abc import Callable
import logging
from uuid import UUID

logger = logging.getLogger(__name__)

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.automation import (
    Application,
    ApplicationStatus,
    AutofillLog,
    ContextSource,
    Preparation,
    PreparationMode,
    PreparationStatus,
)
from app.schemas.automation import (
    AutofillResultRequest,
    PreparationResponse,
    PrepareApplicationRequest,
)
from app.schemas.job import JobAnalysisResponse, JobCreate, JobResponse
from app.services.context_service import MIN_JD_LENGTH, ContextService
from app.services.cover_letter_service import CoverLetterService
from app.services.form_mapping_service import FormMappingService
from app.services.jd_extraction_service import JdExtractionService
from app.services.job_analysis_service import JobAnalysisService
from app.services.job_service import JobService
from app.services.resume_tailoring_service import ResumeTailoringService


class PreparationService:
    @staticmethod
    def create_preparation(
        db: Session, user_id: UUID, payload: PrepareApplicationRequest
    ) -> Preparation:
        if payload.idempotency_key:
            existing = db.scalar(
                select(Preparation).where(
                    Preparation.user_id == user_id,
                    Preparation.idempotency_key == payload.idempotency_key,
                )
            )
            if existing is not None:
                return existing

        prep = Preparation(
            user_id=user_id,
            status=PreparationStatus.CREATED,
            idempotency_key=payload.idempotency_key,
            progress_json={"step": "CREATED", "steps_completed": []},
            result_json={},
        )
        db.add(prep)
        db.commit()
        db.refresh(prep)
        return prep

    @staticmethod
    async def run_preparation(
        preparation_id: UUID,
        user_id: UUID,
        payload: PrepareApplicationRequest,
        session_factory: Callable[[], Session] | None = None,
    ) -> None:
        factory = session_factory or SessionLocal
        db = factory()
        try:
            prep = db.scalar(
                select(Preparation).where(
                    Preparation.id == preparation_id, Preparation.user_id == user_id
                )
            )
            if prep is None or prep.status == PreparationStatus.CANCELLED:
                return

            def _advance(new_status: PreparationStatus) -> None:
                db.refresh(prep)
                if prep.status == PreparationStatus.CANCELLED:
                    raise RuntimeError("CANCELLED")
                completed = list(prep.progress_json.get("steps_completed", []))
                if prep.status.value not in completed:
                    completed.append(prep.status.value)
                prep.status = new_status
                prep.progress_json = {"step": new_status.value, "steps_completed": completed}
                db.commit()

            # 1. EXTRACTING -> determine context source
            # (CURRENT_PAGE vs PREVIOUS_JOB_PAGE vs SAVED_JOB vs PROFILE_ONLY)
            _advance(PreparationStatus.EXTRACTING)
            jd_text = payload.extracted_page_content.job_description.strip()
            has_current_jd = len(jd_text) >= MIN_JD_LENGTH

            job = None
            context_source = ContextSource.PROFILE_ONLY
            preparation_mode = PreparationMode.PROFILE_ONLY
            has_jd = False
            context_confidence = 0.0

            if has_current_jd:
                normalized_fields, ai_enriched = await JdExtractionService.enrich_if_needed(
                    db, user_id, payload.extracted_page_content
                )
                job = JobService.create_job(
                    db,
                    user_id,
                    JobCreate(
                        job_url=payload.page_url,
                        application_url=payload.extracted_page_content.application_url
                        or payload.page_url,
                        title=normalized_fields.get("job_title")
                        or payload.extracted_page_content.job_title
                        or payload.page_title
                        or "Untitled Role",
                        company=normalized_fields.get("company_name")
                        or payload.extracted_page_content.company_name,
                        location=normalized_fields.get("location")
                        or payload.extracted_page_content.location,
                        employment_type=normalized_fields.get("employment_type")
                        or payload.extracted_page_content.employment_type,
                        description=jd_text,
                        extraction_source=payload.extracted_page_content.extraction_source,
                        extraction_confidence=payload.extracted_page_content.extraction_confidence,
                    ),
                )
                context_source = ContextSource.CURRENT_PAGE
                preparation_mode = PreparationMode.JOB_SPECIFIC
                has_jd = True
                context_confidence = payload.extracted_page_content.extraction_confidence
            else:
                normalized_fields = {
                    "responsibilities": list(payload.extracted_page_content.responsibilities),
                    "required_skills": list(payload.extracted_page_content.required_skills),
                    "preferred_skills": list(payload.extracted_page_content.preferred_skills),
                    "qualifications": list(payload.extracted_page_content.qualifications),
                }
                ai_enriched = False
                resolved = ContextService.resolve_context(
                    db,
                    user_id=user_id,
                    url=payload.page_url,
                    context_id=payload.context_id,
                    tab_key=payload.tab_key,
                    job_title=payload.extracted_page_content.job_title,
                    company=payload.extracted_page_content.company_name,
                )
                if resolved.has_jd and resolved.job_id is not None:
                    job = JobService.get_job(db, user_id, resolved.job_id)
                    context_source = resolved.context_source
                    preparation_mode = PreparationMode.JOB_SPECIFIC
                    has_jd = True
                    context_confidence = resolved.context_confidence

            if job is not None:
                prep.job_id = job.id
                db.commit()

                # 2. ANALYZING
                _advance(PreparationStatus.ANALYZING)
                analysis = await JobAnalysisService.analyze_job(db, user_id, job.id)

                # 3. GENERATING_RESUME
                _advance(PreparationStatus.GENERATING_RESUME)
                template = str(payload.user_preferences.get("resume_template", "clean_a4"))
                tailored = await ResumeTailoringService.tailor_resume(
                    db, user_id=user_id, job_id=job.id, template=template
                )
                prep.tailored_resume_id = tailored.id
                db.commit()

                # Ensure Application tracker row exists
                existing_app = db.scalar(
                    select(Application).where(
                        Application.user_id == user_id, Application.job_id == job.id
                    )
                )
                if existing_app is None:
                    db.add(
                        Application(
                            user_id=user_id,
                            job_id=job.id,
                            tailored_resume_id=tailored.id,
                            status=ApplicationStatus.PREPARING,
                        )
                    )
                    db.commit()
                else:
                    existing_app.tailored_resume_id = tailored.id
                    db.commit()

                job_dict = JobResponse.model_validate(job).model_dump(mode="json")
                analysis_dict = JobAnalysisResponse.model_validate(analysis).model_dump(mode="json")
                tailored_dict = tailored.model_dump(mode="json")
            else:
                job_dict = None
                analysis_dict = None
                tailored_dict = None

            # 4. GENERATING_ANSWERS (including Cover Letter when form has it or user selected it)
            _advance(PreparationStatus.GENERATING_ANSWERS)
            has_cover_letter_field = any(
                FormMappingService.classify_field_semantics(f)
                in ("cover_letter", "cover_letter_file")
                for f in payload.application_fields
            )
            user_wants_cover_letter = bool(
                payload.user_preferences.get("include_cover_letter", False)
            )
            cover_letter_dict: dict | None = None
            if has_cover_letter_field or user_wants_cover_letter:
                cover_letter_dict = await CoverLetterService.generate_cover_letter(
                    db,
                    user_id=user_id,
                    preparation_id=preparation_id,
                    job=job,
                    reason="form_detected" if has_cover_letter_field else "user_selected",
                )

            # 5. MAPPING_FIELDS
            _advance(PreparationStatus.MAPPING_FIELDS)
            mappings = await FormMappingService.map_fields(
                db,
                user_id=user_id,
                fields=payload.application_fields,
                job_id=job.id if job else None,
                cover_letter_text=cover_letter_dict.get("text") if cover_letter_dict else None,
                cover_letter_fact_ids=(
                    cover_letter_dict.get("supporting_fact_ids") if cover_letter_dict else None
                ),
                cover_letter_has_pdf=bool(cover_letter_dict and cover_letter_dict.get("has_pdf")),
            )

            missing_info = [
                {
                    "field_id": m.field_id,
                    "candidate_field": m.candidate_field,
                    "reason": m.reason,
                }
                for m in mappings
                if m.status in ("NEEDS_USER_INPUT", "USER_ACTION_REQUIRED")
            ]

            # Separate 5 status concepts cleanly
            if not has_jd:
                jd_status = (
                    "LOW_CONFIDENCE"
                    if payload.extracted_page_content.jd_status == "LOW_CONFIDENCE"
                    else "NOT_FOUND"
                )
            elif context_source in (ContextSource.PREVIOUS_JOB_PAGE, ContextSource.SAVED_JOB):
                jd_status = "RECOVERED"
            elif payload.extracted_page_content.jd_status in (
                "EXTRACTED",
                "PARTIAL",
                "LOW_CONFIDENCE",
            ):
                jd_status = payload.extracted_page_content.jd_status
            else:
                jd_status = "EXTRACTED" if len(jd_text) >= 150 else "PARTIAL"

            analysis_status = "COMPLETED" if analysis_dict is not None else "SKIPPED_NO_JD"

            ready_mappings = [m for m in mappings if m.status == "READY"]
            if not payload.application_fields:
                form_status = "NOT_DETECTED"
            elif ready_mappings and not missing_info:
                form_status = "READY_TO_AUTOFILL"
            elif ready_mappings:
                form_status = "MAPPING_REQUIRED"
            else:
                form_status = "DETECTED"

            if not has_jd:
                prep_status = "PROFILE_ONLY"
            elif missing_info or jd_status in ("PARTIAL", "LOW_CONFIDENCE"):
                prep_status = "REVIEW_REQUIRED"
            else:
                prep_status = "PREPARED"

            jd_quality = {
                "completeness_score": payload.extracted_page_content.completeness_score,
                "confidence_score": context_confidence,
                "source_reliability": payload.extracted_page_content.source_reliability,
                "extraction_source": payload.extracted_page_content.extraction_source,
                "extraction_strategy": payload.extracted_page_content.extraction_strategy,
                "extraction_timestamp": payload.extracted_page_content.extraction_timestamp,
                "original_source_url": payload.extracted_page_content.original_source_url
                or payload.page_url,
                "ai_enriched": ai_enriched,
                "field_evidence": payload.extracted_page_content.field_evidence,
                "normalized_fields": normalized_fields,
            }

            prep.result_json = {
                "context_source": context_source.value,
                "preparation_mode": preparation_mode.value,
                "has_jd": has_jd,
                "context_confidence": context_confidence,
                "jd_status": jd_status,
                "jd_quality": jd_quality,
                "analysis_status": analysis_status,
                "prep_status": prep_status,
                "form_status": form_status,
                "job": job_dict,
                "analysis": analysis_dict,
                "tailored_resume": tailored_dict,
                "cover_letter": cover_letter_dict,
                "field_mappings": [m.model_dump(mode="json") for m in mappings],
                "missing_information": missing_info,
            }
            db.commit()
            _advance(PreparationStatus.READY_TO_AUTOFILL)

        except RuntimeError as exc:
            if str(exc) == "CANCELLED":
                return
            raise
        except HTTPException as exc:
            db.rollback()
            prep = db.scalar(select(Preparation).where(Preparation.id == preparation_id))
            if prep is not None:
                prep.status = PreparationStatus.FAILED
                prep.error_code = f"HTTP_{exc.status_code}"
                prep.error_message = str(exc.detail)
                db.commit()
        except Exception as exc:
            logger.exception("Preparation %s failed unexpectedly", preparation_id)
            db.rollback()
            prep = db.scalar(select(Preparation).where(Preparation.id == preparation_id))
            if prep is not None:
                prep.status = PreparationStatus.FAILED
                prep.error_code = "INTERNAL_ERROR"
                detail = str(exc).strip().splitlines()[0][:200] if str(exc).strip() else ""
                prep.error_message = (
                    f"Preparation failed unexpectedly ({type(exc).__name__}: {detail})."
                    if detail
                    else f"Preparation failed unexpectedly ({type(exc).__name__})."
                )
                db.commit()
        finally:
            db.close()

    @staticmethod
    def get_preparation(db: Session, user_id: UUID, preparation_id: UUID) -> PreparationResponse:
        prep = db.scalar(
            select(Preparation).where(
                Preparation.id == preparation_id, Preparation.user_id == user_id
            )
        )
        if prep is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Preparation not found."
            )
        return PreparationService.to_response(prep)

    @staticmethod
    def cancel_preparation(db: Session, user_id: UUID, preparation_id: UUID) -> PreparationResponse:
        prep = db.scalar(
            select(Preparation).where(
                Preparation.id == preparation_id, Preparation.user_id == user_id
            )
        )
        if prep is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Preparation not found."
            )
        prep.status = PreparationStatus.CANCELLED
        db.commit()
        db.refresh(prep)
        return PreparationService.to_response(prep)

    @staticmethod
    def record_autofill_result(
        db: Session,
        user_id: UUID,
        preparation_id: UUID,
        payload: AutofillResultRequest,
    ) -> PreparationResponse:
        prep = db.scalar(
            select(Preparation).where(
                Preparation.id == preparation_id, Preparation.user_id == user_id
            )
        )
        if prep is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Preparation not found."
            )

        for fid in payload.filled:
            db.add(
                AutofillLog(
                    user_id=user_id,
                    preparation_id=prep.id,
                    field_id=fid,
                    result="FILLED",
                )
            )
        for fid in payload.skipped:
            db.add(
                AutofillLog(
                    user_id=user_id,
                    preparation_id=prep.id,
                    field_id=fid,
                    result="SKIPPED",
                )
            )
        for fid in payload.failed:
            db.add(
                AutofillLog(
                    user_id=user_id,
                    preparation_id=prep.id,
                    field_id=fid,
                    result="FAILED",
                )
            )
        for fid in payload.needs_user_input:
            db.add(
                AutofillLog(
                    user_id=user_id,
                    preparation_id=prep.id,
                    field_id=fid,
                    result="NEEDS_USER_INPUT",
                )
            )

        res = dict(prep.result_json or {})
        res["autofill_report"] = payload.model_dump()
        prep.result_json = res
        prep.status = (
            PreparationStatus.REVIEW_REQUIRED
            if payload.needs_user_input
            or payload.failed
            or payload.resume_attachment == "USER_ACTION_REQUIRED"
            else PreparationStatus.COMPLETED
        )
        db.commit()
        db.refresh(prep)
        return PreparationService.to_response(prep)

    @staticmethod
    def to_response(prep: Preparation) -> PreparationResponse:
        res = prep.result_json or {}
        return PreparationResponse(
            preparation_id=prep.id,
            status=prep.status,
            context_source=ContextSource(
                res.get("context_source", ContextSource.PROFILE_ONLY.value)
            ),
            preparation_mode=PreparationMode(
                res.get("preparation_mode", PreparationMode.PROFILE_ONLY.value)
            ),
            has_jd=bool(res.get("has_jd", False)),
            context_confidence=float(res.get("context_confidence", 0.0)),
            jd_status=res.get("jd_status", "NOT_FOUND"),
            jd_quality=res.get("jd_quality", {}),
            analysis_status=res.get("analysis_status", "PENDING"),
            prep_status=res.get("prep_status", "READY_TO_PREPARE"),
            form_status=res.get("form_status", "NOT_DETECTED"),
            progress_json=prep.progress_json or {},
            job=res.get("job"),
            analysis=res.get("analysis"),
            tailored_resume=res.get("tailored_resume"),
            cover_letter=res.get("cover_letter"),
            answers=res.get("answers", []),
            field_mappings=res.get("field_mappings", []),
            missing_information=res.get("missing_information", []),
            error_code=prep.error_code,
            error_message=prep.error_message,
            created_at=prep.created_at,
            updated_at=prep.updated_at,
        )
