"""Flask web application for the TECHLURA Offer Letter Generator."""

from __future__ import annotations

import base64
from datetime import datetime
from io import BytesIO
from pathlib import Path

import fitz
from flask import Flask, Response, abort, jsonify, render_template, request, send_from_directory
from werkzeug.utils import secure_filename

from pdf_generator import (
    BASE_DIR,
    MASTER_TEMPLATE_PATH,
    generate_offer_letter,
    get_output_dir,
    is_serverless_env,
)

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
)


def _current_output_dir() -> Path:
    """Resolve and ensure the writable output directory (/tmp on Vercel, output/ locally)."""
    out_dir = get_output_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def _safe_output_file(filename: str) -> Path:
    """Resolve a PDF filename safely inside the active output directory."""
    safe_name = secure_filename(filename)
    if not safe_name or not safe_name.lower().endswith(".pdf"):
        abort(404)
    out_dir = _current_output_dir().resolve()
    target = (out_dir / safe_name).resolve()
    if target.parent != out_dir or not target.is_file():
        abort(404)
    return target


def _render_pdf_assets(pdf_path: Path) -> tuple[str, str, str]:
    """Return base64 PDF and data-URI PNG previews for Page 1 & Page 2."""
    pdf_bytes = pdf_path.read_bytes()
    pdf_b64 = base64.b64encode(pdf_bytes).decode("ascii")

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        p1_png = doc[0].get_pixmap(dpi=130).tobytes("png")
        p2_png = doc[1].get_pixmap(dpi=130).tobytes("png")
    finally:
        doc.close()

    p1_uri = "data:image/png;base64," + base64.b64encode(p1_png).decode("ascii")
    p2_uri = "data:image/png;base64," + base64.b64encode(p2_png).decode("ascii")
    return pdf_b64, p1_uri, p2_uri


@app.route("/")
def index():
    today_iso = datetime.now().strftime("%Y-%m-%d")
    serverless = is_serverless_env()
    storage_label = "/tmp (Temporary Serverless Storage)" if serverless else "output/"
    return render_template(
        "index.html",
        today_iso=today_iso,
        master_exists=MASTER_TEMPLATE_PATH.exists(),
        master_name=MASTER_TEMPLATE_PATH.name,
        storage_label=storage_label,
    )


@app.route("/api/health")
def health():
    out_dir = _current_output_dir()
    return jsonify(
        {
            "ok": MASTER_TEMPLATE_PATH.exists(),
            "pymupdf": fitz.__version__,
            "master_exists": MASTER_TEMPLATE_PATH.exists(),
            "serverless": is_serverless_env(),
            "output_dir": str(out_dir),
        }
    )


@app.route("/api/generate", methods=["POST"])
def api_generate():
    payload = request.get_json(silent=True)
    if payload is None:
        payload = request.form.to_dict()

    out_dir = _current_output_dir()
    try:
        result = generate_offer_letter(payload, output_dir=out_dir)
        pdf_path = Path(result["output_path"])
        pdf_b64, p1_uri, p2_uri = _render_pdf_assets(pdf_path)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except FileNotFoundError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500
    except Exception as exc:
        return jsonify({"ok": False, "error": f"PDF generation failed: {exc}"}), 500

    filename = result["filename"]
    display_path = (
        f"/tmp/{filename}" if is_serverless_env() else f"output/{filename}"
    )
    return jsonify(
        {
            "ok": True,
            "filename": filename,
            "output_path": display_path,
            "preview_url": f"/preview/{filename}",
            "download_url": f"/download/{filename}",
            "page1_image_url": f"/api/page-image/{filename}/1",
            "page2_image_url": f"/api/page-image/{filename}/2",
            "pdf_base64": pdf_b64,
            "page1_image_data": p1_uri,
            "page2_image_data": p2_uri,
            "generated_at": datetime.now().strftime("%d %b %Y, %I:%M %p"),
        }
    )


@app.route("/preview/<path:filename>")
def preview_pdf(filename: str):
    target = _safe_output_file(filename)
    return send_from_directory(
        target.parent,
        target.name,
        mimetype="application/pdf",
        as_attachment=False,
    )


@app.route("/download/<path:filename>")
def download_pdf(filename: str):
    target = _safe_output_file(filename)
    return send_from_directory(
        target.parent,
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
    out_dir = _current_output_dir()
    files = sorted(
        (p for p in out_dir.glob("*.pdf") if p.is_file()),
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
                "output_path": f"/tmp/{p.name}" if is_serverless_env() else f"output/{p.name}",
                "preview_url": f"/preview/{p.name}",
                "download_url": f"/download/{p.name}",
                "page1_image_url": f"/api/page-image/{p.name}/1",
                "page2_image_url": f"/api/page-image/{p.name}/2",
            }
        )
    return jsonify({"ok": True, "items": items})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
