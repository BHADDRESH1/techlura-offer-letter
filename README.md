# TECHLURA Offer Letter Generator

Local & Vercel-ready Flask + PyMuPDF web application that generates official two-page TECHLURA internship offer letters using `template/TECHLURA_Internship_Offer_S_Yuvaraj.pdf` as the permanent, unmodified master template.

## Project Structure

- `app.py` — Flask web server (`app`) & PDF preview/download API
- `pdf_generator.py` — PyMuPDF (`fitz`) engine that removes only old variable text on Page 1 and inserts new intern details with overflow/wrap protection
- `template/TECHLURA_Internship_Offer_S_Yuvaraj.pdf` — Permanent master PDF template (read-only)
- `output/` — Local Windows output directory for generated PDFs (on Vercel serverless, `/tmp/techlura_offer_letters` is used automatically)
- `templates/index.html`, `static/style.css`, `static/app.js` — TECHLURA blue-and-white web UI
- `vercel.json`, `.vercelignore` — Vercel Python/Flask deployment configuration
- `tests/test_app.py` — Automated verification suite

## Running Locally on Windows

1. Open PowerShell or Command Prompt in this folder (`c:\Users\bhadd\Downloads\offer letter`).
2. Start the Flask server using the virtual environment:

   ```powershell
   .venv\Scripts\python.exe app.py
   ```

3. Open your browser to:

   ```text
   http://127.0.0.1:5000
   ```

## Deploying to Vercel

- `app.py` exports the Flask instance as `app`.
- `vercel.json` bundles `templates/`, `static/`, and `template/` while excluding local-only artifacts (`.venv/`, `tests/`, `output/`).
- `requirements.txt` specifies Linux-compatible `Flask==3.1.3` and `PyMuPDF==1.25.5`.
- When `VERCEL` is set in the environment, generated PDFs are written to `/tmp/techlura_offer_letters`, and `/api/generate` also returns inline base64 PDF and PNG preview data so preview and download work across stateless serverless instances.

## Running Tests

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```
