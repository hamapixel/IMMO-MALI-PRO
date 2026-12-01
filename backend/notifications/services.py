from clientportal.models import AccessGrant
from .models import Notification

def emit(org,recipient_id,key,category,title,message,grant=None,document=""):
    if not recipient_id: return
    Notification.objects.get_or_create(recipient_id=recipient_id,event_key=key,defaults={"organization":org,"grant":grant,"category":category,"title":title,"message":message,"document_path":document})

def owner_notice(org,key,category,title,message):
    emit(org,org.founder_id,key,category,title,message)

def rent_notice(operation,reversed=False):
    lease=operation.lease
    if operation.kind not in ("rent","deposit","advance"): return
    org=lease.organization
    grant=AccessGrant.objects.filter(client=lease.tenant,client__active=True,state="active",user__is_active=True).first()
    if not grant: return
    amount=f"{operation.amount:,}".replace(","," ")+" FCFA"
    title="Règlement corrigé" if reversed else "Règlement enregistré"
    message=f"{operation.get_kind_display()} : {amount}. "+("Votre agence a annulé cette opération." if reversed else "Votre agence a enregistré votre règlement. Le justificatif est disponible.")
    emit(org,grant.user_id,f"rent:{operation.pk}:{'void' if reversed else 'created'}","payment",title,message,grant,f"/api/v1/client-portal/{grant.pk}/tenant/documents/rent/{operation.pk}/")
