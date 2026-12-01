from cashbook.exports import excel_table
from payouts.exports import html_response
from .models import Parcel

def inventory_report(org,rows,mode,paper):
    headers=["Référence","Parcelle","Agence","Lotissement / série","Ville","Surface (m²)","Prix affiché (FCFA)","Statut","Vendeur"]
    data=[[r["code"],r["name"],r["branch"]," / ".join(filter(None,[r["development"],r["series"]])),r["city"],r["area_m2"],r["price_xof"],dict(Parcel._meta.get_field("status").choices)[r["status"]],r["seller"]] for r in rows]
    if mode=="xlsx": return excel_table([[org+" — Inventaire foncier"],headers]+data,"inventaire-foncier.xlsx")
    return html_response(org+" — Inventaire foncier",f"{len(rows)} parcelle(s) / lot(s)",headers,data,"Prix affichés indicatifs, ni ventes réalisées ni sommes encaissées. Les références ne certifient pas les droits de propriété.",paper)

def reservation_report(org,r):
    data=[["Référence",r["reference"]],["Parcelle",r["code"]+" — "+r["parcel"]],["Agence",r["branch"]],["Acheteur",r["buyer"]],["Prix indicatif réservé",f'{r["price_xof"]:,}'.replace(","," ")+" FCFA"],["Date limite",str(r["expires_on"])],["Statut",("Date dépassée — à libérer" if r["overdue"] else {"active":"Active","expired":"Expirée","released":"Libérée","converted":"Convertie en vente"}[r["state"]])],["Observation",r["note"] or "—"]]
    if r["closed_reason"]: data.append(["Motif de clôture",r["closed_reason"]])
    return html_response(org+" — Fiche de réservation", "Réservation interne non financière",["Information","Valeur"],data,"Ce document ne constitue ni un reçu de paiement, ni une vente, ni un titre de propriété.","portrait")
