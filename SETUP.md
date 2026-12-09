# Local MVP setup

Requires Python 3.11+, Node.js 20+, MongoDB (local or Atlas), and a Gemini API key.
From backend, create and activate a virtual environment, install requirements, copy .env.example to .env, configure credentials, then run:
```
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
python -m pytest
```
From frontend:
```
npm install
npm run dev
```
Open http://localhost:5173. Upload publications individually and ask questions. API docs: http://localhost:8000/docs.

This is a local development prototype, not production-ready. No authentication, OCR, table/figure interpretation, S3, or clinical validation. Do not expose it publicly. Documents are stored locally and text is sent to the configured Gemini service; use only authorized documents. Full context is attempted first; document-wise fallback is used for empty verified results or configured token budget overflow. Oversized individual documents and provider errors may fail. Quote matching and model entailment checks do not guarantee accuracy or completeness. Model ID and budget are configurable and must be checked against actual provider availability. Benchmark against manually labeled questions and paraphrases before relying on results.
