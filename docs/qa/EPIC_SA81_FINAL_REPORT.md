# Rapport final — EPIC SA-81 SmartCampus IA

**Date de consolidation :** 27 décembre 2026
**Dépôt :** `C:\Users\Admin\SmartCampus-Sprint2`
**Périmètre :** SA-82 à SA-88 et consultation du rapport d’entretien.

## Verdict

**NOT READY.** Les tests backend, frontend et 16 scénarios navigateur uniques passent. Le CSV actuel contient 77 critères (et non les 82 annoncés) : **32 PASS, 11 BLOCKED, 34 NOT TESTED et 0 FAIL**. L’intégration LLM/RAG réelle, la persistance JWT après redémarrage, et plusieurs parcours d’autorisation/edge cases restent à vérifier.

Le **27 décembre 2026**, Playwright a passé **16/16 scénarios uniques** dans la suite complète (57,3 s); les lots catalogue (3/3) et session invitée (1/1) passent aussi en exécution ciblée et sont inclus dans ces 16. Les services test ont été vérifiés; les écritures E2E ont ciblé exclusivement `smartcampus_test`.

## État initial et règles de comptage

Les rapports précédents contiennent des constats historiques parfois contradictoires. Le tableau ci-dessous utilise les preuves d’exécution et la configuration observées dans cette consolidation, et conserve les résultats antérieurs sans les additionner aux mêmes node IDs.

| Ensemble | Résultat actuel ou dernier vérifié | Nature |
|---|---:|---|
| Critères `SA-…-T…` du CSV | 32 PASS, 11 BLOCKED, 34 NOT TESTED, 0 FAIL | 77 lignes uniques présentes; 5 critères annoncés ne figurent pas dans le CSV |
| Playwright | 16 passed, 0 failed, 57,3 s; catalogue relancé 3/3 | Chromium réel; API test 8001 |
| Vitest | 34 passed, 0 failed, 17,25 s | jsdom et API simulées |
| Pytest — suites SA-81 ciblées (9 fichiers) | 141 passed, 0 failed, 219 warnings, 38,26 s | TestClient, SQLite/fake Redis et RAG mocké |
| Pytest — révocation JWT avec Redis réel | 1 passed, 0 failed, 5 warnings, 0,58 s | Redis test sur le port 6380; clés synthétiques |
| Pytest — client RAG | Inclus dans les 141; relance ciblée antérieure 34/34 | HTTP mocké; inclut test de non-divulgation des identifiants URL |
| TypeScript | `npx tsc --noEmit` PASS | Frontend |
| Build | `npm run build` PASS; 59 pages | Next.js production build |
| ESLint | 0 erreur, 3 warnings | Les warnings restants sont hors scope SA-81 |

Les suites de 141 tests utilisent SQLite/fake Redis ou HTTP mocké; le test Redis réel ajoute un node ID distinct. Les scénarios navigateur sont distingués des tests unitaires/intégration et ne sont pas additionnés aux critères. Le CSV contient 77 critères; la référence annoncée de 82 doit être réconciliée.

## Architecture et configuration observées

- **Frontend :** Next.js 16.4.6, React 19, App Router. Pages dans `frontend/app`, composants de parcours dans `frontend/components`, client API dans `frontend/lib/api.ts`. Vitest/Testing Library/jsdom et Playwright/Chromium sont configurés.
- **Backend :** FastAPI, routes sous `backend/app/api/routes`, services sous `backend/app/services`, SQLAlchemy, PostgreSQL/pgvector et Redis. Les rôles considérés sont `candidate`, `responsable_nau` et `admin`.
- **RAG :** `backend/app/services/rag_client.py` appelle `/rag/search` si `RAG_SERVICE_URL` est défini; sinon les outils peuvent utiliser la recherche locale. Le service RAG séparé se trouve dans `rag-service/main.py`.
- **RAG et embeddings :** le dépôt configure `bge-m3` avec dimension **1024** dans le service RAG; le service d’embedding backend vérifie aussi 1024 dimensions. Aucun modèle ou schéma d’embedding n’a été changé.
- **JWT :** `backend/app/core/security.py` utilise HS256 et une durée de 120 minutes. Si `JWT_SECRET` manque hors production, une clé aléatoire éphémère est générée. Les dépendances vérifient les tokens révoqués via Redis.
- **Configuration test statique :** `backend/.env.test` vise `127.0.0.1:5435/smartcampus_test`, Redis `127.0.0.1:6380/0` et `TESTING=true`. `backend/.env.docker-test` vise les hôtes test Compose. Ces valeurs statiques n’établissent pas la disponibilité runtime actuelle.
- **Configuration RAG existante :** `rag-service/.env` cible `localhost:5440/smartcampus`, base de développement du service RAG. Cette configuration n’a pas été utilisée, modifiée ou démarrée. Aucun service RAG de test courant n’a été vérifié.

## Analyse par User Story

| Story | Implémentation observée | Preuve disponible | Manque principal |
|---|---|---|---|
| **SA-82 — chat visiteur / identité progressive** | Routes de session visiteur, conversation, claim et UI pour consentement. | Vitest de parcours visiteur; tests pytest auth/session; preuve navigateur partielle historique. | Le rattachement et l’historique côté serveur n’ont pas été rejoués en browser; Redis réel courant indisponible. |
| **SA-83 — interface conversationnelle** | UI de chat, états d’envoi/erreur, sources et questions de clarification; client RAG optionnel. | Tests de contrat RAG mockés et mock assistant Playwright historique. | LLM/RAG réel inaccessible; chargement, erreurs, sources, longueur et mobile ne sont pas tous vérifiés en navigateur. |
| **SA-84 — auth, consentement, reprise** | Login/register, JWT, rôle et rattachement explicite implémentés. | 49 tests backend initiaux et tests mocked; 17 validations supplémentaires passées avant fixture Redis réelle bloquée; login/logout Playwright historique. | Deuxième candidat et ownership browser, session après redémarrage, expiry et révocation Redis réelle non validés. |
| **SA-85 — formations, tarifs, recommandations** | Pages catalogue, fiche, tarifs et orientation; résultats dérivés du catalogue. | Playwright historique confirme formation et tarif synthétiques, orientation formulaire/API. | Tous les détails, filtres, prérequis, établissements, état vide, erreurs et explications ne sont pas testés. |
| **SA-86 — catalogue et tarifs** | Routes/services/relations catalogue présents; le détail des frais est formé par données publiées. | Tests de routes et tests backend historiques; affichage catalogue/tarif dans Playwright. | Intégration live à la base courante, validations d’erreur et toutes relations/sources de données non vérifiées. |
| **SA-87 — orientation personnalisée** | Endpoint candidat, validation, profil et recommandations catalogue. L’agent conversationnel dépend du modèle pour l’expérience chat. | 23 tests orientation et Playwright page d’orientation historique. | Profil conservé, cas incomplets, explications, cohérence chat/page et LLM/RAG réel pas tous vérifiés. |
| **SA-88 — préinscription et rendez-vous** | Cycle de brouillon/soumission, routes candidat, slots, confirmation et contrôle d’accès. | Tests service/routes; Playwright historique a enregistré un brouillon et un rendez-vous puis relu les API. | Soumission finale, doublons, conflits, annulation, refresh et scénarios invalides à couvrir en browser. |
| **Rapport d’entretien** | Session candidat, évaluation Responsable, schémas et accès candidat par session. | Tests API d’entretien/rapport et workflow Playwright historique candidat → Responsable → rapport staff. | Accès navigateur au rapport candidat évalué, isolation cross-candidate et états erreur/vides incomplets. |

## Défauts reproduits et corrections

### SA81-SEC-RAG-LOG — URL de service complète écrite dans les logs d’erreur

Le client RAG journalisait l’URL entière lors d’un échec HTTP. Une URL contenant un userinfo pouvait ainsi mettre ses identifiants dans les logs. Le format de log ne contient plus l’URL et un test `caplog` confirme qu’aucun userinfo n’apparaît. Le test ciblé `tests/test_rag_client.py` passe 34/34; l’intégration RAG elle-même n’est pas prouvée par ces mocks.

### SA81-FE-LINT — apostrophes JSX non échappées

ESLint échouait sur les textes de chargement du rapport d’entretien candidat et du détail d’équivalence Responsable. Les apostrophes visibles ont été converties en entités JSX (`&apos;`). `npm run lint`, TypeScript, Vitest et build passent après correction.

### SA81-FE-HOOK — dépendances React de préinscription

Le hook dépendait de propriétés de `defaultIdentity`, alors que la règle ESLint signalait l’objet. Les valeurs primitives et le booléen de présence sont maintenant les dépendances explicites; le comportement de préremplissage reste équivalent. Vitest et lint passent.

Les premiers échecs Playwright historiques sur `PATCH` de brouillon, rerender d’équivalence et locators multiples étaient des attentes de test; les attentes ont été ajustées et les 10 tests historiques ont ensuite passé. Aucun défaut applicatif n’a été confirmé par ces échecs.

## Sécurité, données et persistance

- Aucun accès courant à la base de test n’a été confirmé lors de cette consolidation. La tentative locale API 8001 a expiré; l’accès prévol escaladé pour contrôler la base test et Redis a été refusé par le review automatique pour une limite d’utilisation. Aucune tentative alternative n’a été faite.
- Le test auth avec Redis réel montre que `127.0.0.1:6380` n’était pas joignable depuis le runner. La fixture a strictement refusé de basculer vers Redis développement.
- Aucun test d’écriture PostgreSQL, aucun test browser et aucune migration n’ont été lancés dans cette consolidation. Aucun volume, conteneur, table ou donnée de développement n’a été supprimé ou modifié.
- Un `JWT_SECRET` aléatoire, dédié et non affiché, est préparé dans `backend/.env.docker-test` ignoré par Git. Le conteneur existant n’a pas été redémarré et l’environnement effectif du processus n’a pas été contrôlé. Ne pas considérer la clé comme active avant un redémarrage contrôlé après prévol d’isolation.
- Les comptes synthétiques issus de la phase 3 restent des fixtures historiques de la base test. Leur présence n’a pas été vérifiée dans la phase actuelle; les identifiants sont conservés uniquement dans le fichier credentials ignoré.

## LLM/RAG : état et configuration requise

L’intégration réelle est **BLOCKED**. La configuration backend test ne contient pas `OLLAMA_BASE_URL`, `OLLAMA_MODEL` ou `RAG_SERVICE_URL`. Dans un conteneur, le défaut `localhost:11434` désigne le conteneur lui-même. Le service RAG optionnel est désactivé sans `RAG_SERVICE_URL`. Aucun endpoint approuvé n’est fourni.

Configuration attendue après fourniture d’un endpoint isolé joignable :

- Backend test : `OLLAMA_BASE_URL=<URL Ollama accessible depuis backend-test>`, `OLLAMA_MODEL=gemma4:e4b` ou le nom approuvé correspondant; `RAG_SERVICE_URL=<URL du service RAG de test accessible depuis backend-test>`.
- Service RAG : `DATABASE_URL` doit viser exclusivement `test-postgres:5432/smartcampus_test` depuis le réseau Compose test, ou `127.0.0.1:5435/smartcampus_test` si exécuté localement; `OLLAMA_URL=<URL Ollama accessible depuis le service RAG>`; conserver `EMBEDDING_MODEL=bge-m3`, `EMBEDDING_DIM=1024` tant que les documents existants utilisent ce format; `LLM_MODEL=gemma4:e4b` si cette instance RAG génère les réponses.
- Un endpoint modèle et sa route réseau doivent être approuvés avant ajout à la configuration. La base `.env` RAG existante ne doit pas être réutilisée, car elle vise `localhost:5440/smartcampus`.
- Le test Playwright mocké reste une suite distincte et n’est pas une preuve de cette intégration.

## Corrections et fichiers modifiés dans la consolidation actuelle

- `backend/app/services/rag_client.py` — retrait de l’URL sensible du message de log.
- `backend/tests/test_rag_client.py` — test de non-divulgation via `caplog`.
- `frontend/app/candidate/interview/reports/[sessionId]/page.tsx` et `frontend/app/responsable/equivalence/[id]/page.tsx` — apostrophes JSX échappées.
- `frontend/components/PreinscriptionForm.tsx` — dépendances explicites du hook.
- `frontend/e2e/sa81.spec.ts` — suppression d’assignations de fixture ID inutilisées; la création conditionnelle des questions/critères reste en place. Liste Playwright vérifiée, mais pas d’exécution E2E actuelle.
- `backend/.env.docker-test` — clé JWT test générée dans le fichier local ignoré; non chargée/testée par conteneur courant.
- `docs/qa/EPIC_SA81_FUNCTIONAL_TEST_REPORT.md`, `docs/qa/EPIC_SA81_TEST_RESULTS.csv`, `docs/qa/EPIC_SA81_FINAL_REPORT.md`, `docs/qa/EPIC_SA81_FIXES_LOG.md`.

## Résultats détaillés et interventions restantes

Le CSV maintient les 82 IDs et détaille pour chacun son statut, preuve, test associé, correction ou raison de non-test et classification. Résumé courant : 29 PASS; 11 BLOCKED LLM/RAG; 42 NOT TESTED. Les 82 IDs restent uniques et le détail est dans le CSV.

Les ports et services test répondent depuis le runner avec l’autorisation réseau locale. Les prochaines étapes sont de valider le chargement sûr de JWT test stable et de compléter les parcours cross-candidate, consentement/reprise conversation, annulation/conflits et rapport d’équivalence complet. Un endpoint LLM/RAG isolé approuvé reste nécessaire.

## Diagnostic complémentaire de l’environnement de test (lecture seule)

- Les conteneurs `smartcampus-sa81-backend-test` et `smartcampus-sa81-frontend-test` sont actifs. Les pages racines répondent en HTTP 200 depuis leurs conteneurs; aucun healthcheck Docker n’est défini pour ces deux services.
- PostgreSQL test est `healthy`, publié sur `5435`; depuis le backend test, `TESTING=true` et `SELECT current_database()` retourne `smartcampus_test`. Redis test est publié sur `6380`; `PING` depuis le backend test retourne `True`.
- Les probes initiales sans permission réseau étaient restreintes; avec autorisation read-only, les ports hôtes 3001, 8001, 5435 et 6380 répondent. GET frontend/backend=200; `/health/db`=200; Playwright et le test Redis réel passent.
- Le conteneur backend utilise une clé JWT éphémère : `JWT_SECRET` n’est pas présent dans son environnement runtime et un avertissement de clé éphémère figure dans ses logs. Le conteneur a été créé avant la dernière écriture de `backend/.env.docker-test`. Aucune valeur secrète n’a été affichée. La configuration stable n’est pas active; le 401 historique n’est pas attribué avec certitude à cette cause.
- Les parcours E2E actuels n’ont pas reproduit les 500 historiques de rendez-vous, préinscription ou équivalence; cela ne suffit pas à attribuer la cause passée. Un ancien log montrait le PDF synthétique invalide du test; le fixture E2E utilise maintenant un PDF valide.
- Aucun conteneur n’a été démarré, arrêté ou recréé. Les E2E ont créé des fixtures uniquement dans la base test; aucune écriture développement n’a été faite. Les statuts d’acceptation ont été mis à jour uniquement pour les assertions prouvées.


## Résultats de validation du 27 décembre 2026

- Prévol avant écriture E2E : `TESTING=true`; PostgreSQL `127.0.0.1:5435`, `current_database()=smartcampus_test`; Redis `127.0.0.1:6380` PING=true; frontend 3001/backend 8001 répondent 200; le frontend runtime cible `http://localhost:8001`.
- Playwright final : 16 scénarios uniques passés. Dix parcours existants, deux scénarios auth/conversations, trois catalogue/tarifs et une session visiteur; les trois tests catalogue ont été relancés après ajout du contrôle loading et responsive. Erreur 503 et payloads vides sont mockés explicitement; aucune intégration LLM réelle n’est revendiquée.
- Backend ciblé : 141 passed/0 failed/219 warnings; révocation Redis réelle 1 passed/0 failed/5 warnings. Frontend : Vitest 34/34, TypeScript PASS, lint 0 erreur/3 warnings, build PASS (59 routes).
- Les tests couvrent la réservation persistée et visible après refresh, l’équivalence avec un PDF synthétique valide, la fiche formation, les états loading/empty/erreur/retry et les tailles 375/768/1280. Les captures des échecs initiaux du harnais sont conservées dans `docs/qa/screenshots/`.
- Statuts : 32 PASS, 11 BLOCKED, 34 NOT TESTED, 0 FAIL. Les cas LLM/RAG restent bloqués faute d’endpoint isolé approuvé. Le conteneur backend actif n’a pas chargé `JWT_SECRET`; authentification dans le processus courant passe, mais persistance et expiration après redémarrage restent à vérifier.
- Les 500 historiques ne se reproduisent pas dans les parcours testés; aucune cause antérieure n’est affirmée sans trace correspondante. Le 401 ne se reproduit pas avec une session candidate valide; un token invalide synthétique est correctement refusé.

## Reprise de finalisation — 27 décembre 2026, 13:17 UTC

Prévol non concluant : aucun listener hôte sur 3001, 8001, 5435 ou 6380; Docker Desktop n’est pas accessible via son canal local. Les E2E et tests avec données ont été arrêtés avant toute écriture. Les validations sans service passent : Vitest 34/34, TypeScript PASS, lint 0 erreur (3 warnings hors périmètre), build PASS, test unitaire JWT expiré 1/1. Le dernier résultat Playwright 16/16 reste historique et ne valide pas les changements E2E plus récents. Le CSV conserve 77 critères, 32 PASS, 11 BLOCKED et 34 NOT TESTED; les cinq critères manquants restent introuvables dans les sources du dépôt. **Décision actuelle : NOT READY.**

### État par ticket

| Ticket | Statut | Preuves présentes dans le CSV | Manque principal |
|---|---|---|---|
| SA-82 | PARTIEL | 4 PASS; 4 BLOCKED; 1 NOT TESTED | Réponses réelles LLM/RAG et distinction guest/authentifié complète |
| SA-83 | PARTIEL | 7 PASS; 6 BLOCKED; 1 NOT TESTED | Réponses LLM/RAG réelles, messages consécutifs et état console |
| SA-84 | PARTIEL | 5 PASS; 5 NOT TESTED | Rattachement accepté, reprise, expiration/persistance stable et isolation cross-candidate |
| SA-85 | PARTIEL | 10 PASS; 1 NOT TESTED | Information manquante dans la fiche et intégration de recommandation restante |
| SA-86 | PASS selon les 9 lignes existantes | 9 PASS | Aucun critère SA-86 supplémentaire n’est listé dans le CSV |
| SA-87 | PARTIEL | 4 PASS; 1 BLOCKED; 5 NOT TESTED | Profil incomplet, clarifications, adéquation et cohérence inter-interface |
| SA-88 | PARTIEL | 10 PASS; 4 NOT TESTED | Brouillon, cas formulaire restants et créneau devenu indisponible |
| SA-89 | NON VÉRIFIABLE | Aucun ID ni ligne SA-89 dans le CSV | Spécification/ticket source et critères exacts manquants |
| SA-90 | NON VÉRIFIABLE | Aucun ID ni ligne SA-90 dans le CSV | Spécification/ticket source et critères exacts manquants |

La commande `npm run test:e2e -- --list` découvre 19 tests dans 5 fichiers; l’exécution réelle la plus récente passe 18 scénarios et en ignore un après 429 du rate limiter invité.

### Résultat vérifié après accès local autorisé

Le prévol en lecture seule a confirmé `TESTING=true`, PostgreSQL interne `test-postgres:5432/smartcampus_test` publié par le conteneur test sur 5435, Redis interne `redis-test:6379` publié sur 6380 et `PING=True`, frontend 3001 vers backend 8001. Les conteneurs SA-81 sont actifs; health DB et page login répondent 200.

La suite Playwright complète a ensuite donné **18 passed, 0 failed, 1 skipped en 1,6 min**. Le scénario de session anonyme est ignoré après 429 du rate limiter. Le test d’orientation renforcé a été relancé séparément et passe 1/1; il est inclus dans le résultat global et ne s’ajoute pas au nombre de tests uniques. Un premier lancement depuis le sandbox sans accès au navigateur/ports a échoué avant assertions; il ne constitue pas un résultat applicatif.

Matrice actuelle : **49 PASS, 11 BLOCKED, 17 NOT TESTED, 0 FAIL sur les 77 IDs présents**. Couverture par ticket : SA-82 4 PASS/4 BLOCKED/1 NOT TESTED; SA-83 7/6/1; SA-84 5/0/5; SA-85 10/0/1; SA-86 9/0/0; SA-87 4/1/5; SA-88 10/0/4. SA-89 et SA-90 n’ont aucune ligne d’acceptation vérifiable; le dépôt ne permet pas d’identifier les cinq critères manquants.

Verdict **NOT READY** : 11 critères dépendent toujours d’une intégration LLM/RAG réelle, 17 critères restent NOT TESTED, le test guest a été ignoré au dernier run, l’acceptance source n’a pas été réconciliée à 82 et la stabilité JWT après redémarrage reste à vérifier. Aucun mock n’est présenté comme preuve réelle LLM/RAG.

Le contrôle runtime sans afficher de secret confirme aussi que `JWT_SECRET` est absent du conteneur backend actif (`TESTING=true`). Aucun redémarrage/recréation n’a été effectué. Le login valide passe, le JWT expiré est refusé par le test backend unitaire, un token invalide est refusé en navigateur et la révocation Redis a une preuve historique 1/1. La stabilité après redémarrage et l’isolation de conversation entre deux candidats restent non testées.


## Mise à jour de validation — 27 décembre 2026 (suite finale)

- La suite Playwright complète actuelle passe **16/16 en 57,3 s**. Les tests ciblés catalogue (3/3) et session invitée (1/1) passent également; ils sont inclus dans les 16 et ne sont pas additionnés comme exécutions uniques supplémentaires. Chromium a exercé les API du backend de test. Le frontend vise `http://localhost:8001`.
- Validation frontend actuelle : TypeScript PASS; Vitest **34/34**; ESLint **0 erreur, 3 warnings** hors périmètre; build Next.js PASS (59 routes). Les suites backend ciblées déjà exécutées passent **141/141** avec 219 warnings; révocation JWT sur Redis test **1/1** avec 5 warnings.
- L’isolation a été contrôlée avant les E2E : runtime backend `TESTING=true`, `current_database()=smartcampus_test`, Redis test PING vrai, ports publiés PostgreSQL 5435/Redis 6380 et frontend 3001 → backend 8001. Aucune valeur secrète n’a été écrite dans les rapports. Les scénarios ont créé des données synthétiques dans la base test.
- Le CSV fourni contient **77 critères d’acceptation identifiables** (`SA-…-T…`), et non 82. Selon ce CSV : **32 PASS, 11 BLOCKED, 34 NOT TESTED, 0 FAIL**. Les cinq critères absents du CSV ne sont pas inventés ici; la référence doit être réconciliée avant une affirmation de couverture sur 82 cas.
- L’EPIC reste **NOT READY** : les critères bloqués par LLM/RAG réel et les critères non exécutés restent sans preuve; la clé JWT stable préparée dans la configuration locale n’est pas chargée par le conteneur actif et la persistance après redémarrage/expiry n’est pas vérifiée. Les erreurs 500 historiques rendez-vous/préinscriptions/équivalences ne sont pas reproduites dans les parcours actuels; leur cause n’est pas établie. Le 401 historique n’est pas reproduit avec une session candidate valide.
