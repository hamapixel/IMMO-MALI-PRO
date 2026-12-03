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

## P19D — Sauvegarde PostgreSQL et vérification de restauration

Le profil Docker `backup` est facultatif. Le dump logique PostgreSQL inclut les données de toutes les organisations, les photos et documents binaires (patrimoine, clients, marketplace, dossiers administratifs, foncier, maintenance), ainsi que les modèles de contrats. Les secrets externes au SGBD (.env, clés Django/MFA, clés Web Push, SMTP, intégrations) ne sont pas inclus. Conserver les secrets de production séparément dans un coffre chiffré, notamment la clé MFA nécessaire pour retrouver les données chiffrées.

### Premier test (PowerShell / Linux)

```powershell
docker compose --profile backup config --quiet
docker compose exec db pg_isready
docker compose --profile backup run --rm backup once
docker compose --profile backup run --rm --no-deps backup list
docker compose --profile backup run --rm --no-deps restore-check restore-check latest
```

La dernière commande vérifie la somme SHA-256, crée une nouvelle instance PostgreSQL/PostGIS éphémère dans un conteneur sans réseau, restaure réellement le dump et consulte plusieurs tables essentielles. Aucun accès à la base active, aucune commande de restauration sur celle-ci. Le conteneur temporaire est supprimé après le test. Contrôler le code de sortie et les compteurs ; un dump lisible ne garantit pas à lui seul une reprise applicative complète.

### Sauvegarde automatique

```powershell
docker compose --profile backup up -d backup
docker compose --profile backup ps
docker compose --profile backup logs --tail 50 backup
```

Un dump est produit au démarrage, puis toutes les 24 heures après réussite. Un échec est journalisé et réessayé après cinq minutes. Un verrou empêche deux sauvegardes simultanées. Les fichiers ne sont publiés qu'après création du dump et contrôle d'intégrité ; la rotation (14 jours par défaut, configurable entre 1 et 365) ne s'effectue qu'après une nouvelle sauvegarde réussie. La santé du service signale l'absence d'une réussite récente (26 heures). Arrêter uniquement ce service avec `docker compose --profile backup stop backup`. Ne pas lancer le service restore-check en permanence.

### Contrôle et export

```powershell
docker compose --profile backup exec backup bash /ops/backup.sh list
```

Remplacer ID par un identifiant affiché ci-dessus :

```powershell
docker compose --profile backup exec backup bash /ops/backup.sh verify ID
docker compose --profile backup run --rm --no-deps restore-check restore-check ID
```

Les archives sont stockées dans le volume Docker backupdata, distinct de pgdata, sous /backups/ID, avec des droits restrictifs. Elles contiennent des données sensibles et ne sont **pas chiffrées par le script**. Ne jamais les copier dans Git, les rendre publiques ou les exposer aux agences. Pour une copie externe, utiliser un emplacement protégé et chiffré hors du VPS ; par exemple, sur Windows, exporter d'abord dans un dossier sur un disque chiffré :

```powershell
$destination = "$HOME\IMMO-MALI-PRO-backups"
New-Item -ItemType Directory -Force -Path $destination
docker compose --profile backup cp backup:/backups/ID "$destination"
```

Le service backup doit être démarré pour cet export. Vérifier SHA-256 après transfert. La destination doit être protégée ; cet exemple ne chiffre pas automatiquement le dossier. Une politique hors serveur chiffrée, un compte de sauvegarde dédié, des alertes opérationnelles et un exercice de reprise complet seront nécessaires avant production. Un volume local ne protège pas d'une panne ou compromission du serveur. Ne jamais utiliser `docker compose down -v` ni `docker volume prune` sans vérifier les volumes concernés.

En cas de sinistre : conserver l'original, vérifier l'archive et restaurer d'abord sur une instance isolée ; vérifier les secrets, la version du code, les accès, les documents et les soldes. La remise en service exige une procédure explicitement autorisée (invalidation des sessions et notifications en attente notamment). Aucun mécanisme de remplacement automatique de la base active n'est fourni.
