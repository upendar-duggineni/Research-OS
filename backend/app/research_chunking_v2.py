"""Page-grounded multi-granularity chunks; raw evidence remains unchanged."""
import re
from collections import Counter
from .research_chunking import units, split_spans, HEADING, EVIDENCE

VERSION = "research-v2"
NUMBERED = re.compile(r"^(\d+(?:\.\d+)*\.?)[ \t]+([A-Z][^\n]{2,110})$")
END = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:references|bibliography|acknowledg(?:e)?ments|funding|conflicts? of interest)\s*[:.]?$",re.I)
SPECIAL = re.compile(r"(?im)^(?:[ \t]*(?:table|fig(?:ure)?\.?)\s+\d+[^\n]*|[ \t]*(?:[•●▪]|\(?[a-z0-9]+[.)])\s+[^\n]+)")
ABBR = re.compile(r"\b([A-Za-z][A-Za-z -]{2,90})\s*\(([A-Z][A-Za-z0-9-]{1,10})\)")

def clean(text):
    text = re.sub(r"(?<=\w)-[ \t]*\n[ \t]*(?=[a-z])","",text)
    return " ".join(text.split())

def margin_key(line):
    return re.sub(r"\d+","#",clean(line)).casefold()

def repeated_margins(pages):
    counts = Counter()
    for p in pages:
        lines = [m.group().strip() for m in re.finditer(r"(?m)^.+$",p["text"]) if m.group().strip()]
        counts.update(set(margin_key(s) for s in lines[:2]+lines[-2:] if len(s)<=150))
    return {s for s,n in counts.items() if len(pages)>=3 and n>=max(3,(len(pages)+1)//2)}

def spans(text, target, overlap, minimum):
    """Prefer paragraph boundaries, then sentence-aware word windows."""
    words = units(text)
    if not words: return []
    result = []
    start = 0
    while start < len(words):
        end = min(start+target,len(words))
        if end < len(words):
            floor = max(start+1,end-target//3)
            for i in range(end-1,floor-1,-1):
                if re.search(r"\n\s*\n",text[words[i].end():words[i+1].start()]):
                    end=i+1
                    break
            else:
                for i in range(end-1,floor-1,-1):
                    if re.search(r"[.!?;][\])\"']?$",words[i].group()):
                        end=i+1
                        break
        if len(words)-end < minimum:
            end=len(words)
        result.append((words[start].start(),words[end-1].end()))
        if end==len(words): break
        start=max(start+1,end-overlap)
    return result

def build_chunks(page_records, document_id, kb_id, title, authors=None, year=None):
    sections,chunks=[],[]
    margins=repeated_margins(page_records)
    hierarchy=[]
    excluded=False
    for page in page_records:
        raw=page["text"]
        lines=list(re.finditer(r"(?m)^.+$",raw))
        nonempty=[m for m in lines if m.group().strip()]
        edge={m.start() for m in nonempty[:2]+nonempty[-2:]}
        boundaries=[(0,tuple(hierarchy),excluded)]
        for m in nonempty:
            line=m.group().strip()
            if m.start() in edge and margin_key(line) in margins: continue
            numbered=NUMBERED.fullmatch(line)
            if not HEADING.fullmatch(line) and not (numbered and len(line.split())<=14 and not line.endswith((".", ";"))): continue
            depth=len(numbered.group(1).rstrip(".").split(".")) if numbered else 1
            hierarchy=hierarchy[:depth-1]+[line]
            excluded=bool(END.fullmatch(line)) or (depth>1 and excluded)
            boundaries.append((m.start(),tuple(hierarchy),excluded))
        removed=[(m.start(),m.end()) for m in nonempty if m.start() in edge and margin_key(m.group()) in margins]
        def embedding_clean(a,b):
            segment=raw[a:b]
            for x,y in reversed(removed):
                lo,hi=max(a,x),min(b,y)
                if lo<hi: segment=segment[:lo-a]+" "*(hi-lo)+segment[hi-a:]
            return clean(segment)
        for i,(start,path,skip) in enumerate(boundaries):
            stop=boundaries[i+1][0] if i+1<len(boundaries) else len(raw)
            if skip or stop<=start: continue
            label=" > ".join(path) or "Unclassified"
            for a,b in spans(raw[start:stop],700,0,60):
                a,b=a+start,b+start
                parent=raw[a:b]
                if not embedding_clean(a,b): continue
                sid=f"{document_id}:v2:s:{page['locator']}:{a}"
                base=dict(document_id=document_id,knowledge_base_id=kb_id,section=label,section_path=list(path),
                          page_start=int(page["locator"]),page_end=int(page["locator"]),chunking_version=VERSION)
                sections.append(dict(base,_id=sid,text=parent,char_start=a,char_end=b))
                prefix=f"Title: {title}\nAuthors: {authors or 'Unknown'}\nYear: {year or 'Unknown'}\nSection: {label}\n"
                seen=set()
                def add(x,y,kind):
                    passage=parent[x:y]
                    cleaned=embedding_clean(a+x,a+y)
                    if not cleaned or cleaned in seen: return
                    seen.add(cleaned)
                    chunks.append(dict(base,_id=f"{sid}:{kind}:{x}:{y}",parent_section_id=sid,
                        chunk_type=kind,text=passage,char_start=a+x,char_end=a+y,
                        embedding_text=prefix+cleaned,word_count=len(units(passage)),
                        authors=authors,year=year))
                for x,y in spans(parent,150,30,35): add(x,y,"child")
                for x,y in spans(parent,65,15,20): add(x,y,"micro")
                for m in SPECIAL.finditer(parent):
                    add(m.start(),m.end(),"caption_or_list")
    return sections,chunks
