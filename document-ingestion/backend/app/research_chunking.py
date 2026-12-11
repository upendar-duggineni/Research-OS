"""Conservative scientific text chunking. Original page offsets are retained."""
import re

VERSION = "research-v1"
HEADING = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:abstract|introduction|background|materials and methods|methods|methodology|results|discussion|results and discussion|conclusions?|limitations|references|bibliography|acknowledg(?:e)?ments|funding|conflicts? of interest)\s*[:.]?$", re.I)
EVIDENCE = re.compile(r"\b(?:p\s*[<=>]|confidence interval|\d+(?:\.\d+)?\s*%|hazard ratio|odds ratio|mmHg|mg/dL)\b|\d\s*%", re.I)

def units(text):
    # Whitespace units are an approximate token budget, not model tokens.
    return list(re.finditer(r"\S+", text))

def split_spans(text, limit, overlap=0):
    words = units(text)
    start = 0
    while start < len(words):
        end = min(start + limit, len(words))
        if end < len(words):
            for i in range(end - 1, max(start, end - limit // 4), -1):
                if re.search(r"[.!?;]$", words[i].group()):
                    end = i + 1
                    break
        yield words[start].start(), words[end-1].end()
        if end == len(words):
            break
        start = max(start + 1, end - overlap)

def build_chunks(page_records, document_id, kb_id, title):
    sections, chunks = [], []
    heading = "Unclassified"
    for page in page_records:
        raw = page["text"]
        boundaries = [(0, heading)]
        for match in re.finditer(r"(?m)^([^\n]+)$", raw):
            line = match.group().strip()
            if HEADING.fullmatch(line):
                boundaries.append((match.start(), line))
        for idx, (start, label) in enumerate(boundaries):
            stop = boundaries[idx+1][0] if idx+1 < len(boundaries) else len(raw)
            heading = label
            if stop <= start or not raw[start:stop].strip():
                continue
            if re.search(r"references|bibliography|acknowledg|funding|conflict", label, re.I):
                continue
            for a,b in split_spans(raw[start:stop], 1200):
                a,b = a+start,b+start
                parent = raw[a:b]
                sid = f"{document_id}:s:{page['locator']}:{a}"
                base = dict(document_id=document_id, knowledge_base_id=kb_id,
                            section=label, page_start=int(page["locator"]),
                            page_end=int(page["locator"]), chunking_version=VERSION)
                sections.append(dict(base, _id=sid, text=parent, char_start=a, char_end=b))
                for x,y in split_spans(parent, 300, 45):
                    passage = parent[x:y]
                    cid = f"{sid}:c:{x}"
                    chunks.append(dict(base, _id=cid, parent_section_id=sid,
                        chunk_type="evidence" if EVIDENCE.search(passage) else "child",
                        text=passage, char_start=a+x, char_end=a+y,
                        embedding_text=f"Title: {title}\nSection: {label}\n{passage}",
                        word_count=len(units(passage))))
    return sections, chunks
