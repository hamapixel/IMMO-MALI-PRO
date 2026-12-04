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

## P19E — Sécurité et ressources

Le worker Celery utilise deux processus enfants par défaut (configurable avec `CELERY_WORKER_CONCURRENCY`), précharge une tâche par enfant et recycle ses enfants après 100 tâches ou au-delà de 256000 Kio de RSS après une tâche. Ce seuil n'est pas une limite dure de mémoire. Adapter la concurrence et mesurer la latence des tâches sur le futur VPS. L'arrêt gracieux dispose de 60 secondes ; une interruption de tâche longue reste possible. Le backend, le worker et le scheduler abandonnent les capacités Linux et interdisent l'acquisition de nouveaux privilèges. PostgreSQL et le service de restauration ne sont pas modifiés.

Les limites de connexion conservent leurs seuils précédents, avec un compteur Redis atomique, une fenêtre bornée et sans allocation d'une nouvelle clé d'identité lorsque l'adresse IP est bloquée. Redis indisponible entraîne un refus. L'adresse du pair réseau reste la seule source de confiance : derrière un proxy, plusieurs utilisateurs peuvent partager le compteur d'adresse. Le reverse proxy de production doit appliquer une limitation par client vérifié ; ne jamais faire confiance aux en-têtes X-Forwarded-For envoyés directement par le navigateur. Aucune modification des rôles, MFA ou durées de session.

Validation locale :
```powershell
docker compose --profile backup config --quiet
docker compose up -d --wait backend worker scheduler
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend pytest -q
docker compose exec backend python -m pip check
docker compose exec worker celery -A config inspect stats --timeout=10
docker stats --no-stream
docker compose exec frontend npm test -- --maxWorkers=1
docker compose exec frontend npm run build
docker compose exec frontend npm audit
```

L'audit Python peut être exécuté dans un conteneur jetable, sans installer de dépendance dans l'image applicative (accès réseau requis) :
```powershell
docker compose run --rm --no-deps backend sh -c "python -m venv /tmp/audit && /tmp/audit/bin/pip install pip-audit && /tmp/audit/bin/pip-audit -r requirements.lock.txt --no-deps"
```
Un échec réseau ou de résolution ne signifie pas absence de vulnérabilités. Les résultats doivent être examinés avant toute mise à niveau de versions.

Le tableau de bord filtre les dates par intervalles de timestamps (bornes en heure de Bamako) et compte les locataires distincts en retard, sans modifier les droits de visibilité. Le bénéfice de performance doit être mesuré sur des données représentatives ; aucune promesse de temps de réponse.

Avant publication : configuration production sans DEBUG, secrets distincts et durables, TLS et proxy de confiance, vérification Django de déploiement, audit des images et dépendances, supervision de la file Celery et de l'âge des sauvegardes, stockage chiffré hors serveur et restauration de reprise complète. La configuration Compose locale ne doit pas être exposée publiquement. L'intégration du stockage externe dépend du fournisseur et des identifiants choisis. Ne pas supprimer les volumes de développement.

## P19F-A — Vitrine commerciale

Routes publiques : `/accueil` (présentation), `/tarifs` (offres publiées par le superadministrateur), `/annonces` (marketplace). La racine `/` reste réservée à l'application et à la reprise de session PWA. Les liens `/?inscription=agency`, `/?inscription=owner` et `/?inscription=client` ouvrent le formulaire existant avec le profil correspondant. Les paramètres non reconnus sont ignorés. Le backend reste responsable des permissions et de la validation des comptes. La vitrine ne crée pas de compte automatiquement et n'affiche aucun chiffre client fictif ; son aperçu est illustratif.

Après récupération de la branche (les fichiers index.html et scripts/check-bundle.mjs sont copiés dans l'image) :
```powershell
docker compose up -d --build --no-deps --force-recreate --wait frontend
docker compose exec frontend npm test -- --maxWorkers=1
docker compose exec frontend npm run build
docker compose exec frontend npm audit
```
Ouvrir http://localhost:8040/accueil et contrôler la navigation, les trois liens d'inscription, les thèmes et l'affichage sur téléphone, tablette et PC. Les tests de rendu DOM ne remplacent pas une validation visuelle. Les métadonnées HTML de base sont génériques ; l'indexation par route et les URL canoniques dépendront du domaine de production. Aucun changement de dépendance ni de schéma de base.

Le déploiement de production (P19F-B) fera l'objet d'une validation distincte : serveur applicatif de production, frontend statique et proxy API même origine, paramètres HTTPS, secrets, sauvegarde hors serveur chiffrée, vérifications de sécurité et supervision. Ne pas utiliser le compose de développement comme configuration Internet publique.

## P19F — Identité professionnelle et abonnement SasPay réel (préparation)

Le profil permet au fondateur de personnaliser le slogan, le logo et la bannière. Les fichiers JPEG/PNG sont limités à 2 Mio, décodés et réencodés côté serveur, stockés dans PostgreSQL et servis aux seuls membres autorisés. La personnalisation n'altère pas le nom légal, les permissions ou la validation du dossier administratif. Le mot de passe actuel et une nouvelle confirmation sont obligatoires pour changer le mot de passe ; les autres sessions deviennent invalides et les appareils push sont révoqués. Le dossier administratif conserve ses protections, notamment l'interdiction de modification après soumission/validation.

### SasPay : activation réelle désactivée par défaut

Le sandbox existant ne crée jamais d'abonnement réel. Le parcours réel dispose d'un modèle séparé et exige `DJANGO_DEBUG=0`, `SASPAY_LIVE_ENABLED=1`, une clé payin live secrète dans `SASPAY_LIVE_KEY`, l'identifiant marchand UUID dans `SASPAY_MERCHANT_ID` et une origine HTTPS publique dans `SASPAY_PUBLIC_ORIGIN`. Configurer ces variables dans le gestionnaire de secrets de production uniquement après validation. Ne jamais employer une clé test sur l'API live, ni coller la clé dans GitHub ou une conversation.

Le prix est déterminé par le catalogue du serveur. Une seule demande réelle non résolue par organisation ; pas de nouvelle création automatique après un résultat ambigu. L'URL de retour documentée par SasPay déclenche une vérification de la transaction ; la tâche périodique vérifie les paiements en attente même si le navigateur est fermé. Vérification stricte de l'identifiant de session, marchand, devise, montant, métadonnées, identifiant de transaction et statut PAID. L'activation et la conservation de l'identifiant de transaction sont atomiques. Une modification concurrente de l'abonnement, un résultat ambigu ou une incohérence reste à rapprocher par BTDIGIT ; ne jamais forcer un abonnement à partir d'une simple capture de paiement.

**Règle commerciale proposée à valider avant activation réelle** : le renouvellement du même plan prolonge sa date de fin ; un changement de plan prend effet immédiatement, conserve les jours restants d'un plan payant actif et y ajoute la durée achetée. Aucun prorata monétaire n'est calculé. Le prix du catalogue est envoyé avec une demande de frais déduits ; vérifier le réglage marchand SasPay (le prestataire peut ignorer la surcharge par session). Un abonnement futur déjà programmé nécessite un rapprochement administratif. Les loyers et ventes continuent d'être encaissés au bureau.

Documentation prestataire : https://docs.saspay.me/api-reference/payments/checkout-create et https://docs.saspay.me/api-reference/payments/checkout-get. Le retour automatique est prévu en cas de succès ; en cas d'échec/annulation, le prestataire peut ne pas rediriger. Une référence locale de paiement permet aussi de reprendre la vérification après retour manuel dans le navigateur. Le rapprochement périodique (Celery beat/worker) doit être opérationnel en production. Vérifier la correspondance exacte des réponses réelles, des frais, la redirection mobile money et la reprise de session sur un environnement de préproduction avant d'autoriser de vrais encaissements. Les tests automatisés utilisent un prestataire simulé.

### Vérification locale

Sauvegarder avant les deux migrations additives. Reconstruire les services et exécuter `migrate`, `check`, `makemigrations --check --dry-run`, `pytest -q`, les tests frontend et le build. Ne pas activer le live en local.
