# P02 — Authentification
Première implémentation : inscription client/agence/propriétaire, connexion téléphone (+223 normalisé) ou e-mail, username superuser local, sessions Django, CSRF, MFA obligatoire pour professionnels et administrateurs, TOTP et QR local, protection contre réutilisation du compteur, 8 codes de secours hachés et à usage unique, limite Redis par compte/IP, récupération du mot de passe par e-mail via Celery. Les comptes ne sont authentifiés qu'après le second facteur requis.
## Local
docker compose up -d --build --wait
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend pytest -q
docker compose exec frontend npm test
docker compose exec frontend npm run build
Superadmin : docker compose exec backend python manage.py createsuperuser (mot de passe choisi localement). Utiliser son e-mail ou username.
## Limites et prérequis
- L'inscription ne crée pas encore d'organisation, ni de dossier client. P03 gère les rôles/permissions/affectations. Aucun accès à des données métier. Comptable et recouvreur seront imposés MFA par leurs futures permissions.
- Le téléphone et l'e-mail déclarés ne sont pas encore vérifiés à l'inscription ; ne jamais rattacher un dossier ou publier une annonce sur cette seule base. Vérification de contact, invitation employé, vérification professionnelle et récupération MFA assistée à développer avant production. L'enrôlement initial MFA est après mot de passe ; il faudra sécuriser ce premier enrôlement par une procédure d'activation vérifiée.
- Client sans e-mail : pas de réinitialisation autonome ; canal de récupération vérifié à définir. Pas encore de gestion multi-appareils ni MFA volontaire des clients.
- En développement, le lien de réinitialisation est écrit dans les logs Celery (docker compose logs --tail 80 worker). Ne pas partager les logs contenant un lien. SMTP réel et adresse expéditeur vérifiée obligatoires en production.
- MFA_MASTER_KEY doit être stable, distinct de DJANGO_SECRET_KEY en production et sauvegardé de manière sécurisée ; la rotation nécessite une procédure de réenrôlement. Le secret est dérivé de cette clé et d'une graine aléatoire par utilisateur ; pas de secret TOTP brut stocké.
- Le QR est généré localement, aucun service tiers. Cookies sécurisés en production ; le proxy doit préserver l'origine et appliquer ses propres limites. Vite n'est pas le serveur de production.
- Marketplace et PWA restent à leurs phases prévues. Le prototype P00 est inchangé.
- Les tests doivent être exécutés localement et en CI avant fusion ; audit de sécurité, dépendances et configuration de production encore à faire.
