"""No database writes or embedding calls."""
import argparse
import json
from pathlib import Path
import fitz
from app.research_chunking import build_chunks as v1
from app.research_chunking_v2 import build_chunks as v2

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--pdf",type=Path)
    parser.add_argument("--output",type=Path,default=Path("data/chunking_v2_preview.json"))
    args=parser.parse_args()
    files=[args.pdf] if args.pdf else sorted(Path("knowledge_base").glob("*.pdf"))
    if not files: parser.error("No PDFs found")
    report=[]
    for i,path in enumerate(files):
        with fitz.open(path) as pdf:
            meta=pdf.metadata or {}
            pages=[{"locator":str(j+1),"text":p.get_text(sort=True)} for j,p in enumerate(pdf)]
        title=meta.get("title") or path.stem
        old_s,old_c=v1(pages,str(i),"preview",title)
        sections,chunks=v2(pages,str(i),"preview",title,meta.get("author"))
        parents={s["_id"]:s for s in sections}
        for c in chunks:
            raw=pages[c["page_start"]-1]["text"]
            assert raw[c["char_start"]:c["char_end"]]==c["text"]
            p=parents[c["parent_section_id"]]
            assert p["char_start"]<=c["char_start"]<c["char_end"]<=p["char_end"]
        counts={k:sum(c["chunk_type"]==k for c in chunks) for k in ("child","micro","caption_or_list")}
        print(path.name,"V1:",len(old_c),"V2:",len(chunks),counts)
        report.append(dict(filename=path.name,title=title,v1_count=len(old_c),v2_count=len(chunks),counts=counts,sections=sections,chunks=chunks))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("Report:",args.output)

if __name__=="__main__": main()
