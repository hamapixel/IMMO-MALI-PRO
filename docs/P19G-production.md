# IMMO MALI — Préparation P19G (préproduction, non validée)

## Environnement distinct
Le fichier `compose.production.yaml` est indépendant de `compose.yaml` : aucun montage du code de développement, aucun port publié pour PostgreSQL, Redis ou Django. Gunicorn sert Django, Nginx sert le build Vite et relaie /api/ sur la même origine. Les volumes production sont distincts. Ne pas combiner les deux fichiers ni utiliser `down -v`. Ne jamais déployer depuis une branche non validée.

## SasPay sandbox local
Dans le tableau de bord SasPay en mode bac à sable : Développeur > Clés API, portée Paiement, nom immo-mali sandbox, Générer. Copier la clé de test uniquement dans le fichier local .env (ignoré par Git) :
```
SASPAY_SANDBOX_ENABLED=1
SASPAY_API_KEY=<clé de test fournie par SasPay>
SASPAY_LIVE_ENABLED=0
```
Recréer le backend local avec `docker compose up -d --force-recreate --no-deps --wait backend`. Vérifier Mon abonnement, Mensuel/Annuel, sélection du plan, création de la session puis statut de test. Le sandbox ne modifie jamais un véritable abonnement. Ne pas publier la clé ni l'envoyer par messagerie. Le retour et l'activation du parcours live doivent être testés séparément dans une préproduction autorisée ; le sandbox existant n'en constitue pas une preuve.

## Coolify / VPS
1. Valider les tests P19F et P19G, construire les images de production, vérifier les audits et contrôler les versions/digests d'images avant ouverture.
2. Créer une ressource Docker Compose dédiée dans Coolify, sélectionner compose.production.yaml sur la branche approuvée. Choisir un domaine de préproduction; configurer DNS et HTTPS avant utilisation. Aucun domaine n'est réservé par cette procédure.
3. Assigner le domaine uniquement au service frontend, port 80. Aucun port public pour backend, db, redis, worker, scheduler, backup. Interdire tout accès direct au gateway hors du reverse proxy de confiance. Vérifier que Traefik nettoie X-Forwarded-Proto provenant des clients et transmet https pour une requête TLS. Rediriger HTTP vers HTTPS au niveau ingress. Ne jamais activer DJANGO_TRUST_PROXY sur un serveur directement accessible.
4. Renseigner les variables à partir de .env.production.example dans les secrets Coolify. Générer deux secrets distincts d'au moins 50 caractères pour Django et MFA, les conserver durablement et hors Git. Prévoir SMTP TLS (Brevo ou équivalent), mot de passe PostgreSQL fort, domaine exact. Paiement live et push désactivés jusqu'à validation des paramètres. Ne pas copier des données de test privées en production.
5. Examiner les limites mémoire/CPU, le stockage des volumes et les droits du projet. Un seul scheduler Celery. Le rate limiting Django se fonde sur le pair réseau, donc il faut valider les limites agrégées derrière Nginx et une protection par véritable IP au niveau ingress, sans faire confiance aux en-têtes clients.
6. Vérifier les services Healthy, le HTTPS sans boucle, les cookies Secure, HttpOnly et SameSite, l'authentification et MFA, la séparation des organisations, les rapports et l'installation PWA. Tester le changement de mot de passe, les images et le retour de paiement. Exécuter `python manage.py check --deploy` dans backend et examiner chaque avertissement, notamment HSTS (3600 s initialement, augmenter après validation; pas de preload automatique).
7. Configurer Uptime Kuma sur https://<domaine>/api/v1/health/ready/. Superviser aussi backup, scheduler/worker, SMTP, espace disque et les paiements en rapprochement. Une sauvegarde locale quotidienne n'est pas une sauvegarde hors VPS : exporter les archives chiffrées vers un stockage indépendant, contrôler la rétention et effectuer régulièrement un restore-check isolé. Conserver séparément les secrets nécessaires au déchiffrement MFA.
8. N'activer SASPAY_LIVE_ENABLED=1 qu'après accord sur la politique commerciale, validation réelle des paramètres marchands, des frais, de la devise, du montant, de la réconciliation et du retour sur mobile. Ne jamais confondre clé sandbox et live. Les paiements locatifs restent manuels.

## Vérifications locales de configuration
Avec Docker Compose récent, créer un fichier .env.production privé à partir du modèle et le remplir (valeurs de préproduction, jamais les secrets du serveur dans un dépôt). Valider sans afficher les secrets :
```powershell
docker compose --env-file .env.production -f compose.production.yaml config --quiet
docker compose --env-file .env.production -f compose.production.yaml build
```
Ne pas lancer cette composition comme remplacement du projet de développement. Les tests runtime HTTPS nécessitent un véritable ingress de préproduction. Le fichier de composition et les images doivent être validés avant usage; ce document ne constitue pas une attestation de déploiement.

## Retour arrière
Conserver l'image/commit précédent et une sauvegarde vérifiée avant migration. Revenir à une image compatible avec le schéma courant; ne pas inverser une migration ni restaurer la base active sans plan de restauration et autorisation. Tester le retour arrière en préproduction.


## P19G-A — Vérification locale isolée (Windows)
Depuis la racine du dépôt, lancer d'abord la construction :
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\ops\check_production.ps1 -BuildOnly
```
Puis, lorsque la construction est réussie :
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\ops\check_production.ps1
```
Le script crée le fichier privé .env.p19g.local s'il n'existe pas, avec des secrets propres à l'essai. Il utilise exclusivement le projet Docker immo-mali-p19g-check, des volumes distincts et une composition de surcharge neutralisant les paiements réels, le push et SMTP externe. Aucun port n'est publié. La construction est répétée avec le cache Docker. La vérification contrôle le build, les services, le routage API, la redirection HTTP de Django, le cookie CSRF, le Host, le worker et une restauration isolée. Elle affiche les avertissements de check --deploy sans les masquer : vérifier chacun avant ouverture. Le HTTPS est simulé uniquement au niveau de l'en-tête sur le réseau privé ; le certificat, le nettoyage des en-têtes par Traefik, les connexions et la PWA réelle via HTTPS restent à tester sur le VPS.
Si la mémoire de Docker Desktop est insuffisante, arrêter temporairement les conteneurs de développement non utilisés (sans supprimer les volumes).
Après vérification :
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\ops\check_production.ps1 -Stop
```
Cette commande arrête uniquement le projet d'essai et conserve ses volumes et le fichier .env.p19g.local. Ne jamais réutiliser ces secrets pour la production.
Les réseaux web/jobs/data séparent la passerelle, les tâches et les données ; Coolify peut modifier les attaches réseau, donc vérifier en P19G-C que seul le frontend rejoint le réseau ingress. Les sauvegardes automatiques commencent après la disponibilité de Django (et donc après migration). La rotation locale des logs limite leur croissance, mais ne remplace pas la supervision. Le dump local n'est pas chiffré ; le chiffrement et l'export hors VPS restent une étape distincte.


## P19G-B — Règle commerciale de renouvellement et de changement
- Même formule, y compris mensuel vers annuel ou annuel vers mensuel : conserver les jours restants et ajouter la nouvelle période calendaire après l'échéance.
- Autre formule : contrôler les quotas avant le paiement, payer le nouveau tarif intégralement et activer la nouvelle formule après confirmation serveur. La valeur non consommée des périodes réellement payées est convertie en jours supplémentaires au tarif du nouveau paiement (arrondi au jour supérieur, valeur affichée arrondie au FCFA supérieur). Exemple pédagogique : si 7 500 FCFA restent et que la nouvelle période de 30 jours coûte 30 000 FCFA, elle dure 38 jours après conversion.
- Les périodes payées et leurs montants historiques sont stockés séparément des tarifs du catalogue. Un changement de prix n'augmente pas rétroactivement le crédit. Les attributions administratives sans paiement ne créent pas de crédit; renouveler la même formule conserve néanmoins leurs jours restants.
- Les anciens abonnements payés dont les périodes ne sont pas documentées nécessitent un rapprochement avant une nouvelle commande. Une ancienne demande en cours qui promettait une autre règle de conversion doit être examinée avant activation. Ne pas inventer un montant historique, ne pas supprimer d'écriture, ne pas réessayer un paiement incertain.
- Expiration : accès à la formule gratuite publiée si disponible; aucune suppression de données. Le sandbox ne modifie aucun abonnement réel. Aucun flux d'abonnement ne doit entrer dans la caisse de l'agence.
- Avant de fusionner, appliquer la migration platformops 0005, exécuter tous les tests backend/frontend et le build, puis valider le parcours de confirmation. L'ouverture des paiements réels reste conditionnée à la préproduction et à une vérification réelle SasPay.
