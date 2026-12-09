from pathlib import Path
from uuid import uuid4
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from .database import publications, pages
from .document_processor import extract
from .qa import answer

app=FastAPI(title="ResearchOS")
app.add_middleware(CORSMiddleware,allow_origins=["http://localhost:5173"],allow_methods=["*"],allow_headers=["*"])
storage=Path("data"); storage.mkdir(exist_ok=True)
@app.get("/health")
def health(): return {"status":"ok"}
@app.post("/publications")
async def upload(file: UploadFile=File(...)):
    data=await file.read(25*1024*1024+1)
    if len(data)>25*1024*1024: raise HTTPException(413,"File too large")
    name=Path(file.filename or "unknown").name
    try: extracted=extract(data,name)
    except Exception: raise HTTPException(400,"Invalid or unsupported document")
    if not any(p["text"].strip() for p in extracted): raise HTTPException(422,"No extractable text; OCR not supported")
    doc_id=str(uuid4())
    path=storage/doc_id
    path.write_bytes(data)
    try:
        pages.insert_many([dict(p,document_id=doc_id) for p in extracted])
        publications.insert_one({"_id":doc_id,"filename":name,"pages":len(extracted),"status":"ready"})
    except Exception:
        pages.delete_many({"document_id":doc_id})
        path.unlink(missing_ok=True)
        raise
    return {"id":doc_id,"filename":name,"status":"ready"}
@app.get("/publications")
def list_publications():
    return [{"id":p["_id"],"filename":p["filename"],"pages":p["pages"],"status":p["status"]} for p in publications.find()]
@app.get("/publications/{doc_id}/file")
def original(doc_id:str):
    p=publications.find_one({"_id":doc_id})
    if not p: raise HTTPException(404,"Not found")
    return FileResponse(storage/p["_id"],filename=p["filename"])
class Question(BaseModel):
    question:str=Field(min_length=1,max_length=4000)
@app.post("/chat")
def chat(body:Question):
    ids=[p["_id"] for p in publications.find({"status":"ready"})]
    corpus=list(pages.find({"document_id":{"$in":ids}},{"_id":0}))
    try: return answer(body.question,corpus)
    except Exception: raise HTTPException(502,"Question answering failed; check model configuration and context limits")
