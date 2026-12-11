"""V3 S3 processing core."""
import hashlib
import math
from pathlib import Path
from bson.binary import Binary, BinaryVectorDtype
from google import genai
from google.genai import types
from app.scientific_extraction_v31 import extract_pdf
from app.scientific_structure_v3 import reconstruct
from app.scientific_preparation_v3 import prepare
from app.scientific_chunking_v3 import build_chunks, VERSION, OPT_VERSION
from app.chunk_quality_v3 import validate, estimate
from app.storage_budget import check_budget

def ingest(db,cfg,path,record,doc,kb,progress):
    digest=record["file_hash"]
    extracted=extract_pdf(path)
    optimized=cfg.get("CHUNKING_PROFILE","v3")=="v31"
    result=build_chunks(prepare(reconstruct(extracted)),doc,optimized=optimized)
    errors=validate(result)
    if errors or not result["chunks"]:
        raise ValueError(errors or "No extractable evidence")
    model=cfg.get("GEMINI_EMBEDDING_MODEL","gemini-embedding-2")
    dims=768
    if int(cfg.get("EMBEDDING_DIMENSIONS","768"))!=dims:
        raise ValueError("V3 pilot requires 768 dimensions")
    meta=extracted.get("metadata") or {}
    title=meta.get("title") or Path(record["filename"]).stem
    scope={"document_id":doc,"knowledge_base_id":kb}
    pub={"_id":doc,**scope,"filename":record["filename"],"title":title,"authors":meta.get("author"),"file_hash":digest,"pages":len(extracted["pages"]),"chunking_version":result["version"],"embedding_model":model,"embedding_dimensions":dims,"status":"processing","storage_provider":"s3","bucket":record["bucket"],"storage_key":record["storage_key"]}
    check_budget(db,cfg,result,scope,pub)
    db.publications_v3.replace_one({"_id":doc},pub,upsert=True)
    progress(processing_status="embedding",total_chunks=len(result["chunks"]))
    ai=None
    try:
        ai=genai.Client(api_key=cfg["GEMINI_API_KEY"])
        for parent in result["parents"]:
            db.sections_v3.replace_one({"_id":parent["id"]},dict(parent,**scope,_id=parent["id"]),upsert=True)
        for i,item in enumerate(result["deferred"]):
            key=f"{doc}:deferred:{i}"
            db.deferred_v3.replace_one({"_id":key},dict(item,**scope,_id=key),upsert=True)
        for i,c in enumerate(result["chunks"],1):
            prompt=f"{title}\nSection: {c['section']}\n{c['text']}"
            fingerprint=hashlib.sha256(prompt.encode()).hexdigest()
            prev=db.chunks_v3.find_one({"_id":c["id"],"embedding_model":model,"embedding_dimensions":dims,"embedding_hash":fingerprint})
            vector=prev.get("embedding") if prev else None
            if not isinstance(vector,Binary):
                vector=None
            else:
                try:
                    decoded=vector.as_vector()
                    if decoded.dtype!=BinaryVectorDtype.FLOAT32 or len(decoded.data)!=dims or not all(math.isfinite(x) for x in decoded.data) or not any(decoded.data):
                        vector=None
                except Exception:
                    vector=None
            if vector is None:
                response=ai.models.embed_content(model=model,contents=prompt,config=types.EmbedContentConfig(output_dimensionality=dims))
                values=list(response.embeddings[0].values)
                if len(values)!=dims or not all(math.isfinite(x) for x in values) or not any(values):
                    raise ValueError("Invalid embedding")
                vector=Binary.from_vector(values,BinaryVectorDtype.FLOAT32)
            db.chunks_v3.replace_one({"_id":c["id"]},dict(c,**scope,_id=c["id"],embedding=vector,embedding_hash=fingerprint,embedding_model=model,embedding_dimensions=dims,status="ready"),upsert=True)
            if i%10==0 or i==len(result["chunks"]):
                progress(embedded_chunks=i)
        for name,ids in [("chunks_v3",[c["id"] for c in result["chunks"]]),("sections_v3",[p["id"] for p in result["parents"]]),("deferred_v3",[f"{doc}:deferred:{i}" for i in range(len(result["deferred"]))])]:
            db[name].delete_many(dict(scope,_id={"$nin":ids}))
        db.publications_v3.update_one({"_id":doc},{"$set":{"status":"ready","chunk_count":len(result["chunks"])}})
        progress(processing_status="ready",embedded_chunks=len(result["chunks"]))
    except Exception:
        db.publications_v3.update_one({"_id":doc},{"$set":{"status":"failed"}})
        raise
    finally:
        if ai is not None: ai.close()

