# P03 — Organisations et RBAC
## Modèle
Organisation identifiée par UUID et fondateur unique. Un compte peut appartenir à plusieurs organisations par Membership. Chaque rôle appartient à une organisation et contient des permissions du catalogue commun. Plusieurs rôles cumulables. Le fondateur conserve les droits d'administration de son organisation, sans recruter. L'administration RBAC n'est pas délégable aux employés à ce stade.
## Migration
Les comptes professionnels agence/propriétaire existants (hors superadmin) sont provisionnés avec leurs rôles de base et leur membership. Les nouvelles inscriptions professionnelles provisionnent leur organisation dans la transaction de création du compte. Les clients existants ne sont pas rattachés automatiquement à des dossiers. Aucune donnée d'authentification/MFA modifiée.
## Invitation
Le fondateur choisit l'e-mail et un ou plusieurs rôles. L'application affiche un secret à transmettre en privé au destinataire, valable 24 heures, dont seul le SHA-256 est stocké. Le destinataire se connecte à son propre compte, dont l'e-mail doit correspondre, puis saisit le secret. Le jeton est consommé dans une transaction. Une nouvelle connexion avec MFA est nécessaire avant l'accès professionnel. Tous les membres actifs professionnels, même agents, sont soumis au MFA. Les invitations peuvent être révoquées. Ne jamais publier le code ni l'envoyer à un tiers non autorisé. Envoi automatique et vérification des contacts restent à finaliser.
## Contrôle serveur
API sous /api/v1/organizations/. La permission globale IsFullyAuthenticated protège chaque route. Résolution du membership actif depuis utilisateur + UUID, non depuis un simple identifiant fourni par le client. Les mutations d'administration sérialisées par verrou organisation. Les requêtes de rôles et membres sont restreintes à l'organisation. Un superadmin ne dispose d'aucun accès implicite aux données privées. Un employé suspendu ne peut plus accéder à l'organisation en ligne, mais garde ses autres comptes/dossiers. Les changements de permissions sont évalués à chaque nouvelle requête. Les audits ne disposent d'aucune API de modification ou suppression.
Les futurs modules métier doivent utiliser OrganizationPermission avec IsFullyAuthenticated, filtrer les querysets par request.organization, vérifier les objets et rattacher les écritures côté serveur. Pour les transactions sensibles, revalider les droits sous verrou au moment de l'écriture. Les affectations par bien restent à développer en P06, car aucun modèle Property n'existe encore. Aucun cloisonnement des futures tables métier n'est garanti par ce seul module. RLS à étudier.
## Interface
Espace connecté responsive avec sélection d'organisation, onglets personnel/rôles/invitations/audit pour le fondateur. Les salariés ne voient pas les menus d'administration. Le client peut accepter une invitation. Superadmin conserve son écran P02 jusqu'à P05.
## Validation
docker compose up -d --build --wait
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend pytest -q
docker compose exec frontend npm test
docker compose exec frontend npm run build
Tester en local une agence seule, création d'un rôle, invitation d'un compte client de test, MFA, attribution multiple, suspension et deuxième agence. Vérification métier par bien, profil professionnel complet, vérification administrative, messagerie réelle, sessions par appareil, PWA/offline et sécurité production restent à développer.
