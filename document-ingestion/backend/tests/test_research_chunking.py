from app.research_chunking import build_chunks, split_spans

def test_source_offsets_and_scope():
    raw = "Results\nFlow-mediated dilation increased from 4.2% to 6.8%.\nReferences\nExample citation."
    sections, chunks = build_chunks([{"locator":"1","text":raw}], "doc", "kb", "Title")
    assert chunks
    for chunk in chunks:
        assert chunk["text"] == raw[chunk["char_start"]:chunk["char_end"]]
        assert chunk["knowledge_base_id"] == "kb"
        assert chunk["parent_section_id"] in {s["_id"] for s in sections}
        assert "Example citation" not in chunk["text"]
    assert any(c["chunk_type"] == "evidence" for c in chunks)

def test_split_progress():
    text = " ".join(["word"] * 1000)
    spans = list(split_spans(text, 300, 45))
    assert spans[0][0] == 0
    assert spans[-1][1] == len(text)
    assert all(a < b for a,b in spans)
