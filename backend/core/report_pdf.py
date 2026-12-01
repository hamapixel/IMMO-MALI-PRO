"""Small, dependency-free vector PDF for French-language tabular reports.

All user text is encoded as escaped WinAnsi literals; no PDF actions or markup.
"""
from django.http import HttpResponse
import textwrap

def literal(value):
    raw = str(value).replace("\r", " ").replace("\n", " ").encode("cp1252", errors="replace")
    return b"(" + b"".join(bytes([x]) if 32 <= x < 127 and x not in (40,41,92) else ("\\%03o" % x).encode("ascii") for x in raw) + b")"

def pdf_response(title, period, headers, rows, totals, note, paper, filename):
    width, height = (842,595) if paper=="landscape" else (595,842)
    margin=34
    col=(width-2*margin)/len(headers)
    # Conservative width bound for Helvetica at 8pt; wrap rather than truncate.
    limit=max(8,int((col-12)/8))
    pages=[]
    commands=[]
    y=0
    def text(x,y,value,size=9,bold=False):
        commands.append(f"BT /F{2 if bold else 1} {size} Tf 1 0 0 1 {x:.2f} {y:.2f} Tm ".encode()+literal(value)+b" Tj ET")
    def line(x1,y1,x2,y2):
        commands.append(f"0.78 0.84 0.81 RG {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S".encode())
    def wrap(v,n):
        if isinstance(v,int):
            v=f"{v:,}".replace(","," ")
        return textwrap.wrap(str(v),width=n,replace_whitespace=True,break_long_words=True) or [""]
    def finish():
        text(margin,20,"IMMO MALI PRO - Document de gestion",8)
        text(width-95,20,f"Page {len(pages)+1}",8)
        pages.append(b"\n".join(commands))
    def begin():
        nonlocal commands,y
        commands=[b"0.06 0.22 0.18 rg"]
        y=height-margin
        for part in wrap(title,max(16,int((width-2*margin)/17))):
            text(margin,y,part,15,True); y-=19
        for part in wrap(period,max(16,int((width-2*margin)/9))):
            text(margin,y,part,9);y-=13
        y-=8
    def table_header():
        nonlocal y
        cells=[wrap(h,limit) for h in headers]
        n=max(map(len,cells))
        commands.append(f"0.90 0.95 0.92 rg {margin} {y-n*11-6:.2f} {width-2*margin} {n*11+8} re f 0.06 0.22 0.18 rg".encode())
        for i,parts in enumerate(cells):
            for j,p in enumerate(parts): text(margin+i*col+5,y-j*11-2,p,8,True)
        y-=n*11+10
    begin(); table_header()
    for row in rows:
        cells=[wrap(v,limit) for v in row]
        # Split unusually long rows across pages instead of losing text.
        for offset in range(0,max(map(len,cells)),20):
            parts=[c[offset:offset+20] for c in cells]
            n=max(map(len,parts))
            if y-n*11-8<45:
                finish();begin();table_header()
            for i,cell in enumerate(parts):
                for j,p in enumerate(cell): text(margin+i*col+5,y-j*11,p,8)
            y-=n*11+6
            line(margin,y,width-margin,y);y-=5
    for label,value in [("Totaux de la sélection","")]+[(m["label"],str(m["value"]) + (" FCFA" if m["money"] else "")) for m in totals]+[("Note",note)]:
        for part in wrap(label+(": "+value if value else ""),max(16,int((width-2*margin)/9))):
            if y<45: finish();begin()
            text(margin,y,part,9,True if not value else False);y-=13
    finish()
    objects=[b"<< /Type /Catalog /Pages 2 0 R >>",b"",b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    kids=[]
    for stream in pages:
        page_id=len(objects)+1; stream_id=page_id+1
        kids.append(f"{page_id} 0 R")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {stream_id} 0 R >>".encode())
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode()+stream+b"\nendstream")
    objects[1]=f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(kids)}] >>".encode()
    out=bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets=[0]
    for i,obj in enumerate(objects,1):
        offsets.append(len(out));out.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
    xref=len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]: out.extend(f"{offset:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    response=HttpResponse(bytes(out),content_type="application/pdf")
    response["Content-Disposition"]=f'attachment; filename="{filename}"'
    response["X-Content-Type-Options"]="nosniff"
    return response
