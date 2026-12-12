"use strict";
const $ = (id) => document.getElementById(id);
const MAX_BYTES = 10 * 1024 * 1024;

const LABELS = {
  analyze: { run: "Analyze", out: "Analysis Result", text: "Hidden message (if found)", showText: false },
  decode:  { run: "Decode",  out: "Decode Result",   text: "Recovered message",         showText: true  },
  encode:  { run: "Encode",  out: "Image Output",    text: "Text box",                  showText: true  },
};

let mode = "encode";
let file = null;
let previewUrl = null;

/* ---------- mode / tabs ---------- */
function setMode(m) {
  mode = m;
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.mode === m));
  const L = LABELS[m];
  $("runBtn").textContent = L.run;
  $("outputCaption").textContent = L.out;
  $("textLabel").textContent = L.text;
  $("textSection").hidden = !L.showText;
  $("messageBox").readOnly = m === "decode";
  $("messageBox").placeholder = m === "decode" ? "The recovered message will appear here..." : "Type or upload your text...";
  $("txtUploadBtn").hidden = m !== "encode";
  clearOutput();
}
$("tabs").addEventListener("click", (e) => {
  const tab = e.target.closest(".tab");
  if (tab) setMode(tab.dataset.mode);
});

/* ---------- output / status ---------- */
function setStatus(msg, isError = false) {
  $("statusMsg").textContent = msg;               // textContent only: results can never inject HTML
  $("statusMsg").classList.toggle("error", isError);
}
function clearOutput() {
  $("imageOutput").hidden = true; $("imageOutput").removeAttribute("src");
  $("resultBox").hidden = false; $("resultBox").textContent = "";
  $("downloadLink").hidden = true;
  if (mode === "decode") $("messageBox").value = "";
  setStatus("");
}

/* ---------- file selection ---------- */
function setFile(f) {
  if (!f) return;
  if (!f.name.toLowerCase().endsWith(".png") || (f.type && f.type !== "image/png")) {
    return setStatus("Only PNG images are accepted.", true);
  }
  if (f.size > MAX_BYTES) return setStatus("File is too large (limit 10 MB).", true);
  file = f;
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = URL.createObjectURL(f);
  $("imagePreview").src = previewUrl; $("imagePreview").hidden = false;
  $("dropHint").hidden = true;
  clearOutput();
}
const zone = $("dropZone");
zone.addEventListener("click", () => $("fileInput").click());
zone.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("fileInput").click(); } });
$("fileInput").addEventListener("change", (e) => setFile(e.target.files[0]));
zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("over"); });
zone.addEventListener("dragleave", () => zone.classList.remove("over"));
zone.addEventListener("drop", (e) => { e.preventDefault(); zone.classList.remove("over"); setFile(e.dataTransfer.files[0]); });

/* ---------- text file upload ---------- */
$("txtUploadBtn").addEventListener("click", () => $("txtInput").click());
$("txtInput").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  if (f.size > 200 * 1024) return setStatus("Text file is too large (limit 200 KB).", true);
  $("messageBox").value = await f.text();
  e.target.value = "";
});

/* ---------- Python engine (Pyodide: Python + Pillow running inside the browser) ---------- */
let enginePromise = null;
function initEngine() {
  if (enginePromise) return enginePromise;
  enginePromise = (async () => {
    setStatus("Loading the Python engine (first time only, needs internet)...");
    $("runBtn").disabled = true;
    try {
      const py = await loadPyodide();
      await py.loadPackage("pillow");
      py.FS.mkdir("/stego");
      for (const [name, src] of Object.entries(PY_SOURCES)) py.FS.writeFile("/stego/" + name, src);
      py.runPython("import sys; sys.path.insert(0, '/stego')\nfrom web_api import run");
      const run = py.globals.get("run");
      setStatus("Ready.");
      return run;
    } catch (err) {
      enginePromise = null;
      setStatus("Could not load the Python engine. Check your internet connection and reload the page.", true);
      throw err;
    } finally {
      $("runBtn").disabled = false;
    }
  })();
  return enginePromise;
}

function toBase64(f) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(",")[1]);
    r.onerror = () => reject(new Error("Could not read the file."));
    r.readAsDataURL(f);
  });
}
async function call(action, extra = {}) {
  const run = await initEngine();
  const b64 = await toBase64(file);
  await new Promise((r) => setTimeout(r, 30));          // let the "Working..." text paint first
  const out = JSON.parse(run(action, b64, extra.message || ""));
  if (!out.ok) throw new Error(out.error);
  return out.data;
}

function formatAnalysis(r) {
  const lines = [r.verdict, ""];
  lines.push("Image: " + r.size[0] + " x " + r.size[1] + " px (" + r.mode + ")");
  lines.push("", "PNG text metadata: " + (r.metadata.marker_found ? r.metadata.reasons.join(" ") : "no marker"));
  const fields = Object.entries(r.metadata.text_fields);
  if (fields.length) {
    lines.push("Text fields (information only, not evidence):");
    fields.forEach(([k, v]) => lines.push("  " + k + ": " + v));
  }
  lines.push("", "RGB least significant bits: " + r.lsb.detail);
  if (r.lsb.marker_found) lines.push("Payload size: " + r.lsb.payload_bytes + " bytes");
  if (r.lsb.message_preview) lines.push("Message: " + r.lsb.message_preview);
  return lines.join("\n");
}

$("runBtn").addEventListener("click", async () => {
  if (!file) return setStatus("Please choose a PNG image first.", true);
  const btn = $("runBtn");
  btn.disabled = true; setStatus("Working...");
  try {
    if (mode === "analyze") {
      $("resultBox").textContent = formatAnalysis(await call("analyze"));
      setStatus("Analysis finished.");
    } else if (mode === "decode") {
      const r = await call("decode");
      if (r.found) { $("messageBox").value = r.message; $("resultBox").textContent = "Message recovered."; }
      else { $("messageBox").value = ""; $("resultBox").textContent = r.detail; }
      setStatus(r.found ? "Done." : "");
    } else {
      const text = $("messageBox").value;
      if (!text.trim()) throw new Error("Please type a message to hide.");
      const r = await call("encode", { message: text });
      $("imageOutput").src = r.image; $("imageOutput").hidden = false;
      $("resultBox").hidden = true;
      $("downloadLink").href = r.image; $("downloadLink").download = "stego.png"; $("downloadLink").hidden = false;
      const q = r.report;
      setStatus("Done. Used " + q.message_bytes + " of " + q.capacity_bytes + " bytes; PSNR " +
                (q.psnr_db === null ? "infinite" : q.psnr_db + " dB") + ".");
    }
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    btn.disabled = false;
  }
});

setMode("encode");
initEngine().catch(() => {});     // start loading Python right away
