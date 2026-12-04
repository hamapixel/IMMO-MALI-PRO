# P19G-B — SasPay : validation progressive

## Étape 1 : accès sandbox en lecture seule
Dans le tableau de bord SasPay, activer le bac à sable et créer une clé de portée Paiement. Dans le .env local (jamais dans Git), définir SASPAY_API_KEY avec cette clé sk_test_. Laisser SASPAY_SANDBOX_ENABLED=0, SASPAY_SANDBOX_CHECKOUT_CONFIRMED=0 et SASPAY_LIVE_ENABLED=0. Ne transmettre la clé à personne.

Recréer le backend : docker compose up -d --build --force-recreate --no-deps --wait backend
Exécuter : docker compose exec backend python manage.py check_saspay_sandbox

Le diagnostic utilise exclusivement GET https://sandbox-api.saspay.me/api/v1/checkout-sessions/ ; aucune création, aucun paiement, aucun secret ou contenu de session affiché. Un GET réussi ne valide ni le checkout ni les opérateurs au Mali.

## Étape 2 : checkout de test
La documentation officielle https://docs.saspay.me/sandbox confirme que le checkout sandbox utilise sandbox-checkout.saspay.me et simule les transactions. L'API et le navigateur rejettent désormais les URL de production dans le parcours sandbox, et inversement. Après validation des tests locaux, SASPAY_SANDBOX_ENABLED=1 et SASPAY_SANDBOX_CHECKOUT_CONFIRMED=1 permettent un essai volontaire, avec SASPAY_LIVE_ENABLED=0. Vérifier le domaine exact dans le navigateur avant toute saisie. Utiliser uniquement un numéro fictif plausible terminé par 0 (succès simulé), 1 (échec), 2 (solde insuffisant), ou 9 (attente). Ne pas utiliser une carte réelle, un vrai portefeuille, un OTP réel ou l'hôte api.saspay.me pour tester. Si le checkout renvoie vers un domaine non sandbox, arrêter l'essai. Aucun test sandbox ne doit activer un abonnement réel.
Un nouveau contrôle de statut recoupe la session complète et le statut de transaction avant de constater un succès. Les tests unitaires sont simulés, pas des encaissements.

## Étape 3 : production (non autorisée à ce stade)
Activer seulement après vérification du domaine HTTPS, du marchand, des moyens de paiement, des frais (mode DEDUCTED souhaité mais le compte peut l'ignorer), du retour réel et de la règle commerciale de changement de formule. La règle existante conserve les jours restants en cas de changement de plan ; elle doit être approuvée avant lancement. Ne pas activer les clés réelles dans le développement.
Le retour automatique est documenté uniquement pour un succès ; le navigateur ne constitue jamais une preuve de paiement. Celery poursuit les vérifications indépendamment du retour. Les cas ambigus sont bloqués pour rapprochement manuel.

## Références officielles
- https://docs.saspay.me/api-reference/payments/checkout-list
- https://docs.saspay.me/api-reference/payments/checkout-create
- https://docs.saspay.me/api-reference/payments/checkout-get
- https://docs.saspay.me/api-reference/payments/checkout-status

## Tests locaux (aucun appel fournisseur dans les tests)
docker compose exec backend pytest payments -q
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec frontend npm test -- --maxWorkers=1 src/MyPlanPanel.test.tsx src/PaymentReturn.test.tsx
docker compose exec frontend npm run build
