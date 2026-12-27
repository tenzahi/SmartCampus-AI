# Journal des corrections — EPIC SA-81

Ce journal liste uniquement les modifications effectuées dans la consolidation du 25 janvier 2027. Les changements des phases précédentes restent décrits comme résultats historiques dans le rapport fonctionnel.

| ID | Problème | Cause | Fichier(s) modifié(s) | Correction | Test de validation | Résultat |
|---|---|---|---|---|---|---|
| SA81-SEC-RAG-LOG | Une URL RAG complète était incluse dans un log d’échec HTTP. | Le message de `logger.exception` interpolait `settings.rag_service_url`; une URL avec userinfo aurait pu exposer des identifiants. | `backend/app/services/rag_client.py`; `backend/tests/test_rag_client.py` | Retrait de l’URL du message de log; ajout d’un test `caplog` avec userinfo synthétique qui vérifie qu’aucune partie credential ne paraît. | `backend/.venv\Scripts\python.exe -m pytest tests/test_rag_client.py -q` | 34 passed, 0 failed, 0.41 s. RAG réel non testé. |
| SA81-FE-LINT-01 | ESLint échouait sur un texte de chargement du détail de rapport candidat. | Apostrophe littérale dans du texte JSX. | `frontend/app/candidate/interview/reports/[sessionId]/page.tsx` | Texte échappé avec `&apos;`, rendu visible inchangé. | `npm run lint`; `npx tsc --noEmit`; `npm run build` | 0 erreur ESLint; TS PASS; build PASS. |
| SA81-FE-LINT-02 | ESLint échouait sur un texte de chargement d’équivalence Responsable. | Apostrophe littérale dans du texte JSX. | `frontend/app/responsable/equivalence/[id]/page.tsx` | Texte échappé avec `&apos;`, rendu visible inchangé. | `npm run lint`; `npx tsc --noEmit`; `npm run build` | 0 erreur ESLint; TS PASS; build PASS. |
| SA81-FE-HOOK | ESLint signalait `defaultIdentity` comme dépendance absente dans le hook de chargement préinscription. | Le hook lisait un objet optionnel et dépendait de ses propriétés séparées. | `frontend/components/PreinscriptionForm.tsx` | Extraction des trois valeurs primitives et de la présence d’identité; dépendances explicites, logique de préremplissage conservée. | `npm test`; `npm run lint`; `npx tsc --noEmit`; `npm run build` | Vitest 34/34; lint 0 erreur (3 warnings hors scope); TS PASS; build PASS. |
| SA81-E2E-LINT | Deux IDs de questions/critères étaient assignés mais jamais lus dans le setup Playwright. | Les tests n’emploient pas ces IDs; le setup ne vérifie que présence/création avant d’ouvrir un entretien. | `frontend/e2e/sa81.spec.ts` | Retrait des variables/assignations inutilisées; requêtes de présence et création conditionnelle conservées. | `npm run test:e2e -- --list` | 10 tests listés. Exécution browser non relancée dans cette consolidation faute d’accès au backend/DB test. |
| SA81-JWT-TEST-CONFIG | L’environnement test reposait auparavant sur une clé éphémère au démarrage. | `JWT_SECRET` absent de la configuration Docker test locale. | `backend/.env.docker-test` (ignoré par Git) | Ajout d’une clé aléatoire de test; valeur non imprimée, aucun secret de développement copié. | Inspection noms de variables uniquement; pas de redémarrage autorisé/vérifié. | Configuration préparée; clé pas prouvée active; restart, validation, persistance et expiry restent BLOCKED/NOT TESTED. |

## Modifications inspectées mais non effectuées

- Aucun correctif de workflows LLM/RAG appliqué : endpoints isolés et modèle approuvé manquants.
- Aucune migration, fixture additionnelle, écriture PostgreSQL, opération Redis réelle, redémarrage ou test Playwright n’a été exécuté dans cette consolidation.
- Aucune modification de `rag-service/.env`; ce fichier vise la base de développement `localhost:5440/smartcampus` et n’a pas été utilisé.
- Trois warnings ESLint restent dans les pages QCM et détail Responsable hors du périmètre immédiat SA-81.

## Revalidation locale — 27 décembre 2026

- `frontend/components/ui/Showcase.tsx` utilise maintenant une propriété `backgroundImage` inline pour l’image du campus au lieu d’une classe Tailwind avec URL arbitraire; le build de production a réussi. La correction E2E complète reste à confirmer, car les services Docker et les ports test étaient indisponibles pendant cette reprise.
- Le test `test_jwt_expire_refuse_sur_auth_et_historique` passe localement avec une fixture isolée (1 passed, 2 warnings). Cela vérifie le refus d’un JWT expiré, pas la clé runtime stable, la persistance au redémarrage ni la révocation Redis réelle dans cette exécution.
- Vitest 34/34; TypeScript PASS; lint 0 erreur et 3 warnings; build PASS. À la date de cette section, aucun statut d’acceptation n’avait encore été changé.

## E2E après prévol local — 27 décembre 2026

- Le prévol Docker autorisé a confirmé TESTING actif, `smartcampus_test`, ports PostgreSQL 5435 et Redis 6380, Redis PING, frontend 3001 vers backend 8001 et deux conteneurs SA-81 actifs.
- Playwright complet : 18 passés, 0 échoué, 1 ignoré sur 19. Le scénario guest a atteint le rate limiter et reçu 429; aucun seuil de sécurité n’a été modifié. Le test d’orientation relancé après renforcement du locator passe 1/1.
- Le premier lancement sandbox a buté sur l’accès aux ports et au cache Chromium. Le même run a passé avec accès local autorisé; le premier résultat infrastructurel n’est pas une preuve de défaut applicatif.
- Le CSV passe à 49 PASS, 11 BLOCKED et 17 NOT TESTED parmi les 77 critères identifiables. Les cas UI mockés restent distincts de l’intégration LLM/RAG réelle.

## Vérification d’environnement complémentaire

La session de diagnostic a seulement effectué des lectures : PostgreSQL test a répondu `current_database=smartcampus_test`, Redis test a répondu à `PING` depuis le backend, et les pages des conteneurs backend/frontend ont répondu en interne. Depuis le runner, les ports hôtes 3001/8001/5435/6380 ne répondaient pas. Le conteneur backend actif n’a pas chargé `JWT_SECRET` depuis le fichier test et a émis un avertissement de clé éphémère. Aucun correctif de code n’a été appliqué et aucun conteneur n’a été recréé. Les détails et statuts d’environnement figurent dans le rapport final et le CSV.

## Tests navigateur supplémentaires et résultat courant

| ID | Modifications de test | Validation | Résultat |
|---|---|---|---|
| SA81-E2E-COVERAGE | Ajout de `sa81.catalogue.spec.ts` (API/fiche, loading, empty/error/retry, 375/768/1280px) et `sa81.conversations.spec.ts` (historique authentifié, JWT invalide). Stabilisation des locators, libellé unique de créneau et PDF synthétique valide. | Playwright complet actuel 16/16; catalogue ciblé 3/3; session invitée ciblée 1/1. | PASS; aucun changement du comportement applicatif. Captures temporaires sous `docs/qa/screenshots/`. |
| SA81-ENV-LIVE | Vérification des services sur ports publiés : TESTING/base/Redis test, health et API frontend-backend. | SELECT current_database, Redis PING, GET 3001/8001 et `/health/db`. | PASS; E2E réels exécutés après prévol complet. |
| SA81-REDIS-REVOCATION | Relance du test réel de révocation sur Redis test, clés synthétiques namespacées. | `test_logout_invalide_le_jwt_dans_redis_reel`. | 1 passed; JWT stable après redémarrage toujours non vérifié. |

Aucun correctif backend des 500 historiques n’a été appliqué : les erreurs ne se sont pas reproduites et les logs disponibles n’établissent pas leur cause. Le backend runtime n’a pas chargé la clé stable du fichier test; son rechargement n’a pas été tenté pour préserver le conteneur actif.


## Mise à jour de validation — 27 décembre 2026 (suite finale)

- La suite Playwright complète actuelle passe **16/16 en 57,3 s**. Les tests ciblés catalogue (3/3) et session invitée (1/1) passent également; ils sont inclus dans les 16 et ne sont pas additionnés comme exécutions uniques supplémentaires. Chromium a exercé les API du backend de test. Le frontend vise `http://localhost:8001`.
- Validation frontend actuelle : TypeScript PASS; Vitest **34/34**; ESLint **0 erreur, 3 warnings** hors périmètre; build Next.js PASS (59 routes). Les suites backend ciblées déjà exécutées passent **141/141** avec 219 warnings; révocation JWT sur Redis test **1/1** avec 5 warnings.
- L’isolation a été contrôlée avant les E2E : runtime backend `TESTING=true`, `current_database()=smartcampus_test`, Redis test PING vrai, ports publiés PostgreSQL 5435/Redis 6380 et frontend 3001 → backend 8001. Aucune valeur secrète n’a été écrite dans les rapports. Les scénarios ont créé des données synthétiques dans la base test.
- Le CSV fourni contient **77 critères d’acceptation identifiables** (`SA-…-T…`), et non 82. Selon ce CSV : **32 PASS, 11 BLOCKED, 34 NOT TESTED, 0 FAIL**. Les cinq critères absents du CSV ne sont pas inventés ici; la référence doit être réconciliée avant une affirmation de couverture sur 82 cas.
- L’EPIC reste **NOT READY** : les critères bloqués par LLM/RAG réel et les critères non exécutés restent sans preuve; la clé JWT stable préparée dans la configuration locale n’est pas chargée par le conteneur actif et la persistance après redémarrage/expiry n’est pas vérifiée. Les erreurs 500 historiques rendez-vous/préinscriptions/équivalences ne sont pas reproduites dans les parcours actuels; leur cause n’est pas établie. Le 401 historique n’est pas reproduit avec une session candidate valide.
