from contextlib import closing
import hashlib
import logging
import math
from pathlib import Path
import boto3
import fitz
from dotenv import dotenv_values
from google import genai
from google.genai import types
from pymongo import MongoClient, ReturnDocument
from .research_chunking_v2 import build_chunks, VERSION

BASE = Path(__file__).resolve().parents[1]
log = logging.getLogger(__name__)

def s3_client(cfg):
    opts = {"region_name": cfg.get("AWS_REGION") or "ap-south-1"}
    for env, arg in [("AWS_ACCESS_KEY_ID","aws_access_key_id"),("AWS_SECRET_ACCESS_KEY","aws_secret_access_key"),("AWS_SESSION_TOKEN","aws_session_token")]:
        if cfg.get(env):
            opts[arg] = cfg[env]
    return boto3.client("s3", **opts)

def process_document(doc_id, kb):
    cfg = dotenv_values(BASE / ".env")
    with MongoClient(cfg["MONGO_URI"], serverSelectionTimeoutMS=10000) as client:
        db = client[cfg.get("MONGO_DB") or "researchos"]
        scope = {"_id":doc_id,"knowledge_base_id":kb}
        record = db.document_uploads.find_one_and_update(
            dict(scope, processing_status={"$in":["pending","failed"]}),
            {"$set":{"processing_status":"extracting","embedded_chunks":0,"total_chunks":0,"error":None}},
            return_document=ReturnDocument.AFTER)
        if not record:
            return
        owned = False
        ai = None
        def progress(**fields):
            db.document_uploads.update_one(scope, {"$set":fields})
        try:
            model = cfg.get("GEMINI_EMBEDDING_MODEL") or "gemini-embedding-2"
            dims = int(cfg.get("EMBEDDING_DIMENSIONS") or 768)
            old = db.publications_v2.find_one(scope)
            if old and any(old.get(k)!=v for k,v in {"embedding_model":model,"embedding_dimensions":dims,"chunking_version":VERSION}.items()):
                raise ValueError("Existing publication uses a different embedding configuration")
            if old and old.get("status")=="ready":
                db.publications_v2.update_one(scope,{"$set":{"storage_provider":"s3","bucket":record["bucket"],"storage_key":record["storage_key"]}})
                progress(processing_status="ready",embedded_chunks=old["chunk_count"],total_chunks=old["chunk_count"])
                return
            if old and old.get("status")=="processing":
                raise ValueError("Publication already being processed")
            with closing(s3_client(cfg)) as s3:
                body = s3.get_object(Bucket=record["bucket"],Key=record["storage_key"])["Body"]
                try:
                    data = body.read(25*1024*1024+1)
                finally:
                    body.close()
            if len(data)>25*1024*1024 or hashlib.sha256(data).hexdigest()!=record["file_hash"]:
                raise ValueError("Stored PDF integrity check failed")
            with fitz.open(stream=data,filetype="pdf") as pdf:
                meta = pdf.metadata or {}
                pages = [{"locator":str(i+1),"text":p.get_text(sort=True)} for i,p in enumerate(pdf)]
            title = (meta.get("title") or "").strip() or Path(record["filename"]).stem
            authors = meta.get("author") or None
            progress(processing_status="chunking")
            sections,chunks = build_chunks(pages,doc_id,kb,title,authors)
            if not chunks:
                raise ValueError("No extractable research text; scanned PDFs require OCR")
            parents = {s["_id"]:s for s in sections}
            for c in chunks:
                p = parents[c["parent_section_id"]]
                if pages[c["page_start"]-1]["text"][c["char_start"]:c["char_end"]]!=c["text"] or not p["char_start"]<=c["char_start"]<c["char_end"]<=p["char_end"]:
                    raise ValueError("Invalid source offsets")
            pub = dict(scope,filename=record["filename"],title=title,authors=authors,year=None,pages=len(pages),file_hash=record["file_hash"],chunking_version=VERSION,embedding_model=model,embedding_dimensions=dims,storage_provider="s3",bucket=record["bucket"],storage_key=record["storage_key"],status="processing")
            db.publications_v2.replace_one(scope,pub,upsert=True)
            owned = True
            ds = {"document_id":doc_id,"knowledge_base_id":kb}
            for p in pages:
                pid = doc_id+":"+p["locator"]
                db.pages_v2.replace_one({"_id":pid},dict(p,**ds,_id=pid),upsert=True)
            for s in sections:
                db.sections_v2.replace_one({"_id":s["_id"]},s,upsert=True)
            progress(processing_status="embedding",total_chunks=len(chunks))
            ai = genai.Client(api_key=cfg["GEMINI_API_KEY"])
            def valid(v):
                return len(v)==dims and all(math.isfinite(x) for x in v) and any(v)
            for i,c in enumerate(chunks,1):
                prev = db.chunks_v2.find_one({"_id":c["_id"],"embedding_text":c["embedding_text"],"embedding_model":model,"embedding_dimensions":dims,"status":"ready"})
                vector = prev.get("embedding",[]) if prev else []
                if not valid(vector):
                    response = ai.models.embed_content(model=model,contents=c["embedding_text"],config=types.EmbedContentConfig(output_dimensionality=dims))
                    vector = list(response.embeddings[0].values)
                if not valid(vector):
                    raise ValueError("Invalid embedding")
                db.chunks_v2.replace_one({"_id":c["_id"]},dict(c,embedding=vector,embedding_model=model,embedding_dimensions=dims,status="ready"),upsert=True)
                if i%5==0 or i==len(chunks):
                    progress(embedded_chunks=i)
            db.chunks_v2.delete_many(dict(ds,_id={"$nin":[c["_id"] for c in chunks]}))
            db.sections_v2.delete_many(dict(ds,_id={"$nin":[s["_id"] for s in sections]}))
            db.publications_v2.update_one(scope,{"$set":{"status":"ready","chunk_count":len(chunks)}})
            progress(processing_status="ready")
        except Exception:
            log.exception("S3 ingestion failed for %s",doc_id)
            if owned:
                db.publications_v2.update_one(scope,{"$set":{"status":"failed"}})
            progress(processing_status="failed",error="Processing failed. Check backend logs and retry.")
        finally:
            if ai is not None:
                ai.close()
