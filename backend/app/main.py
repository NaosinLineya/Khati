"""Khati backend API (multi-image /analyze with Gemini vision and rule engine)."""

from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.rules import evaluate_label
from app.schemas import (
    AnalyzeResponse,
    HealthResponse,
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

app = FastAPI(title="Khati API", version="0.1.0")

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
