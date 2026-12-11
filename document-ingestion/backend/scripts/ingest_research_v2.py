"""Run from backend. Single ingestion operator only; V1 is never modified."""
import argparse
import hashlib
import math
from pathlib import Path
import fitz
from dotenv import dotenv_values
from google import genai
from google.genai import types
from pymongo import MongoClient
from app.research_chunking_v2 import build_chunks, VERSION

BASE=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--pdf",type=Path,help="Pilot one PDF before processing the corpus")
    parser.add_argument("--write",action="store_true",help="Explicitly enable Atlas writes and paid embedding calls")
    args=parser.parse_args()
    cfg=dotenv_values(BASE/".env")
    kb=cfg.get("KNOWLEDGE_BASE_ID") or "cardiovascular_kb_001"
    model=cfg.get("GEMINI_EMBEDDING_MODEL") or "gemini-embedding-2"
    dims=int(cfg.get("EMBEDDING_DIMENSIONS") or 768)
    files=[args.pdf] if args.pdf else sorted((BASE/"knowledge_base").glob("*.pdf"))
    if not files: parser.error("No PDFs found")
    if args.write and (not cfg.get("MONGO_URI") or not cfg.get("GEMINI_API_KEY")):
        parser.error("Missing MongoDB or Gemini configuration")
    client=MongoClient(cfg["MONGO_URI"],serverSelectionTimeoutMS=10000) if args.write else None
    ai=genai.Client(api_key=cfg["GEMINI_API_KEY"]) if args.write else None
    db=client[cfg.get("MONGO_DB") or "researchos"] if client is not None else None
    total=0
    try:
        for path in files:
            data=path.read_bytes()
            digest=hashlib.sha256(data).hexdigest()
            doc_id=hashlib.sha256((kb+":"+digest).encode()).hexdigest()
            with fitz.open(stream=data,filetype="pdf") as pdf:
                meta=pdf.metadata or {}
                pages=[{"locator":str(i+1),"text":p.get_text(sort=True)} for i,p in enumerate(pdf)]
            title=(meta.get("title") or "").strip() or path.stem
            authors=meta.get("author") or None
            sections,chunks=build_chunks(pages,doc_id,kb,title,authors)
            if not chunks: raise ValueError(f"No chunks: {path.name}")
            parents={s["_id"]:s for s in sections}
            for c in chunks:
                raw=pages[c["page_start"]-1]["text"]
                p=parents[c["parent_section_id"]]
                if raw[c["char_start"]:c["char_end"]]!=c["text"] or not p["char_start"]<=c["char_start"]<c["char_end"]<=p["char_end"]:
                    raise ValueError("Invalid source offsets")
            total+=len(chunks)
            print(path.name,"parents",len(sections),"chunks",len(chunks),flush=True)
            if db is None: continue
            scope={"document_id":doc_id,"knowledge_base_id":kb}
            pub=dict(_id=doc_id,knowledge_base_id=kb,filename=path.name,title=title,authors=authors,
                     year=None,pages=len(pages),file_hash=digest,chunking_version=VERSION,
                     embedding_model=model,embedding_dimensions=dims,storage_provider="local",
                     storage_path="data/"+doc_id,status="processing")
            old=db.publications_v2.find_one({"_id":doc_id})
            if old and any(old.get(k)!=pub[k] for k in ("embedding_model","embedding_dimensions","chunking_version")):
                raise ValueError("Existing V2 configuration differs; use a new staging version")
            if old and old.get("status")=="ready" and old.get("chunk_count")==len(chunks) and db.chunks_v2.count_documents(dict(scope,status="ready"))==len(chunks):
                print("SKIP ready",path.name,flush=True)
                continue
            db.publications_v2.replace_one({"_id":doc_id},pub,upsert=True)
            try:
                for p in pages:
                    db.pages_v2.replace_one({"_id":doc_id+":"+p["locator"]},dict(p,**scope,_id=doc_id+":"+p["locator"]),upsert=True)
                for s in sections:
                    db.sections_v2.replace_one({"_id":s["_id"]},s,upsert=True)
                for i,c in enumerate(chunks,1):
                    old_c=db.chunks_v2.find_one({"_id":c["_id"],"embedding_text":c["embedding_text"],"embedding_model":model,"embedding_dimensions":dims,"status":"ready"})
                    vector=old_c.get("embedding",[]) if old_c else []
                    if len(vector)!=dims or not all(math.isfinite(v) for v in vector) or not any(vector):
                        response=ai.models.embed_content(model=model,contents=c["embedding_text"],config=types.EmbedContentConfig(output_dimensionality=dims))
                        vector=list(response.embeddings[0].values)
                    if len(vector)!=dims or not all(math.isfinite(v) for v in vector) or not any(vector):
                        raise ValueError("Invalid embedding")
                    db.chunks_v2.replace_one({"_id":c["_id"]},dict(c,embedding=vector,embedding_model=model,embedding_dimensions=dims,status="ready"),upsert=True)
                    if i%25==0 or i==len(chunks): print("Embedded",i,"/",len(chunks),flush=True)
                db.chunks_v2.delete_many(dict(scope,_id={"$nin":[c["_id"] for c in chunks]}))
                db.sections_v2.delete_many(dict(scope,_id={"$nin":[s["_id"] for s in sections]}))
                db.publications_v2.update_one({"_id":doc_id},{"$set":{"status":"ready","chunk_count":len(chunks)}})
                print("READY",path.name,flush=True)
            except Exception:
                db.publications_v2.update_one({"_id":doc_id},{"$set":{"status":"failed"}})
                raise
        print("Total chunks:",total,"Mode:","Atlas write" if args.write else "dry run")
    finally:
        if client is not None: client.close()
        if ai is not None: ai.close()

if __name__=="__main__": main()
