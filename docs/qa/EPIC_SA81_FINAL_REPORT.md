# Rapport final — EPIC SA-81 SmartCampus IA

**Date de consolidation :** 25 janvier 2027
**Dépôt :** `C:\Users\Admin\SmartCampus-Sprint2`
**Périmètre :** SA-82 à SA-88 et consultation du rapport d’entretien.

## Verdict

**NOT READY.** Le dépôt contient les principaux parcours et des suites unitaires/API passent, mais les preuves n’établissent pas que les 82 critères sont tous fonctionnels. La matrice compte **18 PASS, 11 BLOCKED, 53 NOT TESTED et 0 FAIL**. Le service LLM/RAG réel, l’accès PostgreSQL/Redis courant et plusieurs workflows navigateur restent à vérifier.

Les **10 tests Playwright** passés le 27 décembre 2026 restent la dernière exécution browser complète vérifiée. Ils n’ont pas été relancés dans la consolidation actuelle : le backend local a expiré et le prévol d’accès test a été refusé par le review automatique pour une limite d’utilisation. Cette décision n’est pas une détermination de risque. Aucun nouveau test d’écriture PostgreSQL n’a donc été exécuté.

## État initial et règles de comptage

Les rapports précédents contiennent des constats historiques parfois contradictoires. Le tableau ci-dessous utilise les preuves d’exécution et la configuration observées dans cette consolidation, et conserve les résultats antérieurs sans les additionner aux mêmes node IDs.

| Ensemble | Résultat actuel ou dernier vérifié | Nature |
|---|---:|---|
| Critères d’acceptation SA-82 à SA-88 / rapport | 18 PASS, 11 BLOCKED, 53 NOT TESTED, 0 FAIL | 82 cas uniques, tous conservés dans le CSV |
| Playwright | 10 passed, 0 failed, 38,3 s (27/12/2026) | Chromium réel; pas relancé maintenant |
| Vitest | 34 passed, 0 failed, 16,54 s | jsdom et API simulées |
| Pytest — orientation, rapport, services préinscription/rendez-vous, chat/RAG | 49 passed, 0 failed, 58 warnings, 14,17 s | TestClient et SQLite/fake Redis |
| Pytest — routes préinscription, rendez-vous, équivalence | 58 passed, 0 failed, 161 warnings, 22,02 s | TestClient et SQLite isolé |
| Pytest — client RAG | 34 passed, 0 failed, 0,41 s | HTTP mocké; inclut test de non-divulgation des identifiants URL |
| Pytest — validation avec Redis réel | 17 passed, puis 1 erreur de fixture | La fixture Redis `127.0.0.1:6380` a expiré; test de révocation non exécuté |
| TypeScript | `npx tsc --noEmit` PASS | Frontend |
| Build | `npm run build` PASS; 59 pages | Next.js production build |
| ESLint | 0 erreur, 3 warnings | Les warnings restants sont hors scope SA-81 |

Les 49 et 58 tests avaient déjà été rapportés antérieurement; ces relances utilisent les mêmes node IDs et ne créent pas de nouveaux cas. Le client RAG ajoute 34 node IDs distincts et la validation auth fournit 17 tests passés distincts. Les tests TestClient/SQLite, les mocks Vitest, les tests Playwright et les intégrations live sont distingués dans le CSV. Les 10 lignes `PW-SA81-*` décrivent les exécutions et ne s’ajoutent pas aux 82 critères.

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

Le CSV maintient les 82 IDs et détaille pour chacun son statut, preuve, test associé, correction ou raison de non-test et classification. Résumé : 18 PASS; 11 BLOCKED LLM/RAG; 17 NOT TESTED faute de fixtures/comptes/dataset adéquats; 36 NOT TESTED faute d’exécution navigateur directe.

Pour avancer, une intervention manuelle est requise afin de rétablir/autoriser les services test sur les ports 5435/6380/8001/3001, contrôler les cibles effectives, puis relancer avec prévol frais. Un opérateur doit aussi fournir un endpoint Ollama/RAG de test approuvé. Après ça, il faudra redémarrer uniquement le backend test pour charger le JWT test dédié, puis vérifier token, redémarrage et expiry. Les tests E2E supplémentaires devront couvrir mobile/tablette, erreurs et loading/empty, rapport candidat évalué, cross-candidate, validation, conflits et annulation, sans supprimer de fixtures.
