# SA-58 — Tester et améliorer le RAG

> Rapport final de l'évaluation du RAG (12/12/2026).

## Résumé

- **Recherche** : la bonne fiche est trouvée pour **100 %** des questions (34/34).
- **Réponses** : **94 %** de réponses justes (32/34), **0 faux refus**, **71 %** de bons refus (5/7 questions hors données).
- **Langues** : arabe 2/2 et arabizi 6/6 justes, mais Gemma répond toujours en français (voir section 4).
- **Temps** : **13 s** par question en moyenne sur un PC avec carte graphique. Sur un PC sans carte graphique, avec Docker limité à 7,6 Go, une question peut prendre jusqu'à 52 min.
- **Améliorations faites** : réflexion de Gemma coupée (environ 3 fois plus rapide), réponse courte, temps limite, connexion à la base qui réessaie, évaluation qui ne perd plus rien (`--debut`, `--relancer`, `--pause`).
- **À améliorer** : les comparaisons de prix, la langue de la réponse, la confusion entre « 9 mois » (période des frais) et la durée des études.

## 1. Ce qu'on a testé

- **Le RAG complet** : question → embedding bge-m3 → recherche pgvector (top 4) → réponse de Gemma (`gemma4:e4b`) avec citations [n].
- **La vraie base** : les 12 fiches IIT importées par le script de Rim (SA-46), soit 32 morceaux.
- **L'examen** : `eval/questions_test.csv`, 41 questions (SA-57).
  - 31 factuelles, 3 comparaisons, 7 hors données ;
  - 32 en français, 7 en arabizi, 2 en arabe.
- **L'outil** : `scripts/evaluer.py`, qui calcule 4 notes :
  - **bonne recherche** : la bonne fiche est parmi les 4 passages ;
  - **bonne réponse** : la réponse contient les mots-clés attendus ;
  - **bons refus** : « Je n'ai pas trouvé… » pour les questions hors données ;
  - **faux refus** : refus alors que la réponse existe.

## 2. Résultats

### Recherche seule (sans Gemma)

| Essai | Questions | Bonne recherche | Temps moyen |
|---|---|---|---|
| Vraie base, 11/12 | 34 (hors données exclues) | **100 %** | **0,4 s** |

### Réponse de Gemma : avant / après

| Réglage | Questions | Bonne réponse | Faux refus | Temps par question |
|---|---|---|---|---|
| Avec réflexion (06/12, petite base) | 5 | 5/5 | 0 | 112 s en moyenne |
| Avec réflexion (11/12, vraie base) | 2 | 2/2, puis la base ne répond plus | – | 111 à 141 s |
| **Sans réflexion** (11/12, vraie base) | 5 | **5/5** | **0** | **43 s en moyenne** |
| **Sans réflexion**, Q01 à Q12 | 12 | **12/12** | **0** | 10 à 19 s quand la machine est libre (pics jusqu'à 771 s) |

### Q13 à Q41 sur le PC de Tenzahi (12/12, sans réflexion)

`python scripts/evaluer.py --debut 13 --nom "vraie-base-41-suite"` → `eval/resultats_20261212_1557.csv`

| Note | Valeur |
|---|---|
| Questions posées | 29 |
| Questions avec une réponse | 11 (Q13 à Q19, Q25 à Q27, Q33) |
| Bonne recherche | **11/11** |
| Bonne réponse | **10/11** (seule la Q25 est comptée fausse, voir section 4) |
| Faux refus | **0** |
| Arabizi / arabe | 1/1 (Q27) et 1/1 (Q33) |
| Erreurs techniques | **18** « connection timeout » : la base n'a pas répondu (voir section 3, n° 7) |
| Temps par question | 42 à 94 s pour Q13 à Q18 ; pics à 739 s (Q33) et 1 493 s (Q19) |

Relance des 18 questions en erreur (`--relancer`, `eval/resultats_20261212_1708.csv`) : 6 questions essayées, toutes en erreur, de 138 s à 3 127 s par question. Essai arrêté.

Bilan sur ce PC : sur les **23 questions qui ont reçu une réponse** (Q01 à Q19, Q25 à Q27, Q33), **22 bonnes réponses (96 %)**, **0 faux refus**, recherche **100 %**. Les 7 questions hors données (Q35 à Q41) n'ont pas pu être testées.

### Essai complet sur un PC avec carte graphique (Nourcine, 12/12)

`python scripts/evaluer.py --nom "gpu-nourcine-41"` → `eval/resultats_20261212_2113.csv`

Même base (les 32 morceaux exportés avec `pg_dump`), même code, mêmes réglages. Seule différence : Ollama tourne sur une carte graphique NVIDIA (`docker run --gpus all`).

| Note | PC sans carte graphique (Tenzahi) | PC avec carte graphique (Nourcine) |
|---|---|---|
| Questions avec une réponse | 23/41 | **41/41** |
| Bonne recherche | 100 % | **100 %** (34/34) |
| Bonne réponse | 96 % (22/23) | **94 %** (32/34) |
| Bons refus (7 hors données) | non testé | **71 %** (5/7) |
| Faux refus | 0 | **0** |
| Arabe / arabizi | 1/1 et 1/1 | **2/2 et 6/6** |
| Erreurs techniques | 18 | **0** |
| Temps par question | 10 s à 52 min | **13,3 s en moyenne** (médiane 9,6 s ; 149 s pour la 1re question, le temps de charger le modèle) |

Les deux essais donnent la même qualité. Avec une carte graphique, le RAG répond à toutes les questions, environ 10 s par question, sans erreur technique.

## 3. Problèmes trouvés et ce qu'on a changé

| # | Problème observé | Correction |
|---|---|---|
| 1 | Les fiches de Rim s'appellent `fiche_iit_Génie_Informatique.txt` (avec des `_`) : le script ne reconnaissait plus la bonne source. | `rang_bonne_source()` compare le nom du fichier **et** la formation, en remplaçant les `_` par des espaces. |
| 2 | En mode réflexion, Gemma met 111 à 141 s par question et sature la mémoire du PC (Ollama et PostgreSQL tournent dans le même Docker). | `LLM_THINK=false` : réponse directe, environ 3 fois plus rapide, sans perte de qualité sur les essais. |
| 3 | Sous forte charge, la connexion à la base dépassait 5 s. | `connect_timeout` passé à 15 s. |
| 4 | Certaines réponses étaient longues (Q07, Q09, Q12 toujours les plus lentes). | `LLM_MAX_TOKENS=400` (2 à 4 phrases n'en utilisent qu'environ 150) ; `LLM_TIMEOUT` réglable, avec un message clair en cas de dépassement. |
| 5 | Si Gemma dépassait 300 s sur une question, l'évaluation s'arrêtait et **tous** les résultats étaient perdus. | `evaluer.py` note la question en « ⚠️ ERREUR » et continue. Les résultats sont écrits au fur et à mesure, et l'option `--debut N` permet de reprendre. |
| 6 | Le test `test_parametres_invalides` était cassé (décorateur mal placé). | Fichier `tests/test_search.py` corrigé (6/6). |
| 7 | Docker n'a droit qu'à 7,6 Go (la moitié des 15,7 Go du PC). Gemma (6,6 Go), bge-m3 (1,2 Go) et la base n'y tiennent pas ensemble : Ollama relit le modèle sur le disque (106 Go lus), une question peut prendre 52 min et la base ne répond plus (18 « connection timeout »). | Diagnostic avec `docker stats` et `ollama ps`. Donner 10 Go à WSL (`.wslconfig`) a empêché Docker Desktop de redémarrer sur ce PC : réglage annulé. L'essai complet a été refait sur un PC avec carte graphique : 0 erreur, 13 s par question. |
| 8 | Une connexion ratée à la base faisait perdre la question. | `get_connection()` réessaie 2 fois (10 s puis 20 s). `--relancer FICHIER` repose seulement les questions en erreur, et `--pause N` laisse souffler le PC entre deux questions. |

## 4. Observations sur la qualité

- Les **chiffres** (frais, durées, diplômes) sont justes et **cités** (ex. 776 DT / 278 € pour Architecture, avec la source `fiche_iit_Architecture.txt`).
- **Comparaisons de prix (Q24, Q25)** : Gemma ne compare que les **prix internationaux** et oublie les prix tunisiens.
  - Q24 (Génie Civil / Génie Informatique) : il répond « pas de différence » en ne regardant que le prix international, alors que les prix tunisiens sont différents (556 DT et 778 DT).
  - Q25 (Mécatronique ou Big Data) : la conclusion est juste (Mécatronique), mais avec 167 € / 189 € au lieu des prix tunisiens attendus (567 DT / 667 DT).
  - Les deux bonnes fiches sont pourtant trouvées à chaque fois. La Q26 (« même prix ? ») est juste.
- **Questions hors données** :
  - Q35 (débouchés du Génie Informatique) : Gemma dit que les débouchés ne sont pas détaillés, puis décrit une spécialité. Il n'invente rien, mais il n'utilise pas la phrase de refus prévue : le contrôle automatique compte donc la réponse fausse.
  - Q36 (durée de la licence Big Data) : **vraie erreur**. Gemma confond « 9 mois » (la période couverte par les frais, « 667DT/9 mois ») avec la durée de la licence.
  - Q37 à Q41 (piscine, frais de l'ISB, bourses, date limite, foyer) : refus corrects.
- **Langue** : l'arabe et l'arabizi sont bien **compris** (8/8 justes), mais Gemma répond **toujours en français**, alors que la règle 4 demande de répondre dans la langue de la question. Le contrôle par mots-clés ne le voit pas.
- Gemma **reformule** parfois : « national / international » devient « étudiants tunisiens / internationaux ». C'est logique, mais ce n'est pas écrit tel quel dans la source.
- Gemma **ajoute parfois une information** que la question ne demandait pas (ex. le règlement du dossier, cité avec la source [4]).

## 5. Limites

- La base ne contient que l'**IIT**. Les questions sur l'ISB doivent donc être refusées : c'est attendu, pas un bug.
- La « Licence en informatique » n'a pas de fiche, car le site ne donne aucune information.
- Le contrôle par **mots-clés** est approximatif : une réponse juste mais formulée autrement peut être comptée fausse, et l'inverse. Un refus honnête mais formulé autrement (Q35) est compté comme une erreur.
- **Matériel** : Gemma (6,6 Go) tourne sur le processeur d'un PC étudiant sans carte graphique, dans un Docker limité à 7,6 Go. Quand le PC est libre, une réponse prend 10 à 19 s ; quand la mémoire manque, jusqu'à 52 min, et la base ne répond plus. Avec une carte graphique NVIDIA : 13 s en moyenne.

## 6. Recommandations

1. Garder `LLM_THINK=false` et `LLM_MAX_TOKENS=400` par défaut.
2. Pour la démo ou la production : une carte graphique NVIDIA (Ollama lancé avec `--gpus all`) ou au moins 10 Go de mémoire pour Docker, et Ollama séparé de la base.
3. Ajouter des fiches ISB, puis relancer l'évaluation (`--nom "avec-isb"`) pour comparer dans `eval/historique.csv`.
4. **Prix** : demander dans la consigne de donner les deux tarifs (tunisien et international), et de comparer les deux pour les questions de comparaison.
5. **Langue** : renforcer la règle 4, par exemple en indiquant à Gemma la langue détectée dans la question.
6. **Fiches** : écrire « frais pour une année universitaire (9 mois) » au lieu de « 9 mois » seul, pour éviter la confusion avec la durée des études (Q36).

## 7. Refaire l'évaluation

```
cd rag-service
venv\Scripts\activate
$env:DATABASE_URL = "postgresql://smartcampus:<mot de passe>@localhost:5432/smartcampus"
python scripts/evaluer.py --sans-llm --nom "recherche"   # quelques secondes
python scripts/evaluer.py --nom "complet"                 # toutes les questions
python scripts/evaluer.py --debut 13 --nom "suite"        # reprendre à la question 13
python scripts/evaluer.py --relancer eval/resultats_<date>.csv --pause 10   # seulement les questions en erreur
```
Les résultats sont dans `eval/resultats_<date>.csv`, et les notes de chaque essai dans `eval/historique.csv`.

### Sur un autre PC (même base, avec carte graphique)

Sur le PC qui a la base, exporter les documents :
```
docker exec smartcampus-db pg_dump -U smartcampus -d smartcampus -t documents -t document_chunks --no-owner -f /tmp/rag_vraie_base.sql
docker cp smartcampus-db:/tmp/rag_vraie_base.sql rag_vraie_base.sql
```
Sur l'autre PC, créer une base temporaire (port 5440), y charger le fichier, puis lancer Ollama sur la carte graphique :
```
docker run -d --name eval-db -p 5440:5432 -e POSTGRES_USER=smartcampus -e POSTGRES_PASSWORD=smartcampus -e POSTGRES_DB=smartcampus_eval pgvector/pgvector:pg16
docker cp rag_vraie_base.sql eval-db:/tmp/rag_vraie_base.sql
docker exec eval-db psql -U smartcampus -d smartcampus_eval -c "CREATE EXTENSION IF NOT EXISTS vector"
docker exec eval-db psql -U smartcampus -d smartcampus_eval -f /tmp/rag_vraie_base.sql
docker stop smartcampus-ollama
docker run -d --gpus all --name smartcampus-ollama-gpu --volumes-from smartcampus-ollama -p 11434:11434 -e OLLAMA_KEEP_ALIVE=-1 ollama/ollama
$env:DATABASE_URL = "postgresql://smartcampus:smartcampus@localhost:5440/smartcampus_eval"
python scripts/evaluer.py --nom "gpu"
```
Les erreurs `relation "users"` ou `"programmes" does not exist` pendant le chargement sont normales : ces tables ne servent pas au RAG.
