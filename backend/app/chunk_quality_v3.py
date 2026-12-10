"""Validate structural invariants; estimates exclude indexes and deferred source storage."""
from bson import BSON
from bson.binary import Binary, BinaryVectorDtype

def validate(result):
    parents = {p["id"]:p for p in result["parents"]}
    errors = []
    if len(parents)!=len(result["parents"]): errors.append("duplicate parent IDs")
    seen = set()
    coverage = {pid:[] for pid in parents}
    for c in result["chunks"]:
        if c["id"] in seen: errors.append("duplicate chunk ID: "+c["id"])
        seen.add(c["id"])
        p = parents.get(c["parent_id"])
        if not p:
            errors.append("missing parent: "+c["id"])
            continue
        if not 0<=c["start"]<c["end"]<=len(p["text"]) or p["text"][c["start"]:c["end"]]!=c["text"]:
            errors.append("invalid offsets: "+c["id"])
        if not c["sources"] or any(s not in p["sources"] for s in c["sources"]):
            errors.append("invalid sources: "+c["id"])
        if c["kind"]!="micro": coverage[p["id"]].append((c["start"],c["end"]))
    for pid,p in parents.items():
        covered = bytearray(len(p["text"]))
        for a,b in coverage[pid]:
            if 0<=a<b<=len(covered): covered[a:b]=b"\x01"*(b-a)
        if any(not flag and not char.isspace() for flag,char in zip(covered,p["text"])):
            errors.append("uncovered parent text: "+pid)
    return errors

def estimate(result):
    vector = Binary.from_vector([0.1]*768,BinaryVectorDtype.FLOAT32)
    parent_bytes = sum(len(BSON.encode(p)) for p in result["parents"])
    chunk_bytes = sum(len(BSON.encode(dict(c,embedding=vector))) for c in result["chunks"])
    return {"parent_bytes":parent_bytes,"chunk_bytes_with_vectors":chunk_bytes,"deferred_bytes":sum(len(BSON.encode(p)) for p in result["deferred"])}
