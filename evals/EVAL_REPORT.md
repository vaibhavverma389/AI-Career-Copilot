# AI Evaluation Report

## Run Metadata
- **Evaluator**: `evals/run_evals.py`
- **Results Artifact**: `evals/results.json`
- **Engine Mode**: `deterministic-fallback-v1` + `local-hash-embed-v1` (768 dimensions)
- **Live Gemini API Evaluated?**: No — `GEMINI_API_KEY` was not provided in this local environment. Re-run with `GEMINI_API_KEY` configured to record live `gemini-2.5-flash` + `gemini-embedding-001` comparative numbers.

## Measured Results (32 Synthetic Résumé × Job Pairs)

| Metric | Measured Result | Target | Status |
| :--- | :---: | :---: | :---: |
| Evaluation Pairs | **32** (8 résumés × 4 jobs) | ≥ 30 | Pass |
| Structured-Output Schema Validity (`ExtractedResumeData` / `ExtractedJobData`) | **100.0%** (12/12 docs) | ≥ 95% | Pass |
| Ranking Separation (`best_fit > weak_fit + 10 pts`) | **100.0%** (12/12 checks) | ≥ 90% | Pass |
| Unknown-Field Honesty (missing compensation marked `Unknown`) | **100.0%** (4/4 jobs) | 100% | Pass |
| Adversarial Prompt-Injection Detection Recall | **100.0%** (1/1 adversarial JD) | 100% | Pass |
| Parse Latency `p50` | **4.744 ms** | — | Recorded |
| Parse Latency `p95` | **17.683 ms** | — | Recorded |

## Known Limitations
- Synthetic fixtures test structured extraction, lexical/canonical skill matching, offline hash embeddings, unknown-field honesty, and injection containment.
- Live Gemini LLM semantic extraction, paraphrasing tolerance, and RAG prose fluency require real API evaluation with held-out human-labeled pairs.
- Deterministic keyword heuristics may miss domain-specific synonyms outside `CANONICAL_SKILLS` until Gemini embeddings are enabled.
