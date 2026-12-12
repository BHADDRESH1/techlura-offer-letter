"""Flask web application for the TECHLURA Offer Letter Generator."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path

import fitz
from flask import Flask, Response, abort, jsonify, render_template, request, send_from_directory
from werkzeug.utils import secure_filename

from pdf_generator import MASTER_TEMPLATE_PATH, OUTPUT_DIR, generate_offer_letter

app = Flask(__name__)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _safe_output_file(filename: str) -> Path:
    """Resolve a PDF filename safely inside OUTPUT_DIR."""
    safe_name = secure_filename(filename)
    if not safe_name or not safe_name.lower().endswith(".pdf"):
        abort(404)
    target = (OUTPUT_DIR / safe_name).resolve()
    if target.parent != OUTPUT_DIR.resolve() or not target.is_file():
        abort(404)
    return target


@app.route("/")
def index():
    today_iso = datetime.now().strftime("%Y-%m-%d")
    return render_template(
        "index.html",
        today_iso=today_iso,
        master_exists=MASTER_TEMPLATE_PATH.exists(),
        master_name=MASTER_TEMPLATE_PATH.name,
    )


@app.route("/api/generate", methods=["POST"])
def api_generate():
    payload = request.get_json(silent=True)
    if payload is None:
        payload = request.form.to_dict()

    try:
        result = generate_offer_letter(payload, output_dir=OUTPUT_DIR)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except FileNotFoundError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500
    except Exception as exc:
        return jsonify({"ok": False, "error": f"PDF generation failed: {exc}"}), 500

    filename = result["filename"]
    return jsonify(
        {
            "ok": True,
            "filename": filename,
            "output_path": f"output/{filename}",
            "preview_url": f"/preview/{filename}",
            "download_url": f"/download/{filename}",
            "page1_image_url": f"/api/page-image/{filename}/1",
            "page2_image_url": f"/api/page-image/{filename}/2",
            "generated_at": datetime.now().strftime("%d %b %Y, %I:%M %p"),
        }
    )


@app.route("/preview/<path:filename>")
def preview_pdf(filename: str):
    target = _safe_output_file(filename)
    return send_from_directory(
        OUTPUT_DIR,
        target.name,
        mimetype="application/pdf",
        as_attachment=False,
    )


@app.route("/download/<path:filename>")
def download_pdf(filename: str):
    target = _safe_output_file(filename)
    return send_from_directory(
        OUTPUT_DIR,
        target.name,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=target.name,
    )


@app.route("/api/page-image/<path:filename>/<int:page_num>")
def render_page_image(filename: str, page_num: int):
    target = _safe_output_file(filename)
    if page_num < 1:
        abort(404)

    doc = fitz.open(str(target))
    try:
        if page_num > len(doc):
            abort(404)
        page = doc[page_num - 1]
        pix = page.get_pixmap(dpi=150)
        png_bytes = pix.tobytes("png")
    finally:
        doc.close()

    return Response(BytesIO(png_bytes).getvalue(), mimetype="image/png")


@app.route("/api/history")
def list_history():
    files = sorted(
        (p for p in OUTPUT_DIR.glob("*.pdf") if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    items = []
    for p in files[:20]:
        stat = p.stat()
        items.append(
            {
                "filename": p.name,
                "size_kb": round(stat.st_size / 1024, 1),
                "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%d %b %Y, %I:%M %p"),
                "preview_url": f"/preview/{p.name}",
                "download_url": f"/download/{p.name}",
                "page1_image_url": f"/api/page-image/{p.name}/1",
                "page2_image_url": f"/api/page-image/{p.name}/2",
            }
        )
    return jsonify({"ok": True, "items": items})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
