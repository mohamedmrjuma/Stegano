"""Shared helpers for the PNG LSB steganography project.

Hidden-data layout (embedded in the LSBs of the R, G, B channels, one bit per
channel, in reading order; the alpha channel is never touched):

    MAGIC (4 bytes "STG1") | LENGTH (4 bytes, big-endian) | PAYLOAD (UTF-8) | CRC32 (4 bytes)

The MAGIC + CRC32 pair is the "recognized marker" that Analyze and Decode,
give other files instructions.
"""
import io
import struct
import zlib

from PIL import Image, UnidentifiedImageError

MAGIC = b"STG1"
HEADER_LEN = 8                     # magic (4) + length (4)
CRC_LEN = 4
FRAME_OVERHEAD = HEADER_LEN + CRC_LEN

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_FILE_BYTES = 10 * 1024 * 1024  # upload size limit (OWASP: limit file size)
MAX_PIXELS = 25_000_000            


class StegoError(Exception):
    """Any expected, user-facing failure."""


class ValidationError(StegoError):
    """The upload is not an acceptable PNG."""

def validate_png(data):
    """Validate raw upload bytes and return a fully loaded PIL image.

    Checks: non-empty, size limit, PNG signature (content, not file name),
    Pillow can parse it as format PNG, pixel-count limit, full decode succeeds.
    """
    if not isinstance(data, (bytes, bytearray)) or len(data) == 0:
        raise ValidationError("The uploaded file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise ValidationError(f"File is too large (limit {MAX_FILE_BYTES // (1024 * 1024)} MB).")
    if not bytes(data[:8]) == PNG_SIGNATURE:
        raise ValidationError("The file is not a PNG image.")

    try:
        probe = Image.open(io.BytesIO(data))
        if probe.format != "PNG":
            raise ValidationError("The file is not a PNG image.")
        if probe.width * probe.height > MAX_PIXELS:
            raise ValidationError("The image dimensions are too large.")
        probe.verify()                       # structural check (CRCs, chunks)
        img = Image.open(io.BytesIO(data))   # verify() invalidates the object; reopen
        img.load()                           # full decode; also reads trailing text chunks
    except StegoError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError,
            zlib.error, Image.DecompressionBombError):
        raise ValidationError("The file is not a valid PNG image.")
    return img

def normalize(img):
    """Return an RGB or RGBA image so every file uses the same bit layout."""
    if img.mode in ("RGB", "RGBA"):
        return img
    try:
        if img.mode in ("LA", "La", "PA", "RGBa") or (img.mode == "P" and "transparency" in img.info):
            return img.convert("RGBA")
        return img.convert("RGB")
    except ValueError:
        raise ValidationError("This PNG color mode is not supported.") 
def total_bits(img):
    return img.width * img.height * 3

def capacity_bytes(img):
    """Maximum message size in bytes (after the 12-byte frame overhead)."""
    return max(0, total_bits(img) // 8 - FRAME_OVERHEAD)


def _index(mode, k):
    """Position in the raw pixel buffer of the k-th usable colour channel."""
    return k if mode == "RGB" else (k // 3) * 4 + k % 3


def embed_bytes(img, data, byte_offset=0):
    """Write `data` into the LSBs. Returns (new_image, number_of_bits_changed)."""
    mode = img.mode
    start = byte_offset * 8
    if start + len(data) * 8 > total_bits(img):
        raise StegoError("Not enough capacity in this image.")
    raw = bytearray(img.tobytes())
    changed = 0
    k = start
    for byte in data:
        for shift in range(7, -1, -1):
            bit = (byte >> shift) & 1
            i = _index(mode, k)
            if (raw[i] & 1) != bit:
                changed += 1
            raw[i] = (raw[i] & 0xFE) | bit
            k += 1
    return Image.frombytes(mode, img.size, bytes(raw)), changed

def read_bytes(img, byte_offset, count):
    if (byte_offset + count) * 8 > total_bits(img):
        raise StegoError("Read past the end of the image data.")
    mode = img.mode
    raw = img.tobytes()
    out = bytearray(count)
    k = byte_offset * 8
    for n in range(count):
        v = 0
        for _ in range(8):
            v = (v << 1) | (raw[_index(mode, k)] & 1)
            k += 1
        out[n] = v
    return bytes(out)


def build_frame(payload):
    return MAGIC + struct.pack(">I", len(payload)) + payload + struct.pack(">I", zlib.crc32(payload))


def read_frame(img):
    """Look for the project's marker in the LSBs.

    Returns {"found": False, "reason": str} or
            {"found": True, "length": int, "crc_ok": bool, "payload": bytes}.
    """
    if total_bits(img) < FRAME_OVERHEAD * 8:
        return {"found": False, "reason": "Image too small to hold a marker."}
    head = read_bytes(img, 0, HEADER_LEN)
    if head[:4] != MAGIC:
        return {"found": False, "reason": "No marker header in the LSBs."}
    length = struct.unpack(">I", head[4:8])[0]
    if length > capacity_bytes(img):
        return {"found": False, "reason": "Marker header has an impossible length."}
    payload = read_bytes(img, HEADER_LEN, length)
    stored_crc = struct.unpack(">I", read_bytes(img, HEADER_LEN + length, CRC_LEN))[0]
    return {"found": True, "length": length,
            "crc_ok": stored_crc == zlib.crc32(payload), "payload": payload}
