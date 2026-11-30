# IMMO MALI PRO

Plateforme immobilière SaaS BTDIGIT, adaptée au Mali.

## P01 — Démarrage local (Windows PowerShell / Docker Desktop)

Docker Desktop doit être démarré. Depuis la racine :
```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose config --quiet
docker compose up -d --build
docker compose ps
```
Ouvrir http://localhost:8040. Seul le frontend est publié sur localhost ; /api est proxifié vers Django. PostgreSQL et Redis restent internes. La P00 est préservée dans prototype/index.html (ouvrir séparément).

## Validation
```powershell
docker compose exec backend python -m pip check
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

Dépendances Python verrouillées dans backend/requirements.lock.txt et JavaScript dans frontend/package-lock.json. Docker installe le lock Python et exécute npm ci lors de la construction de l’image frontend uniquement. Les répertoires frontend/src et frontend/public restent montés pour le développement ; les dépendances et fichiers de configuration proviennent de l’image. Après une modification des dépendances ou de la configuration, reconstruire le frontend avec `docker compose up -d --build --no-deps --force-recreate --wait frontend`. L’ancien volume frontend_modules n’est plus utilisé ; il n’est pas nécessaire de le supprimer. Ne pas supprimer pgdata. Pour une mise à jour volontaire, régénérer les lockfiles dans les répertoires du projet (ou dans un conteneur temporaire avec le répertoire concerné monté), examiner leur diff, reconstruire les images et relancer tous les tests. Les images de base restent sur des tags de version ; les digests d'images, vérifications de vulnérabilités et durcissement sont à traiter avant la production. Environnement uniquement local : serveur Django de développement, secrets de démonstration, aucun déploiement public. Ne jamais versionner .env.
