"""Khati backend API (multi-image /analyze with Gemini vision, rule engine, and /reports)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware

from app.db import init_db, insert_report, list_reports
from app.rules import evaluate_label
from app.schemas import (
    AnalyzeResponse,
    HealthResponse,
    ReportCreate,
    ReportResponse,
)
from app.vision import (
    MAX_FILE_BYTES,
    MAX_IMAGES,
    ImageInput,
    InvalidImageError,
    InvalidVisionResponseError,
    MissingApiKeyError,
    VisionModelError,
    VisionTimeoutError,
    extract_label_from_images,
)

load_dotenv(dotenv_path=Path(__file__).resolve().parents[1] / ".env", override=False)

LOCAL_FRONTEND_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Ensure the SQLite database directory and schema exist at startup."""
    init_db()
    yield


app = FastAPI(title="Khati API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=LOCAL_FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Return service health status."""
    return HealthResponse(status="ok")


@app.get("/reports", response_model=list[ReportResponse])
async def get_reports(
    batch_no: str | None = Query(default=None),
) -> list[ReportResponse]:
    """Return community reports newest first, optionally filtered by batch_no."""
    return list_reports(batch_no=batch_no)


@app.post("/reports", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
async def create_report(payload: ReportCreate) -> ReportResponse:
    """Validate and store a new community product report."""
    return insert_report(payload, is_demo=False)


@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze(
    images: list[UploadFile] = File(default=[]),
) -> AnalyzeResponse:
    """Accept 1-5 product label images, extract merged fields via Gemini, and run rules."""
    try:
        if not images:
            raise HTTPException(
                status_code=400,
                detail="At least 1 image file is required.",
            )
        if len(images) > MAX_IMAGES:
            raise HTTPException(
                status_code=400,
                detail=f"At most {MAX_IMAGES} image files are allowed (received {len(images)}).",
            )

        image_inputs: list[ImageInput] = []
        for upload in images:
            data = await upload.read(MAX_FILE_BYTES + 1)
            image_inputs.append(
                ImageInput(
                    data=data,
                    content_type=upload.content_type,
                    filename=upload.filename,
                )
            )
    finally:
        for upload in images:
            await upload.close()

    try:
        vision_result = await extract_label_from_images(image_inputs)
    except InvalidImageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except VisionTimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except MissingApiKeyError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except (VisionModelError, InvalidVisionResponseError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    verdict, reasons = evaluate_label(vision_result.extracted)
    if vision_result.conflicts:
        reasons = [*reasons, *vision_result.conflicts]

    return AnalyzeResponse(
        extracted=vision_result.extracted,
        verdict=verdict,
        reasons=reasons,
    )
