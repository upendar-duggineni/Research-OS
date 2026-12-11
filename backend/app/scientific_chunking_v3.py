"""Offline hierarchical chunks with parent-relative offsets and block provenance."""
import hashlib
import re

VERSION = "research-v3-refined-preview"
NON_EVIDENCE = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:references|bibliography|acknowledg(?:e)?ments|data availability)$",re.I)
SIGNAL = re.compile(r"\b(?:significantly|associated with|increased|decreased|inhibited|reduced|knockdown|hazard ratio|odds ratio|confidence interval)\b|\bp\s*[<=>]\s*0?\.\d+",re.I)

def spans(text, target, maximum, minimum):
    """Partition words, preferring sentence boundaries; never discard a tail."""
    words = list(re.finditer(r"\S+",text))
    i = 0
    while i < len(words):
        end = min(i+target,len(words))
        cap = min(i+maximum,len(words))
        if len(words)-end < minimum and len(words)<=cap:
            end = len(words)
        elif end < len(words):
            candidates = [j for j in range(i+minimum,cap+1) if re.search(r"[.!?][)\]”\"']?$",words[j-1].group())]
            if candidates:
                end = min(candidates,key=lambda j:abs(j-end))
        yield words[i].start(),words[end-1].end()
        i = end

OPT_VERSION = "research-v3.1-evidence-preview"
EXTRA_SIGNAL = re.compile(r"\b(?:patients?|participants?|mortality|survival|randomized|placebo|phosphorylation|expression|signaling|activation|inhibition|dose|treatment|controls?|mechanism|fold change|relative risk|sample size)\b|\b[np]\s*[=<>≤≥]\s*\d|\d\s*(?:%|mmHg\b|mg\b|μg\b|nM\b|hours?\b)",re.I)

def build_chunks(document, document_id=None, optimized=False):
    version = OPT_VERSION if optimized else VERSION
    tag = "v31" if optimized else "v3"
    if document_id is None:
        document_id = hashlib.sha256(document["filename"].encode()).hexdigest()
    parents, chunks, deferred = [], [], []
    for si,section in enumerate(document["sections"]):
        heading = section["heading"]
        if NON_EVIDENCE.fullmatch(heading):
            deferred.extend(dict(p,reason="non_evidence_section",section=heading) for p in section["paragraphs"])
            continue
        runs, run = [], []
        paragraphs = section["paragraphs"]
        for i,p in enumerate(paragraphs):
            if p["kind"]=="review":
                deferred.append(dict(p,reason="uncertain_fragment",section=heading))
                # Bridge only tiny nonnumeric fragments between same-page prose.
                following = paragraphs[i+1] if i+1<len(paragraphs) else None
                pages = lambda q: {s["page"] for s in q["sources"]}
                bridge = (run and following and following["kind"]=="body"
                          and len(p["text"].split())<=3 and not re.search(r"\d|[=<>%≤≥]",p["text"])
                          and bool(pages(run[-1]) & pages(p) & pages(following))
                          and sum(len(q["text"].split()) for q in run)<120)
                if bridge:
                    run[-1] = dict(run[-1],flags=sorted(set(run[-1].get("flags",[])+["deferred_gap_review"])))
                elif run: runs.append(run); run=[]
            elif p["kind"] in {"caption","table"}:
                if run: runs.append(run); run=[]
                runs.append([p])
            else:
                run.append(p)
        if run: runs.append(run)
        for ri,run in enumerate(runs):
            text = ""
            mapping = []
            for p in run:
                if text: text += "\n\n"
                start = len(text)
                text += p["text"]
                mapping.append((start,len(text),p["sources"],p.get("flags",[])))
            for pi,(a,b) in enumerate(spans(text,750,1000,500)):
                pid = f"{document_id}:{tag}:{si}:{ri}:{pi}"
                body = text[a:b]
                def provenance(x,y):
                    refs = {}
                    flags = set()
                    for lo,hi,sources,f in mapping:
                        if lo<y and hi>x:
                            flags.update(f)
                            for s in sources:
                                refs[s["block_id"]] = {k:s[k] for k in ("page","block_id","bbox")}
                    return list(refs.values()),sorted(flags)
                refs,flags = provenance(a,b)
                parent = {"id":pid,"document_id":document_id,"section":heading,"text":body,"sources":refs,"flags":flags,"version":version}
                parents.append(parent)
                seen = set()
                def add(kind,x,y):
                    value = body[x:y]
                    key = (kind,x,y)
                    if not value or key in seen: return
                    seen.add(key)
                    refs,flags = provenance(a+x,a+y)
                    chunks.append({"id":f"{pid}:{kind}:{x}:{y}","parent_id":pid,"document_id":document_id,"section":heading,"kind":kind,"text":value,"start":x,"end":y,"sources":refs,"flags":flags,"version":version})
                if run[0]["kind"] in {"caption","table"} and len(body.split())<=250:
                    add(run[0]["kind"],0,len(body))
                else:
                    previous = None
                    for x,y in spans(body,160 if optimized else 180,220 if optimized else 250,120):
                        add("child",x,y)
                        if optimized and previous is not None:
                            left = list(re.finditer(r"\S+",body[previous:x]))
                            right = list(re.finditer(r"\S+",body[x:y]))
                            if len(left)>=20 and len(right)>=20:
                                lo=previous+left[-min(25,len(left))].start()
                                hi=x+right[min(25,len(right))-1].end()
                                if (SIGNAL.search(body[lo:hi]) or EXTRA_SIGNAL.search(body[lo:hi])) and "deferred_gap_review" not in flags:
                                    add("micro",lo,hi)
                        previous=x
                        # Select evidence-rich micro spans per child.
                        candidates = [(u,v) for u,v in spans(body[x:y],70,100,40) if 40<=len(body[x+u:x+v].split())<=100 and (SIGNAL.search(body[x+u:x+v]) or (optimized and EXTRA_SIGNAL.search(body[x+u:x+v])))]
                        for u,v in candidates[:2 if optimized else 1]:
                            if y-x>v-u:
                                add("micro",x+u,x+v)
    return {"version":version,"document_id":document_id,"parents":parents,"chunks":chunks,"deferred":deferred}
