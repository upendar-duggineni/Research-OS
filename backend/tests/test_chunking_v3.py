from app.scientific_chunking_v3 import build_chunks
from app.chunk_quality_v3 import validate, estimate

def para(text,kind="body"):
    return {"text":text,"kind":kind,"sources":[{"page":1,"block_id":"p1:b0","bbox":[0,0,10,10]}],"flags":[]}

def run(*paragraphs,heading="Results"):
    return build_chunks({"filename":"test.pdf","sections":[{"heading":heading,"paragraphs":list(paragraphs)}]})

def test_coverage():
    r=run(para("BMPR2 was significantly reduced. "*310))
    assert not validate(r)
    assert len(r["parents"])>1
    assert all(len(p["text"].split())<=1000 for p in r["parents"])

def test_deferred():
    r=run(para("n = 3","review"))
    assert not r["chunks"] and len(r["deferred"])==1

def test_references():
    r=run(para("Reference text."),heading="References")
    assert not r["chunks"] and r["deferred"]

def test_caption():
    r=run(para("Fig 1. BMPR2 expression.","caption"))
    assert r["chunks"][0]["kind"]=="caption"
    assert not validate(r)

def test_storage():
    r=run(para("BMPR2 expression was reduced."))
    assert estimate(r)["chunk_bytes_with_vectors"]>3072
