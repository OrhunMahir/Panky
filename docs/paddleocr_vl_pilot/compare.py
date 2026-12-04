"""Does the labelled value appear in an OCR text? Loose match: case, spaces, dots, dashes, apostrophes ignored;
amounts also tried as 1'234.50 / 1234,50 / 1 234.50; dates also as DD.MM.YYYY / DD/MM/YYYY / DD.MM.YY."""
import csv, json, re, sys
FIELDS = ["number", "iban", "uid", "total", "subtotal", "reference", "issued_on", "due_on"]
def norm(s): return re.sub(r"[\s.\-'’/,:]", "", s or "").lower()
def variants(field, v):
    if v is None: return []
    if field in ("total", "subtotal"):
        s = f"{float(v):.2f}"; return [s, s.replace(".", ","), s.rstrip("0").rstrip(".")]
    if field in ("issued_on", "due_on"):
        y, m, d = v.split("-"); return [f"{d}{m}{y}", f"{d}{m}{y[2:]}", f"{y}{m}{d}"]
    return [v]
def get(e, f):
    return {"iban": (e.get("payment") or {}).get("iban"), "reference": (e.get("payment") or {}).get("reference"),
            "uid": (e.get("issuer") or {}).get("uid")}.get(f, e.get(f))
def found(text, field, v):
    t = norm(text)
    return any(norm(x) in t for x in variants(field, v) if norm(x))
if __name__ == "__main__":
    lab = {r["id"]: json.loads(r["extraction"]) for r in csv.DictReader(open(sys.argv[1]))}
    A = json.load(open(sys.argv[2])); B = json.load(open(sys.argv[3]))
    ids = [i for i in A if i in B]
    from collections import Counter
    tab = {f: Counter() for f in FIELDS}; rows = []
    for i in ids:
        for f in FIELDS:
            v = get(lab[i], f)
            if v is None: continue
            a = found(A[i] if isinstance(A[i], str) else A[i]["first"] + A[i]["view"], f, v)
            b = found(B[i] if isinstance(B[i], str) else B[i]["first"] + B[i]["view"], f, v)
            k = {(1,1):"both",(1,0):"base_only",(0,1):"vl_only",(0,0):"neither"}[(a,b)]
            tab[f][k] += 1; rows.append((i, f, k))
    print(f"{'field':10} both base_only vl_only neither")
    tot = Counter()
    for f in FIELDS:
        c = tab[f]; tot += c; print(f"{f:10} {c['both']:4} {c['base_only']:9} {c['vl_only']:7} {c['neither']:7}")
    print(f"{'ALL':10} {tot['both']:4} {tot['base_only']:9} {tot['vl_only']:7} {tot['neither']:7}")
    json.dump(rows, open(sys.argv[4], "w")) if len(sys.argv) > 4 else None
