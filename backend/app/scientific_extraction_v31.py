"""Conservative scientific refinement; retain excluded blocks for audit."""
import re
import unicodedata
from app.scientific_extraction_v3 import extract_pdf as extract_layout, order_blocks

VERSION = "extraction-v3.1-preview"
HEADING = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:abstract|introduction|background|methods|materials and methods|results|discussion|conclusions?|references|limitations|data availability|acknowledg(?:e)?ments)\s*$", re.I)
META = re.compile(r"^(?:received:|accepted:|revised:|published:|citation:|copyright:|academic editor:|check for updates$|e-mail:|a list of authors and their affiliations|article\s+https://doi\.org/)", re.I)
def normalize(text):
    # NFC preserves superscripts and mathematical distinctions.
    text = unicodedata.normalize("NFC", text)
    for a,b in zip("ﬁﬂﬀﬃﬄ", ("fi","fl","ff","ffi","ffl")):
        text = text.replace(a,b)
    return " ".join(text.split())

def refine(document):
    document["version"] = VERSION
    for page in document["pages"]:
        blocks = []
        h = page["height"]
        for block in page["blocks"]:
            raw = block["text"]
            clean = normalize(raw)
            kind = block["type"]
            y0,y1 = block["bbox"][1],block["bbox"][3]
            if META.match(clean) and len(clean.split()) < 60:
                kind = "metadata"
            elif re.fullmatch(r"1234567890\(\):,;",clean):
                kind = "artifact"
            elif y0 > .94*h and (re.search(r"\b\d+$",clean) or re.fullmatch(r"\d+",clean)):
                kind = "margin_candidate"
            elif HEADING.fullmatch(clean):
                kind = "heading"
            elif kind == "body" and HEADING.fullmatch(normalize(raw.splitlines()[0])):
                kind = "heading_body"
            elif kind == "body" and len(clean.split()) <= 3:
                kind = "short_fragment_review"
            blocks.append(dict(block,raw_text=raw,clean_text=clean,type=kind))
        excluded = {"metadata","artifact","margin_candidate"}
        active = [b for b in blocks if b["type"] not in excluded]
        ordered,layout = order_blocks(active,page["width"])
        page["blocks"] = blocks
        page["reading_order"] = [b["block_id"] for b in ordered]
        page["layout"] = layout
        page["text"] = "\n\n".join(b["clean_text"] for b in ordered)
        page["excluded_block_ids"] = [b["block_id"] for b in blocks if b["type"] in excluded]
        if any(b["type"] in {"short_fragment_review","heading_body","margin_candidate"} for b in blocks):
            page["flags"].append("scientific_region_review")
        if not active:
            page["flags"].append("no_scientific_text_review")
    return document

def extract_pdf(path):
    return refine(extract_layout(path))
