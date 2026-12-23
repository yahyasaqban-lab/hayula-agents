---
name: rag-indexing
description: Build and evaluate document chunking, embedding, and hybrid retrieval pipelines.
---

# RAG Indexing Workflow

1. **Chunking:** Split documents along semantic boundaries (headings/paragraphs) with modest overlap (`10–15%`).
2. **Hybrid Retrieval:** Combine dense vector search with keyword/BM25 search and reranking.
3. **Grounding:** Attach source file/URL metadata to every chunk and require inline citations in answers.
