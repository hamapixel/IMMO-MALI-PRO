"""Read-only exports. XLSX cells containing user input are always inline strings."""
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from xml.sax.saxutils import escape
import re
from django.http import HttpResponse
from django.utils import timezone
from django.utils.html import format_html, format_html_join
from .models import METHODS

def safe_text(value):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]","",str(value))

def row_values(row):
    return [timezone.localtime(row["event_at"]).strftime("%d/%m/%Y %H:%M"),row["branch"],dict(METHODS)[row["method"]],
            row["label"]+(" — Correction" if row["correction"] else ""),row["property"],row["reference"],
            row["amount"],row["actor"],row["note"]]

HEAD=["Date","Agence","Compte","Nature","Bien","Référence","Montant signé (FCFA)","Agent","Observation"]

def excel_report(org,a,b,rows):
    table=[[org],["Journal financier — "+str(a)+" au "+str(b)],HEAD]+[row_values(r) for r in rows]+[["Total net","","","","","",sum(r["amount"] for r in rows)]]
    return excel_table(table,f"journal-{a}-{b}.xlsx")

def excel_table(table,filename):
    buf=BytesIO()
    def cell(value,i,n):
        address=chr(65+i)+str(n)
        if isinstance(value,int): return f'<c r="{address}"><v>{value}</v></c>'
        return f'<c r="{address}" t="inlineStr"><is><t xml:space="preserve">{escape(safe_text(value))}</t></is></c>'
    body="".join(f'<row r="{n}">'+ "".join(cell(v,i,n) for i,v in enumerate(row))+"</row>" for n,row in enumerate(table,1))
    with ZipFile(buf,"w",ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        z.writestr("_rels/.rels",'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Journal" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml",'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cols>'+''.join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i,w in enumerate([24,25,20,30,24,42,24,24,50],1))+'</cols><sheetData>'+body+'</sheetData></worksheet>')
    response=HttpResponse(buf.getvalue(),content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"]=f'attachment; filename="{filename}"'
    response["X-Content-Type-Options"]="nosniff"
    return response

def print_report(org,a,b,rows,paper):
    headers=format_html_join("","<th>{}</th>",((h,) for h in HEAD))
    cells=[]
    for r in rows:
        values=row_values(r);values[6]=f"{values[6]:,}".replace(","," ")
        cells.append(format_html("<tr>{}</tr>",format_html_join("","<td>{}</td>",((v,) for v in values))))
    content=format_html_join("","{}",((c,) for c in cells))
    html=format_html("""<!doctype html><html lang="fr"><meta charset="utf-8"><title>Journal financier</title><style>@page{{size:A4 {};margin:10mm}}*{{box-sizing:border-box}}body{{font:11px system-ui,sans-serif;color:#16332d;margin:20px auto;max-width:1100px}}h1{{font-size:21px;border-bottom:2px solid #103d35;padding-bottom:10px}}table{{border-collapse:collapse;width:100%;table-layout:fixed}}th,td{{border:1px solid #ccd7d0;padding:5px;text-align:left;overflow-wrap:anywhere}}th{{background:#e8f2ec}}thead{{display:table-header-group}}tr{{break-inside:avoid}}@media print{{body{{margin:0;max-width:none}}.screen{{display:none}}}}</style><body><p class="screen">Ctrl+P pour imprimer ou enregistrer en PDF.</p><h1>{} — Journal financier</h1><p>Période : {} au {} · {} écriture(s)</p><p>Les fonds détenus, les transferts et les corrections ne constituent pas nécessairement des revenus de l’agence.</p><table><thead><tr>{}</tr></thead><tbody>{}</tbody></table><h2>Total net des écritures : {} FCFA</h2><p>Signature / cachet : ________________________</p></body></html>""",
    paper,org,a.strftime("%d/%m/%Y"),b.strftime("%d/%m/%Y"),len(rows),headers,content,f"{sum(r['amount'] for r in rows):,}".replace(","," "))
    response=HttpResponse(html,content_type="text/html; charset=utf-8")
    response["Content-Security-Policy"]="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    response["X-Content-Type-Options"]="nosniff"
    return response

def print_day(org,d):
    labels=[("Agence",d["branch"]),("Journée",d["day"]),("Ouverte par",d["opened_by"]),("Clôturée par",d["closed_by"]),
            ("Date de clôture",timezone.localtime(d["closed_at"]).strftime("%d/%m/%Y %H:%M")),
            ("Solde théorique à l'ouverture",d["opening_expected"]),("Espèces comptées à l'ouverture",d["opening_count"]),
            ("Écart à l'ouverture",d["opening_difference"]),("Motif d'ouverture",d["opening_reason"] or "—"),
            ("Solde théorique à la clôture",d["expected"]),("Espèces comptées à la clôture",d["closing_count"]),
            ("Écart à la clôture",d["closing_difference"]),("Motif de clôture",d["closing_reason"] or "—")]
    cells=format_html_join("","<tr><th>{}</th><td>{}</td></tr>",((k,f"{v:,}".replace(","," ")+" FCFA" if isinstance(v,int) else v) for k,v in labels))
    html=format_html("""<!doctype html><html lang="fr"><meta charset="utf-8"><title>Clôture de caisse</title><style>@page{{size:A4 portrait;margin:15mm}}body{{font:14px system-ui,sans-serif;color:#16332d;max-width:700px;margin:20px auto}}h1{{border-bottom:2px solid #103d35;padding-bottom:10px}}table{{width:100%;border-collapse:collapse}}th,td{{padding:10px;border-bottom:1px solid #ccd7d0;text-align:left;overflow-wrap:anywhere}}th{{width:50%;font-weight:500}}@media print{{body{{margin:0}}.screen{{display:none}}}}</style><body><p class="screen">Ctrl+P pour imprimer ou enregistrer en PDF.</p><h1>{} — Clôture de caisse espèces</h1><p>Rapport de rapprochement. Les écarts constatés n’ajustent pas automatiquement le journal.</p><table>{}</table><p>Signature du responsable : _____________________</p></body></html>""",org,cells)
    r=HttpResponse(html,content_type="text/html; charset=utf-8")
    r["Content-Security-Policy"]="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    r["X-Content-Type-Options"]="nosniff"
    return r
