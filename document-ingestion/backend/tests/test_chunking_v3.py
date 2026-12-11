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


def test_bridge_short_prose():
    r=run(para("Endothelial cells were cultured."),para("A","review"),para("The cells were treated with BMP4."))
    assert len(r["parents"])==1
    assert len(r["deferred"])==1
    assert "deferred_gap_review" in r["parents"][0]["flags"]
    assert not validate(r)

def test_numeric_gap_not_bridged():
    r=run(para("Endothelial cells were cultured."),para("n = 3","review"),para("The cells were treated with BMP4."))
    assert len(r["parents"])==2
    assert not validate(r)

def test_caption_boundary_preserved():
    r=run(para("Endothelial cells were cultured."),para("Fig 1. Cells.","caption"),para("The cells were treated with BMP4."))
    assert len(r["parents"])==3
    assert not validate(r)
