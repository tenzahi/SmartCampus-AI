# Rapport d’audit fonctionnel — EPIC SA-81 SmartCampus IA

**Date de l’audit :** 26 décembre 2026
**Périmètre :** SA-82 à SA-88 et consultation du rapport d’entretien
**Méthode :** inspection statique, tests frontend automatisés avec mocks, vérifications read-only du backend isolé et contrôles de build. Aucun code applicatif ni donnée de développement n’a été modifié.

## Mise à jour — phase 3 Playwright (27 décembre 2026)

Les constats ci-dessous remplacent les mentions antérieures indiquant que Playwright, les comptes synthétiques et les parcours navigateur n’étaient pas disponibles. Les sections historiques plus bas décrivent l’état au moment de leur exécution.

- **Installation/configuration :** `@playwright/test` est installé dans `frontend` avec npm; `package.json` et `package-lock.json` sont mis à jour. `frontend/playwright.config.ts` utilise `http://localhost:3001`, Chromium, un worker et capture screenshot/trace/vidéo sur échec. Le script est `npm run test:e2e`. Chromium et headless shell sont présents.
- **Résultat navigateur final :** **10 passed, 0 failed (38,3 s)**. Dix tests Playwright distincts couvrent login/logout candidat, dashboard, catalogue/tarif, orientation, brouillon de préinscription et lecture API persistée, mock déterministe du compagnon, création de dossier d’équivalence et dépôt de fichier synthétique, réservation et lecture API persistée, entretien candidat, évaluation Responsable et lecture du rapport, refus d’accès candidat à une route Responsable et ouverture de la gestion des entretiens Responsable.
- **Traçabilité des 82 critères :** les 82 lignes d’acceptation sont conservées; **18 PASS** sont reliés aux tests E2E qui les démontrent directement, et **64 restent BLOCKED** faute d’exécution complète. Les 10 lignes `PW-SA81-*` décrivent les exécutions et ne sont pas additionnées au nombre de critères.
- **Isolation vérifiée avant le lot final :** `TESTING=true`; `backend/.env.test` pointe vers `127.0.0.1:5435/smartcampus_test`; `current_database()` a retourné `smartcampus_test`. Redis `127.0.0.1:6380/0` a répondu `PING=True`. Le frontend a utilisé 3001 et l’API test 8001. Le seed et les parcours avec écritures ont utilisé les seuls comptes/données synthétiques de cette base. Aucun appel au port 5432 ou Redis de développement n’a été fait.
- **Comptes/fixtures :** un compte Candidate synthétique et un compte Responsable (`responsable_nau`) ont été préparés par le script `backend/scripts/seed_sa81_e2e.py`, via le service d’inscription existant. Le script vérifie les URL et la base active avant toute écriture. Les secrets de comptes restent dans le fichier local ignoré `frontend/.playwright-sa81-credentials.json`; aucun identifiant ou mot de passe n’est reproduit ici. Les fixtures ont créé formation/tarif, un brouillon, un dossier d’équivalence avec document synthétique, créneau/rendez-vous et données d’entretien/rapport dans la base test.
- **JWT :** le backend de test utilise toujours sa clé éphémère générée au démarrage. Elle n’est ni la clé développement ni copiée depuis un environnement de développement. Les parcours login et API ont passé dans le backend déjà actif; la continuité après redémarrage du backend n’a pas été testée.
- **Diagnostic des premiers essais :** les premiers échecs E2E provenaient des attentes du test : le brouillon existant est mis à jour par `PATCH`, l’ouverture du formulaire d’équivalence déclenche un rendu React, et une adresse candidate apparaît dans plusieurs lignes de la liste Responsable. Les attentes/locators ont été ajustés dans le test Playwright; le run final passe 10/10. Aucun défaut applicatif n’a été confirmé par ces échecs.
- **Assistant :** le test navigateur intercepte uniquement `/api/companion/chat` et renvoie une réponse fixe de test; cela ne remplace pas l’implémentation serveur. Le LLM réel configuré reste injoignable sur `localhost:11434`; l’intégration réelle demeure **BLOCKED / NOT VERIFIED**.
- **Autres validations :** `npm test` — **34 passed, 0 failed** (6 fichiers; avertissement jsdom de navigation simulée encore émis); `npx tsc --noEmit` — **PASS**; `npm run build` — **PASS**, 59 pages générées. Une exclusion Vitest a été ajoutée pour ne pas collecter `frontend/e2e` ni les tests internes de `node_modules`.
- **Captures :** les screenshots, traces et vidéos sont configurés sur échec sous `frontend/test-results/`. Le run final a 10/10 réussites, donc il n’a pas produit de screenshot d’échec; les captures des premières tentatives ne sont plus présentes après le run final.
- **Limite d’acceptation :** le CSV garde les **82** critères SA-82 à SA-88/rapport séparément identifiables. Les dix exécutions navigateur sont ajoutées comme lignes `PW-SA81-*` distinctes et ne s’ajoutent pas au total 82. Plusieurs critères fins restent non testés (dont états erreur/vides exhaustifs, responsive, scénarios de propriété entre deux candidats, tous les cas RAG et tous les critères de chacune des stories); ils restent BLOCKED/NOT TESTED. EPIC **NOT READY**.

## Mise à jour — phase 4 de traçage (25 janvier 2027)

Le CSV comporte maintenant une colonne `Classification Phase 4` pour chacune des 82 lignes d’acceptation. Statuts selon preuve directe : **18 PASS, 11 BLOCKED, 53 NOT TESTED, 0 FAIL**. Les 11 cases BLOCKED exigent un workflow de réponse LLM/RAG réel; la route mockée du test `PW-SA81-05` ne fournit pas de preuve à leur sujet. Parmi les 53 NOT TESTED, 17 exigent des données ou comptes synthétiques additionnels et 36 demandent une vérification navigateur supplémentaire. Les résultats pytest/Vitest pertinents sont décrits dans la colonne preuve lorsqu’ils existent, mais ne sont pas élevés au rang de réussite navigateur. Aucune case non prouvée n’est marquée PASS.

- La liste comprend 82 critères de recette et 10 exécutions Playwright distinctes (`PW-SA81-01` à `PW-SA81-10`). Les exécutions ne sont pas additionnées aux critères. Les cinq fichiers backend rapportés à 49 PASS et les suites de routes à 58 PASS sont des résultats antérieurs conservés, sans recompter leurs relances.
- Tentative de vérification read-only du backend local sur `127.0.0.1:8001` : expirée. Avant la tentative actuelle, l’exécution de contrôle DB/Redis via sandbox escaladé a été rejetée par le review automatique, qui a signalé une limite d’usage et non un risque de sécurité. La commande n’a pas été exécutée. Donc aucun nouveau test Playwright, en particulier aucun scénario qui écrit, n’a été démarré dans cette phase. L’isolation vérifiée le 27/12/2026 demeure le dernier résultat d’accès; elle ne remplace pas un contrôle préalable à un nouveau run.
- Une clé `JWT_SECRET` test aléatoire a été ajoutée au seul `backend/.env.docker-test` ignoré par Git. Elle n’a pas été affichée, copiée d’un environnement de développement ni chargée dans le conteneur test déjà lancé. Le conteneur existant a été préservé; faute de capacité à exécuter les opérations Docker, la stabilité de signature, le redémarrage du backend, la validation après redémarrage et l’expiration ne sont **pas vérifiés**. Aucun test ne doit être lancé en supposant que le conteneur actif emploie cette nouvelle valeur.
- Intégration LLM approuvée à fournir dans la configuration isolée backend : URL accessible par le conteneur test via `OLLAMA_BASE_URL` et nom de modèle via `OLLAMA_MODEL` (la valeur locale actuelle observée dans le dépôt est `gemma4:e4b`, pas une recommandation de endpoint); si le service RAG distinct doit être testé, définir `RAG_SERVICE_URL` sur son URL isolée approuvée. Aucun endpoint ni identifiant externe n’a été inventé. L’intégration réelle doit être une suite séparée sans mock navigateur.
- Les nouveaux scénarios responsive, états de chargement/erreur, expiration token, propriété entre candidats, validation de fichiers, conflit de créneaux et workflow d’évaluation candidat n’ont pas été exécutés. La phase 4 s’arrête donc au traçage fondé sur preuve, avec les statuts exacts de chaque ligne dans le CSV.

## Mise à jour — diagnostic et corrections locales finales (25 janvier 2027)

- Résultats frais : Vitest **34 passed, 0 failed, 16.54 s**; `npx tsc --noEmit` **PASS**; `npm run build` **PASS** (59 pages); ESLint **0 erreurs, 3 warnings** (deux hooks QCM et une directive disable hors SA-81). Les deux erreurs ESLint SA-81 de texte JSX ont été corrigées.
- Backend frais, fixtures locales : cinq suites **49 passed, 0 failed, 58 warnings in 14.17s** (SQLite/fake Redis); routes préinscription/rendez-vous/équivalence **58 passed, 0 failed, 161 warnings in 22.02s** (SQLite/fake Redis); client RAG **34 passed, 0 failed, 0.41s** (HTTP mocké). Ces lots sont distincts; ils ne valident pas PostgreSQL/RAG live.
- Auth/RBAC au-delà de ces lots : `test_epic23_validation.py -x -q` a produit **17 passed**, puis une erreur de fixture sur `test_logout_invalide_le_jwt_dans_redis_reel` : connexion à `127.0.0.1:6380` en timeout. Aucun test n’a basculé vers Redis de développement. Une tentative groupée plus large des suites security/companion a été interrompue faute de progression et n’est pas comptée comme résultat.
- Un défaut de journalisation a été reproduit par test : le client RAG inscrivait l’URL configurée entière dans le log d’échec, ce qui pouvait exposer des userinfo si une URL contenait des identifiants. Le log ne contient plus l’URL et un test `caplog` vérifie l’absence des identifiants. `backend/tests/test_rag_client.py` : **34 passed**.
- Diagnostic RAG : `backend/.env.docker-test` n’a pas `OLLAMA_BASE_URL`, `OLLAMA_MODEL` ni `RAG_SERVICE_URL`; les defaults backend pointent vers `localhost` dans son conteneur et le RAG optionnel est désactivé. `rag-service/.env` cible `localhost:5440/smartcampus`, configuration de développement distincte. Elle n’a pas été démarrée, modifiée ni utilisée. Le code RAG et l’indexation gardent `bge-m3`, dimension **1024**. Aucun endpoint Ollama/RAG de test approuvé n’est fourni ou joignable.
- Le backend test local 8001 a expiré au contrôle; le prévol base/Redis courant n’a pas été permis par le review automatique, qui a indiqué la limite d’utilisation. La configuration statique `.env.test` vise toujours port 5435, `smartcampus_test`, Redis 6380 et `TESTING=true`, mais le dernier contrôle de connexions positif date du 27/12/2026. Aucun nouveau test browser ni test d’écriture PostgreSQL n’a été lancé.
- La clé JWT test dédiée existe dans le fichier ignoré `backend/.env.docker-test`, valeur non affichée. Le backend en cours n’a pas été redémarré ni prouvé comme consommant cette valeur. La validation après redémarrage, la persistance et l’expiration restent non testées.

Verdict consolidé : **18 PASS, 11 BLOCKED, 53 NOT TESTED, 0 FAIL** sur les 82 critères. Les 10 tests Playwright historiques passent, mais ils ne couvrent pas les 64 autres critères. EPIC **NOT READY**.

## Synthèse exécutive

L’audit confirme statiquement l’existence des principales pages et routes API. Après deux corrections limitées au test `candidatePages.test.tsx`, la nouvelle exécution Vitest passe **34/34**. TypeScript et le build frontend passent aussi.

Résultat backend historique fourni : **49 passed, 0 failed, 58 warnings in 17.41s**. Nouvelle relance antérieure : **49 passed, 0 failed, 58 warnings in 13.49s**. Les deux exécutions couvrent les mêmes 49 node IDs, non additionnés. Puis 58 tests de routes ont passé (**58 passed, 161 warnings in 11.75s**) sur préinscription, rendez-vous et équivalence. La relance de suivi a repassé ces mêmes cas : préinscription **4 passed** et rendez-vous/équivalence/orientation/rapports **87 passed, 194 warnings in 32.30s**. Les 87 comprennent des node IDs déjà présents dans les lots 49 et 58; ils ne s’ajoutent donc pas au décompte de cas distincts. Ces tests utilisent FastAPI TestClient et SQLite; ils ne sont pas des parcours navigateur ni des intégrations PostgreSQL live.

| Mesure | Résultat |
|---|---:|
| Cas d’acceptation EPIC inventoriés dans le CSV | 82 (18 PASS, 11 BLOCKED, 53 NOT TESTED) |
| Backend pytest historique (fourni) | 49 PASS, 0 FAIL, 58 warnings, 17,41 s |
| Backend pytest nouvelle relance actuelle | 49 PASS, 0 FAIL, 58 warnings, 14,17 s |
| Tests additionnels de routes backend, relance actuelle | 58 PASS, 0 FAIL, 161 warnings, 22,02 s |
| Client RAG, tests avec HTTP mocké | 34 PASS, 0 FAIL, 0,41 s |
| Auth validation, tentative avec Redis réel | 17 PASS; 1 BLOCKED au setup faute de Redis 6380 joignable |
| Relance de suivi des routes préinscription | 4 PASS, 0 FAIL, 18 warnings, 3,48 s |
| Relance de suivi rendez-vous/équivalence/orientation/rapports | 87 PASS, 0 FAIL, 194 warnings, 32,30 s |
| Vitest historique | 34 (29 PASS, 5 FAIL; APIs simulées) |
| Vitest nouvelle relance | 34 PASS, 0 FAIL (APIs simulées) |
| Cas d’acceptation non passés (BLOCKED + NOT TESTED) | 64 |
| Cas pytest distincts réussis documentés | 158 (49 + 58 + 34 client RAG + 17 auth; mêmes relances non additionnées) |
| Cas de route dont le résultat a été relancé | 58 PASS à nouveau, plus 33 IDs déjà présents dans le lot de 49 |
| Cas Vitest distincts documentés dans le CSV | 34 (résultat courant PASS; échecs historiques conservés) |
| Défauts critiques observés | 0 |
| Défauts haute priorité observés | 0 |
| État EPIC | **NOT READY — 18 critères passent; 11 sont bloqués par LLM/RAG et 53 restent non testés** |

Les 82 lignes SA-82 à SA-88 et rapport d’entretien restent des critères de parcours complets, distincts des cas pytest et Vitest. Le CSV conserve les 49 IDs pytest d’origine (historique et relance sur les mêmes IDs), 58 IDs pytest de routes, 34 IDs Vitest, plus les smoke checks HTTP. Chaque cas automatisé distinct apparaît une seule fois.

## Architecture découverte

- **Frontend :** Next.js 16.4.6, React 19, TypeScript, App Router sous `frontend/app`, composants de page et client API dans `frontend/components` et `frontend/lib/api.ts`. Les tests frontend sont Vitest + Testing Library + jsdom; Playwright n’est pas configuré dans le dépôt.
- **Backend :** FastAPI, routes sous `backend/app/api/routes`, services métier sous `backend/app/services`, SQLAlchemy et migrations Alembic sous `backend/alembic/versions`.
- **RAG :** service FastAPI distinct dans `rag-service/main.py`; routes `/health`, `/rag/ask`, `/rag/search`. Le backend expose son client RAG via `backend/app/services/rag_client.py` et l’agent/chat l’utilise. Le service n’était pas accessible.
- **Données :** modèles SQLAlchemy sous `backend/app/db/models` couvrant notamment utilisateur, session visiteur, conversation, message, préinscription, rendez-vous, entretien, rapports d’évaluation et documents/catalogue. PostgreSQL/pgvector est défini par Compose; Redis gère les sessions.
- **Authentification :** routes `/api/auth` et dépendances de sécurité backend; rôles de compte documentés dans le README comme `candidate`, `responsable_nau` et `admin`. Les sessions visiteur sont distinctes et émises via `/api/chat/sessions`.
- **Migrations :** versions présentes pour catalogue, chunks documentaires et autres entités. Aucune migration n’a été exécutée durant l’audit.

## Cartographie SA-82 à SA-88

| Story | Frontend observé | Backend/service observé | Limite de vérification |
|---|---|---|---|
| SA-82 | `/` et `/candidate/chat`; `frontend/app/page.tsx`, `frontend/app/candidate/chat/page.tsx` | `/api/chat/sessions`, `/api/chat`, `/api/conversations`; session visiteur et chat | Existence statique seulement; aucun échange réel |
| SA-83 | composants `frontend/components/chat/*`; page de chat | `/api/chat` et client RAG | Aucun rendu navigateur réel, citation ou console runtime inspectés |
| SA-84 | `/login`, `/register`, dashboard candidat; helpers session/rattachement dans `frontend/lib/api.ts` | `/api/auth`, `/api/chat/sessions/{session_id}/claim`, conversations | Les tests de consentement frontend utilisent des mocks; propriété et continuité serveur non testées |
| SA-85 | `/formations`, `/formations/[id]`, `/tarifs`, `/candidate/orientation` | `/api/formations`, `/api/orientation/recommendations`, `/tarifs` et routes du catalogue | Catalogue et contenu réels non lus; aucune institution ou tarif n’est validé |
| SA-86 | vues catalogue et tarifs, routes publiques/candidat | `GET /api/formations`, `GET /api/formations/{formation_id}`, `GET /tarifs` (préfixes confirmés dans les routeurs) | Intégration HTTP et cohérence de données non testées |
| SA-87 | `/candidate/orientation` et interface chat | `POST /api/orientation/recommendations`, `GET /api/orientation/chat-profile`, service d’orientation | Recommandations et données réelles non exécutées |
| SA-88 | `/candidate/pre-registration`, `/candidate/appointments` | `/api/preinscriptions` (création, lecture, mise à jour, soumission); `/api/appointments` (créneaux, réservation, consultation, annulation) | Aucune mutation n’a été lancée; test UI simulé de réservation en échec |
| Rapport d’entretien | `/candidate/interview`, `/candidate/interview/complete`, `/candidate/interview/reports`, `/candidate/interview/reports/[sessionId]` | `GET /api/interview/my/sessions`, `GET /api/interview/my/sessions/{session_id}/report` | Routes/pages observées; génération, autorisation et reprise non vérifiées en runtime |

Les noms et préfixes ci-dessus viennent des déclarations source. Ils ne constituent pas une preuve que le serveur les publie ou qu’ils fonctionnent.

## Environnement, données et sécurité

- URLs de service demandées : frontend `localhost:3000`, backend `127.0.0.1:8000`, RAG `127.0.0.1:8002`; toutes les requêtes de disponibilité ont expiré ou refusé la connexion.
- Environnement de test configuré dans `backend/.env.test` : PostgreSQL `127.0.0.1:5435/smartcampus_test`, Redis `127.0.0.1:6380/0`, `TESTING=true`. PostgreSQL a confirmé `current_database() = smartcampus_test` et l’extension vector; Redis a répondu `PING`. Le fichier ignoré `backend/.env.docker-test` a été préparé à partir des seuls identifiants test existants avec `DATABASE_URL` vers `test-postgres:5432/smartcampus_test`, `REDIS_URL` vers `redis-test:6379/0` et `TESTING=true`. Les conteneurs applicatifs dédiés sont maintenant actifs sur 8001 et 3001, sous des noms de conteneur uniques; les anciens conteneurs arrêtés n’ont pas été supprimés.
- Aucun compte candidat n’a été utilisé ou créé. Aucun mot de passe, jeton ou donnée personnelle n’est inclus dans ce rapport.
- Les appels HTTP réels de cette phase étaient GET/OPTIONS uniquement. Les suites TestClient modifient seulement leurs bases SQLite isolées temporaires. Aucune table/base n’a été supprimée, aucune clé Redis n’a été effacée, aucun conteneur/volume existant n’a été supprimé et aucune migration n’a été exécutée.
- Les cinq fichiers backend ciblés ont été exécutés avec `backend/.venv` et la configuration de test isolée. Résultat historique conservé : **49 passed, 0 failed, 58 warnings in 17.41s**; relance de cette phase : **49 passed, 0 failed, 58 warnings in 13.49s**. Le premier essai avec l’interpréteur système avait échoué à l’import faute de `pgvector`; les deux résultats réussis suivants sont distincts du premier essai.
- Les vérifications d’accès inter-candidat, de session, de propriété et d’expiration n’ont pas été exécutées sur un serveur réel. La présence de tests source ou de gardes d’accès ne suffit pas à conclure au succès.

## Résultats automatisés et qualité

### Frontend Vitest

Commande : `npm test` dans `frontend/`. Résultat historique : 34 tests, 29 réussis et 5 échoués. Après correction : **6 fichiers réussis, 34 tests réussis, 0 échec**.

- Les quatre échecs historiques de préinscription venaient du mock `next/navigation` incomplet. La page appelle `useSearchParams().get("formation")`. Le mock fournit désormais `new URLSearchParams()`; les quatre cas réussissent sans changement applicatif.
- Le cinquième échec du même fichier concerne la réservation : le test clique sur « Réserver ce créneau », puis attend l’appel `bookCandidateAppointment` sans cliquer sur « Confirmer la réservation ». Le composant passe d’abord à l’état de confirmation et n’appelle l’API qu’au clic explicite sur ce second bouton. La séquence du test est incomplète; ce résultat n’établit pas de défaut applicatif.
- Les 34 tests actuels réussissent dans jsdom avec APIs simulées. Ils ne sont pas des tests navigateur ou d’intégration HTTP réelle.
- Avertissement Vitest/Vite observé : syntaxe ESM dans `vitest.config.ts` chargée comme CommonJS avec `configLoader: 'native'`.
- jsdom a aussi émis `Not implemented: navigation (except hash changes)` pendant un test. Ce message provient de la simulation de navigation et ne constitue pas une observation console navigateur réel.

### TypeScript et build

- `npx tsc --noEmit` : **PASS**, code de sortie 0.
- `npm run build` : **PASS**, compilation, vérification TypeScript et génération des 59 pages terminées.
- Aucun contrôle de lint n’a été lancé.
- Pas de Playwright installé/configuré et pas de capture d’écran navigateur. Desktop 1440×900, tablette 768×1024 et mobile 390×844 restent non testés.

### Backend, API et base

- Résultats des cinq fichiers : historique fourni **49 passed, 0 failed, 58 warnings in 17.41s**; nouvelle relance **49 passed, 0 failed, 58 warnings in 13.49s**. Décompte distinct : orientation API 23, rapport d’entretien API 10, service rendez-vous 2, service préinscription 6, chat/RAG 8.
- Les 23 tests orientation et 10 tests rapport utilisent FastAPI `TestClient`, SQLite isolé et Redis simulé. Les deux tests rendez-vous et six tests préinscription sont des tests de service SQLAlchemy sur SQLite isolé. Les huit tests chat/RAG exercent le parcours API avec SQLite et RAG/LLM simulés. Aucun des 49 tests n’est un test navigateur ou une intégration au service RAG réel; les tests n’établissent pas la persistance dans PostgreSQL.
- Suite route additionnelle : **58 passed, 0 failed, 161 warnings in 11.75s** — 4 tests `test_preinscription_routes.py`, 1 `test_appointment_routes.py`, 53 `test_equivalence_routes.py`. Ce sont des vérifications HTTP/RBAC/propriété/validation via TestClient avec SQLite isolé; elles n’ont pas écrit dans PostgreSQL de développement ni PostgreSQL test.
- Relance de suivi effectuée dans cette phase : `test_preinscription_routes.py` **4 passed, 0 failed, 18 warnings in 3.48s**; `test_appointment_routes.py`, `test_equivalence_routes.py`, `test_orientation_api.py` et `test_interview_candidate_report_api.py` ensemble **87 passed, 0 failed, 194 warnings in 32.30s**. Le lot de 87 recouvre 54 IDs de route déjà exécutés et 33 IDs des cinq fichiers du lot initial. Les résultats sont des relances, pas 91 nouveaux cas distincts. Les fixtures `sqlite_sessions` et `fake_redis` isolent les écritures dans SQLite en mémoire; aucune mutation PostgreSQL n’a été exécutée.
- Smoke checks réels via l’application de test : `/health/db` 200; `GET /api/formations` 200 liste vide; `GET /tarifs` 200 liste vide; GET anonyme sur les listes préinscription, entretiens, créneaux et équivalence renvoie 401 attendu. Le préflight CORS pour l’origine `http://localhost:3001` retourne 200 et autorise POST. Les cinq URLs de page candidates retournent 200 HTML, ce qui vérifie seulement le rendu HTTP du shell; aucune hydratation/browser/authentification n’a été contrôlée.
- Le backend logue l’avertissement prévu indiquant qu’aucun `JWT_SECRET` n’est fourni et qu’une clé éphémère a été générée. Le serveur fonctionne; les tokens seront invalidés à son redémarrage. Aucun secret n’a été créé ou copié. Aucun compte candidat synthétique n’existe encore.
- Le dépôt ne configure pas Playwright : aucun package `playwright`, `playwright-core` ou `@playwright/test` dans `frontend/node_modules`, aucun script/config E2E. Des exécutables Chromium sont présents dans le cache local, mais aucun test Playwright n’est exécutable sans le package/config.
- Routes candidat existantes pouvant être incluses au futur E2E : `/candidate/chat`, `/candidate/conversations`, `/candidate/formations`, `/candidate/formations/[id]`, `/candidate/tarifs`, `/candidate/orientation`, `/candidate/pre-registration`, `/candidate/appointments`, `/candidate/interview`, `/candidate/interview/reports` et `/candidate/interview/reports/[sessionId]`. Leur fonctionnement live n’est pas vérifié.

### Analyse des 58 avertissements pytest

La relance des 49 cas a confirmé les 58 avertissements : 44 `python-jose` (`datetime.utcnow`, 22 orientation + 15 rapports + 7 chat/RAG) et 14 adaptateurs sqlite date/heure (orientation). La suite de routes additionnelle a émis 161 avertissements `python-jose` (`datetime.utcnow`, 18 préinscription + 14 rendez-vous + 129 équivalence). Le message `pytest-asyncio` sur la portée de boucle de fixture est aussi émis au démarrage, mais ne figure pas dans le total du résumé pytest de 58.

| Famille | Impact actuel | Action de maintenance recommandée |
|---|---|---|
| `pytest-asyncio`: portée de boucle de fixture non définie | Avertissement de configuration; les tests présents terminent avec PASS. Une valeur par défaut changera dans une version future et peut modifier l’isolation des fixtures async. Le `--collect-only` effectué pendant l’audit a reproduit cet avertissement. | Définir explicitement `asyncio_default_fixture_loop_scope` après avoir confirmé la portée voulue, puis rejouer la suite. |
| `python-jose`: dépréciation de `datetime.utcnow()` | Pas d’échec maintenant; l’implémentation installée appelle encore `datetime.utcnow()` dans le calcul du temps JWT. Risque de compatibilité future Python et usage d’un datetime naïf. | Planifier la mise à niveau/remplacement de la bibliothèque et valider les frontières d’expiration JWT; ne pas changer la dépendance durant l’audit. |
| Adaptateurs date/heure sqlite Python/SQLAlchemy dépréciés | Tests SQLite réussis aujourd’hui; les conversions implicites date/heure sont dépréciées par Python et peuvent évoluer. Risque limité au banc SQLite et à la sérialisation de date/heure lors d’une mise à niveau. | Définir des conversions explicites dans la couche SQLAlchemy ou le fixture de test et ajouter une vérification de round-trip avant une mise à niveau Python. |

Ces actions sont des recommandations futures. Aucun code ni dépendance n’a été modifié.

### Diagnostic et préparation E2E navigateur

- **Playwright :** absent du package frontend et du dépôt; aucun fichier de configuration ou script Playwright trouvé. Les binaires Chromium existent dans le cache utilisateur, mais ils ne suffisent pas à exécuter des tests Playwright.
- **Applications :** backend de test et frontend de test sont actifs sous les noms `smartcampus-sa81-backend-test` et `smartcampus-sa81-frontend-test`, sur les ports 8001/3001. Les anciens conteneurs arrêtés et appartenant au projet `smartcampus-ai` ont été préservés après conflit de nom.
- **Configuration runtime :** `backend/.env.docker-test` est un fichier local ignoré dérivé du seul URL de base de test déjà vérifié. Le moteur FastAPI reçoit `DATABASE_URL` vers `test-postgres:5432/smartcampus_test`; Redis reçoit `REDIS_URL` vers `redis-test:6379/0`; `TESTING=true`. L’inspection du conteneur confirme ces cibles. La valeur frontend Compose utilise l’API sur 8001. Ne pas lancer le frontend local avec `frontend/.env.local`, dont le backend configuré est 8000.
- **JWT :** `JWT_SECRET` n’est pas défini dans l’env test; le backend a généré une clé éphémère et signalé que les tokens changent au redémarrage. Aucun secret n’a été inventé ou copié. Un secret test stable peut être fourni si des sessions doivent survivre aux redémarrages.
- **LLM/RAG :** depuis le conteneur backend test, `localhost:11434` refuse la connexion. Aucun service Ollama dédié n’est attaché au réseau test, et le backend test n’a pas de `RAG_SERVICE_URL` configuré. Les pages s’ouvrent, mais le flux assistant de préinscription/RAG n’est pas vérifié et peut nécessiter un service modèle de test.
- **Comptes :** aucun compte candidat synthétique ni compte staff de test n’est disponible. Les tests d’écriture futurs doivent utiliser comptes/données factices créés uniquement dans `smartcampus_test`; un candidat suffit pour préinscription, rapport, équivalence; un compte responsable test distinct est nécessaire pour créer des créneaux.
- **Commandes de prochaine phase :** les services test et app sont déjà actifs. Pour vérification : `docker compose -p smartcampus-sa81-e2e -f docker-compose.yml -f $env:TEMP\smartcampus-sa81-compose.override.yaml --profile test ps`. Pour les tests unitaires frontend : `cd frontend; npm test`. Playwright doit être ajouté/configuré selon une procédure approuvée avant `npx playwright test`; aucune dépendance ni lockfile n’a été modifié.
- **Routes E2E :** parcours public `/`, `/formations`, `/formations/[id]`, `/tarifs`; parcours candidat authentifié chat, orientation, préinscription, rendez-vous et rapports listés ci-dessus. La création d’un candidat de test doit se faire une seule fois dans l’environnement isolé après vérification de la cible.
- **Captures/console/réseau :** aucune capture, console navigateur ou requête navigateur n’a été collectée. Les navigateurs 1440×900, 768×1024 et 390×844 restent à tester.

### Plan initial proposé pour Playwright — historique, remplacé par les exécutions phase 3

Le package et le fichier `playwright.config.ts` manquent; aucune dépendance n’a été installée. La dépendance nécessaire est `@playwright/test` (changement de `package.json` et `package-lock.json` à autoriser avant installation). Les exécutables Chromium sont déjà en cache; il faudra vérifier la compatibilité de version avant de télécharger quoi que ce soit.

Configuration proposée après approbation : `baseURL=http://localhost:3001`, webServer déjà lancé séparément, aucune dépendance vers le port 3000 ou le backend 8000; tests dirigés uniquement vers l’API 8001 et les services test. Chaque test doit vérifier erreurs console, réponses HTTP, échec réseau et capture d’écran sur échec.

| Parcours navigateur proposé | Préconditions de test |
|---|---|
| Tarifs | Public; confirmer catalogue vide ou données de test et navigation détail formation. |
| Préinscription | Compte candidat synthétique; tester champs invalides/valides et persistance; parcours assistant bloqué jusqu’à un modèle de test accessible. |
| Entretiens/rapports | Compte candidat synthétique et session évaluée dans test DB; vérifier liste, rapport, retour page et isolation d’un second candidat. |
| Rendez-vous | Candidat synthétique et compte staff responsable distinct pour créer un créneau; réserver via les deux étapes, vérifier conflit et historique. |
| Équivalence | Candidat synthétique et fichier fictif autorisé; créer, consulter et vérifier accès propriétaire sans document personnel. |

La création de comptes doit cibler explicitement le backend de test sur 8001; l’inscription publique produit un rôle candidat. Pour les créneaux, obtenir un compte responsable de test approuvé ou une fixture locale isolée. Aucun mot de passe ni compte réel n’est réutilisé.

### Diagnostic des cinq pages ciblées

| Page | Constat vérifié | Conclusion |
|---|---|---|
| `/candidate/tarifs` | La vue appelle `GET /api/formations` et `GET /tarifs`; les deux répondent 200 avec listes vides sur la base test. La route candidate répond 200 HTML. | Aucun défaut d’URL/CORS observé. L’absence de tarifs/formations est l’état vide du dataset de test; le parcours navigateur n’est pas vérifié. |
| `/candidate/pre-registration` | Le composant lit le paramètre `formation`; les quatre anciens échecs Vitest venaient uniquement de `useSearchParams` absent du mock. Le mock est corrigé. Les 4 tests de routes préinscription passent. | Défaut de test confirmé, corrigé; aucune preuve d’un défaut applicatif. Les écritures d’un candidat et l’assistant ne sont pas testés en browser. |
| `/candidate/interview/reports` | Router `/api/interview/my` inclus; les tests rapport couvrent authentification, propriété, états et contenu. GET sans jeton renvoie 401 attendu. Route page HTTP 200. | Aucun mismatch statique. Données/compte candidat et lecture réelle d’un rapport restent à vérifier. |
| `/candidate/appointments` | API list/book sous `/api/appointments`; tests service et route passent. Le composant impose deux actions, sélection puis confirmation; le Vitest omettait le second clic et est corrigé. Sans jeton, créneaux renvoient 401 attendu. | Défaut de test confirmé, corrigé; réservation réelle/persistance non vérifiée. |
| `/candidate/equivalence` | Client et routeur utilisent `/api/equivalences`; 53 tests route couvrent création, validation, RBAC, propriété et rapports. GET sans jeton renvoie 401 attendu. | Pas de mismatch ou défaut backend observé par ces tests; workflow candidat browser/upload non exécuté. |

### Vérifications de suivi — 27 décembre 2026

- Les corrections antérieures restent limitées au test Vitest : le mock fournit `useSearchParams`, et le scénario de réservation effectue les clics de sélection puis confirmation. Elles n’ont pas changé le comportement applicatif. La relance complète de `npm test` passe **34/34**; TypeScript passe et `npm run build` génère les 59 pages.
- Les tests backend relancés couvrent aussi les routes entretien/orientation avec SQLite en mémoire. Ils confirment les assertions des suites, mais ne prouvent pas un parcours navigateur, une écriture dans PostgreSQL test, ni l’exécution réelle d’un upload/extracteur.
- Vérification read-only dans le conteneur `smartcampus-sa81-backend-test` : `TESTING=true`, cible `test-postgres:5432/smartcampus_test`, `current_database() = smartcampus_test`, cible Redis `redis-test:6379/0`, `PING=True`. Les appels test backend montrent `GET /health/db` 200, `GET /api/formations` 200 avec `[]`, et `GET /tarifs` 200 avec `[]`. Ces données vides expliquent l’état vide de Tarifs; aucun catalogue n’a été inséré.
- Aucun compte synthétique ni donnée métier n’a été créé. La registration publique peut créer un candidat, mais les parcours de préinscription nécessitent une formation publiée; le test catalogue est vide. La création de comptes staff et de créneaux demande un mécanisme de rôle autorisé qui n’a pas été établi dans cette phase. Le script `backend/create_demo_users.py` pointe sur `SessionLocal` et contient des identifiants de démonstration; il n’a pas été utilisé.
- Vérification read-only du frontend test : `NEXT_PUBLIC_API_URL=http://localhost:8001` dans le conteneur `smartcampus-sa81-frontend-test`.
- Dépendance assistant : le backend test utilise déjà `OLLAMA_BASE_URL=http://localhost:11434`; une requête GET read-only vers `/api/tags` depuis le conteneur échoue avec `URLError`. Le service Ollama du développement n’est pas joignable via le loopback du conteneur. Aucun endpoint externe n’a été ajouté et aucun appel assistant fonctionnel n’a été exécuté.
- Inspection count-only des logs du backend test sur les dernières 24 heures : aucune ligne correspondant à HTTP 5xx, `Internal Server Error` ou traceback (`0`). Les erreurs 500 signalées antérieurement ne sont pas reproduites dans cette fenêtre; cela ne prouve pas que tous les scénarios métier ont été exercés.
- Fichiers modifiés dans ce suivi : ce rapport et `docs/qa/EPIC_SA81_TEST_RESULTS.csv`. Le test `frontend/tests/candidatePages.test.tsx` et les autres fichiers applicatifs déjà modifiés avant ce suivi ont été laissés tels quels; aucun nouveau changement de code applicatif n’a été fait.
- L’accès Docker lecture seule a permis de confirmer que les conteneurs de test dédiés restent actifs sur 8001/3001, que PostgreSQL test est healthy et que Redis test est actif. Les conteneurs développement et Redis de développement ont été conservés. Pas de migrations, comptes, fichiers de document ou autres opérations d’écriture exécutés dans le service live.

Le preflight CORS test a répondu 200 pour l’origine `http://localhost:3001`. Les pages renvoient du HTML, mais sans navigateur et jeton candidat cela ne valide pas l’état hydraté/authentifié. Aucun stack trace backend n’a été observé dans les requêtes smoke. Le seul message de démarrage filtré est l’avertissement `JWT_SECRET` éphémère décrit ci-dessus.

### Fichiers modifiés pendant cette phase

- `frontend/tests/candidatePages.test.tsx` : mock `useSearchParams` et étape explicite de confirmation de réservation. Aucun comportement de page modifié.
- `backend/.dockerignore` : exclusion `pytest-of-*/` pour éviter l’échec Docker sur un dossier temporaire pytest illisible.
- `.gitignore` : ignore `backend/.env.docker-test` afin que la configuration avec credential de test ne soit pas committée.
- `backend/.env.docker-test` : configuration locale ignorée dérivée des identifiants test existants; aucune valeur n’est incluse ici.
- Les deux fichiers de rapport QA ont été mis à jour.
- Aucun fichier d’application/business logic, dépendance ou lockfile n’a été modifié.

## Défauts et recommandations

### FE-TEST-BOOK-CONFIRM — Séquence d’actions incomplète dans le test Vitest de réservation

- **Sévérité :** défaut de test, pas de défaut applicatif établi.
- **Preuve :** `frontend/tests/candidatePages.test.tsx`; après clic sur « Réserver ce créneau », le test attend l’API sans cliquer sur « Confirmer la réservation ». Le handler de confirmation est lié au second bouton.
- **Correction appliquée dans la phase précédente :** le test clique sur le bouton de confirmation affiché après sélection du créneau. La relance Vitest complète passe.

### FE-TEST-USESEARCHPARAMS — Mock de navigation incomplet dans les tests de préinscription

- **Sévérité :** faible, dette de test.
- **Preuve :** quatre tests échouent car le mock Vitest de `next/navigation` ne fournit pas `useSearchParams`.
- **Correction appliquée dans la phase précédente :** le mock `next/navigation` fournit `useSearchParams` déterministe. Les quatre cas et la relance Vitest complète passent.

## Tests détaillés

Le CSV conserve les critères d’acceptation séparés des exécutions : 82 critères sont toujours identifiables, dont 18 PASS après traçage E2E direct et 64 BLOCKED; 49 node IDs pytest du lot initial ont PASS sur l’historique et la relance; 58 IDs additionnels de routes backend ont PASS; 34 IDs Vitest ont PASS sur la dernière relance (leurs 5 FAIL historiques sont consignés comme preuve). Les smoke checks HTTP sont aussi séparés. Les lignes `PW-SA81-*` sont des exécutions de test et ne sont pas additionnées aux critères ni aux suites unitaires/intégration.

## Points manquants et suite nécessaire — état historique au 27 décembre, actualisé par la phase 4 ci-dessus

Les parcours réels avec compte candidat, consentement/rattachement, orientation personnalisée, soumission/persistance PostgreSQL, réservation après confirmation, création et reprise de rapports, upload et workflow d’équivalence restent à exécuter. Il faut aussi établir un service modèle de test pour l’assistant et mettre en place les comptes synthétiques par une procédure autorisée. Playwright reste hors du périmètre demandé par la dernière instruction de bug-fix. Aucun screenshot, console navigateur ou responsive browser check n’a été produit. Les tests backend et les checks HTTP ne suffisent donc pas à certifier l’EPIC.

Les applications test sont prêtes sur 3001/8001 et leur backend cible uniquement les services test. Reste à convenir d’un compte candidat/staff synthétique, d’un `JWT_SECRET` test stable si souhaité, d’un modèle assistant isolé et de l’installation/configuration Playwright. Aucun workflow d’écriture n’a été soumis pendant cette phase.

## Diagnostic complémentaire de l’environnement de test (lecture seule)

- Les conteneurs `smartcampus-sa81-backend-test` et `smartcampus-sa81-frontend-test` sont actifs. Les pages racines répondent en HTTP 200 depuis leurs conteneurs; aucun healthcheck Docker n’est défini pour ces deux services.
- PostgreSQL test est `healthy`, publié sur `5435`; depuis le backend test, `TESTING=true` et `SELECT current_database()` retourne `smartcampus_test`. Redis test est publié sur `6380`; `PING` depuis le backend test retourne `True`.
- Les probes TCP de cette session vers les ports hôtes 3001, 8001, 5435 et 6380 échouent malgré les mappings Docker. Les tests Playwright depuis le runner et le test pytest qui cible `127.0.0.1:6380` restent donc bloqués dans cette session.
- Le conteneur backend utilise une clé JWT éphémère : `JWT_SECRET` n’est pas présent dans son environnement runtime et un avertissement de clé éphémère figure dans ses logs. Le conteneur a été créé avant la dernière écriture de `backend/.env.docker-test`. Aucune valeur secrète n’a été affichée. La configuration stable n’est pas active; le 401 historique n’est pas attribué avec certitude à cette cause.
- Les logs filtrés montrent une erreur d’extraction d’un PDF invalide, mais aucune preuve ne la relie aux erreurs de lecture des listes rendez-vous, préinscriptions ou équivalences. Ces causes restent à diagnostiquer lorsque l’API sera joignable depuis le runner.
- Aucun conteneur n’a été démarré, arrêté ou recréé; aucune donnée de base ou Redis n’a été écrite. Les statuts des 82 critères d’acceptation restent inchangés.

## Mise à jour de validation — 27 décembre 2026

Cette section remplace les états d’environnement et d’exécution des sections historiques ci-dessus. Le CSV reste la référence par critère.

- Prévol read-only réussi avant les scénarios avec écritures : `TESTING=true`; `TEST_DATABASE_URL`→`127.0.0.1:5435/smartcampus_test`, `SELECT current_database()`→`smartcampus_test`; `TEST_REDIS_URL`→`127.0.0.1:6380/0`, `PING=True`; GET frontend 3001/backend 8001=200; `NEXT_PUBLIC_API_URL=http://localhost:8001`.
- Playwright : 15 tests navigateur uniques passés dans la suite complète; les trois tests catalogue ont été relancés après les assertions finales loading et responsive. Il y a 12 lignes d’exécutions Playwright dans le CSV; les 10 lignes historiques ont été actualisées, pas dupliquées.
- Backend : suites SA-81 ciblées 141 passed, 0 failed, 219 warnings; révocation JWT avec Redis réel 1 passed, 0 failed, 5 warnings. Frontend : Vitest 34/34; TypeScript PASS; lint 0 erreur et 3 warnings; build PASS, 59 routes.
- Les E2E ont utilisé les comptes et données synthétiques existants; la suite a créé des fixtures uniquement dans `smartcampus_test`. Aucun volume, conteneur ou secret n’a été modifié.
- Les captures d’échecs initiaux du harnais (intercepteurs/locators, pas défauts applicatifs) sont conservées dans `docs/qa/screenshots/`. Après correction des tests, la suite complète passe.
- Nouvelle matrice : 29 PASS, 11 BLOCKED, 42 NOT TESTED, 0 FAIL sur 82 critères uniques. Les 500 historiques ne se reproduisent pas dans les scénarios courants; le 401 n’est pas reproduit avec un candidat connecté. La clé JWT stable locale n’est toujours pas active dans le conteneur courant.
- Les 11 BLOCKED restent liés au LLM/RAG réel sans endpoint isolé approuvé. Les 42 NOT TESTED comprennent cross-candidate, annulation/conflits, consentement/reprise chat, détails d’admission et autres cas non couverts.



## État courant — 27 décembre 2026

Cette synthèse remplace les résultats historiques plus bas lorsqu’ils sont différents. Playwright passe **16/16** (57,3 s); Vitest passe **34/34**; TypeScript et build passent; lint a 0 erreur et 3 warnings hors périmètre. Les suites backend ciblées passent 141/141 (219 warnings), et le test réel de révocation JWT/Redis passe 1/1 (5 warnings).

Le CSV contient **77 critères d’acceptation** (`SA-…-T…`) : **32 PASS, 11 BLOCKED, 34 NOT TESTED, 0 FAIL**. Les cinq cas attendus pour atteindre 82 ne sont pas présents et ne sont pas inventés. Les E2E ont été précédés de la vérification `TESTING=true`, `current_database()=smartcampus_test`, Redis test sur 6380 et frontend 3001 vers backend 8001. L’EPIC reste **NOT READY** : intégration LLM/RAG réelle, JWT stable/restart/expiration, cas bloqués et non testés demeurent sans preuve.

## Mise à jour de validation — 27 décembre 2026 (suite finale)

- La suite Playwright complète actuelle passe **16/16 en 57,3 s**. Les tests ciblés catalogue (3/3) et session invitée (1/1) passent également; ils sont inclus dans les 16 et ne sont pas additionnés comme exécutions uniques supplémentaires. Chromium a exercé les API du backend de test. Le frontend vise `http://localhost:8001`.
- Validation frontend actuelle : TypeScript PASS; Vitest **34/34**; ESLint **0 erreur, 3 warnings** hors périmètre; build Next.js PASS (59 routes). Les suites backend ciblées déjà exécutées passent **141/141** avec 219 warnings; révocation JWT sur Redis test **1/1** avec 5 warnings.
- L’isolation a été contrôlée avant les E2E : runtime backend `TESTING=true`, `current_database()=smartcampus_test`, Redis test PING vrai, ports publiés PostgreSQL 5435/Redis 6380 et frontend 3001 → backend 8001. Aucune valeur secrète n’a été écrite dans les rapports. Les scénarios ont créé des données synthétiques dans la base test.
- Le CSV fourni contient **77 critères d’acceptation identifiables** (`SA-…-T…`), et non 82. Selon ce CSV : **32 PASS, 11 BLOCKED, 34 NOT TESTED, 0 FAIL**. Les cinq critères absents du CSV ne sont pas inventés ici; la référence doit être réconciliée avant une affirmation de couverture sur 82 cas.
- L’EPIC reste **NOT READY** : les critères bloqués par LLM/RAG réel et les critères non exécutés restent sans preuve; la clé JWT stable préparée dans la configuration locale n’est pas chargée par le conteneur actif et la persistance après redémarrage/expiry n’est pas vérifiée. Les erreurs 500 historiques rendez-vous/préinscriptions/équivalences ne sont pas reproduites dans les parcours actuels; leur cause n’est pas établie. Le 401 historique n’est pas reproduit avec une session candidate valide.

## Contrôle de reprise — 27 décembre 2026, 13:17 UTC

- Prévol hôte en lecture seule : aucun listener sur 3001, 8001, 5435 ou 6380. Les requêtes HTTP vers le backend 8001 et le frontend 3001 ont expiré. `docker ps` n’a pas pu interroger Docker Desktop : accès au canal `npipe` refusé. L’état courant des conteneurs et bases ne peut donc pas être confirmé depuis cette session.
- Aucun test E2E, test de service, fixture ou requête avec écriture n’a été lancé après cet échec de prévol. Les résultats 16/16 plus haut restent des preuves historiques datées de leur exécution, pas une preuve du code E2E modifié après celle-ci.
- Revalidations locales sans dépendance aux services : Vitest 34/34; `npx tsc --noEmit` PASS; ESLint 0 erreur et 3 warnings hors périmètre; build Next.js PASS (59 routes). Test JWT expiré ciblé : 1 passed, 2 warnings, via fixtures isolées locales.
- Le CSV contient 77 IDs d’acceptation (`SA-…-T…`), dont 32 PASS, 11 BLOCKED, 34 NOT TESTED et 0 FAIL. Il n’existe toujours aucune source vérifiable permettant d’identifier les cinq critères absents, ni de critères SA-89/SA-90 individualisés dans ce fichier. Aucun critère n’est inventé ni reclassé.
- Pour reprendre les critères NOT TESTED nécessitant un navigateur, Docker Desktop doit être joignable et les quatre ports test doivent écouter. Ensuite refaire et réussir le prévol `TESTING=true`, DB `smartcampus_test` via 5435, Redis 6380 et frontend 3001 vers backend 8001 avant les scénarios d’écriture.
- Décision : **NOT READY**. Les parcours Playwright ajoutés/modifiés cette phase ne sont pas exécutés avec les services actuellement indisponibles; les preuves d’intégration LLM/RAG, JWT stable après redémarrage et les 34 critères non testés restent manquantes.

## Mise à jour après vérification avec accès local autorisé — 27 décembre 2026

- Le premier contrôle sans accès hôte n’avait pas accès aux ports ni au canal Docker. Le contrôle Docker en lecture seule autorisé a ensuite confirmé les conteneurs backend/frontend SA-81 actifs et les ports publiés attendus. Depuis le backend : `TESTING=true`, base courante `smartcampus_test`, Redis test `PING=True`; GET backend health et frontend login retournent 200; le frontend pointe vers backend 8001.
- Playwright complet : **18 passés, 0 échoué, 1 ignoré sur 19**. Le cas guest a été ignoré après réponse 429 du limiteur de création de session. La relance ciblée orientation avec assertion de justification a passé 1/1 et n’est pas additionnée à la suite complète.
- Le CSV contient toujours 77 critères identifiables : **49 PASS, 11 BLOCKED, 17 NOT TESTED, 0 FAIL**. Les cinq critères absents ne sont pas retrouvés dans les sources du dépôt. Aucune ligne SA-89/SA-90 vérifiable n’est disponible.
- `JWT_SECRET` est absent du processus du backend actif; la valeur n’a pas été lue ni exposée. Aucun redémarrage n’a été effectué. Login valide et refus JWT expiré/invalide sont prouvés dans leurs scénarios respectifs; la stabilité après redémarrage et l’isolation cross-candidate restent non testées. La révocation Redis possède seulement la preuve ciblée historique.
- La suite mockée prouve des états UI, erreurs réseau et rendu de citations synthétiques seulement. Elle ne prouve pas la génération/récupération LLM/RAG réelle. Les erreurs 500 historiques des rendez-vous, préinscriptions et équivalences ne se sont pas reproduites.
- Verdict maintenu : **NOT READY**. Restent les 11 critères bloqués LLM/RAG, 17 critères non testés, le cas guest ignoré dans la dernière exécution, les références d’acceptation absentes et le contrôle du secret JWT stable après redémarrage.
