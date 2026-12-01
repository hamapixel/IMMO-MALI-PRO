from cashbook.exports import excel_table
from payouts.exports import html_response
from django.utils import timezone
from cashbook.models import METHODS

def money(n): return f"{n:,}".replace(","," ")+" FCFA"
def contract_report(s,d):
    rows=[["Référence",d["reference"]],["Bien",d["asset"]],["Référence du bien",d["asset_reference"]],["Acheteur",d["buyer"]+" · "+s.snapshot["buyer_reference"]],["Vendeur",d["seller"]+" · "+s.snapshot["seller_reference"]],["Autorisation",s.authorization_reference or "—"],["Prix contractuel",money(s.price_xof)],["Commission prévue",money(d["commission_expected"])],["Conditions particulières",s.terms or "—"],["État",s.get_state_display()]]
    rows.extend([["Échéance "+str(i["number"])+" — "+str(i["due_on"]),money(i["amount"])] for i in d["installments"]])
    return html_response(s.snapshot["organization"]+" — Convention de vente","ANNULÉE" if s.state=="cancelled" else "Convention interne à faire signer et vérifier",["Information","Valeur"],rows,"Signatures acheteur et vendeur requises. Ce document ne constitue pas un titre de propriété ni une preuve de transfert légal.","portrait")
def receipt_report(s,o,paper):
    rows=[["Référence",str(o.reference)],["Vente",str(s.reference)],["Bien",s.snapshot["asset"]],["Acheteur",s.snapshot["buyer"]],["Vendeur",s.snapshot["seller"]],["Nature",o.get_kind_display()],["Montant",money(o.amount)],["Compte",dict(METHODS)[o.method]],["Date",timezone.localtime(o.created_at).strftime("%d/%m/%Y %H:%M")],["Référence externe",o.external_reference or "—"],["Observation",o.note or "—"]]
    if o.voided_at: rows.append(["Correction",o.void_reason])
    r=html_response(s.snapshot["organization"]+" — Justificatif de vente","ANNULÉ — opération corrigée" if o.voided_at else "Opération déclarée effectuée",["Information","Valeur"],rows,"Aucun transfert électronique automatique. Ne constitue pas un titre de propriété.","portrait")
    if paper=="a5": r.content=r.content.replace(b"size:A4 portrait",b"size:A5 portrait")
    return r
def sales_report(org,rows,mode,paper):
    headers=["Référence","Bien","Acheteur","Vendeur","État","Prix (F)","Encaissé (F)","Reste (F)","Commission (F)","Reversé (F)","Solde vendeur (F)"]
    data=[[r["reference"],r["asset"],r["buyer"],r["seller"],{"active":"Sous contrat","completed":"Clôturée","cancelled":"Annulée"}[r["state"]],r["price_xof"],r["paid"],r["remaining"] if r["state"]!="cancelled" else 0,r["commission"],r["remitted"],r["seller_remaining"]] for r in rows]
    if mode=="xlsx": return excel_table([[org+" — Registre des ventes"],headers]+data,"ventes.xlsx")
    return html_response(org+" — Registre des ventes",f"{len(rows)} vente(s)",headers,data,"Prix contractuels distincts des encaissements. Les ventes annulées restent dans l’historique.",paper)
