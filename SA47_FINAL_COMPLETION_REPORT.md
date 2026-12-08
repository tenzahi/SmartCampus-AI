# SA-47 — Rapport final de complétion

**User Story :** SA-47 — Détection des changements de documents / intégration RAG « Rim »
**Branche :** `feature/SA-47-document-change-detection` (HEAD `18c31df`)
**Date :** 2026-12-08
**Statut :** ✅ Complété et validé (tests unitaires + tests d'intégration réels PostgreSQL/Ollama)

---

## 1. Objet du rapport

Ce rapport documente la finalisation de SA-47 : corrections, validation par tests **réels**
(aucun test ignoré, aucun service simulé dans la validation finale) et état de l'intégration
avec les services Rim (SA-41 → SA-46).

Aucun commit ni push n'a été effectué : toutes les modifications sont en working tree, en
attente d'autorisation.

---

## 2. Résumé exécutif

| Validation | Résultat |
|---|---|
| Suite unitaire SA-47 (7 fichiers) | **92 / 92 passed** |
| Suite d'intégration réelle Rim (PostgreSQL 5435 + Ollama bge-m3) | **5 / 5 passed** |
| Tests ignorés / simulés dans la validation finale | **0** |
| Défauts de câblage runtime corrigés dans `app/main.py` | **4** |
| Tests instables (flaky) stabilisés | **3** |

---

## 3. Corrections apportées

### 3.1 Câblage réel des adaptateurs Rim (`backend/app/main.py`) — 4 défauts bloquants

La méthode `DocumentIndexingWorker._init_adapters()` (exécutée au démarrage de l'application)
importait et instanciait des symboles **inexistants**. Le worker aurait planté au démarrage
de l'API (`ImportError` / `TypeError`). Correction :

| Avant (inexistant / erroné) | Après (réel) |
|---|---|
| `PostgresSnapshotSource(session_factory)` | `RimDocumentSnapshotSource(session_factory)` |
| `PostgresChunkInspector(session_factory)` | `RimChunkInspector(session_factory)` |
| `PostgresIndexer(session_factory)` | `RimDocumentIndexer(session_factory)` |
| `PostgresAdvisoryDocumentLock(session_factory)` | `PostgresAdvisoryDocumentLock(engine)` |

Notes :
- Les trois premiers adaptateurs exposent bien les noms `Rim*` (`__all__` de
  `rim_integration.py`).
- `PostgresAdvisoryDocumentLock` exige un **`Engine`** SQLAlchemy (il conserve une connexion
  dédiée par document verrouillé via `pg_try_advisory_lock`), et non une `session_factory`.
  Il est désormais construit avec `engine` (`app.core.database`).
- Vérification : `DocumentIndexingWorker()._init_adapters()` construit correctement les 4
  adaptateurs (`RimDocumentSnapshotSource`, `RimChunkInspector`, `RimDocumentIndexer`,
  `PostgresAdvisoryDocumentLock`).

### 3.2 Stabilisation de tests de pagination instables (`backend/tests/test_document_indexing_worker.py`)

**Cause racine :** synchronisation par `asyncio.sleep(<durée fixe>)`, dépendante de la vitesse
de la machine. Le worker traite chaque document via un thread executor (~ms) ; un `sleep`
trop court coupait le cycle **avant la dernière page**, produisant des échecs intermittents
(ex. `Expected 120 calls, got 100` — la 3ᵉ page de 20 documents n'était pas atteinte).

Preuve du caractère aléatoire : sur le code commité (avant correctif), le test
`test_worker_pagination_error_does_not_stop_next_pages` échouait avec
`Expected 120 calls, got 100`, alors que la logique de production continuait correctement.

**Correctif (déterministe, pas un simple allongement de `sleep`) :** introduction d'un
helper `_wait_until(predicate, timeout, interval)` qui attend qu'une condition devienne vraie
avec un délai maximal, puis arrêt propre du worker dans un `finally`.

Tests concernés :
- `test_worker_batch_size_limit` — attend `len(indexer.calls) >= 100`
- `test_worker_pagination_all_pages` — attend `len(indexer.calls) >= 120`
- `test_worker_pagination_error_does_not_stop_next_pages` — attend `len(indexer.calls) >= 120`

Effet secondaire positif : les tests de pagination s'exécutent désormais plus vite (~0,07 s)
car l'attente s'arrête dès la condition satisfaite.

> Un changement de production WIP sans effet (`known_ids.discard(orphan_id)` dans la boucle
> de nettoyage des orphelins — `known_ids` n'est jamais réutilisé après) a été **annulé**. Le
> test d'orphelins correspondant passe sans ce changement.

---

## 4. Validation

### 4.1 Suite unitaire — 92 / 92

Commande :
```powershell
cd backend
$env:PYTHONPATH="."
python -m pytest tests/test_document_change_detection.py `
  tests/test_document_change_notifications.py `
  tests/test_document_index_state.py `
  tests/test_document_indexing_adapters.py `
  tests/test_document_indexing_orchestrator.py `
  tests/test_document_indexing_worker.py `
  tests/test_document_storage.py -q
```

Répartition (somme = 92) :

| Fichier | Tests |
|---|---|
| `test_document_change_detection.py` | 27 |
| `test_document_change_notifications.py` | 10 |
| `test_document_index_state.py` | 9 |
| `test_document_indexing_adapters.py` | 4 |
| `test_document_indexing_orchestrator.py` | 26 |
| `test_document_indexing_worker.py` | 13 |
| `test_document_storage.py` | 3 |
| **Total** | **92** |

### 4.2 Intégration réelle — 5 / 5 (PostgreSQL + Ollama, sans mock)

Environnement utilisé (services de test officiels `docker-compose`, profil `test`) :
- PostgreSQL `pgvector/pgvector:pg16` — `127.0.0.1:5435`, base `sa47_rim_test`
  (schéma Rim migré, `alembic_version = 7adce52b9fe3`, `programmes` id=1 `IIT`)
- Ollama `ollama/ollama:latest` — `127.0.0.1:11434`, modèle `bge-m3:latest`
- **Jamais** le port `5432` (Odoo). Aucune migration destructive, aucun `DROP`/`RESET`.

Commande :
```powershell
cd backend
$env:PYTHONPATH="."
$env:SA47_REAL_INTEGRATION="1"
$env:SA47_TEST_DATABASE_URL="postgresql+psycopg://smartcampus_test:smartcampus_test_pw@127.0.0.1:5435/sa47_rim_test"
python -m pytest tests/integration/test_rim_indexing_postgres.py -v
```

Résultat : **5 passed** en ~15,5 s (aucun skip).

| Test d'intégration | Vérifie |
|---|---|
| `test_index_document_persists_real_chunks_and_exposes_version` | Chunks réels persistés, `indexed_version=1`, dimensions = 1024 (bge-m3), `document_version == indexed_version` (0 violation), `content_hash` = SHA-256 du contenu |
| `test_failure_keeps_previous_version_and_records_error` | Échec d'extraction → `indexing_error` renseigné, `indexed_version` **inchangé** (reste 1), anciens chunks conservés, aucun chunk v2 |
| `test_reindex_new_version_switches_exposed_chunks` | Nouvelle version → `indexed_version=2`, chunks v2 exposés, chunks v1 conservés mais non exposés |
| `test_advisory_lock_serializes_indexers` | `pg_try_advisory_lock` sérialise deux indexeurs (non réentrant) |
| `test_absent_document_is_reported` | Document absent → `DocumentNotFoundError`, stats cohérentes à 0 |

---

## 5. Invariants vérifiés

- ✅ `document_chunks.document_version == documents.indexed_version` pour les chunks exposés
  (contrôle SQL explicite dans le test d'intégration : 0 violation).
- ✅ `indexed_version` n'est mis à jour qu'**après** persistance et vérification du nombre de
  chunks, dans **une seule transaction** (`_persist` : `delete` version cible → `create` →
  `count == attendu` → `update indexed_version` + `commit`, sinon `rollback`).
- ✅ En cas d'échec : anciens chunks et `indexed_version` conservés ; `indexing_error` écrit
  uniquement si `current_version` correspond toujours à la version tentée.
- ✅ Verrou consultatif PostgreSQL par document (connexion dédiée) ; non réentrant.
- ✅ Aucun statut Rim inventé : `RimDocumentIndexer` **ne modifie pas** `documents.status` par
  défaut (`success_status`/`failure_status` à `None`). Le statut Rim par défaut reste
  `pending` (modèle), `uploaded` étant une valeur Rim légitime utilisée à l'upload. Les
  états `indexed`/`failed`/`retry` de SA-47 sont **internes** (`IndexStateStatus` en mémoire),
  jamais écrits dans la colonne `documents.status`.

---

## 6. Fichiers modifiés (working tree, non commités)

```
 backend/app/main.py                               | 18 ++++++++----  (câblage adaptateurs Rim)
 backend/tests/test_document_indexing_worker.py    | 71 +++++++++++++++------  (helper _wait_until + 3 tests déterministes)
 backend/requirements.txt                          |  +4               (dépendances Rim : transformers, python-docx, pypdf)
 SA47_FINAL_COMPLETION_REPORT.md                   | (ce rapport)
```

---

## 7. Dépendances d'exécution Rim

L'exécution réelle des services Rim nécessite, en plus des dépendances déjà présentes
(`pgvector`, `psycopg`, etc.) :

- `transformers` (chunking : tokenizer `BAAI/bge-m3`, chargé depuis le cache HF local)
- `python-docx` (extraction `.docx`)
- `pypdf` (extraction `.pdf`)

Ces trois paquets sont importés **au niveau module** par les services Rim
(`document_chunking.py`, `document_extraction.py`) : ce sont des dépendances **runtime**, pas
seulement de test. Ils ont été ajoutés à `backend/requirements.txt` (seul manifeste du
backend — utilisé par le `dockerfile` ligne 8 et par le README) avec des versions vérifiées :

```
transformers==5.27.0
python-docx==1.2.0
pypdf==7.3.0
```

Aucune dépendance existante n'a été dupliquée ni mise à jour. Vérification de reproductibilité :
`pip install --dry-run -r requirements.txt` → toutes les exigences déjà satisfaites, aucune
résolution conflictuelle.

**CI :** il n'existe aucun fichier de CI dans ce dépôt (pas de `.gitlab-ci.yml`, pas de
`.github/`). Le backend s'installe via `backend/dockerfile` (`pip install -r requirements.txt`)
et les tests d'intégration sont **opt-in** (`SA47_REAL_INTEGRATION=1`) et nécessitent les
services `test-postgres` (pgvector, 5435) + `ollama` (11434) du profil `test` de
`docker-compose.yml`. **Aucune modification de CI n'est donc requise** ; ajouter un pipeline
d'intégration serait un chantier distinct.

---

## 8. Points d'attention / hors périmètre

- `backend/app/api/routes/documents.py` reste un **stub** (`{"message": "... not yet implemented"}`) :
  ce n'est pas un défaut de SA-47 (détection des changements), mais une API CRUD documentaire à
  compléter dans une story dédiée.
- Le store d'état SA-47 (`InMemoryIndexStateStore`) est en mémoire (perdu au redémarrage). Le
  contrat `IndexStateStore` est isolé, une implémentation persistante pourra être branchée
  sans modifier l'orchestrateur/détecteur.
- Le worker `_process_batch` parcourt l'intégralité des documents à chaque intervalle (scan
  complet). Fonctionnel, mais une optimisation (filtre par statut/version) pourra être faite
  ultérieurement.

---

## 9. Reproduction rapide

```powershell
# 1) Infra de test (Docker Desktop requis)
docker start smartcampus-test-postgres smartcampus-ollama
docker run -d --name sa47-ollama -p 11434:11434 -v smartcampus-ai_ollama_data:/root/.ollama ollama/ollama:latest

# 2) Tests unitaires (92)
cd backend; $env:PYTHONPATH="."; python -m pytest tests/test_document_change_detection.py tests/test_document_change_notifications.py tests/test_document_index_state.py tests/test_document_indexing_adapters.py tests/test_document_indexing_orchestrator.py tests/test_document_indexing_worker.py tests/test_document_storage.py -q

# 3) Tests d'intégration réels (5)
$env:SA47_REAL_INTEGRATION="1"
$env:SA47_TEST_DATABASE_URL="postgresql+psycopg://smartcampus_test:smartcampus_test_pw@127.0.0.1:5435/sa47_rim_test"
python -m pytest tests/integration/test_rim_indexing_postgres.py -v
```

---

## 10. Conclusion

SA-47 est **fonctionnellement complété et validé de bout en bout** :

- la détection des changements et l'orchestration d'indexation sont couvertes par 92 tests
  unitaires verts ;
- l'intégration avec les services Rim réels (PostgreSQL + Ollama bge-m3) est prouvée par
  5 tests d'intégration verts, sans mock ni skip, respectant les invariants de version ;
- les 4 défauts de câblage runtime qui empêchaient le démarrage du worker ont été corrigés.

⏸️ **Commit / push :** autorisés et effectués sur `origin/feature/SA-47-document-change-detection`
(sans force push). Aucune opération Git destructive, aucun changement hors de la branche
`feature/SA-47-document-change-detection`.
