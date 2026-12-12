# SA-58 — Tester et améliorer le RAG

> Brouillon. La section « Résultats complets (Q13 à Q41) » est à remplir après la fin de l'évaluation.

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

### Résultats complets (Q13 à Q41)

À compléter avec la commande :
`python scripts/evaluer.py --debut 13 --nom "vraie-base-41-suite"`

| Note | Valeur |
|---|---|
| Bonne recherche | … |
| Bonne réponse | … |
| Bons refus (7 hors données) | … |
| Faux refus | … |
| Réponses en arabizi / arabe | … |
| Erreurs techniques | … |

## 3. Problèmes trouvés et ce qu'on a changé

| # | Problème observé | Correction |
|---|---|---|
| 1 | Les fiches de Rim s'appellent `fiche_iit_Génie_Informatique.txt` (avec des `_`) : le script ne reconnaissait plus la bonne source. | `rang_bonne_source()` compare le nom du fichier **et** la formation, en remplaçant les `_` par des espaces. |
| 2 | En mode réflexion, Gemma met 111 à 141 s par question et sature la mémoire du PC (Ollama et PostgreSQL tournent dans le même Docker). | `LLM_THINK=false` : réponse directe, environ 3 fois plus rapide, sans perte de qualité sur les essais. |
| 3 | Sous forte charge, la connexion à la base dépassait 5 s. | `connect_timeout` passé à 15 s. |
| 4 | Certaines réponses étaient longues (Q07, Q09, Q12 toujours les plus lentes). | `LLM_MAX_TOKENS=400` (2 à 4 phrases n'en utilisent qu'environ 150) ; `LLM_TIMEOUT` réglable, avec un message clair en cas de dépassement. |
| 5 | Si Gemma dépassait 300 s sur une question, l'évaluation s'arrêtait et **tous** les résultats étaient perdus. | `evaluer.py` note la question en « ⚠️ ERREUR » et continue. Les résultats sont écrits au fur et à mesure, et l'option `--debut N` permet de reprendre. |
| 6 | Le test `test_parametres_invalides` était cassé (décorateur mal placé). | Fichier `tests/test_search.py` corrigé (6/6). |

## 4. Observations sur la qualité

- Les **chiffres** (frais, durées, diplômes) sont justes et **cités** (ex. 776 DT / 278 € pour Architecture, avec la source `fiche_iit_Architecture.txt`).
- Gemma **reformule** parfois : « national / international » devient « étudiants tunisiens / internationaux ». C'est logique, mais ce n'est pas écrit tel quel dans la source.
- Gemma **ajoute parfois une information** que la question ne demandait pas (ex. le règlement du dossier, cité avec la source [4]).
- L'**arabizi** est bien compris (déjà vu au SA-54 avec `gemma4:e4b`).

## 5. Limites

- La base ne contient que l'**IIT**. Les questions sur l'ISB doivent donc être refusées : c'est attendu, pas un bug.
- La « Licence en informatique » n'a pas de fiche, car le site ne donne aucune information.
- Le contrôle par **mots-clés** est approximatif : une réponse juste mais formulée autrement peut être comptée fausse, et l'inverse.
- **Matériel** : Gemma (6,6 Go) tourne sur le processeur d'un PC étudiant, sans carte graphique. Les temps dépendent beaucoup de la mémoire libre.

## 6. Recommandations

1. Garder `LLM_THINK=false` et `LLM_MAX_TOKENS=400` par défaut.
2. Pour la démo ou la production : une machine avec plus de RAM ou une carte graphique, et Ollama séparé de la base.
3. Ajouter des fiches ISB, puis relancer l'évaluation (`--nom "avec-isb"`) pour comparer dans `eval/historique.csv`.

## 7. Refaire l'évaluation

```
cd rag-service
venv\Scripts\activate
$env:DATABASE_URL = "postgresql://smartcampus:<mot de passe>@localhost:5432/smartcampus"
python scripts/evaluer.py --sans-llm --nom "recherche"   # quelques secondes
python scripts/evaluer.py --nom "complet"                 # toutes les questions
python scripts/evaluer.py --debut 13 --nom "suite"        # reprendre à la question 13
```
Les résultats sont dans `eval/resultats_<date>.csv`, et les notes de chaque essai dans `eval/historique.csv`.
