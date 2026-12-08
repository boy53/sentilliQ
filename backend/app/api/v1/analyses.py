"""FastAPI v1 routes for text/image/video analysis and history management."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, Query, Response, UploadFile

from app.dependencies import AnalysisOrchestratorDep, UploadLimitsDep
from app.schemas.analysis import (
    AnalysisResponse,
    FactVerifyRequest,
    FactVerifyResponse,
    TextAnalysisCreateRequest,
    UrlAnalysisCreateRequest,
)
from app.schemas.history import AnalysisHistory, AnalysisHistoryQuery
from app.utils.uploads import (
    read_upload_with_limit,
    sanitize_upload_filename,
    validate_content_type,
)
from shared.contracts.enums import AnalysisStatus, InputType, RiskTier

router = APIRouter()


@router.post(
    "/analyze/text",
    response_model=AnalysisResponse,
    summary="Analyze English news text or social claim",
)
async def analyze_text(
    payload: TextAnalysisCreateRequest,
    orchestrator: AnalysisOrchestratorDep,
) -> AnalysisResponse:
    """Run NLP -> Geolocation -> Fusion pipeline and persist the unified report."""
    return await orchestrator.analyze_text(payload)


@router.post(
    "/analyze/url",
    response_model=AnalysisResponse,
    summary="Fetch article URL and run multimodal credibility and verification pipeline",
)
async def analyze_url(
    payload: UrlAnalysisCreateRequest,
    orchestrator: AnalysisOrchestratorDep,
) -> AnalysisResponse:
    """Fetch HTML article text & images -> Vision/OCR -> NLP/Geo/Verification -> Fusion."""
    return await orchestrator.analyze_url(payload)


@router.post(
    "/verify",
    response_model=FactVerifyResponse,
    summary="Verify a claim against cited evidence and save the report",
)
async def verify_fact(
    payload: FactVerifyRequest,
    orchestrator: AnalysisOrchestratorDep,
) -> FactVerifyResponse:
    return await orchestrator.verify_fact(payload)


@router.post(
    "/analyze/image",
    response_model=AnalysisResponse,
    summary="Analyze uploaded image, meme, or screenshot",
)
async def analyze_image(
    orchestrator: AnalysisOrchestratorDep,
    limits: UploadLimitsDep,
    file: Annotated[UploadFile, File(...)],
    input_type: Annotated[InputType, Form()] = InputType.IMAGE,
    text: Annotated[str | None, Form()] = None,
    source_context: Annotated[str | None, Form()] = None,
    skip_cache: Annotated[bool, Form()] = False,
) -> AnalysisResponse:
    """Run Vision + OCR -> NLP -> Geolocation -> Fusion pipeline cleanly off the event loop."""
    try:
        declared_mime = validate_content_type(file.content_type, limits.allowed_image_mime_types)
        file_bytes = await read_upload_with_limit(
            file,
            max_bytes=limits.max_image_size_bytes,
            chunk_size=limits.upload_chunk_size_bytes,
        )
        original_filename = sanitize_upload_filename(
            file.filename,
            default_stem="image",
            mime_type=declared_mime,
        )
    finally:
        await file.close()

    return await orchestrator.analyze_image(
        file_bytes=file_bytes,
        original_filename=original_filename,
        declared_mime=declared_mime,
        input_type=input_type,
        text=text,
        source_context=source_context,
        skip_cache=skip_cache,
    )


@router.post(
    "/analyze/video",
    response_model=AnalysisResponse,
    summary="Analyze short uploaded video clip (<= 60s)",
)
async def analyze_video(
    orchestrator: AnalysisOrchestratorDep,
    limits: UploadLimitsDep,
    file: Annotated[UploadFile, File(...)],
    text: Annotated[str | None, Form()] = None,
    source_context: Annotated[str | None, Form()] = None,
    skip_cache: Annotated[bool, Form()] = False,
) -> AnalysisResponse:
    """Sample bounded OpenCV frames -> Vision + OCR -> NLP -> Geolocation -> Fusion."""
    try:
        declared_mime = validate_content_type(file.content_type, limits.allowed_video_mime_types)
        file_bytes = await read_upload_with_limit(
            file,
            max_bytes=limits.max_video_size_bytes,
            chunk_size=limits.upload_chunk_size_bytes,
        )
        original_filename = sanitize_upload_filename(
            file.filename,
            default_stem="video",
            mime_type=declared_mime,
        )
    finally:
        await file.close()

    return await orchestrator.analyze_video(
        file_bytes=file_bytes,
        original_filename=original_filename,
        declared_mime=declared_mime,
        text=text,
        source_context=source_context,
        skip_cache=skip_cache,
    )


@router.get(
    "/analyses",
    response_model=AnalysisHistory,
    summary="List paginated analysis history",
)
async def list_analyses(
    orchestrator: AnalysisOrchestratorDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    input_type: Annotated[InputType | None, Query()] = None,
    status: Annotated[AnalysisStatus | None, Query()] = None,
    risk_tier: Annotated[RiskTier | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
) -> AnalysisHistory:
    """Return paginated and filtered analysis summaries from persistence."""
    query = AnalysisHistoryQuery(
        page=page,
        page_size=page_size,
        input_type=input_type,
        status=status,
        risk_tier=risk_tier,
        search=search,
    )
    return await orchestrator.list_analyses(query)


@router.get(
    "/analyses/{analysis_id}",
    response_model=AnalysisResponse,
    summary="Fetch full persisted analysis report by ID",
)
async def get_analysis(
    analysis_id: UUID,
    orchestrator: AnalysisOrchestratorDep,
) -> AnalysisResponse:
    """Retrieve a persisted AnalysisResponse by UUID."""
    return await orchestrator.get_analysis(analysis_id)


@router.delete(
    "/analyses/{analysis_id}",
    status_code=204,
    summary="Delete a persisted analysis record and derivative artifacts",
)
async def delete_analysis(
    analysis_id: UUID,
    orchestrator: AnalysisOrchestratorDep,
) -> Response:
    """Delete a stored analysis and cascade-remove module results and locations."""
    await orchestrator.delete_analysis(analysis_id)
    return Response(status_code=204)
