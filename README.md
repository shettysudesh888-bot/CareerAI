# CareerAI

CareerAI is a career intelligence web application. It compares a resume with official **O*NET** occupation data using
the pretrained **sentence-transformers/all-MiniLM-L6-v2** model and **TF-IDF** retrieval. It returns the three most
similar occupations, the evidence behind each, an O*NET skill analysis, a learning roadmap, a comparison, job-search
links and a PDF report.

* Built from scratch; independent of earlier CareerAI versions. Runs in its own folder.
* No account, no paid API, no resume storage. Analysis lives in server memory for the session only.
* No supervised model training and no synthetic data. The only fitting step is TF-IDF on the O*NET occupation corpus.
* Replaceable prediction backend: a separately evaluated CareerAI V3.1 model can be plugged in (see docs/API.md).

> Scores are **similarity measures**, not probabilities or accuracy estimates. CareerAI has not been evaluated against
> labelled real resumes or hiring outcomes.

## Requirements (Windows 10/11, 64-bit)

* Python **3.11, 3.12 or 3.13** (64-bit) from python.org. Tested with 3.13.
* About 2.5 GB free disk space; 8 GB RAM is enough.
* Internet access during setup to `pypi.org`, `download.pytorch.org`, `huggingface.co` and `www.onetcenter.org`.
  After setup CareerAI runs offline (job-search links and O*NET OnLine links need internet).
* Node.js is **not** required: the frontend is shipped prebuilt in `frontend/dist`.

## Install and run

1. Extract the ZIP to a new folder, for example `C:\CareerAI`. It does not touch any other CareerAI installation.
2. Double-click **`SETUP_WINDOWS.bat`**. It runs once and takes 10-20 minutes. It:
   1. creates `.venv` inside the folder and installs the Python packages (CPU-only PyTorch);
   2. creates `.env` from `.env.example`;
   3. downloads `all-MiniLM-L6-v2` at the pinned revision and checks `model.safetensors` against its SHA-256. On a
      mismatch it deletes the download and stops; no other model is used;
   4. downloads the 11 official O*NET 31.0 CSV files and checks every file's structure and row count against the
      official data dictionary;
   5. builds the retrieval index (`data/index`) and runs a self-check on a sample resume.
3. Double-click **`START_CAREERAI.bat`**. A minimised "CareerAI server" window opens and the browser opens at
   http://127.0.0.1:8765.
4. To stop, run **`STOP_CAREERAI.bat`** (or close the "CareerAI server" window). STOP only ends the process recorded in
   `run\careerai.pid`, after checking that its command line is this folder's `run_server.py`. It never stops processes
   by name.

`RUN_TESTS.bat` runs the automated tests. Problems: see [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Using CareerAI

Home → **Upload** (PDF, DOCX, TXT or paste) → **Validation** (ACCEPT / REVIEW / REJECT with every reason) →
**Text preview** (edit and re-check; REVIEW needs explicit confirmation; REJECT blocks analysis) → **Preferences**
(optional: location, career stage, interests; interests change the ranking only if you tick the box) → **Analysis** →
**Dashboard**:

| Section | Content |
|---|---|
| Overview | Top 3 with O*NET codes and scores, resume-to-O*NET-task evidence, shared terms, resume-quality assessment (internal heuristic), key improvements |
| Skills | O*NET requirements with status (*Shown in resume* / *Not found in resume* / *Not confirmed*), skills found in your resume, wording suggestions that never add facts |
| Roadmap | Short / medium / long term priorities. Each item is labelled **O*NET** (sourced) or **CareerAI suggestion** (generated). Includes project ideas and milestones |
| Compare | All three careers side by side: scores, evidence coverage, gaps, preparation (Job Zone) |
| Jobs | LinkedIn and Indeed **search** links with editable location and country; not verified vacancies |

The career selector above the sections switches Skills, Roadmap and Jobs between the three careers. Compare always shows
all three. The floating **assistant** (bottom right) answers from your analysis in rule-based guided mode. The **PDF
report** button downloads everything above. **Start over** deletes the session.

## Optional external AI for the assistant

Set `CAREERAI_LLM_BASE_URL`, `CAREERAI_LLM_API_KEY`, `CAREERAI_LLM_MODEL` (any OpenAI-compatible
`/chat/completions` endpoint) and optionally `CAREERAI_LLM_PROVIDER_NAME` in `.env`. The key stays in the server
process and is never sent to the browser. The user must tick a consent box. Only the question and an analysis summary
are sent (career titles and codes, scores, skill statuses, quality findings), never the resume text or contact details.

## Project layout

```
backend/app/            FastAPI app: extraction, validation, prediction/, skills, quality, roadmap, analysis, assistant, report
backend/scripts/        download_model.py, download_onet.py, build_index.py, run/stop/wait scripts, self_check.py
backend/tests/          pytest suite + fixtures (a small TEST catalog in O*NET format - not O*NET data - and sample resumes)
frontend/               React 19 + TypeScript + Vite source (v2, ink & teal design; zustand, Radix UI, bundled fonts); frontend/dist = production build
frontend_old/           previous frontend, kept as a backup
e2e/run_e2e.py          Browser end-to-end test (Playwright) at desktop and mobile sizes
docs/                   METHODOLOGY.md, API.md, openapi.json, TROUBLESHOOTING.md, screenshots/
VERIFICATION_REPORT.md  What was executed and tested, on which data, and what still needs local verification
```

## Development

```
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8765   (from backend\)
npm run dev                                                              (from frontend\; proxies /api to :8765)
```

Versions used: Python 3.13; FastAPI 0.128.8, Uvicorn 0.54.0, Pydantic 2.13.5, scikit-learn 1.9.1,
sentence-transformers 6.3.0, transformers 5.23.0, PyTorch 2.15.0 (CPU), pypdf 6.17.0, pdfplumber 0.11.10,
python-docx 1.2.0, ReportLab 5.0.1; React 19.3.1, Vite 8.3.8, Tailwind CSS 4.3.5, TypeScript 5.9.3, Vitest 5.1.0.
Exact pins are in `backend/requirements.txt` and `frontend/package.json` / `package-lock.json`.

## Data and licences

* O*NET 31.0 Database by the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA), CC BY 4.0.
  CareerAI has modified the information for its purposes; USDOL/ETA has not approved, endorsed or tested these
  modifications. O*NET® is a trademark of USDOL/ETA.
* all-MiniLM-L6-v2 by sentence-transformers, Apache-2.0.
* The O*NET data and the model are downloaded during setup and are not included in the ZIP.
