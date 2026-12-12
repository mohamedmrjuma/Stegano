"""Decode: recover a hidden message from a PNG created by encode.py.
"""
import argparse

from stego_common import StegoError, normalize, read_frame, validate_png


def decode_message(png_bytes):
    img = normalize(validate_png(png_bytes))
    frame = read_frame(img)
    if not frame["found"]:
        return {"found": False, "message": None, "detail": "No supported message was found."}
    if not frame["crc_ok"]:
        return {"found": False, "message": None,
                "detail": "A marker was found but the data is corrupted (checksum mismatch)."}
    try:
        text = frame["payload"].decode("utf-8")
    except UnicodeDecodeError:
        return {"found": False, "message": None, "detail": "A marker was found but the data is not valid text."}
    return {"found": True, "message": text, "detail": f"Recovered {frame['length']} bytes."}


def main():
    ap = argparse.ArgumentParser(description="Recover a hidden message from a PNG.")
    ap.add_argument("input")
    args = ap.parse_args()
    with open(args.input, "rb") as f:
        data = f.read()
    try:
        result = decode_message(data)
    except StegoError as e:
        raise SystemExit(f"Error: {e}")
    print(result["message"] if result["found"] else result["detail"])


if __name__ == "__main__":
    main()
