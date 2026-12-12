import base64
import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import fitz
from flask import Flask

from app import app
from pdf_generator import (
    BASE_DIR,
    MASTER_TEMPLATE_PATH,
    OUTPUT_DIR,
    REQUIRED_FIELDS,
    generate_offer_letter,
    get_output_dir,
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class TestTechluraOfferGenerator(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="tl_test_"))
        self.master_hash_before = _sha256(MASTER_TEMPLATE_PATH)

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)
        self.assertEqual(
            _sha256(MASTER_TEMPLATE_PATH),
            self.master_hash_before,
            "Master PDF template must never be modified!",
        )

    def _sample_payload(self):
        return {
            "full_name": "KAVYA KRISHNAN",
            "email": "kavya.krishnan@example.com",
            "phone": "9876501234",
            "college_name": "PSG College of Technology",
            "degree": "B.E.",
            "academic_year": "III Year",
            "position": "Machine Learning Intern",
            "department": "Applied AI & Data Science",
            "mode": "Virtual (Online)",
            "duration": "3 Months",
            "start_date": "2027-01-10",
            "end_date": "2027-04-10",
            "stipend": "₹5,000 / month",
            "offer_id": "TL-INT-2027-KAV-007",
            "issue_date": "2026-12-10",
        }

    def test_generate_normal_preserves_pages_and_replaces_only_variables(self):
        res = generate_offer_letter(self._sample_payload(), output_dir=self.tmp_dir)
        out_path = Path(res["output_path"])
        self.assertTrue(out_path.exists())

        master_doc = fitz.open(str(MASTER_TEMPLATE_PATH))
        gen_doc = fitz.open(str(out_path))
        try:
            self.assertEqual(len(gen_doc), 2)
            p1_text = gen_doc[0].get_text("text").replace("\xa0", " ")

            # Old intern details must be gone
            for old_val in (
                "S YUVARAJ",
                "syuvaraj635@gmail.com",
                "9182966520",
                "Panimalar Engineering College",
                "TL-INT-2026-YUV-001",
                "07/01/2027",
                "07/12/2026",
            ):
                self.assertNotIn(old_val, p1_text)

            # New details must be present
            for expected in (
                "KAVYA KRISHNAN",
                "kavya.krishnan@example.com | 9876501234",
                "PSG College of Technology | B.E. (III Year)",
                "Subject: Offer of Internship - Machine Learning Intern",
                "Dear KAVYA KRISHNAN,",
                "Machine Learning Intern",
                "Applied AI & Data Science",
                "Virtual (Online)",
                "3 Months",
                "10/01/2027",
                "10/04/2027",
                "₹5,000 / month",
                "TL-INT-2027-KAV-007",
                "10/12/2026",
            ):
                self.assertIn(expected, p1_text)

            # Static labels and Page 2 must remain intact
            self.assertIn("As communicated by TECHLURA", p1_text)
            self.assertEqual(gen_doc[1].get_text("text"), master_doc[1].get_text("text"))
            self.assertEqual(len(gen_doc[0].get_images(full=True)), len(master_doc[0].get_images(full=True)))
            self.assertEqual(len(gen_doc[1].get_images(full=True)), len(master_doc[1].get_images(full=True)))
        finally:
            master_doc.close()
            gen_doc.close()

    def test_long_inputs_do_not_overlap_static_headings(self):
        payload = self._sample_payload()
        payload["full_name"] = "VENKATANARAYANASUBRAMANYAM BALASUBRAMANIAN CHANDRASEKAR"
        payload["college_name"] = "Sri Sivasubramaniya Nadar College of Engineering and Technology, Kalavakkam Campus"
        payload["degree"] = "B.E. Computer Science and Engineering (AI & ML)"
        payload["position"] = "Generative Artificial Intelligence, Multi-Agent Systems & Applied LLM Engineering Intern"
        payload["department"] = "Enterprise Generative Artificial Intelligence & Cloud Automation Systems Engineering"

        res = generate_offer_letter(payload, output_dir=self.tmp_dir)
        doc = fitz.open(res["output_path"])
        try:
            page = doc[0]
            blocks = page.get_text("dict")["blocks"]
            internship_details_top = None
            recipient_bottoms = []
            for b in blocks:
                if b["type"] != 0:
                    continue
                for line in b["lines"]:
                    for s in line["spans"]:
                        if s["text"] == "Internship Details":
                            internship_details_top = s["bbox"][1]
                        if 280 <= s["bbox"][1] <= 391 and s["text"] != "To,":
                            recipient_bottoms.append(s["bbox"][3])
                            self.assertLessEqual(s["bbox"][2], 545.0, f"Overflowed right margin: {s['text']}")

            self.assertIsNotNone(internship_details_top)
            self.assertTrue(recipient_bottoms)
            self.assertLess(max(recipient_bottoms), internship_details_top)
        finally:
            doc.close()

    def test_flask_endpoints(self):
        client = app.test_client()

        # Home page renders all 15 inputs
        resp = client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        for field in REQUIRED_FIELDS:
            self.assertIn(f'name="{field}"', html)

        # Validation error on empty payload
        bad = client.post("/api/generate", json={"full_name": "Only Name"})
        self.assertEqual(bad.status_code, 400)
        self.assertFalse(bad.get_json()["ok"])

        # Valid generation
        payload = self._sample_payload()
        ok = client.post("/api/generate", json=payload)
        self.assertEqual(ok.status_code, 200)
        data = ok.get_json()
        self.assertTrue(data["ok"])
        gen_file = OUTPUT_DIR / data["filename"]
        self.assertTrue(gen_file.exists())

        try:
            prev = client.get(data["preview_url"])
            self.assertEqual(prev.status_code, 200)
            self.assertEqual(prev.mimetype, "application/pdf")
            self.assertTrue(prev.data.startswith(b"%PDF-"))
            prev.close()

            dl = client.get(data["download_url"])
            self.assertEqual(dl.status_code, 200)
            self.assertIn("attachment", dl.headers.get("Content-Disposition", ""))
            dl.close()

            img1 = client.get(data["page1_image_url"])
            self.assertEqual(img1.status_code, 200)
            self.assertEqual(img1.mimetype, "image/png")

            img2 = client.get(data["page2_image_url"])
            self.assertEqual(img2.status_code, 200)
            self.assertEqual(img2.mimetype, "image/png")

            hist = client.get("/api/history")
            self.assertEqual(hist.status_code, 200)
            self.assertTrue(any(item["filename"] == data["filename"] for item in hist.get_json()["items"]))

            # Inline base64 assets for stateless serverless preview & download
            self.assertIn("pdf_base64", data)
            pdf_bytes = base64.b64decode(data["pdf_base64"])
            self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
            self.assertTrue(data["page1_image_data"].startswith("data:image/png;base64,"))
            self.assertTrue(data["page2_image_data"].startswith("data:image/png;base64,"))

            # Static assets and health endpoint
            css_resp = client.get("/static/style.css")
            self.assertEqual(css_resp.status_code, 200)
            css_resp.close()

            js_resp = client.get("/static/app.js")
            self.assertEqual(js_resp.status_code, 200)
            js_resp.close()

            health = client.get("/api/health")
            self.assertEqual(health.status_code, 200)
            self.assertTrue(health.get_json()["ok"])

            # Security: traversal returns 404
            trav = client.get("/preview/..%2Fapp.py")
            self.assertEqual(trav.status_code, 404)
        finally:
            if gen_file.exists():
                gen_file.unlink()

    def test_vercel_serverless_mode_uses_temp_dir_and_config_valid(self):
        self.assertIsInstance(app, Flask)

        vercel_cfg = BASE_DIR / "vercel.json"
        self.assertTrue(vercel_cfg.exists())
        cfg = json.loads(vercel_cfg.read_text(encoding="utf-8"))
        inc = cfg["functions"]["app.py"]["includeFiles"]
        for folder in ("templates/**", "static/**", "template/**"):
            self.assertIn(folder, inc)

        with mock.patch.dict(os.environ, {"VERCEL": "1"}):
            tmp_out = get_output_dir()
            self.assertNotEqual(tmp_out.resolve(), (BASE_DIR / "output").resolve())
            self.assertIn("techlura_offer_letters", str(tmp_out))

            client = app.test_client()
            resp = client.get("/")
            self.assertEqual(resp.status_code, 200)
            self.assertIn("Temporary Serverless Storage", resp.get_data(as_text=True))

            ok = client.post("/api/generate", json=self._sample_payload())
            self.assertEqual(ok.status_code, 200)
            data = ok.get_json()
            self.assertTrue(data["ok"])
            self.assertTrue(data["output_path"].startswith("/tmp/"))

            gen_file = tmp_out / data["filename"]
            self.assertTrue(gen_file.exists())
            self.assertFalse((BASE_DIR / "output" / data["filename"]).exists())

            try:
                prev = client.get(data["preview_url"])
                self.assertEqual(prev.status_code, 200)
                prev.close()

                dl = client.get(data["download_url"])
                self.assertEqual(dl.status_code, 200)
                dl.close()
            finally:
                if gen_file.exists():
                    gen_file.unlink()


if __name__ == "__main__":
    unittest.main(verbosity=2)
