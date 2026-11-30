# P04 — Design premium et fondations PWA
## Interface
Sidebar réductible sur ordinateur, menu latéral sur téléphone, header fixe, menu actif, thème clair/sombre mémorisé sur l'appareil, profil en lecture seule, recherche et pagination locale (8 éléments par page) pour rôles, personnel, invitations et audit. Le formulaire d'invitation est déplacé vers une rubrique dédiée pour les membres existants. Les droits et mutations P03 sont conservés. Les confirmations utilisent un dialogue. Les indicateurs affichent uniquement des données réelles disponibles à ce stade. Superadmin dispose du shell commun ; ses fonctionnalités propres arrivent en P05.
## PWA
Manifest, icônes PNG 192/512, affichage standalone, bouton visible avant authentification et dans le header. Installation native si beforeinstallprompt disponible, instructions sinon. Les navigateurs ne garantissent pas tous l'installation automatique. HTTPS requis sur téléphone et en production ; localhost est un contexte sécurisé sur le PC. Le port Docker est limité à localhost ; pour tester un téléphone physique, utiliser un environnement HTTPS de test approprié.
## Hors connexion
Service worker : cache exclusivement les ressources publiques explicitement listées (logo, icônes, manifeste, page de secours). Navigation réseau d'abord puis page de secours si échec. Aucune réponse API, page authentifiée, document privé, secret MFA ni session n'est persistée dans Cache Storage. L'interface connectée est démontée sur perte réseau signalée par le navigateur et la session doit être relue au retour. Ne pas confondre navigateur en ligne et disponibilité serveur ; le centre de connexion vérifie l'API readiness. IndexedDB conserve uniquement une date de dernier contact serveur, non une donnée métier. Le thème est enregistré dans localStorage. Pas de file d'opérations ou d'authentification hors ligne dans cette phase, ni consultation de dossiers hors ligne après rechargement. Les opérations provisoires, le stockage privé, la résolution des conflits et la synchronisation réelle restent à développer avec les modules et P19. Les codes de secours MFA affichés une fois doivent être conservés avant une interruption.
## Validation
docker compose up -d --build --wait
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend pytest -q
docker compose exec frontend npm test
docker compose exec frontend npm run build
Tester à 360/390/768/1440 px, sidebar, thème, navigation clavier, recherche, pagination, confirmations, affichage superadmin et organisation, installation Chrome/Edge sur localhost, mode hors ligne via DevTools après activation du service worker. En cas de worker obsolète, vérifier le panneau Application et recharger après mise à jour. Vérifier le cache et l'absence de réponses API. Tests sur navigateur réel nécessaires avant validation.
