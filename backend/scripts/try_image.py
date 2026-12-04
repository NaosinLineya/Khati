"""CLI helper to test Gemini vision label extraction on a local image file."""

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.vision import VisionError, extract_label_from_image_file  # noqa: E402


def main() -> int:
    """Parse CLI arguments, extract label fields from the image, and print JSON."""
    parser = argparse.ArgumentParser(
        description="Run Gemini vision label extraction on a product image."
    )
    parser.add_argument("image_path", help="Path to the product label image file.")
    args = parser.parse_args()

    try:
        extracted = extract_label_from_image_file(args.image_path)
    except (FileNotFoundError, VisionError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(extracted.model_dump(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
