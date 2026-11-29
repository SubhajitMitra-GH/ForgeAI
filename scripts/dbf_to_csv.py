import csv, struct, sys
src, dst = sys.argv[1], sys.argv[2]
with open(src, "rb") as f:
    hdr = f.read(32)
    nrec, hlen, rlen = struct.unpack("<IHH", hdr[4:12])
    fields = []
    while True:
        d = f.read(32)
        if d[0] == 0x0D: break
        name = d[:11].split(b"\x00")[0].decode("latin-1")
        fields.append((name, d[11:12].decode(), d[16]))
    f.seek(hlen)
    with open(dst, "w", newline="", encoding="utf-8") as out:
        w = csv.writer(out); w.writerow([n for n, _, _ in fields])
        for _ in range(nrec):
            rec = f.read(rlen)
            if not rec or rec[0:1] == b"*": continue
            pos, row = 1, []
            for _, _, ln in fields:
                row.append(rec[pos:pos+ln].decode("latin-1").strip()); pos += ln
            w.writerow(row)
print(nrec, "records,", len(fields), "fields")
