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
