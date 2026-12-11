from app.scientific_chunking_v3 import build_chunks, OPT_VERSION
from app.chunk_quality_v3 import validate

def document(text):
    return {"filename":"sample.pdf","sections":[{"heading":"Results","paragraphs":[{"kind":"body","text":text,"sources":[{"page":1,"block_id":"p1:b0","bbox":[0,0,100,100]}],"flags":[]}]}]}

def test_optimized_preserves_parent_text():
    doc=document("Treatment reduced mortality in patients by 15% compared with controls. "*100)
    old=build_chunks(doc,"sample")
    new=build_chunks(doc,"sample",optimized=True)
    assert not validate(new)
    assert [p["text"] for p in old["parents"]]==[p["text"] for p in new["parents"]]
    assert len(new["chunks"])>len(old["chunks"])
    assert new["version"]==OPT_VERSION
    assert not set(c["id"] for c in old["chunks"]) & set(c["id"] for c in new["chunks"])

def test_boundary_evidence():
    result=build_chunks(document("Treatment reduced mortality in patients by 15% compared with controls. "*60),"sample",optimized=True)
    assert not validate(result)
    for parent in result["parents"]:
        children=[c for c in result["chunks"] if c["parent_id"]==parent["id"] and c["kind"]=="child"]
        if len(children)>1:
            boundary=children[1]["start"]
            assert any(c["parent_id"]==parent["id"] and c["kind"]=="micro" and c["start"]<boundary<c["end"] for c in result["chunks"])

def test_uncertain_fragments_stay_deferred():
    doc=document("n = 12")
    doc["sections"][0]["paragraphs"][0]["kind"]="review"
    result=build_chunks(doc,optimized=True)
    assert not result["chunks"]
    assert len(result["deferred"])==1
