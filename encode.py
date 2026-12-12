"""Encode: hide a text message in the RGB LSBs of a PNG and return a NEW PNG.
"""
import argparse
import io
import math

from PIL.PngImagePlugin import PngInfo

from stego_common import (StegoError, ValidationError, build_frame, capacity_bytes,
                          embed_bytes, normalize, total_bits, validate_png)


def encode_message(png_bytes, message):
    """Return (stego_png_bytes, report). The original bytes are never modified."""
    if not isinstance(message, str) or not message.strip():
        raise StegoError("Please enter a message to hide.")
    payload = message.encode("utf-8")

    original = validate_png(png_bytes)
    img = normalize(original)

    cap = capacity_bytes(img)
    if len(payload) > cap:
        raise StegoError(f"Message too long: {len(payload)} bytes, but this image can hold {cap} bytes.")

    stego, changed_bits = embed_bytes(img, build_frame(payload))

   
    info = PngInfo()
    for key, value in getattr(original, "text", {}).items():
        if isinstance(key, str) and isinstance(value, str):
            info.add_text(key, value)

    out = io.BytesIO()
    stego.save(out, format="PNG", pnginfo=info)

    n = total_bits(img)
    mse = changed_bits / n
    report = {
        "message_bytes": len(payload),
        "capacity_bytes": cap,
        "capacity_used_percent": round(100 * len(payload) / cap, 4) if cap else 100.0,
        "channel_values_changed": changed_bits,
        "changed_percent": round(100 * changed_bits / n, 4),
        "mse": round(mse, 8),
        "psnr_db": round(10 * math.log10(255 ** 2 / mse), 2) if mse > 0 else float("inf"),
    }
    return out.getvalue(), report


def main():
    ap = argparse.ArgumentParser(description="Hide a text message in a PNG (LSB).")
    ap.add_argument("input")
    ap.add_argument("message")
    ap.add_argument("-o", "--output", default="stego.png")
    args = ap.parse_args()
    with open(args.input, "rb") as f:
        data = f.read()
    try:
        out, report = encode_message(data, args.message)
    except (StegoError, ValidationError) as e:
        raise SystemExit(f"Error: {e}")
    with open(args.output, "wb") as f:
        f.write(out)
    print(f"Saved {args.output}")
    for k, v in report.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
