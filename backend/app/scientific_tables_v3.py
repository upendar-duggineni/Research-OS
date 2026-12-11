"""Supplemental table evidence; retain original prose for audit."""
import re
import fitz

def clean(value):
    return " ".join((value or "").split())

def extract_tables(path):
    sections, warnings = [], []
    with fitz.open(path) as pdf:
        for page in pdf:
            if not hasattr(page, "find_tables"):
                raise RuntimeError("PyMuPDF find_tables support required")
            try:
                tables = page.find_tables().tables
            except Exception as exc:
                warnings.append({"page":page.number+1,"reason":str(exc)})
                continue
            for ti, table in enumerate(tables):
                headers = [clean(h) for h in table.header.names]
                rows = table.extract()
                if len(headers)<2 or any(not h for h in headers) or len(set(headers))!=len(headers) or all(re.fullmatch(r"Col\\d+",h,re.I) for h in headers):
                    warnings.append({"page":page.number+1,"table":ti,"reason":"ambiguous headers"})
                    continue
                paragraphs=[]
                for ri,row in enumerate(rows):
                    cells=[clean(c) for c in row]
                    if cells==headers: continue
                    if len(cells)!=len(headers) or any(not c for c in cells):
                        warnings.append({"page":page.number+1,"table":ti,"row":ri,"reason":"missing or merged cells"})
                        continue
                    value="; ".join(f"{h}: {c}" for h,c in zip(headers,cells))
                    if len(value.split())>250:
                        warnings.append({"page":page.number+1,"table":ti,"row":ri,"reason":"oversized row"})
                        continue
                    paragraphs.append({"kind":"table","text":value,"sources":[{"page":page.number+1,"block_id":f"p{page.number+1}:table{ti}:row{ri}","bbox":list(table.rows[ri].bbox),"raw_text":value}],"flags":["table_structure_review","supplemental_table_evidence"]})
                if paragraphs:
                    sections.append({"heading":f"Table evidence (page {page.number+1}, region {ti+1})","paragraphs":paragraphs})
    return sections,warnings
