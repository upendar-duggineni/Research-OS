from app.research_chunking_v2 import build_chunks, clean, spans

def test_clean_hyphenation():
    assert clean("Nanopar-\nticles   are useful.") == "Nanoparticles are useful."

def test_offsets_and_metadata():
    raw="Introduction\n"+"Nanoparticles deliver drugs. "*100+"\nReferences\nExcluded citation."
    sections,chunks=build_chunks([{"locator":"1","text":raw}],"doc","kb","Title","Author",2025)
    parents={p["_id"]:p for p in sections}
    assert {"child","micro"} <= {c["chunk_type"] for c in chunks}
    for c in chunks:
        assert raw[c["char_start"]:c["char_end"]]==c["text"]
        assert c["parent_section_id"] in parents
        assert "Authors: Author" in c["embedding_text"]
        assert "Year: 2025" in c["embedding_text"]
        assert "Excluded citation" not in c["text"]

def test_spans_cover_words():
    raw=" ".join("word"+str(i) for i in range(501))
    windows=spans(raw,65,15,20)
    assert windows[0][0]==0 and windows[-1][1]==len(raw)
    assert all(b>=c for (_,b),(c,_) in zip(windows,windows[1:]))

def test_repeated_margin_removed_only_from_embedding():
    pages=[{"locator":str(i),"text":"Journal running header\nIntroduction\n"+"Scientific evidence is relevant. "*20+"\nPage "+str(i)} for i in range(1,5)]
    _,chunks=build_chunks(pages,"doc","kb","Title")
    assert chunks
    assert all("Journal running header" not in c["embedding_text"] for c in chunks)
