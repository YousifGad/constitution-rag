# Constitution RAG

A **version-aware retrieval system for the 2014 Egyptian Constitution and its 2019 amendments**, built for Arabic text.

Constitutional questions are rarely version-neutral: an article may have been changed, added, or repealed between the 2014 original and the 2019 amended text. This project treats the two versions as first-class citizens. It parses both documents into articles, links corresponding articles across versions, and retrieves results *within the version the user asked about*.

## Highlights

- **Arabic OCR pipeline** with manual review of the extracted text.
- **Article-level segmentation** that handles multi-page articles, several articles on one line, `مكرر` (mukarrar) articles, and in-text references that look like headings.
- **Cross-version lineage:** every article gets a stable `lineage_id`, and each lineage is classified as `unchanged`, `amended`, `repealed`, or `added`.
- **Three retrievers behind one interface:** BM25, dense (BGE-M3 + FAISS), and hybrid (Reciprocal Rank Fusion).
- **Version filtering:** each version has its own index, so results never leak across versions.
- **Exact article lookup** for queries such as `المادة 140` or `مادة (244 مكرر)`.
- **Reproducible evaluation** with Recall@k, MRR, and version correctness.

## Results

Retrieval quality on the initial hand-built evaluation set:

| System | Recall@1 | Recall@5 | Recall@10 | MRR | Version Correctness |
|---|---:|---:|---:|---:|---:|
| BM25 | 0.491 | 0.759 | 0.793 | 0.644 | 1.000 |
| Dense (BGE-M3) | **0.862** | **0.966** | **1.000** | **0.936** | 1.000 |
| Hybrid (RRF) | 0.664 | **0.966** | 0.966 | 0.828 | 1.000 |

**Takeaways**

- Dense retrieval with BGE-M3 is the strongest system on every ranking metric.
- The current RRF configuration does **not** improve on dense retrieval alone. Hybrid ties on Recall@5 but is worse on Recall@1, Recall@10, and MRR. One lever worth testing is the default `candidate_k=5`, which caps how many candidates each retriever contributes to the fusion.
- All three systems achieve 1.000 version correctness.

These results are preliminary. They reflect the size and composition of the initial evaluation set and are not a claim of general performance across all constitutional questions.

## How it works

```mermaid
flowchart LR
    A[Source PDFs] --> B[OCR: Qari-OCR]
    B --> C[Page JSONL]
    C --> D[Article segmentation]
    D --> E[Normalization + schema]
    E --> F[Lineage matching]
    E --> G[Cross-references]
    F --> H[Chunks]
    H --> I[BM25]
    H --> J[Dense: BGE-M3 + FAISS]
    I --> K[Hybrid: RRF]
    J --> K
    I --> L[Evaluation]
    J --> L
    K --> L
```

### 1. Text extraction

Both PDFs are rendered to images with PyMuPDF (200 DPI) and transcribed with the OCR model [`NAMAA-Space/Qari-OCR-0.4.0-VL-4B-Instruct`](https://huggingface.co/NAMAA-Space/Qari-OCR-0.4.0-VL-4B-Instruct).

- **2014 original:** the PDF has no text layer, so OCR was required.
- **2019 amended:** plain PyMuPDF text extraction was messy and unreliable, so OCR was used here as well.

After OCR, both texts were manually reviewed against the source documents and corrected for minor OCR and formatting errors. Perfect transcription accuracy is not assumed. The original PDFs are never modified, and each page is stored as one JSONL record with its page number and source version.

### 2. Article segmentation

`scripts/segment_articles.py` turns page-level OCR output into individual articles. It uses a regular expression for headings such as `مادة (٢٤٤ مكرر)` and **enforces sequential numbering**: a match is only accepted as an article start if it is the next expected number (or a `مكرر` of the previous one). This is what prevents in-text references like "وفقاً للمادة (102)" from being mistaken for headings.

It also handles articles that span pages, several articles on a single OCR line, and the footer pages at the end of each document.

### 3. Normalization

`normalize_arabic` produces a search-friendly form of the text while the original wording is preserved separately:

- Unicode NFKC normalization
- Removal of diacritics and tatweel
- Alef variants (`أ إ آ ٱ`) → `ا`
- Yeh variant `ى` → `ي`
- Arabic-Indic digits → ASCII digits
- Whitespace collapsing

### 4. Lineage matching

`ingest/lineage.py` pairs articles across versions by `(number, suffix)` and compares their normalized text with `difflib.SequenceMatcher`:

| `change_type` | Meaning |
|---|---|
| `unchanged` | Present in both versions with similarity ≥ 0.9 |
| `amended` | Present in both versions with similarity < 0.9 |
| `repealed` | Present only in the 2014 original |
| `added` | Present only in the 2019 amended text |

Each record carries `_similarity` and `_needs_review` fields so that every non-`unchanged` case can be checked by hand. The resulting `lineage_id` is attached to every article.

### 5. Cross-references

`ingest/references.py` extracts references to other articles (single articles and ranges such as `المواد من 10 إلى 15`) and resolves them to article IDs within the same version. Output goes to `data/processed/references.jsonl`.

### 6. Chunking

Each article becomes one chunk. A context header is prepended to the normalized search text so that the embedding and the BM25 index both "know" which version and article they are looking at:

```
[دستور 2014 (معدل 2019) | مادة 140]
<normalized article text>
```

### 7. Retrieval

| Retriever | Implementation | Notes |
|---|---|---|
| `BM25ArticleRetriever` | `rank-bm25` (`BM25Okapi`) | One index per version, whitespace tokenization on normalized text |
| `DenseArticleRetriever` | `BAAI/bge-m3` + FAISS `IndexFlatIP` | Normalized embeddings (1024-dim), one index per version |
| `HybridArticleRetriever` | Reciprocal Rank Fusion | `candidate_k=5`, `rrf_k=60` by default |
| `ExactArticleLookup` | Dictionary lookup | Parses queries like `مادة (244 مكرر)`; `الدستور الأصلي` switches to the 2014 original |

All `search()` methods share the signature `search(query, version="2014-amended-2019", k=3)` and return dictionaries with `article_id`, `version`, `number`, `score`, and `text_ar`.

## Getting started

### Requirements

- Python ≥ 3.12
- [`uv`](https://docs.astral.sh/uv/)
- A CUDA-capable GPU is strongly recommended for the OCR step. Embedding the ~500 articles with BGE-M3 also runs on CPU.

`pyproject.toml` pulls PyTorch from the `pytorch-cu134` index. If you are on a CPU-only machine or a different CUDA version, change `[tool.uv.sources]` and `[[tool.uv.index]]` accordingly.

### Install

```bash
git clone https://github.com/yousifgad/constitution-rag.git
cd constitution-rag
uv sync
```

### Add the source documents

Download the two PDFs listed in [`data/raw/SOURCES.md`](data/raw/SOURCES.md) and save them as:

```
data/raw/constitution_2014_original.pdf
data/raw/constitution_2014_amended_2019.pdf
```

`SOURCES.md` also records SHA-256 checksums. Verify yours with:

```bash
uv run python scripts/calculate_checksums.py
```

### Run the pipeline

Create `data/interim/` and `data/processed/` if they don't exist, then run the stages in order:

```bash
# 1. OCR (GPU recommended); writes data/interim/*.jsonl
uv run python scripts/extract_constitutions_text.py

# 2. Split pages into articles
uv run python scripts/segment_articles.py

# 3. Validate, normalize, and write processed article records
uv run python -m constitution_rag.ingest.process_articles

# 4. Match articles across versions and attach lineage_id
uv run python -m constitution_rag.ingest.lineage

# 5. Extract cross-references between articles
uv run python -m constitution_rag.ingest.references

# 6. Build retrieval chunks
uv run python -m constitution_rag.ingest.chunks

# 7. Benchmark BM25, dense, and hybrid retrieval
uv run python -m constitution_rag.evaluation.metrics
```

Between steps 1 and 2, review the OCR output manually as described above.

### Query the retrievers

```python
from constitution_rag.utils.utils import read_jsonl_records
from constitution_rag.ingest.lexical import BM25ArticleRetriever
from constitution_rag.ingest.dense import DenseArticleRetriever
from constitution_rag.ingest.hybrid import HybridArticleRetriever
from constitution_rag.ingest.lookup import ExactArticleLookup

chunks = read_jsonl_records("data/processed/chunks.jsonl")

bm25 = BM25ArticleRetriever(chunks)
dense = DenseArticleRetriever(chunks)   # encodes all chunks on construction
hybrid = HybridArticleRetriever(bm25.search, dense.search)

# Semantic search within one version
hits = dense.search("مدة رئاسة الجمهورية", version="2014-amended-2019", k=5)
for hit in hits:
    print(hit["article_id"], round(hit["score"], 3))

# Same question against the original 2014 text
hits_2014 = hybrid.search("مدة رئاسة الجمهورية", version="2014-original", k=5)

# Exact lookup
lookup = ExactArticleLookup(chunks)
article = lookup.lookup_query("نص المادة 140 في الدستور الأصلي")
```

## Data model

### Article

Validated with Pydantic (`models/articles.py`); unknown fields are rejected.

| Field | Description |
|---|---|
| `article_id` | Unique ID within the corpus, e.g. `2014-amended-2019:article-0150-mukarrar` |
| `lineage_id` | Identifier shared by corresponding articles across versions |
| `version` | `2014-original` or `2014-amended-2019` |
| `number` | Article number |
| `suffix` | Article suffix (e.g. `مكرر`), when present |
| `text_ar` | Original Arabic text, as extracted and reviewed |
| `text_ar_search` | Normalized text used for retrieval |
| `start_page`, `end_page` | Source page range |
| `status` | Article status |
| `refs` | References to other articles |

### Evaluation set

`data/eval/gold.jsonl` holds manually prepared questions. Each row has an `id`, `question`, optional `type`, optional `expected_version`, and a list of `gold_article_ids` (empty for questions that have no answer in the corpus).

### Metrics

- **Recall@k:** the share of gold articles found in the top *k* results (k = 1, 5, 10).
- **MRR:** mean reciprocal rank of the first relevant result.
- **Version correctness:** the share of retrieved results that belong to the expected version.

Per-question results are written to `data/eval/retrieval_eval.json`.

## Project structure

```
constitution-rag/
├── data/
│   ├── raw/            # source PDFs + SOURCES.md (provenance and checksums)
│   ├── interim/        # OCR pages and segmented articles
│   ├── processed/      # articles, lineage, references, chunks
│   ├── embeddings/     # embedding metadata
│   └── eval/           # gold questions and evaluation reports
├── scripts/            # extraction, segmentation, checksums
├── src/constitution_rag/
│   ├── ingest/         # normalize, chunks, lineage, references, lookup, retrievers
│   ├── evaluation/     # metrics and benchmark runner
│   ├── models/         # Pydantic schemas
│   └── utils/          # JSONL I/O and query parsing
└── tests/
```

## Limitations

- OCR output was manually reviewed, but residual transcription errors are possible.
- The evaluation set is small and hand-built, so the numbers above should not be treated as general performance.
- Lineage records classified as `amended`, `repealed`, or `added` are flagged for review. The 0.9 similarity threshold is a heuristic.
- Hybrid retrieval has not yet been tuned, and its error analysis is still pending.

## Roadmap

- [x] OCR extraction and manual review
- [x] Article segmentation, normalization, and schema validation
- [x] Cross-version lineage matching
- [x] BM25, dense, and hybrid retrieval with version filtering
- [x] Initial evaluation set and metrics
- [ ] Hybrid error analysis and tuning
- [ ] Citation-grounded answer generation and abstention
- [ ] API development and evaluation

## Sources

Source documents, download dates, and checksums are recorded in [`data/raw/SOURCES.md`](data/raw/SOURCES.md).