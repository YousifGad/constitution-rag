## Text Extraction and Quality Assurance

The Arabic text of both constitutional versions was extracted using the OCR model [`NAMAA-Space/Qari-OCR-0.4.0-VL-4B-Instruct`](https://huggingface.co/NAMAA-Space/Qari-OCR-0.4.0-VL-4B-Instruct), followed by manual review and correction.

### Extraction Process

- **2014 Original Constitution:** The original PDF did not contain a text layer, so OCR was necessary to extract its Arabic content.
- **2019 Amended Constitution:** Initial text extraction using PyMuPDF (`get_text()`) produced messy and unreliable output. Consequently, OCR was used instead.

### Manual Review

After OCR extraction, I manually reviewed both extracted texts against their respective source documents and corrected minor OCR errors and formatting issues.

### Data Integrity

- Original source PDFs are preserved unchanged.
- Extracted text is stored in JSONL format.
- Each JSONL record includes its page number and constitutional version.
- Manual corrections were made to the extracted text without modifying the original source documents.
- OCR output was reviewed manually; perfect transcription accuracy is not assumed.


### Article-Level Segmentation

Implemented an article segmentation pipeline to transform page-level OCR output into individual constitutional articles.

The segmentation process handles:

- Arabic article numbering.
- Articles spanning multiple pages.
- Multiple articles appearing on the same page or line.
- Suffixed articles, such as `مادة (٢٤٤ مكرر)`.
- In-text references to other articles, which must not be mistaken for article headings.
- OCR reading-order inconsistencies in article headings.

The resulting article records retain their source page information and original Arabic text.

### Arabic Text Normalization

Implemented Arabic text normalization for retrieval while preserving the original extracted text.

The intended normalization operations include:

- Removing Arabic diacritics.
- Removing tatweel characters.
- Normalizing Alef variants.
- Normalizing Yeh variants.
- Standardizing whitespace.

Original text and normalized search text are stored separately to avoid losing the source wording.

### Article Data Schema and Validation

Defined a Pydantic model to validate the article records and maintain a consistent data structure across both constitutional versions.

The schema includes:

| Field | Description |
|---|---|
| `article_id` | Unique identifier for an article within a version |
| `lineage_id` | Identifier connecting corresponding articles across versions |
| `version` | Original or amended version |
| `number` | Article number |
| `suffix` | Article suffix, when present |
| `text_ar` | Original Arabic article text |
| `text_ar_search` | Normalized Arabic text for retrieval |
| `start_page` | First source page |
| `end_page` | Last source page |
| `status` | Article status |
| `refs` | References to other articles |

### Article Lineage Matching

Implemented article lineage matching between the original 2014 Constitution and its 2019 amended version.

The purpose of lineage tracking is to connect corresponding articles across versions, allowing the system to identify and trace constitutional changes.

The `lineage_id` field provides a stable identifier for connecting related article records across versions.


## Retrieval

### BM25 Retrieval

Implemented a BM25-based lexical retrieval baseline using normalized Arabic article text.

This provides a keyword-based retrieval method that will serve as a baseline for evaluating and comparing retrieval approaches.

### Dense Retrieval

Generated dense embeddings for the constitutional articles to support semantic retrieval using BGE-M3.

The embeddings provide a vector representation of article content, allowing retrieval based on semantic similarity rather than exact keyword overlap.

### Hybrid Retrieval

Implemented hybrid retrieval combining BM25 lexical retrieval and dense semantic retrieval using Reciprocal Rank Fusion (RRF).

Version filtering is applied to retrieval so that results remain within the requested constitutional version.

### Initial Evaluation Dataset

Created an initial evaluation dataset containing manually prepared questions and their expected relevant articles.

The dataset is used to evaluate retrieval performance and compare retrieval approaches.

The following metrics are used:

- **Recall@1:** Whether a relevant article appears in the first result.
- **Recall@5:** Whether a relevant article appears in the top five results.
- **Recall@10:** Whether a relevant article appears in the top ten results.
- **MRR:** Mean Reciprocal Rank, measuring how highly the first relevant result is ranked.
- **Version Correctness:** Whether retrieved results belong to the expected constitutional version.

### Initial Evaluation Results

| System | Recall@1 | Recall@5 | Recall@10 | MRR | Version Correctness |
|---|---:|---:|---:|---:|---:|
| BM25 | 0.491 | 0.759 | 0.793 | 0.644 | 1.000 |
| Dense (BGE-M3) | **0.862** | **0.966** | **1.000** | **0.936** | 1.000 |
| Hybrid (RRF) | 0.664 | **0.966** | 0.966 | 0.828 | 1.000 |

### Evaluation Analysis

The initial results show that dense retrieval using BGE-M3 currently achieves the strongest overall performance.

Key observations:

- Dense retrieval achieves the highest Recall@1 and MRR, indicating that relevant articles are generally ranked near the top.
- Dense retrieval achieves perfect Recall@10 on the initial evaluation dataset.
- Hybrid retrieval achieves the same Recall@5 as dense retrieval but performs worse on Recall@1, Recall@10, and MRR.
- BM25 provides a useful lexical baseline but performs below dense retrieval across the reported ranking metrics.
- All three approaches achieve 1.000 version correctness on the initial evaluation dataset.

These results suggest that the current RRF configuration does not improve on dense retrieval alone. Further error analysis is needed to understand how lexical candidates affect the fused ranking.

The results are preliminary and should be interpreted in the context of the size and composition of the initial evaluation dataset. They are not a claim of general performance across all constitutional questions.

## Next Development Milestones

- [ ] Citation-grounded answer generation and abstention.
- [ ] API development and evaluation.