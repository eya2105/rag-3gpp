# Chatbot RAG pour les spécifications 3GPP 5G

Projet universitaire RT5 — INSAT, Université de Carthage
Module : Futurs Réseaux Mobiles (Dr Mériem Afif, 2026/2027)

## Présentation

Application de chat basée sur le Retrieval-Augmented Generation (RAG) pour
répondre à des questions techniques sur les spécifications 3GPP 5G. Le système
ingère les documents TS 23.501 (architecture système 5G, V18.12.0) et
TS 24.501 (protocole NAS, V18.14.0), récupère les sections pertinentes via une
recherche hybride, et génère des réponses sourcées en anglais avec des
citations par spécification et numéro de clause.

## Architecture

```
┌───────────────────────────────────────────────────────┐
│                   Streamlit UI                        │
│  (conversations, streaming, source cards, markdown)   │
└──────────────────────┬────────────────────────────────┘
                       │
              ┌────────▼────────┐
              │   RAG Pipeline  │
              │  (src/rag.py)   │
              └──┬─────┬─────┬──┘
                 │     │     │
        ┌────────▼┐ ┌──▼──┐ ┌▼────────┐
        │  FAISS  │ │BM25 │ │Reranker │
        │ Vector  │ │     │ │  (LLM)  │
        └────────┬┘ └──┬──┘ └┬────────┘
                 │     │     │
              ┌──▼─────▼─────▼──┐
              │  Reciprocal     │
              │  Rank Fusion    │
              └────────┬────────┘
                       │
              ┌────────▼────────┐
              │   Groq API      │
              │  (Qwen 27B)     │
              └────────┬────────┘
                       │
              ┌────────▼────────┐
              │    SQLite DB    │
              │ (conversations) │
              └─────────────────┘
```

## Fonctionnalités

- **Recherche hybride** : FAISS (vecteur) + BM25 (mots-clés) fusionnés par
  Reciprocal Rank Fusion, avec routage par spécification
- **Reranking LLM** : réordonnancement des résultats par le modèle pour
  améliorer la précision
- **Streaming** : réponses affichées progressivement au fur et à mesure de la
  génération
- **Interface réactive** : rendu optimiste des messages utilisateur, indicateur
  "thinking" animé, animations fade-in/slide-up
- **Citations sourcées** : cartes de sources cliquables avec modale affichant
  le texte complet de la section
- **Markdown** : réponses formatées (listes, gras, code, titres)
- **Conversations persistantes** : historique sauvegardé dans SQLite
- **Évaluation** : 30 questions de test avec métriques de retrieval (Recall@k,
  MRR) et de génération (taux de citation, taux de refus correct, taux anglais)
- **Docker** : déploiement conteneurisé avec Docker Compose

## Stack technique

| Composant        | Technologie                              |
|------------------|------------------------------------------|
| Interface        | Streamlit                                |
| Orchestration    | LangChain                                |
| LLM              | Groq API — Qwen 27B (`qwen/qwen3.8-27b`)|
| Embeddings       | `sentence-transformers/all-MiniLM-L6-v2` |
| Index vectoriel  | FAISS                                    |
| Index mots-clés  | BM25 (rank-bm25)                         |
| Base de données  | SQLite                                   |
| Conteneurisation | Docker + Docker Compose                  |

## Structure du projet

```
rag-3gpp/
├── app.py                  # Interface Streamlit
├── config.py               # Configuration (specs, modèles, chemins)
├── src/
│   ├── rag.py              # Pipeline RAG (recherche, reranking, streaming)
│   ├── llm.py              # Wrapper Groq API
│   ├── database.py         # CRUD SQLite (conversations, messages)
│   ├── chunking.py         # Découpage structurel des documents
│   ├── parsing.py          # Parsing des fichiers .docx
│   ├── corpus.py           # Téléchargement des spécifications
│   ├── ingestion.py        # Construction de l'index FAISS
│   └── models.py           # Modèles de données
├── scripts/
│   ├── download_specs.py   # Télécharge TS 23.501 et TS 24.501
│   ├── build_chunks.py     # Découpe et sauvegarde les chunks
│   ├── verify_chunks.py    # Vérifie l'intégrité du corpus
│   └── inspect_chunks.py   # Inspection interactive des chunks
├── evaluation/
│   ├── evaluate.py         # Pipeline d'évaluation
│   └── test_set.json       # 30 questions de test
├── Dockerfile
├── compose.yml
└── requirements.txt
```

## Prérequis

- Python 3.11+
- Une clé API Groq (gratuite sur [groq.com](https://groq.com))
- Docker Desktop (pour le déploiement conteneurisé)

## Démarrage rapide avec Docker

1. Copier le fichier d'environnement :

   ```powershell
   Copy-Item .env.example .env
   ```

2. Renseigner `GROQ_API_KEY` dans `.env`.

3. Construire et lancer :

   ```powershell
   docker compose up --build
   ```

4. Ouvrir http://localhost:8501.

Au premier lancement, le conteneur télécharge les spécifications, les découpe,
télécharge le modèle d'embeddings et construit l'index FAISS.

Arrêter l'application :

```powershell
docker compose down
```

Volumes montés :

- `data/` — spécifications téléchargées, chunks, base SQLite
- `storage/` — index FAISS
- `huggingface-cache/` — cache du modèle d'embeddings

## Développement local

Créer un environnement virtuel et installer les dépendances :

```powershell
python -m venv .venv
. .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Copier `.env.example` vers `.env` et ajouter la clé Groq :

```text
GROQ_API_KEY=your-groq-api-key
```

Télécharger et préparer le corpus :

```powershell
python scripts/download_specs.py
python scripts/build_chunks.py
python scripts/build_index.py
```

Lancer l'interface :

```powershell
python -m streamlit run app.py
```

Ouvrir http://localhost:8501.

## Évaluation

Lancer le pipeline d'évaluation complet :

```powershell
python evaluation/evaluate.py
```

Ce script exécute trois expériences de retrieval (vector-only, hybride,
hybride + reranking) et évalue la génération sur 30 questions (20 simples,
7 cross-spec, 3 hors-corpus). Les résultats sont sauvegardés dans
`evaluation/results/evaluation_report.json`.

Vérifier l'intégrité du corpus :

```powershell
python scripts/verify_chunks.py
```

## Sécurité

Ne jamais committer `.env`, les clés API, ou la base de données.
Le `.gitignore` exclut `.env`, les données brutes, les données traitées et
le stockage par défaut.
