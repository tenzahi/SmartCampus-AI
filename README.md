# SmartCampus AI

Plateforme d’orientation universitaire pour l’IIT et l’ISB, avec un chatbot accessible aux visiteurs et des espaces selon les rôles `candidate`, `responsable_nau` et `admin`.

Les services de préinscription, QCM, rendez-vous, gestion des dossiers candidats, entretiens, résultats et paramètres ne sont pas encore reliés à des API et ne sont donc pas proposés comme fonctionnalités opérationnelles.

## Technologies

- **Frontend** : Next.js
- **Backend** : FastAPI (Python)
- **Base de données** : PostgreSQL (avec pgvector)
- **Mémoire de session** : Redis
- **Conteneurs** : Docker et Docker Compose

## Prérequis

Installer les outils nécessaires au mode choisi :

- [Git](https://git-scm.com/)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) avec Docker Compose, pour le lancement conteneurisé
- Node.js LTS avec npm, pour lancer ou valider le frontend localement
- Python 3.12 ou version compatible avec `backend/requirements.txt`, pour lancer ou tester le backend localement

## Installation

```bash
git clone https://github.com/tenzahi/SmartCampus-AI.git
cd SmartCampus-AI
```

Créer le fichier de configuration :

```bash
# Windows PowerShell
copy .env.example .env

# macOS / Linux
cp .env.example .env
```

Renseigner les valeurs locales requises dans `.env`, notamment un `JWT_SECRET` aléatoire et suffisamment long. Ne jamais committer `.env` ni partager ses valeurs.

Démarrer l’environnement de développement (la cible `frontend` démarre ses dépendances, sans démarrer les services `*-test`) :

```bash
docker compose up --build frontend
```

> La première fois, le démarrage peut prendre quelques minutes.
> Le service PostgreSQL de développement utilise le volume Docker `postgres_data`. Ne le supprimez pas pour résoudre un problème de tests.

## Adresses du projet

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 |
| Backend | http://localhost:8000 |
| Documentation de l'API | http://localhost:8000/docs |
| Vérification de connexion PostgreSQL | http://localhost:8000/health/db |
| Programmes du catalogue | http://localhost:8000/programmes |
| Backend de test dédié (si configuré) | http://localhost:8001 |
| Frontend de test dédié (si configuré) | http://localhost:3001 |

## Vérifier que tout fonctionne

1. Ouvrir http://localhost:8000/health/db : le résultat doit être `{"database":"ok"}`.
2. Ouvrir http://localhost:8000/programmes : le catalogue peut être vide si aucune donnée n’a été chargée.
3. Ouvrir http://localhost:3000 : le frontend doit s'afficher.

## Commandes utiles

```bash
docker compose up -d frontend     # démarrer l'environnement de développement
docker compose logs -f backend    # voir les logs du backend
docker compose stop               # arrêter sans supprimer conteneurs ni volumes
```

## Structure du projet

```
SmartCampus-AI/
├── backend/          API FastAPI
│   └── app/
│       ├── api/routes/   routes de l'API
│       ├── core/         configuration, base de données, erreurs
│       ├── schemas/      modèles de données
│       └── services/     logique métier
├── frontend/         application Next.js
├── db/init.sql       création des tables et données de démonstration
├── docker-compose.yml
└── .env.example      modèle du fichier de configuration
```

## Problèmes fréquents

- **Docker ne démarre pas** : vérifier que Docker Desktop est lancé.
- **Port déjà utilisé** : vérifier les ports 3000, 3001, 8000, 8001, 5432, 5435, 6379 et 6380 avant de démarrer un service.
- **Base de données vide ou ancienne** : ne supprimez pas de volume. Vérifiez d’abord l’hôte et le nom de base configurés, puis demandez une procédure de migration/restauration adaptée.
- **Tests Epic 23** : ne lancez pas les tests avec les variables de développement. Les fixtures exigent les URL dédiées décrites ci-dessous et s’arrêtent si leur identité est incorrecte.
- **Erreur sur les variables POSTGRES** : vérifier que le fichier `.env` existe à la racine du projet.

## Epic 23 — Authentification, rôles et rattachement

Les seuls rôles de compte sont `candidate`, `responsable_nau` et `admin`.
Le visiteur anonyme n'est pas un utilisateur : il possède une session temporaire créée par
`POST /api/chat/sessions`.

### Installation et lancement local

```bash
# Backend
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Le backend local utilise `DATABASE_URL` et `REDIS_URL` fournis dans son environnement; vérifiez leurs cibles avant de le lancer. Sans configuration explicite, le code local peut viser les services de développement. Pour lancer le frontend directement :

```bash
cd frontend
npm ci
# Configurer frontend/.env.local avec NEXT_PUBLIC_API_URL pointant vers le backend choisi.
npm run dev
```

### Tests isolés

Les tests PostgreSQL/Redis Epic 23 se lancent depuis l’hôte, dans `backend/`. Le fichier local ignoré `backend/.env.test` doit fournir `TEST_DATABASE_URL`, `TEST_REDIS_URL` et `TESTING=true`. Les valeurs doivent cibler exclusivement PostgreSQL `127.0.0.1:5435/smartcampus_test` et Redis `127.0.0.1:6380/0`. Aucun fallback vers `DATABASE_URL` ou `REDIS_URL` de développement n’est autorisé. Les tests PostgreSQL utilisent un schéma temporaire; Redis est nettoyé uniquement par clés suivies/préfixées par les tests.

Le frontend de test sur `http://localhost:3001` utilise uniquement le backend de test sur `http://localhost:8001`, configuré avec `backend/.env.docker-test` et PostgreSQL de test. Le dépôt ne contient pas de configuration ni de scénario Playwright; les tests frontend inclus sont des tests Vitest, dont les appels API sont simulés. Tout test Playwright externe doit viser le frontend de test, jamais `localhost:3000`.

```bash
cd backend
python -m pytest -v tests/test_epic23_memory.py tests/test_epic23_validation.py tests/test_epic23_full_journey.py tests/test_epic23_postgres.py tests/test_epic23_security.py
python -m pytest -v tests/
```

Validation frontend :

```bash
cd frontend
npm test
npm run lint
npm run build
```

Les tests frontend automatisés couvrent les parcours visiteur et la restauration de
l'historique candidat. Ils complètent les tests d'intégration backend sans les remplacer.

### Expiration et rétention des sessions visiteur

Une session visiteur expire après 24 heures d'inactivité (paramètre
`GUEST_SESSION_TTL_HOURS`). À l'expiration, son jeton et ses métadonnées sont supprimés.
Les conversations non rattachées et leurs messages sont supprimés avec la session.
Les conversations déjà rattachées restent dans l'historique du compte ; seule la session
visiteur expirée est supprimée. Les messages sont limités à 50 par session et à 4 000
caractères par message par défaut (`GUEST_SESSION_MAX_MESSAGES` et
`CHAT_MESSAGE_MAX_LENGTH`). Le nettoyage est également exécuté par lots lors de la création
d'une nouvelle session.

Pour traiter les sessions expirées même lorsqu'aucun nouveau visiteur ne se connecte,
le service `guest-session-cleanup` de `docker-compose.yml` exécute automatiquement toutes
les heures (intervalle configurable `--interval 3600`) la commande suivante avec la même
configuration `DATABASE_URL` que le backend et un verrou consultatif PostgreSQL empêchant
les exécutions concurrentes :

```bash
python -m app.tasks.cleanup_guest_sessions
```

Pour vérifier le fonctionnement du nettoyage :

```bash
docker compose up -d guest-session-cleanup
docker compose ps guest-session-cleanup
docker compose logs -f guest-session-cleanup
docker compose exec guest-session-cleanup python -m app.tasks.cleanup_guest_sessions
```

Le nettoyeur de développement vérifie `GUEST_SESSION_CLEANUP_EXPECTED_DATABASE`
contre la base PostgreSQL réellement connectée et refuse toute suppression si la
variable est absente ou si la base ne correspond pas. Le service de développement
est démarré avec le backend par Compose. Le nettoyeur de test reste désactivé sauf
activation explicite du profil ci-dessous.

Le nettoyage de la base utilisée par `frontend-test` est désactivé par défaut. Après avoir
vérifié que `backend/.env.docker-test` cible bien exclusivement `smartcampus_test`, il peut
être activé explicitement avec le profil `test-cleanup` :

```bash
docker compose --profile test-cleanup up -d guest-session-cleanup-test
```

Ce nettoyeur supprime les sessions visiteurs expirées et les conversations anonymes associées;
ne l'activez pas si ces données doivent être conservées. Il ne modifie pas la base de
développement ni la limite de création en production.

Les services `backend-test` et `frontend-test` publiés sur les ports 8001 et 3001 sont distincts des services de développement. Ils doivent utiliser les fichiers d’environnement dédiés et les conteneurs `smartcampus-test-postgres` et `smartcampus-redis-test`; ne leur fournissez jamais l’URL ou les secrets des services de développement.

### Migrations et protection des données

Les migrations Alembic ne sont pas lancées par les commandes de test ci-dessus. Avant toute migration, vérifier explicitement l’identité de `DATABASE_URL`, sauvegarder la base visée et obtenir l’autorisation requise. Ne jamais utiliser `docker compose down -v` sur un environnement contenant des données à conserver : cette commande supprime les volumes.

```bash
# Arrêt normal sans supprimer les volumes
docker compose stop
```

Endpoints principaux :

- `POST /api/auth/register` : inscription publique candidate.
- `POST /api/auth/login` : connexion OAuth2 (`username` contient l'email).
- `POST /api/auth/logout` : déconnexion.
- `GET /api/auth/me` ou `GET /api/users/me` : utilisateur courant.
- `POST /api/chat/sessions/{session_id}/claim` : rattachement avec consentement explicite.
- `GET /api/conversations` : conversations du candidat connecté.
- `GET /api/conversations/{conversation_id}` : détail possédé par le candidat.
- `GET /api/admin/users` : administration réservée à `admin`.
- Les routes de catalogue sont documentées dans `/docs`; programmes et tarifs sont en lecture seule.

Le JWT contient l'identifiant, le rôle et une expiration. Configurez `JWT_SECRET` avec une
clé aléatoire d'au moins 32 caractères. Le stockage JWT dans le navigateur utilise
`localStorage` dans le frontend actuel ; il reste exposé en cas de XSS et ne doit pas être
présenté comme une solution sans risque. La déconnexion appelle `POST /api/auth/logout` afin
de révoquer le JWT côté serveur. Pour récupérer une conversation, le frontend doit
envoyer `guest_session_id`, `guest_token` et `consent: true`. Le candidat est toujours
déterminé par le JWT, jamais par un identifiant fourni dans le corps.

## Équipe

Projet IA générative 2026-2027, IIT, Groupe 5.