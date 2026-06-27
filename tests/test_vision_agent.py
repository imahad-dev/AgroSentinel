"""
AgroSentinel - Vision Agent Test Suite

Calls ``diagnose()`` directly with three sample images as SINGLE standalone
calls with no shared history between them.  Each call is a stateless
single-turn request to the Gemini API.

Usage:
    python -m tests.test_vision_agent          (from project root)
    python tests/test_vision_agent.py          (direct execution)

Scenarios:
    1. Diseased leaf   – Early Blight sample  → expect "early_blight"
    2. Healthy leaf     – Healthy sample       → expect "healthy"
    3. Non-tomato leaf  – Caladium (pink)      → expect "unclear"
"""

import asyncio
import json
import os
import sys
from pathlib import Path

# Force UTF-8 stdout on Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Ensure project root is on the import path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

load_dotenv()

from agents.vision_agent import diagnose

SEPARATOR = "=" * 70

# ── Sample image paths ───────────────────────────────────────────────
_DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "sample_images"

SAMPLE_IMAGES: list[dict] = [
    {
        "label": "Diseased Leaf (Early Blight)",
        "filename": "0012b9d2-2130-4a06-a834-b1f3af34f57e___RS_Erly.B 8389.JPG",
        "mime_type": "image/jpeg",
        "expected_disease": "early_blight",
    },
    {
        "label": "Healthy Leaf",
        "filename": "017a4026-813a-4983-887a-4052bb78c397___RS_HL 0218.JPG",
        "mime_type": "image/jpeg",
        "expected_disease": "healthy",
    },
    {
        "label": "Non-Tomato (Caladium Pink Splash)",
        "filename": "non-tomato-caladium-pink-splash-royalty-free-image-1720643818.jpg",
        "mime_type": "image/jpeg",
        "expected_disease": "unclear",
    },
]


# ── Test runner ──────────────────────────────────────────────────────

async def run_scenario(sample: dict) -> tuple[str, bool, dict]:
    """Run one standalone diagnose() call and return (label, passed, result)."""
    label = sample["label"]
    image_path = _DATA_DIR / sample["filename"]

    print(f"\n{SEPARATOR}")
    print(f"  SCENARIO: {label}")
    print(SEPARATOR)

    if not image_path.exists():
        print(f"  [SKIP]  Image file not found: {image_path}")
        return label, False, {}

    image_bytes = image_path.read_bytes()
    print(f"  File:    {sample['filename']}")
    print(f"  Size:    {len(image_bytes):,} bytes")
    print(f"  MIME:    {sample['mime_type']}")

    # Each call is a completely independent, stateless single-turn request
    result = await diagnose(image_bytes, sample["mime_type"])

    print(f"  Result:  {json.dumps(result, indent=4)}")

    # Validation checks
    passed = True
    issues: list[str] = []

    # Check that all required keys are present
    for key in ("disease", "confidence", "visual_evidence"):
        if key not in result:
            issues.append(f"Missing key: {key}")
            passed = False

    # Check disease value is one of the allowed enum values
    allowed = {"early_blight", "late_blight", "tylcv", "healthy", "unclear"}
    if result.get("disease") not in allowed:
        issues.append(f"Invalid disease value: {result.get('disease')}")
        passed = False

    # Check confidence is a float in [0, 1]
    conf = result.get("confidence")
    if not isinstance(conf, (int, float)) or not (0.0 <= conf <= 1.0):
        issues.append(f"Confidence out of range: {conf}")
        passed = False

    # Check visual_evidence is a non-empty string
    evidence = result.get("visual_evidence")
    if not isinstance(evidence, str) or len(evidence.strip()) == 0:
        issues.append(f"visual_evidence is empty or not a string")
        passed = False

    # Soft expectation check (informational, does not fail the test)
    expected = sample["expected_disease"]
    actual = result.get("disease")
    if actual == expected:
        print(f"\n  [PASS]  disease = '{actual}' (matches expected '{expected}')")
    else:
        print(f"\n  [NOTE]  disease = '{actual}' (expected '{expected}' — model discretion)")

    if issues:
        for issue in issues:
            print(f"  [FAIL]  {issue}")
    elif passed:
        print(f"  [PASS]  All structural validations passed")

    return label, passed, result


async def main():
    print("\nAgroSentinel - Vision Agent Test Suite")
    print("Stateless single-turn calls to Gemini API\n")

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("[ERROR] GEMINI_API_KEY not set. Cannot run live API tests.")
        print("        Set it in your .env file and try again.")
        sys.exit(1)

    results: list[tuple[str, bool]] = []

    for sample in SAMPLE_IMAGES:
        label, passed, _ = await run_scenario(sample)
        results.append((label, passed))

    # ── Summary ──────────────────────────────────────────────────────
    print(f"\n{SEPARATOR}")
    print("  SUMMARY")
    print(SEPARATOR)
    all_passed = True
    for name, passed in results:
        status_str = "PASS" if passed else "FAIL"
        print(f"  {status_str}  {name}")
        if not passed:
            all_passed = False
    print(SEPARATOR)

    if not all_passed:
        print("\nSome tests FAILED.")
        sys.exit(1)

    print("\nAll 3 scenarios passed structural validation.")


if __name__ == "__main__":
    asyncio.run(main())
