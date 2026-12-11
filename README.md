ResearchOS — Scientific Document Ingestion
ResearchOS is a research knowledge-base MVP designed to ingest scientific publications, preserve evidence provenance, and prepare searchable embeddings for downstream hybrid retrieval. The initial target is approximately 200 cardiovascular research papers; this is a target, not the current corpus size.
Live application
Frontend: https://research-os-frontend.vercel.app/
Backend health: https://research-os-rk37.onrender.com/health
Repository: https://github.com/upendar-duggineni/Research-OS
Development branch: `scientific-ingestion-v3`
Team access requires the password configured on the backend. Obtain it privately from the project administrator.
Architecture
```mermaid
flowchart LR
    A[React dashboard] --> B[FastAPI upload API]
    B --> C[Private AWS S3 PDFs]
    B --> D[(MongoDB job records)]
    D --> E[Ingestion worker]
    C --> E
    E --> F[Layout-aware extraction]
    F --> G[Scientific section reconstruction]
    G --> H[V3.1 hierarchical chunking]
    H --> I[Structural validation]
    I --> J[Gemini embeddings]
    J --> K[(MongoDB Float32 vectors)]
    K -. Planned integration .-> L[Hybrid retrieval and evidence verification]
```
Features
Multiple PDF uploads, with a 25 MiB limit per file.
Original PDF storage in private AWS S3 and access through temporary signed URLs.
Content-hash-based document deduplication within a knowledge base.
Automatic extraction, chunking and embedding through a single ingestion worker.
Dashboard showing publication counts, processing status, chunk counts and embedding progress.
Retry support for failed ingestion jobs.
Shared team password authentication over HTTPS in the hosted application.
Open PDF action designed to open a separate browser tab (deployment/browser validation pending).
Technology stack
Layer	Technology
Frontend	React, Vite
Backend	Python, FastAPI, Uvicorn
PDF extraction	PyMuPDF
Original documents	AWS S3
Knowledge base	MongoDB Atlas
Embeddings	Gemini, 768 dimensions
Vector representation	BSON Float32 vectors
Hosting	Vercel (frontend), Render (backend)
Version control	GitHub
Scientific chunking — V3.1
The pipeline reconstructs scientific sections from layout-aware PDF text blocks, removes selected repetitive margins and metadata from evidence text, and preserves page/block provenance.
Chunk type	Strategy
Parent	Approximately 750 words; target maximum 1,000
Child	Approximately 160 words; target maximum 220
Micro	Selective evidence-focused spans, generally 40–100 words
Caption	Standalone caption evidence
Deferred	References and uncertain fragments retained separately for review
Micro chunks emphasize quantitative results, clinical outcomes, biological mechanisms and statistical signals. Child chunks link to their parent context. Structural validation checks identifiers, parent relationships, offsets and source mappings before storage. These checks do not establish scientific completeness or retrieval accuracy.
Storage design
Original PDFs remain in S3. MongoDB stores document/job metadata, parent sections, chunks, deferred content and embeddings. Main ingestion collections include `knowledge_bases`, `document_uploads`, `publications_v3`, `sections_v3`, `chunks_v3`, `deferred_v3` and `ingestion_locks`.
The MVP uses a 400 MiB application storage budget to leave headroom within the intended MongoDB Atlas M0 free-tier capacity. Float32 vectors reduce embedding storage compared with BSON double arrays. The budget guard is conservative and is not a guarantee of Atlas quota compliance or capacity for all 200 future papers. Monitor actual usage and search-index requirements.
Local setup
Prerequisites: Git, Python, Node.js/npm, MongoDB Atlas access, AWS S3 credentials and a Gemini API key.
```bash
git clone -b scientific-ingestion-v3 https://github.com/upendar-duggineni/Research-OS.git
cd Research-OS/backend
python -m venv .venv
```
Activate the environment on Windows PowerShell:
```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
On Linux/macOS use `source .venv/bin/activate` instead. Create `backend/.env` using the following template. Replace placeholders privately; never commit the file.
```dotenv
APP_ENV=development
STORAGE_PROVIDER=s3
MONGO_URI=<mongodb-connection-string>
MONGO_DB=researchos_ingestion
AWS_REGION=ap-south-1
AWS_ACCESS_KEY_ID=<aws-access-key>
AWS_SECRET_ACCESS_KEY=<aws-secret-key>
S3_BUCKET_NAME=<private-bucket>
GEMINI_API_KEY=<gemini-key>
GEMINI_EMBEDDING_MODEL=gemini-embedding-2
EMBEDDING_DIMENSIONS=768
KNOWLEDGE_BASE_ID=research_kb
CHUNKING_PROFILE=v31
KNOWLEDGE_STORAGE_BUDGET_MIB=400
INGESTION_MODE=worker
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```
Use `AWS_SESSION_TOKEN` if temporary AWS credentials require it. The configured embedding model must be available to your API account. Use a separate development database and bucket or isolated storage configuration when testing alongside the hosted service. Do not run a second worker against the production database.
Start the backend from `backend`:
```bash
python -m scripts.serve_ingestion
```
In a separate terminal, from the repository root:
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. The frontend defaults to http://localhost:8000 for the API.
Deployment
Render backend
Branch: `scientific-ingestion-v3`
Root directory: `backend`
Build command: `pip install -r requirements.txt`
Start command: `python -m scripts.serve_ingestion`
Health check: `/health`
Set `APP_ENV=production`, `STORAGE_PROVIDER=s3`, `INGESTION_MODE=worker`, the required credentials, and a strong `TEAM_ACCESS_PASSWORD`.
Set `CORS_ORIGINS=https://research-os-frontend.vercel.app,http://localhost:5173,http://127.0.0.1:5173`.
Use one backend instance with the current worker design.
Vercel frontend
Branch: `scientific-ingestion-v3`
Root directory: `frontend`
Framework: Vite
Install command: `npm install`
Build command: `npm run build`
Output directory: `dist`
Environment variable: `VITE_API_URL=https://research-os-rk37.onrender.com`
Enter only the URL in the variable's value field. Redeploy the frontend after changing build-time variables. Never place secrets in `VITE_` variables. Use the permanent production domain for team access.
Team workflow
Open the hosted dashboard and authenticate with the team password.
Select one or more research PDFs and upload them.
Monitor extraction, chunking and embedding progress until Completed.
Use Open PDF to inspect the original publication.
Report failures with the filename and error message, without sharing credentials.
Testing and troubleshooting
From `backend`, run the focused chunking tests:
```bash
python -m pytest tests/test_chunking_v3.py tests/test_optimized_chunking_v3.py tests/test_extraction_v3.py tests/test_extraction_v31.py tests/test_structure_v3.py tests/test_preparation_v3.py -q
```
For a read-only ingestion audit:
```bash
python -m scripts.audit_ingestion_release --filename PMC9857213.1.pdf
```
Use an existing ingested filename. Verify backend `/health`, worker readiness, authentication, a new PDF upload, completed processing and PDF opening after deployment.
Worker lock after restart
The current single-worker lock can remain after an unexpected shutdown. If logs show `Worker lock exists`, suspend the hosted service and confirm all workers using the database are stopped. Only then remove the document with `_id: single_ingestion_worker` from `researchos_ingestion.ingestion_locks`, and resume the service. Never clear an active lock or delete research data. Automatic safe lock recovery is a planned improvement.
Failed to fetch
Check backend health, Render runtime logs, the exact frontend API URL, production deployment version and CORS origin. A successful build does not guarantee a healthy runtime.
Current status and roadmap
V3.1 ingestion has been exercised on representative research PDFs and focused structural tests have passed previously. The full 200-paper corpus, hosted end-to-end validation and scientific retrieval benchmarks are not yet established.
Improve graceful shutdown and safe worker-lock recovery.
Validate production ingestion and browser PDF opening.
Improve OCR, complex table handling and source coverage. Table candidates are not currently included in production ingestion.
Integrate V3.1 vectors with hybrid semantic/keyword retrieval, rank fusion, parent expansion and evidence verification.
Evaluate retrieval recall, citation correctness and storage capacity on the growing corpus.
Strengthen authentication and operational monitoring for broader deployment.
Security
Keep S3 private, use least-privilege credentials, protect database connection strings and API keys, and share the team password through a private channel. The current shared-password mechanism is intended for a small trusted team, not multi-tenant production access.
