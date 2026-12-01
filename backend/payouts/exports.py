from django.http import HttpResponse
from django.utils.html import format_html,format_html_join
from django.utils import timezone
from cashbook.exports import excel_table
from cashbook.models import METHODS

def html_response(title,subtitle,headers,rows,footer,paper):
    heads=format_html_join("","<th>{}</th>",((h,) for h in headers))
    cells=format_html_join("","<tr>{}</tr>",((format_html_join("","<td>{}</td>",((v,) for v in row)),) for row in rows))
    body=format_html("""<!doctype html><html lang="fr"><meta charset="utf-8"><title>{}</title><style>@page{{size:A4 {};margin:12mm}}body{{font:12px system-ui,sans-serif;color:#103d35;max-width:1100px;margin:20px auto}}h1{{font-size:22px;border-bottom:2px solid #103d35;padding-bottom:12px}}table{{border-collapse:collapse;width:100%;table-layout:fixed}}th,td{{padding:7px;border:1px solid #ccd7d0;text-align:left;overflow-wrap:anywhere}}th{{background:#e4f3ec}}thead{{display:table-header-group}}tr{{break-inside:avoid}}@media print{{body{{margin:0}}.screen{{display:none}}}}</style><body><p class="screen">Ctrl+P pour imprimer ou enregistrer en PDF.</p><h1>{}</h1><p>{}</p><table><thead><tr>{}</tr></thead><tbody>{}</tbody></table><p>{}</p><p>Signature / cachet : __________________________</p></body></html>""",title,paper,title,subtitle,heads,cells,footer)
    r=HttpResponse(body,content_type="text/html; charset=utf-8")
    r["Content-Security-Policy"]="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    r["X-Content-Type-Options"]="nosniff"
    return r

def statement_report(org,branch,landlord,a,b,rows,mode,paper,opening,closing):
    headers=["Date","Nature / détail","Référence","Loyers (F)","Commission (F)","Dépenses (F)","Reversé (F)","Net (F)"]
    data=[[timezone.localtime(r["event_at"]).strftime("%d/%m/%Y"),r["label"]+" · "+r["detail"],r["reference"],r["gross"],r["commission"],r["charges"],r["paid"],r["net"]] for r in rows]
    totals=["Total période","",""]+[sum(r[k] for r in rows) for k in ("gross","commission","charges","paid","net")]
    title=org+" — Relevé bailleur"
    subtitle=f"{landlord} · {branch} · {a:%d/%m/%Y} au {b:%d/%m/%Y}"
    balance_rows=[["Solde avant période","","","","","","",opening],["Solde fin de période","","","","","","",closing]]
    if mode=="xlsx": return excel_table([[title],[subtitle],headers]+data+[totals]+balance_rows,f"releve-bailleur-{a}-{b}.xlsx")
    return html_response(title,subtitle,headers,data+[totals]+balance_rows,"Solde net hors demandes en attente. Montants en FCFA.",paper)

def payout_receipt(org,p,landlord):
    rows=[["Référence",str(p.reference)],["Agence",p.branch.name],["Bailleur",landlord],["Montant",f"{p.amount:,}".replace(","," ")+" FCFA"],["Mode",dict(METHODS)[p.method]],["Date de reversement",timezone.localtime(p.paid_at).strftime("%d/%m/%Y %H:%M")],["Motif",p.note],["Référence externe",p.external_reference or "—"],["Statut",p.get_state_display()]]
    if p.state=="void": rows.append(["Motif de correction",p.decision_reason])
    return html_response(org+" — Justificatif de reversement","ANNULÉ — ne constitue pas un paiement valide" if p.state=="void" else "Reversement déclaré effectué par l’agence",["Information","Valeur"],rows,"Enregistrement manuel : aucun transfert bancaire ou mobile automatique.","portrait")
