(() => {
  const form = document.getElementById("offerForm");
  const formError = document.getElementById("formError");
  const generateBtn = document.getElementById("generateBtn");
  const clearBtn = document.getElementById("clearBtn");
  const anotherBtn = document.getElementById("anotherBtn");
  const fillSampleBtn = document.getElementById("fillSampleBtn");
  const suggestIdBtn = document.getElementById("suggestIdBtn");
  const refreshHistoryBtn = document.getElementById("refreshHistoryBtn");

  const emptyState = document.getElementById("emptyState");
  const resultBox = document.getElementById("resultBox");
  const viewToggle = document.getElementById("viewToggle");
  const pagesViewer = document.getElementById("pagesViewer");
  const pdfViewer = document.getElementById("pdfViewer");
  const pdfFrame = document.getElementById("pdfFrame");
  const page1Img = document.getElementById("page1Img");
  const page2Img = document.getElementById("page2Img");
  const resultFilename = document.getElementById("resultFilename");
  const resultPath = document.getElementById("resultPath");
  const downloadBtn = document.getElementById("downloadBtn");
  const historyList = document.getElementById("historyList");

  const todayIso = document.getElementById("issue_date").value;
  let activeBlobUrl = null;

  function base64ToPdfBlobUrl(b64) {
    const binary = atob(b64);
    const len = binary.length;
    const bytes = new Uint8Array(len);
    for (let i = 0; i < len; i += 1) {
      bytes[i] = binary.charCodeAt(i);
    }
    const blob = new Blob([bytes], { type: "application/pdf" });
    return URL.createObjectURL(blob);
  }

  function revokeActiveBlob() {
    if (activeBlobUrl) {
      URL.revokeObjectURL(activeBlobUrl);
      activeBlobUrl = null;
    }
  }

  function showError(msg) {
    formError.textContent = msg;
    formError.classList.remove("hidden");
  }

  function clearError() {
    formError.textContent = "";
    formError.classList.add("hidden");
    form.querySelectorAll("input.invalid").forEach((el) => el.classList.remove("invalid"));
  }

  function setPreviewMode(mode) {
    viewToggle.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.mode === mode);
    });
    if (mode === "pdf") {
      pagesViewer.classList.add("hidden");
      pdfViewer.classList.remove("hidden");
    } else {
      pdfViewer.classList.add("hidden");
      pagesViewer.classList.remove("hidden");
    }
  }

  viewToggle.addEventListener("click", (e) => {
    const btn = e.target.closest(".seg-btn");
    if (!btn) return;
    setPreviewMode(btn.dataset.mode);
  });

  function showGeneratedResult(item) {
    const cacheBust = `?t=${Date.now()}`;
    emptyState.classList.add("hidden");
    resultBox.classList.remove("hidden");
    viewToggle.classList.remove("hidden");

    revokeActiveBlob();
    let pdfUrl = item.preview_url + cacheBust;
    let dlUrl = item.download_url;
    if (item.pdf_base64) {
      activeBlobUrl = base64ToPdfBlobUrl(item.pdf_base64);
      pdfUrl = activeBlobUrl;
      dlUrl = activeBlobUrl;
    }

    resultFilename.textContent = item.filename;
    resultPath.textContent = `Saved to ${item.output_path || `output/${item.filename}`}`;
    downloadBtn.href = dlUrl;
    downloadBtn.setAttribute("download", item.filename);

    page1Img.src = item.page1_image_data || (item.page1_image_url + cacheBust);
    page2Img.src = item.page2_image_data || (item.page2_image_url + cacheBust);
    pdfFrame.src = pdfUrl + "#toolbar=1&navpanes=0";
  }

  function resetFormFields(keepDefaultMode = true) {
    clearError();
    form.reset();
    document.getElementById("issue_date").value = todayIso;
    if (keepDefaultMode) {
      document.getElementById("mode").value = "Virtual (Online)";
    }
  }

  clearBtn.addEventListener("click", () => {
    resetFormFields(false);
    document.getElementById("offer_id").focus();
  });

  anotherBtn.addEventListener("click", () => {
    resetFormFields(true);
    revokeActiveBlob();
    resultBox.classList.add("hidden");
    viewToggle.classList.add("hidden");
    emptyState.classList.remove("hidden");
    pdfFrame.src = "about:blank";
    document.getElementById("full_name").focus();
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  suggestIdBtn.addEventListener("click", () => {
    const nameVal = document.getElementById("full_name").value.trim().toUpperCase();
    const initials = nameVal
      ? nameVal
          .split(/\s+/)
          .filter(Boolean)
          .slice(-1)[0]
          .replace(/[^A-Z]/g, "")
          .slice(0, 3) || "INT"
      : "INT";
    const year = (document.getElementById("issue_date").value || "2026").slice(0, 4);
    const seq = String(Math.floor(1 + Math.random() * 999)).padStart(3, "0");
    document.getElementById("offer_id").value = `TL-INT-${year}-${initials}-${seq}`;
  });

  fillSampleBtn.addEventListener("click", () => {
    clearError();
    const samples = {
      offer_id: "TL-INT-2026-ANA-014",
      issue_date: todayIso || "2026-12-10",
      full_name: "ANANYA SHARMA",
      email: "ananya.sharma@example.com",
      phone: "9876543210",
      college_name: "SRM Institute of Science and Technology",
      degree: "B.Tech",
      academic_year: "III Year",
      position: "Generative AI Intern",
      department: "Generative Artificial Intelligence",
      mode: "Virtual (Online)",
      duration: "2 Months",
      start_date: "2026-12-15",
      end_date: "2027-02-15",
      stipend: "To be confirmed",
    };
    Object.entries(samples).forEach(([k, v]) => {
      const el = document.getElementById(k);
      if (el) el.value = v;
    });
  });

  async function loadHistory() {
    try {
      const resp = await fetch("/api/history");
      const data = await resp.json();
      if (!data.ok || !data.items.length) {
        historyList.innerHTML = `<div class="history-empty">No offer letters generated yet.</div>`;
        return;
      }
      historyList.innerHTML = "";
      data.items.forEach((item) => {
        const row = document.createElement("div");
        row.className = "history-item";

        const info = document.createElement("div");
        info.className = "history-item-info";

        const nameEl = document.createElement("div");
        nameEl.className = "history-item-name";
        nameEl.textContent = item.filename;

        const metaEl = document.createElement("div");
        metaEl.className = "history-item-meta";
        metaEl.textContent = `${item.size_kb} KB • ${item.modified}`;

        info.appendChild(nameEl);
        info.appendChild(metaEl);

        const actions = document.createElement("div");
        actions.className = "history-item-actions";

        const prevBtn = document.createElement("button");
        prevBtn.type = "button";
        prevBtn.className = "btn btn-ghost btn-xs";
        prevBtn.textContent = "Preview";
        prevBtn.addEventListener("click", () => showGeneratedResult(item));

        const dlLink = document.createElement("a");
        dlLink.className = "btn btn-outline btn-xs";
        dlLink.href = item.download_url;
        dlLink.setAttribute("download", item.filename);
        dlLink.textContent = "Download";

        actions.appendChild(prevBtn);
        actions.appendChild(dlLink);

        row.appendChild(info);
        row.appendChild(actions);
        historyList.appendChild(row);
      });
    } catch {
      // Non-fatal history load error
    }
  }

  refreshHistoryBtn.addEventListener("click", loadHistory);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearError();

    const inputs = Array.from(form.querySelectorAll("input[required]"));
    const payload = {};
    let firstInvalid = null;

    for (const inp of inputs) {
      const val = inp.value.trim();
      if (!val) {
        inp.classList.add("invalid");
        if (!firstInvalid) firstInvalid = inp;
      }
      payload[inp.name] = val;
    }

    if (firstInvalid) {
      showError("Please fill in all required intern and offer letter fields.");
      firstInvalid.focus();
      return;
    }

    generateBtn.disabled = true;
    generateBtn.querySelector(".btn-label").textContent = "Generating Offer Letter...";

    try {
      const resp = await fetch("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        showError(data.error || "Could not generate offer letter.");
        return;
      }

      showGeneratedResult(data);
      await loadHistory();
    } catch (err) {
      showError("Network error communicating with local Flask server.");
    } finally {
      generateBtn.disabled = false;
      generateBtn.querySelector(".btn-label").textContent = "Generate Offer Letter";
    }
  });

  loadHistory();
})();
