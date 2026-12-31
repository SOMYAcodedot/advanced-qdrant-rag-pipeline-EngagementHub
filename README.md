# Multimodal Document Retrieval Pipeline (Azure OpenAI + Qdrant)

A retrieval pipeline for enterprise documents. It reads PDF, Word and PowerPoint files from Azure Blob Storage, extracts text and image content, stores embeddings in Qdrant, and returns the most relevant chunks for a question, filtered by client, project stage and document.

> **Scope:** this project covers the ingestion and retrieval parts of a RAG system. It returns ranked source chunks and does not yet generate a final answer from them.

## Features

- **Multiple formats:** `.pdf`, `.doc`, `.docx`, `.ppt`, `.pptx`
- **Image understanding:** slides and embedded images are described by a GPT vision model, so visual content is searchable
- **Two-level summaries:** one sentence per chunk, plus a 3-5 sentence summary per file
- **Metadata filtering:** by client, stage and, in the reranking scripts, filename
- **Three retrieval strategies:** vector search, reranking, and multi-query with reranking
- **Incremental ingestion:** processed files are tagged in Blob Storage and skipped on the next run
- **Batching:** embeddings are generated 50 at a time and uploaded to Qdrant 20 at a time

## Architecture

```mermaid
flowchart TD
    A[Azure Blob Storage] --> B{File type}
    B -->|PPT / PPTX| C[LibreOffice: convert to PDF]
    B -->|DOC / DOCX| D[LibreOffice: convert to PDF]
    B -->|PDF| E[PyMuPDF: extract text and images]
    D --> E
    C --> F[Render each slide as an image]
    F --> G[GPT vision: one description per slide]
    E --> H[GPT vision: describe embedded images]
    H --> I[Split into token-based chunks]
    G --> J[Chunk and file summaries]
    I --> J
    J --> K[Azure OpenAI embeddings]
    K --> L[(Qdrant)]

    Q[User question] --> R[Optional query rewriting]
    R --> S[Vector search with metadata filter]
    L --> S
    S --> T[Optional cross-encoder reranking]
    T --> U[Top 4 chunks]
```

## Project Structure

```text
.
├── base_function.py                  # Ingestion: Blob Storage to Qdrant
├── retrieval_basic.py                # Vector search + metadata filter
├── retrieval_rerank.py               # Vector search + reranking
├── retrieval_multiquery_rerank.py    # Query rewriting + reranking
├── reset_blobs.py                    # Clears the "processed" tag on blobs
├── requirements.txt
└── README.md
```

## Tech Stack

| Component | Technology |
|---|---|
| File storage | Azure Blob Storage |
| Vision, summaries, query rewriting | Azure OpenAI chat models |
| Embeddings | Azure OpenAI `text-embedding-ada-002` (1536 dimensions) |
| Vector database | Qdrant (cosine similarity) |
| Reranking | Sentence Transformers `CrossEncoder` |
| Document processing | PyMuPDF, LibreOffice, Pillow |
| Chunking | LangChain text splitters, tiktoken |

## Getting Started

### Prerequisites

- Python 3.10+
- [LibreOffice](https://www.libreoffice.org/download/) (required for Word and PowerPoint files)
- An Azure Storage account with a blob container
- An Azure OpenAI resource with an embedding deployment and a vision-capable chat deployment
- A Qdrant instance (cloud or self-hosted)

### Installation

```bash
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -r requirements.txt
```

`requirements.txt`:

```text
azure-storage-blob
openai
langchain-text-splitters
PyMuPDF
qdrant-client
sentence-transformers
torch
Pillow
python-dotenv
tiktoken
```

### Configuration

Create a `.env` file in the project root. Variable names are case-sensitive on Linux and macOS.

```env
# Azure OpenAI
AZURE_OPENAI_API_KEY=your-api-key
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT=gpt-4o-mini
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=text-embedding-ada-002

# Azure Blob Storage
AzureWebJobsStorage=your-storage-connection-string
Source_container=your-container-name

# Qdrant
QDRANT_URL=https://your-qdrant-url:6333
QDRANT_API_KEY=your-qdrant-api-key
Collection_name=your-collection-name

# Reranker (needed only by the reranking scripts)
reranker_model=cross-encoder/ms-marco-MiniLM-L-6-v2
```

The multi-query script uses a chat deployment named `gpt-4o`, which is set in the code. Change it there if your deployment has another name.

Never commit `.env`. Add these lines to `.gitignore`:

```text
.env
venv/
__pycache__/
temp_batch_files/
```

## Usage

### 1. Organise files in Blob Storage

Client and stage are read from the blob path:

| Blob path | Client | Stage |
|---|---|---|
| `ClientA/Discovery/proposal.pdf` | `ClientA` | `Discovery` |
| `ClientA/proposal.pdf` | `ClientA` | `General` |
| `proposal.pdf` | `UnknownClient` | `General` |

### 2. Ingest documents

```bash
python base_function.py
```

This creates the Qdrant collection if needed, processes new files, and tags each completed file with `processed=yes`.

### 3. Query documents

```bash
python retrieval_rerank.py
```

Choose a client, a stage and optionally a file, then enter your question. The script prints the top 4 chunks with their score, filename, page number, summary and a content preview.

### 4. Reprocess files (optional)

```bash
python reset_blobs.py
python base_function.py
```

> **Warning:** the reset script clears all custom metadata on tagged blobs, but does not delete anything from Qdrant. Chunk IDs are random, so delete the old points or collection first to avoid duplicates.

## Retrieval Strategies

| Script | How it works | Best for |
|---|---|---|
| `retrieval_basic.py` | Embeds the question and returns the top 4 matches. Client and stage are typed in and must match exactly. | Speed and a simple baseline |
| `retrieval_rerank.py` | Retrieves 20 candidates, then reranks them with a cross-encoder to select 4 | Better ranking without extra LLM calls |
| `retrieval_multiquery_rerank.py` | Searches with the original question plus up to 3 rewrites (8 results each), removes duplicates, then reranks up to 30 candidates to select 4 | Vague questions or differing terminology |

## How Ingestion Works

1. **Convert:** Word and PowerPoint files are converted to PDF with LibreOffice.
2. **Extract:** each slide is rendered and described as one chunk. For PDF and Word files, text is extracted and embedded images of at least 100 × 100 px are described inline.
3. **Chunk:** PDF and Word text is split into chunks of up to 1,000 tokens with a 150-token overlap.
4. **Summarise:** a summary is generated for each chunk, then combined into a file summary.
5. **Embed and store:** vectors and metadata are uploaded to Qdrant.

### Stored metadata

| Field | Description |
|---|---|
| `client`, `stage` | Taken from the blob path |
| `file_uuid`, `filename` | Source file identifiers |
| `page_number` | Page or slide where the chunk starts |
| `content` | Chunk text or slide description |
| `chunk_summary`, `file_summary` | Generated summaries |
| `image` | Related images, base64-encoded |

## Known Limitations

- Base64 images are stored in Qdrant payloads, which increases storage use.
- Client, stage and file menus are built from the first 1,000 matching chunks, so large collections may show incomplete lists.
- If an image description or summary call fails, the file is still marked as processed.
- The displayed "Retrieval Confidence Score" is an average of model scores, not a probability. In the multi-query script it uses cosine scores, although the order comes from the reranker.
- The vector size is fixed at 1536, so a different embedding model may require a code change and a new collection.

## Roadmap

- [ ] Generate answers with source citations
- [ ] Store images in Blob Storage and keep only URLs in Qdrant
- [ ] Use deterministic chunk IDs to prevent duplicates
- [ ] Add retrieval evaluation metrics
- [ ] Add an API or web interface
