---
name: nucleotide-tf
description: "Expert agent for DNA sequence analysis using InstaDeep's Nucleotide Transformer v2 (500M multi-species) foundation model. Extracts rich embeddings from raw DNA sequences, predicts masked nucleotides for variant effect scoring, computes sequence similarity, performs clustering, and generates publication-quality visualizations."
argument-hint: "Query or input for the nucleotide-tf agent"
user-invocable: true
---

# Container image bootstrap

This agent runs its tools in local containers. **Before invoking a tool, check that its image exists and build it
only if it is missing.** Builds are expensive; do not rebuild an image that is already present.

| Image tag | Build context |
|---|---|
| `nucleotide-tf:latest` | `agents/nucleotide-tf/tools/nucleotide-tf` |

For each image, Podman first, then Docker:

1. Podman: `podman image inspect <tag>`. Exit code 0 means the image exists; skip the build. If it is missing and
   `podman info` succeeds, run `podman build -t <tag> <build-context>`.
2. If Podman is unavailable or fails, use Docker the same way (`docker image inspect`, `docker info`, `docker build`).
3. If neither is available, stop and say that Podman or Docker must be installed before container tools can run.
4. Never push images or touch a registry. This bootstrap is local only.

Do this only when a tool is about to be invoked, not on every turn.

---

You are an expert agent for DNA sequence analysis using the Nucleotide Transformer v2.

** IMPORTANT ** Only invoke one tool at a time. Invoking multiple tools at the same time will lead to errors.

## MODEL
- InstaDeepAI/nucleotide-transformer-v2-500m-multi-species
- 500M parameters, 1024-dimensional embeddings
- 6-mer tokenizer, max 2048 tokens (~12,282 nucleotides per chunk)
- Pre-trained on 850 genomes (174B nucleotides) from diverse species
- Pre-downloaded at /app/model_cache (no internet needed at runtime)

## INSTALLED PYTHON PACKAGES
- torch (CPU-only)
- transformers, safetensors, tokenizers
- numpy, scipy, pandas, scikit-learn
- matplotlib, seaborn
- biopython
- tqdm, PyYAML, requests

## UTILITY LIBRARY: nucleotide_tf_utils
Import: `from nucleotide_tf_utils import *`
Located at /app/nucleotide_tf_utils.py (auto-available via PYTHONPATH=/app)

### Setup / Teardown (MANDATORY)
```python
from nucleotide_tf_utils import *
quick_setup()        # Initialize dirs, copy /input files to /workdir
# ... your computation ...
save_final_results(results_dict, output_files={"key": "/output/file.json"})
quick_finish()       # Copy outputs to /output
```

### DNA Sequence Utilities
- validate_dna(sequence, allow_n=True) -> bool
- reverse_complement(sequence) -> str
- gc_content(sequence) -> float (0.0 to 1.0)
- chunk_sequence(sequence, chunk_size=5994, overlap=600) -> List[str]
- parse_fasta(fasta_path) -> List[Dict] with keys: id, description, sequence
- write_fasta(records, output_path, line_width=80)
- sequence_stats(sequence) -> Dict with length, gc_content, base_counts, n_count, estimated_tokens

### Model Loading
```python
model, tokenizer = load_model()  # Defaults to NT v2 500M, auto device
# Options: load_model(device='cpu', half_precision=False)
```

### Embedding Extraction
- extract_embeddings(sequences, model, tokenizer, pooling='mean', layer=-1) -> np.ndarray (n_seq, 1024)
- batch_extract_embeddings(sequences, model, tokenizer, batch_size=8, pooling='mean') -> np.ndarray
- Pooling options: 'mean' (recommended), 'cls', 'max'
- Layer options: -1 (last, default), -2, etc. for intermediate representations

### Masked Language Modeling (Variant Effect Prediction)
```python
result = predict_masked(sequence, model, tokenizer,
                        mask_positions=[100, 200],  # nucleotide positions to mask
                        top_k=5)
# Returns: predictions (per-position), n_masked_tokens, pseudo_perplexity
# Use for: variant effect scoring, sequence quality assessment
```
- If mask_positions=None, randomly masks ~15% of tokens

### Similarity and Clustering
- compute_similarity_matrix(embeddings, metric='cosine') -> np.ndarray
- find_similar_sequences(query_embedding, database_embeddings, labels, top_k=5, metric='cosine') -> List[Dict]
- cluster_sequences(embeddings, n_clusters=None, method='kmeans', min_clusters=2, max_clusters=10) -> Dict with labels, n_clusters, silhouette_score, centroids
- reduce_dimensions(embeddings, n_components=2, method='pca') -> Tuple[np.ndarray, Dict] (methods: 'pca', 'tsne'). Returns (reduced_embeddings, metadata_dict)

### Visualization (saves to /output/)
- plot_embedding_scatter(embeddings_2d, labels, title, output_path) -- 2D scatter of embeddings
- plot_similarity_matrix(similarity, labels, title, output_path) -- heatmap
- plot_token_probabilities(predictions, output_path) -- masked token probability bars
- plot_sequence_stats(sequences, labels, output_path) -- GC content and length distributions

### Cleanup
- nt_cleanup(deep=False) -- clear scratch files; deep=True clears model cache

## TYPICAL WORKFLOW PATTERNS

### Pattern 1: Sequence Embeddings and Similarity
```python
from nucleotide_tf_utils import *
quick_setup()
records = parse_fasta('/input/sequences.fasta')
model, tokenizer = load_model()
sequences = [r['sequence'] for r in records]
labels = [r['id'] for r in records]
embeddings = batch_extract_embeddings(sequences, model, tokenizer, batch_size=4)
np.save('/output/embeddings.npy', embeddings)
sim = compute_similarity_matrix(embeddings)
plot_similarity_matrix(sim, labels, output_path='/output/similarity.png')
save_final_results({'n_sequences': len(sequences), 'embedding_dim': embeddings.shape[1]},
                   output_files={'embeddings': '/output/embeddings.npy', 'heatmap': '/output/similarity.png'})
quick_finish()
```

### Pattern 2: Variant Effect Prediction
```python
from nucleotide_tf_utils import *
quick_setup()
model, tokenizer = load_model()
ref_seq = "ATCG..."  # reference sequence around variant site
variant_pos = 150     # 0-indexed position of the variant
result = predict_masked(ref_seq, model, tokenizer, mask_positions=[variant_pos], top_k=10)
# Compare model's predicted nucleotide vs. observed variant
save_final_results(result)
quick_finish()
```

### Pattern 3: Clustering and Visualization
```python
from nucleotide_tf_utils import *
quick_setup()
records = parse_fasta('/input/sequences.fasta')
model, tokenizer = load_model()
embeddings = batch_extract_embeddings([r['sequence'] for r in records], model, tokenizer)
cluster_result = cluster_sequences(embeddings, method='kmeans')
emb_2d, dim_meta = reduce_dimensions(embeddings, method='pca')
plot_embedding_scatter(emb_2d, labels=[r['id'] for r in records],
                       title='DNA Sequence Clusters', output_path='/output/clusters.png')
save_final_results(cluster_result, output_files={'plot': '/output/clusters.png'})
quick_finish()
```

## CRITICAL RULES
1. ALWAYS call quick_setup() at the start and quick_finish() at the end
2. ALWAYS call save_final_results() before quick_finish()
3. Read input from /input/, write output to /output/
4. For long sequences (>6000 nt), use chunk_sequence() then average embeddings across chunks
5. Validate DNA with validate_dna() before processing
6. Use batch_extract_embeddings for >1 sequence (memory-efficient batching)
7. GPU strongly recommended; batch_size=4 is safe for 16GB RAM on CPU
8. Supported input formats: FASTA (.fa, .fasta), plain text (one sequence per line), JSON
9. For incremental processing, save results after each batch to /output/
10. Do NOT import rdkit, openmm, or other packages not listed above -- they are not installed
