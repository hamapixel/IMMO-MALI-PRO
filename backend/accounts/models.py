from django.contrib.auth.models import AbstractUser

class User(AbstractUser):
    """Custom identity root; phone/email login and MFA belong to P02."""
