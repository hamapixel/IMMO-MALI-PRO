# IMMO MALI PRO

Plateforme immobilière SaaS BTDIGIT, adaptée au Mali.

## P01 — Démarrage local (Windows PowerShell / Docker Desktop)

Docker Desktop doit être démarré. Depuis la racine :
```powershell
Copy-Item .env.example .env
docker compose config --quiet
docker compose up -d --build
docker compose ps
```
Ouvrir http://localhost:8040. Seul le frontend est publié sur localhost ; /api est proxifié vers Django. PostgreSQL et Redis restent internes. La P00 est préservée dans prototype/index.html (ouvrir séparément).

## Validation
```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend pytest -q
docker compose exec frontend npm test
docker compose exec frontend npm run build
Invoke-RestMethod http://localhost:8040/api/v1/health/ready/
docker compose logs --tail 80 backend worker frontend
```
Arrêt : docker compose down (ne pas ajouter -v sauf volonté de supprimer les données locales).

## Périmètre
Django/DRF, React/TypeScript/Tailwind, PostgreSQL avec image PostGIS, Redis/Celery, modèle utilisateur personnalisé, healthchecks et CI. L'image PostGIS prépare la phase foncière ; les champs géographiques restent à implémenter. P02 : authentification/MFA ; P03 : organisations/RBAC ; P04 : PWA et intégration du design validé. Aucune authentification ou transaction métier réelle en P01.

Dépendances bornées par versions compatibles ; les lockfiles exacts et le contrôle de vulnérabilités doivent être établis avant validation du socle et production. Environnement uniquement local : serveur Django de développement, secrets de démonstration, aucun déploiement public. Ne jamais versionner .env.
