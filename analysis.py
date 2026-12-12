"""Analyze: look for recognized markers in PNG text metadata and in RGB LSBs.

The two checks are independent. A text field on its own (e.g. a Description)
is NOT evidence of hidden content, so ordinary fields are only listed.

Usage:  python analysis.py image.png
"""
import argparse
import json

from stego_common import MAGIC, StegoError, normalize, read_frame, validate_png

# Metadata keys that this project treats as stego-tool markers (edit as needed).
MARKER_KEYS = {"stego", "stegano", "steganography", "hidden", "hiddendata", "secret", "payload"}
MARKER_PREFIX = MAGIC.decode()           # "STG1"
NO_MARKER = "No supported marker found."


def _check_metadata(img):
    fields = {k: v for k, v in getattr(img, "text", {}).items()
              if isinstance(k, str) and isinstance(v, str)}
    hits = []
    for key, value in fields.items():
        if key.lower() in MARKER_KEYS:
            hits.append(f"Field '{key}' uses a recognized stego marker name.")
        elif value.startswith(MARKER_PREFIX):
            hits.append(f"Field '{key}' starts with the '{MARKER_PREFIX}' marker.")
    return {
        "marker_found": bool(hits),
        "reasons": hits,
        # listed for information only; a comment alone is not treated as evidence
        "text_fields": {k: (v if len(v) <= 200 else v[:200] + "...") for k, v in fields.items()},
    }


def _check_lsb(img):
    frame = read_frame(img)
    if not frame["found"]:
        return {"marker_found": False, "detail": frame["reason"]}
    result = {"marker_found": frame["crc_ok"], "payload_bytes": frame["length"], "checksum_ok": frame["crc_ok"]}
    if frame["crc_ok"]:
        try:
            result["message_preview"] = frame["payload"].decode("utf-8")[:200]
        except UnicodeDecodeError:
            result["message_preview"] = None
        result["detail"] = "Recognized marker found in the RGB least significant bits."
    else:
        result["detail"] = "Marker header found but checksum failed (corrupted or not ours)."
    return result


def analyze_image(png_bytes):
    original = validate_png(png_bytes)
    metadata = _check_metadata(original)
    lsb = _check_lsb(normalize(original))

    locations = []
    if metadata["marker_found"]:
        locations.append("PNG text metadata")
    if lsb["marker_found"]:
        locations.append("RGB pixel LSBs")
    verdict = ("Recognized marker found in: " + " and ".join(locations) + ".") if locations else NO_MARKER
    return {"valid_png": True, "size": [original.width, original.height], "mode": original.mode,
            "metadata": metadata, "lsb": lsb, "marker_found": bool(locations), "verdict": verdict}


def main():
    ap = argparse.ArgumentParser(description="Check a PNG for supported stego markers.")
    ap.add_argument("input")
    args = ap.parse_args()
    with open(args.input, "rb") as f:
        data = f.read()
    try:
        print(json.dumps(analyze_image(data), indent=2))
    except StegoError as e:
        raise SystemExit(f"Error: {e}")


if __name__ == "__main__":
    main()
