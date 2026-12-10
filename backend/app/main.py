from pathlib import Path
from typing import Literal
import logging
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from dotenv import dotenv_values
from pymongo import MongoClient
from .scientific_qa import ask

BASE = Path(__file__).resolve().parents[1]
app = FastAPI(title="ResearchOS", version="0.4.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173","http://127.0.0.1:5173"], allow_methods=["GET","POST"], allow_headers=["*"])
log = logging.getLogger(__name__)

def get_db():
    cfg = dotenv_values(BASE / ".env")
    if not cfg.get("MONGO_URI"):
        raise HTTPException(503, "Database configuration missing")
    with MongoClient(cfg["MONGO_URI"], serverSelectionTimeoutMS=10000) as client:
        yield client[cfg.get("MONGO_DB") or "researchos"]

def ready_scope(kb):
    cfg = dotenv_values(BASE / ".env")
    return {"knowledge_base_id":kb,"status":"ready","chunking_version":"research-v1",
            "embedding_model":cfg.get("GEMINI_EMBEDDING_MODEL") or "gemini-embedding-2",
            "embedding_dimensions":int(cfg.get("EMBEDDING_DIMENSIONS") or 768)}

@app.get("/health")
def health():
    return {"status":"ok"}

@app.get("/knowledge-bases")
def knowledge_bases(db=Depends(get_db)):
    return [{"id":k["_id"],"name":k.get("name",k["_id"]),
             "publication_count":db.publications.count_documents(ready_scope(k["_id"]))}
            for k in db.knowledge_bases.find().sort("name",1)]

@app.get("/publications")
def publications(knowledge_base_id: str, db=Depends(get_db)):
    return [{"id":p["_id"],"title":p.get("title") or p["filename"],
             "filename":p["filename"],"pages":p["pages"],"chunk_count":p.get("chunk_count",0)}
            for p in db.publications.find(ready_scope(knowledge_base_id)).sort("filename",1)]

@app.get("/publications/{doc_id}/file")
def original(doc_id: str, knowledge_base_id: str, db=Depends(get_db)):
    p = db.publications.find_one(dict(ready_scope(knowledge_base_id),_id=doc_id))
    if not p or p.get("storage_provider") != "local":
        raise HTTPException(404,"Publication not found")
    path = BASE / "data" / p["_id"]
    if not path.is_file() or path.resolve().parent != (BASE / "data").resolve():
        raise HTTPException(404,"PDF not available locally")
    return FileResponse(path, media_type="application/pdf", filename=p["filename"], content_disposition_type="inline")

class Question(BaseModel):
    question: str = Field(min_length=1,max_length=4000)
    knowledge_base_id: str = Field(min_length=1,max_length=200)
    document_ids: list[str] | None = Field(default=None,max_length=200)
    mode: Literal["hybrid","memory","adaptive"] = "memory"

@app.post("/chat")
def chat(body: Question, db=Depends(get_db)):
    question = body.question.strip()
    if not question:
        raise HTTPException(422,"Question cannot be blank")
    if not db.knowledge_bases.find_one({"_id":body.knowledge_base_id}):
        raise HTTPException(404,"Knowledge base not found")
    if body.document_ids is not None:
        ids = set(body.document_ids)
        if not ids:
            raise HTTPException(422,"Select at least one publication")
        if db.publications.count_documents(dict(ready_scope(body.knowledge_base_id),_id={"$in":list(ids)})) != len(ids):
            raise HTTPException(422,"Invalid publication selection")
    try:
        return ask(question,body.knowledge_base_id,document_ids=body.document_ids,
                   use_memory=body.mode=="memory",adaptive=body.mode=="adaptive")
    except Exception:
        log.exception("Scientific QA failed")
        raise HTTPException(502,"Question answering failed; check backend configuration and provider availability")
