from django.conf import settings
from django.db import models

class Notification(models.Model):
    recipient=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name="notifications")
    organization=models.ForeignKey("organizations.Organization",on_delete=models.CASCADE)
    grant=models.ForeignKey("clientportal.AccessGrant",on_delete=models.CASCADE,null=True,blank=True)
    category=models.CharField(max_length=20,choices=[("payment","Paiements"),("maintenance","Maintenance"),("listing","Annonces"),("subscription","Abonnements"),("account","Compte")])
    event_key=models.CharField(max_length=150)
    title=models.CharField(max_length=150)
    message=models.CharField(max_length=500)
    document_path=models.CharField(max_length=250,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    read_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["recipient","event_key"],name="notification_recipient_event")]
        indexes=[models.Index(fields=["recipient","read_at","-created_at"],name="notification_inbox_idx")]
