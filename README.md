# TECHLURA Offer Letter Generator

Local Flask + PyMuPDF web application that generates official two-page TECHLURA internship offer letters using `template/TECHLURA_Internship_Offer_S_Yuvaraj.pdf` as the permanent, unmodified master template.

## Project Structure

- `app.py` — Flask web server & PDF preview/download API
- `pdf_generator.py` — PyMuPDF (`fitz`) engine that removes only old variable text on Page 1 and inserts new intern details with overflow/wrap protection
- `template/TECHLURA_Internship_Offer_S_Yuvaraj.pdf` — Permanent master PDF template (read-only)
- `output/` — Generated two-page PDF offer letters
- `templates/index.html`, `static/style.css`, `static/app.js` — TECHLURA blue-and-white web UI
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

## Running Tests

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```
