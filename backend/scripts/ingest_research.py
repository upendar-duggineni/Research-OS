"""Run from backend: python -m scripts.ingest_research"""
import hashlib
import os
import re
from pathlib import Path
import fitz
from dotenv import dotenv_values
from google import genai
from google.genai import types
from pymongo import MongoClient, ReplaceOne
from app.research_chunking import build_chunks, VERSION

BASE = Path(__file__).resolve().parents[1]

def main():
    cfg = dotenv_values(BASE / ".env")
    kb = cfg.get("KNOWLEDGE_BASE_ID") or "cardiovascular_kb_001"
    model = cfg.get("GEMINI_EMBEDDING_MODEL") or "gemini-embedding-2"
    dims = int(cfg.get("EMBEDDING_DIMENSIONS") or 768)
    if not cfg.get("MONGO_URI") or not cfg.get("GEMINI_API_KEY"):
        raise SystemExit("Set MONGO_URI and GEMINI_API_KEY in backend/.env")
    client = MongoClient(cfg["MONGO_URI"], serverSelectionTimeoutMS=10000)
    db = client[cfg.get("MONGO_DB") or "researchos"]
    ai = genai.Client(api_key=cfg["GEMINI_API_KEY"])
    files = sorted((BASE / "knowledge_base").glob("*.pdf"))
    if not files:
        raise SystemExit("No PDFs in backend/knowledge_base")
    db.publications.find_one()
    probe = ai.models.embed_content(model=model, contents="Research evidence",
        config=types.EmbedContentConfig(output_dimensionality=dims))
    if len(probe.embeddings[0].values) != dims:
        raise SystemExit("Unexpected embedding dimension")
    db.knowledge_bases.update_one({"_id":kb}, {"$set":{"name":"Cardiovascular research"}}, upsert=True)
    db.chunks.create_index([("knowledge_base_id",1),("document_id",1)])
    db.pages.create_index("document_id")
    db.sections.create_index("document_id")
    storage = BASE / "data"
    storage.mkdir(exist_ok=True)
    failed = 0
    for path in files:
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        doc_id = hashlib.sha256((kb+":"+digest).encode()).hexdigest()
        old = db.publications.find_one({"_id":doc_id})
        if old and old.get("status") == "ready" and old.get("chunking_version")==VERSION and old.get("embedding_model")==model and old.get("embedding_dimensions")==dims:
            print("SKIP", path.name)
            continue
        try:
            with fitz.open(stream=data, filetype="pdf") as pdf:
                meta = pdf.metadata or {}
                title = (meta.get("title") or "").strip() or path.stem
                records = [{"locator":str(i+1),"text":p.get_text(sort=True)} for i,p in enumerate(pdf)]
            if not any(p["text"].strip() for p in records):
                raise ValueError("No extractable text")
            sections, chunks = build_chunks(records,doc_id,kb,title)
            if not chunks:
                raise ValueError("No searchable chunks")
            pmc = re.search(r"PMC\d+",path.name,re.I)
            db.publications.replace_one({"_id":doc_id},dict(_id=doc_id,
                filename=path.name,title=title,authors=meta.get("author") or None,
                pmc_id=pmc.group().upper() if pmc else None,
                knowledge_base_id=kb,pages=len(records),file_hash=digest,
                storage_provider="local",storage_path="data/"+doc_id,
                status="processing",chunking_version=VERSION,
                embedding_model=model,embedding_dimensions=dims),upsert=True)
            (storage/doc_id).write_bytes(data)
            for coll in (db.pages,db.sections,db.chunks):
                coll.delete_many({"document_id":doc_id})
            db.pages.insert_many([dict(p,document_id=doc_id,knowledge_base_id=kb) for p in records])
            db.sections.insert_many(sections)
            for chunk in chunks:
                response = ai.models.embed_content(model=model,contents=chunk["embedding_text"],
                    config=types.EmbedContentConfig(output_dimensionality=dims))
                vector = list(response.embeddings[0].values)
                if len(vector)!=dims:
                    raise ValueError("Unexpected vector dimension")
                chunk.update(embedding=vector,embedding_model=model,embedding_dimensions=dims,status="ready")
                db.chunks.replace_one({"_id":chunk["_id"]},chunk,upsert=True)
            db.publications.update_one({"_id":doc_id},{"$set":{"status":"ready","chunk_count":len(chunks)}})
            print("READY",path.name,len(chunks),"chunks")
        except Exception as exc:
            failed += 1
            db.publications.update_one({"_id":doc_id},{"$set":{"status":"failed"}})
            print("FAILED",path.name,type(exc).__name__)
    print("Files:",len(files),"Failed:",failed)
    client.close()
    if failed:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
