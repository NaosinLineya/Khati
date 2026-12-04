"""CLI helper to test Gemini vision label extraction on 1-5 local image files."""

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.vision import VisionError, extract_label_from_image_files  # noqa: E402


def main() -> int:
    """Parse CLI arguments, extract merged label fields from images, and print JSON."""
    parser = argparse.ArgumentParser(
        description="Run Gemini vision label extraction on 1 to 5 product images."
    )
    parser.add_argument(
        "image_paths",
        nargs="+",
        help="Paths to 1-5 product label image files.",
    )
    args = parser.parse_args()

    try:
        result = extract_label_from_image_files(args.image_paths)
    except (FileNotFoundError, VisionError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    output = result.extracted.model_dump()
    if result.conflicts:
        output["conflicts"] = result.conflicts

    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
