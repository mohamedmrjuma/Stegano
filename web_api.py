"""Entry point used by the web page (runs inside the browser via Pyodide).

script.js calls run(action, image_base64, message) and gets a JSON string back.
"""
import base64
import json

from analysis import analyze_image
from decode import decode_message
from encode import encode_message
from stego_common import StegoError


def run(action, image_b64, message=""):
    try:
        try:
            data = base64.b64decode(image_b64, validate=True)
        except ValueError:
            raise StegoError("The upload could not be read.")

        if action == "analyze":
            out = analyze_image(data)
        elif action == "decode":
            out = decode_message(data)
        elif action == "encode":
            png, report = encode_message(data, message)
            if report["psnr_db"] == float("inf"):
                report["psnr_db"] = None
            out = {"image": "data:image/png;base64," + base64.b64encode(png).decode(), "report": report}
        else:
            raise StegoError("Unknown action.")
        return json.dumps({"ok": True, "data": out})
    except StegoError as e:
        return json.dumps({"ok": False, "error": str(e)})
    except Exception:
        return json.dumps({"ok": False, "error": "Something went wrong while processing the image."})
