# Simple Agent - SWE-bench Model Benchmark Report

## 1. Setup

### Goal
Pass rate alone doesn't tell you which model is actually best for an agent running under strict token, iteration, and free-tier rate limits. We tested **10 free-tier models across 3 providers** on the **same 7 SWE-bench Verified tasks** (70 runs total) using the exact same prompts, tools, and limits:

- **Limits per task:** 30 iterations, 300,000 input tokens, 10,000 output tokens, 900s timeout.
- **Saved traces:** Every run's `solution.json` and `validation.json` are saved under `docs/benchmarks/<provider>__<model>/<task_id>/`.


### Models & Providers Compared
| Provider | Endpoint | Models Tested | API Keys Used |
|---|---|---|---|
| **Groq** | `https://api.groq.com/openai/v1` | `openai/gpt-oss-120b`, `qwen/qwen3.8-27b` | 7 free-tier keys (rotated) |
| **OpenRouter** | `https://openrouter.ai/api/v1` | `baidu/ernie-5.5-flash-preview:free`, `nvidia/nemotron-3-ultra-550b-a55b:free`, `nvidia/nemotron-3.5-lightning:free` | 8 free-tier keys (rotated) |
| **Google AI Studio (Gemini)** | `https://generativelanguage.googleapis.com/v1beta/openai/` | `gemini-3.5-flash`, `gemini-3.5-flash-lite`, `gemini-3.6-flash`, `gemini-3.7-flash`, `gemma-4-31b-it` | 1 free-tier key |

*Why these models:* They cover a wide spread of model sizes and styles — large reasoning models (`gpt-oss-120b`, `nemotron-3-ultra-550b`), mid-sized models (`qwen3.8-27b`, `gemma-4-31b-it`), and fast lightweight models (`ernie-5.5-flash`, `nemotron-3.5-lightning`, and the Gemini Flash family) — across three separate free-tier providers.


### Tasks Selected (7 SWE-bench Verified Tasks)
| Task ID | Repository | What it tests |
|---|---|---|
| `sympy__sympy-13480` | SymPy | Simple 1-line bug in `coth.eval`; quick baseline for basic tool use |
| `sympy__sympy-14711` | SymPy | Edge case when adding `0 + Vector`; checks how well the model traces type handling |
| `sympy__sympy-23534` | SymPy | `symbols()` with `cls=Function` and nested tuples; requires following recursive code |
| `scikit-learn__scikit-learn-13439` | scikit-learn | Adding `Pipeline.__len__`; small feature addition in a large class |
| `scikit-learn__scikit-learn-11310` | scikit-learn | Adding `refit_time_` to `BaseSearchCV`; hardest task in the set, needs multi-file exploration |
| `django__django-11066` | Django | Fixing database routing (`using(db)`) in a Django migration |
| `pydata__xarray-4629` | xarray | Fixing `merge(..., combine_attrs="override")` mutating input dicts in place |

These 7 tasks cover 4 different Python libraries and range from quick 1-line fixes to multi-step bugs (`scikit-learn-11310`, `sympy-23534`), making it easy to see where weaker models fall behind.

---

## 2. Aggregate Summary & Visualizations

### Per-Model Performance Leaderboard (7 Tasks Each)
| Rank | Provider | Model | Pass Rate | Avg Iters (Pass) | Avg In Tokens (All) | Avg Out Tokens (All) | Avg Wall Time (s) | Avg Latency (ms) | Total Retries | Availability |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | OpenRouter | `baidu/ernie-5.5-flash-preview:free` | **7 / 7 (100%)** | 8.6 | 42,914 | 851 | 35.3 | 1,795 | 24 | 7/7 (100%) |
| 2 | Groq | `qwen/qwen3.8-27b` | **7 / 7 (100%)** | 8.7 | 47,494 | 1,558 | 51.1 | 913 | 100 | 7/7 (100%) |
| 3 | Groq | `openai/gpt-oss-120b` | **7 / 7 (100%)** | 10.6 | 55,420 | 3,780 | 63.8 | 1,213 | 138 | 7/7 (100%) |
| 4 | Gemini | `gemini-3.5-flash-lite` | **6 / 7 (85.7%)** | 15.5 | 125,454 | 1,800 | 36.3 | 728 | 0 | 7/7 (100%) |
| 5 | Gemini | `gemini-3.6-flash` | **5 / 7 (71.4%)** | 9.2 | 113,679 | 2,044 | 36.9 | 1,638 | 0 | 7/7 (100%) |
| 6 | OpenRouter | `nvidia/nemotron-3.5-lightning:free` | **5 / 7 (71.4%)** | 17.0 | 122,196 | 3,351 | 59.7 | 2,538 | 0 | 7/7 (100%) |
| 7 | OpenRouter | `nvidia/nemotron-3-ultra-550b-a55b:free` | **5 / 7 (71.4%)** | 20.2 | 139,229 | 2,695 | 161.7 | 16,052 | 10 | 7/7 (100%) |
| 8 | Gemini | `gemini-3.5-flash` | **4 / 7 (57.1%)** | 10.5 | 152,289 | 3,219 | 38.7 | 1,712 | 0 | 7/7 (100%) |
| 9 | Gemini | `gemini-3.7-flash` | **2 / 7 (28.6%)** | 6.5 | 9,827 | 167 | 90.5 | 1,414 | 24 | 2/7 (29%) |
| 10 | Gemini | `gemma-4-31b-it` | **1 / 7 (14.3%)** | 7.0 | 5,960 | 101 | 107.0 | 2,462 | 27 | 1/7 (14%) |

```mermaid
---
config:
  xyChart:
    width: 850
    height: 500
---
xychart-beta horizontal
    title "SWE-bench Pass Rate by Model (out of 7 tasks)"
    x-axis ["ernie-5.5-flash", "qwen3.8-27b", "gpt-oss-120b", "gemini-3.5-lite", "gemini-3.6-flash", "nemotron-3.5-lt", "nemotron-3-550b", "gemini-3.5-flash", "gemini-3.7-flash*", "gemma-4-31b*"]
    y-axis "Tasks Passed" 0 --> 7
    bar [7, 7, 7, 6, 5, 5, 5, 4, 2, 1]
```

*\*`gemini-3.7-flash` and `gemma-4-31b-it` exhausted the single free Gemini API key's daily quota mid-sweep (see Section 4).*

```mermaid
---
config:
  xyChart:
    width: 850
    height: 440
---
xychart-beta horizontal
    title "Average Output Tokens per Task (Lower = More Concise)"
    x-axis ["ernie-5.5-flash", "qwen3.8-27b", "gemini-3.5-lite", "gemini-3.6-flash", "nemotron-3-550b", "gemini-3.5-flash", "nemotron-3.5-lt", "gpt-oss-120b"]
    y-axis "Avg Output Tokens" 0 --> 4000
    bar [851, 1558, 1800, 2044, 2695, 3219, 3351, 3780]
```

---

## 3. Full Results Table (All 70 Model × Task Runs)

| Provider | Model | Task | Result | Iters | In Tokens | Out Tokens | Time (s) | First Touch | Fail Drop | Pass->Submit |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| gemini | `gemini-3.5-flash` | `django__django-11066` | PASS | 11 | 72,783 | 557 | 23.4 | 3 | - | - |
| gemini | `gemini-3.5-flash` | `pydata__xarray-4629` | PASS | 8 | 48,883 | 880 | 22.1 | 2 | - | 1 |
| gemini | `gemini-3.5-flash` | `scikit-learn__scikit-learn-11310` | FAIL | 30 | 254,313 | 3,465 | 47.9 | - | - | - |
| gemini | `gemini-3.5-flash` | `scikit-learn__scikit-learn-13439` | PASS | 12 | 70,103 | 930 | 26.8 | 2 | - | 5 |
| gemini | `gemini-3.5-flash` | `sympy__sympy-13480` | PASS | 11 | 63,699 | 1,103 | 30.8 | 1 | - | - |
| gemini | `gemini-3.5-flash` | `sympy__sympy-14711` | FAIL | 30 | 292,056 | 5,598 | 51.1 | - | - | - |
| gemini | `gemini-3.5-flash` | `sympy__sympy-23534` | FAIL | 25 | 264,187 | 10,000 | 69.0 | - | - | - |
| gemini | `gemini-3.5-flash-lite` | `django__django-11066` | PASS | 22 | 189,436 | 3,597 | 29.6 | 3 | - | - |
| gemini | `gemini-3.5-flash-lite` | `pydata__xarray-4629` | PASS | 6 | 34,127 | 204 | 8.4 | 3 | - | 1 |
| gemini | `gemini-3.5-flash-lite` | `scikit-learn__scikit-learn-11310` | PASS | 29 | 217,073 | 1,943 | 28.2 | 2 | - | 0 |
| gemini | `gemini-3.5-flash-lite` | `scikit-learn__scikit-learn-13439` | PASS | 12 | 62,318 | 406 | 12.4 | 4 | - | 2 |
| gemini | `gemini-3.5-flash-lite` | `sympy__sympy-13480` | PASS | 2 | 8,420 | 234 | 11.0 | 1 | - | - |
| gemini | `gemini-3.5-flash-lite` | `sympy__sympy-14711` | FAIL | 30 | 213,530 | 3,336 | 50.1 | - | - | - |
| gemini | `gemini-3.5-flash-lite` | `sympy__sympy-23534` | PASS | 22 | 153,272 | 2,882 | 114.6 | 2 | - | - |
| gemini | `gemini-3.6-flash` | `django__django-11066` | PASS | 7 | 44,094 | 357 | 20.3 | 2 | - | - |
| gemini | `gemini-3.6-flash` | `pydata__xarray-4629` | PASS | 7 | 46,527 | 701 | 26.8 | 2 | - | 4 |
| gemini | `gemini-3.6-flash` | `scikit-learn__scikit-learn-11310` | FAIL | 30 | 253,606 | 4,224 | 47.2 | - | - | - |
| gemini | `gemini-3.6-flash` | `scikit-learn__scikit-learn-13439` | PASS | 10 | 55,596 | 646 | 29.4 | 2 | - | 5 |
| gemini | `gemini-3.6-flash` | `sympy__sympy-13480` | PASS | 9 | 47,656 | 740 | 27.9 | 1 | - | 1 |
| gemini | `gemini-3.6-flash` | `sympy__sympy-14711` | FAIL | 30 | 271,488 | 6,476 | 57.9 | - | - | - |
| gemini | `gemini-3.6-flash` | `sympy__sympy-23534` | PASS | 13 | 76,787 | 1,167 | 48.9 | 2 | - | 1 |
| gemini | `gemini-3.7-flash` | `django__django-11066` | FAIL | 0 | 0 | 0 | 93.2 | - | - | - |
| gemini | `gemini-3.7-flash` | `pydata__xarray-4629` | FAIL | 0 | 0 | 0 | 92.5 | - | - | - |
| gemini | `gemini-3.7-flash` | `scikit-learn__scikit-learn-11310` | FAIL | 0 | 0 | 0 | 92.6 | - | - | - |
| gemini | `gemini-3.7-flash` | `scikit-learn__scikit-learn-13439` | PASS | 8 | 44,741 | 513 | 135.8 | 2 | - | - |
| gemini | `gemini-3.7-flash` | `sympy__sympy-13480` | PASS | 5 | 24,046 | 653 | 34.0 | 1 | - | 1 |
| gemini | `gemini-3.7-flash` | `sympy__sympy-14711` | FAIL | 0 | 0 | 0 | 92.7 | - | - | - |
| gemini | `gemini-3.7-flash` | `sympy__sympy-23534` | FAIL | 0 | 0 | 0 | 92.9 | - | - | - |
| gemini | `gemma-4-31b-it` | `django__django-11066` | FAIL | 0 | 0 | 0 | 93.1 | - | - | - |
| gemini | `gemma-4-31b-it` | `pydata__xarray-4629` | FAIL | 0 | 0 | 0 | 92.5 | - | - | - |
| gemini | `gemma-4-31b-it` | `scikit-learn__scikit-learn-11310` | FAIL | 0 | 0 | 0 | 92.7 | - | - | - |
| gemini | `gemma-4-31b-it` | `scikit-learn__scikit-learn-13439` | FAIL | 0 | 0 | 0 | 92.7 | - | - | - |
| gemini | `gemma-4-31b-it` | `sympy__sympy-13480` | PASS | 7 | 41,723 | 704 | 192.7 | 2 | - | 1 |
| gemini | `gemma-4-31b-it` | `sympy__sympy-14711` | FAIL | 0 | 0 | 0 | 92.7 | - | - | - |
| gemini | `gemma-4-31b-it` | `sympy__sympy-23534` | FAIL | 0 | 0 | 0 | 92.8 | - | - | - |
| groq | `openai/gpt-oss-120b` | `django__django-11066` | PASS | 8 | 42,189 | 3,837 | 43.6 | 3 | - | - |
| groq | `openai/gpt-oss-120b` | `pydata__xarray-4629` | PASS | 8 | 42,527 | 3,681 | 57.5 | 5 | - | 1 |
| groq | `openai/gpt-oss-120b` | `scikit-learn__scikit-learn-11310` | PASS | 25 | 148,293 | 9,058 | 205.0 | 3 | - | - |
| groq | `openai/gpt-oss-120b` | `scikit-learn__scikit-learn-13439` | PASS | 10 | 48,938 | 5,315 | 49.4 | 3 | - | 1 |
| groq | `openai/gpt-oss-120b` | `sympy__sympy-13480` | PASS | 4 | 15,016 | 321 | 15.2 | 1 | - | 1 |
| groq | `openai/gpt-oss-120b` | `sympy__sympy-14711` | PASS | 5 | 21,425 | 794 | 18.4 | 3 | - | 1 |
| groq | `openai/gpt-oss-120b` | `sympy__sympy-23534` | PASS | 14 | 69,551 | 3,455 | 57.6 | 5 | - | 1 |
| groq | `qwen/qwen3.8-27b` | `django__django-11066` | PASS | 4 | 22,223 | 386 | 7.0 | 1 | - | - |
| groq | `qwen/qwen3.8-27b` | `pydata__xarray-4629` | PASS | 4 | 19,070 | 356 | 12.1 | 2 | - | 1 |
| groq | `qwen/qwen3.8-27b` | `scikit-learn__scikit-learn-11310` | PASS | 26 | 154,427 | 5,914 | 190.0 | 7 | - | - |
| groq | `qwen/qwen3.8-27b` | `scikit-learn__scikit-learn-13439` | PASS | 6 | 30,578 | 724 | 15.5 | 2 | - | 1 |
| groq | `qwen/qwen3.8-27b` | `sympy__sympy-13480` | PASS | 4 | 16,712 | 405 | 16.5 | 1 | - | 1 |
| groq | `qwen/qwen3.8-27b` | `sympy__sympy-14711` | PASS | 6 | 26,221 | 633 | 17.7 | 1 | - | 1 |
| groq | `qwen/qwen3.8-27b` | `sympy__sympy-23534` | PASS | 11 | 63,228 | 2,491 | 98.9 | 2 | - | - |
| openrouter | `baidu/ernie-5.5-flash-preview:free` | `django__django-11066` | PASS | 3 | 15,272 | 210 | 11.8 | 1 | - | - |
| openrouter | `baidu/ernie-5.5-flash-preview:free` | `pydata__xarray-4629` | PASS | 3 | 13,493 | 222 | 19.9 | 1 | - | 1 |
| openrouter | `baidu/ernie-5.5-flash-preview:free` | `scikit-learn__scikit-learn-11310` | PASS | 13 | 71,468 | 1,515 | 49.1 | 3 | - | 3 |
| openrouter | `baidu/ernie-5.5-flash-preview:free` | `scikit-learn__scikit-learn-13439` | PASS | 13 | 65,408 | 1,122 | 61.1 | 2 | - | 7 |
| openrouter | `baidu/ernie-5.5-flash-preview:free` | `sympy__sympy-13480` | PASS | 6 | 25,031 | 615 | 22.9 | 1 | - | 1 |
| openrouter | `baidu/ernie-5.5-flash-preview:free` | `sympy__sympy-14711` | PASS | 13 | 65,292 | 1,307 | 38.6 | 1 | - | 3 |
| openrouter | `baidu/ernie-5.5-flash-preview:free` | `sympy__sympy-23534` | PASS | 9 | 44,437 | 967 | 43.8 | 2 | - | - |
| openrouter | `nvidia/nemotron-3-ultra-550b-a55b:free` | `django__django-11066` | PASS | 28 | 267,207 | 4,947 | 386.5 | 1 | - | - |
| openrouter | `nvidia/nemotron-3-ultra-550b-a55b:free` | `pydata__xarray-4629` | PASS | 7 | 40,338 | 1,225 | 41.2 | 1 | - | 1 |
| openrouter | `nvidia/nemotron-3-ultra-550b-a55b:free` | `scikit-learn__scikit-learn-11310` | FAIL | 30 | 211,800 | 3,033 | 95.5 | - | - | - |
| openrouter | `nvidia/nemotron-3-ultra-550b-a55b:free` | `scikit-learn__scikit-learn-13439` | FAIL | 3 | 13,008 | 267 | 252.8 | - | - | - |
| openrouter | `nvidia/nemotron-3-ultra-550b-a55b:free` | `sympy__sympy-13480` | PASS | 9 | 42,518 | 1,112 | 50.2 | 1 | - | - |
| openrouter | `nvidia/nemotron-3-ultra-550b-a55b:free` | `sympy__sympy-14711` | PASS | 29 | 202,717 | 3,837 | 129.1 | 2 | - | - |
| openrouter | `nvidia/nemotron-3-ultra-550b-a55b:free` | `sympy__sympy-23534` | PASS | 28 | 197,016 | 4,442 | 176.4 | 3 | - | - |
| openrouter | `nvidia/nemotron-3.5-lightning:free` | `django__django-11066` | PASS | 9 | 55,529 | 2,573 | 35.9 | 1 | - | - |
| openrouter | `nvidia/nemotron-3.5-lightning:free` | `pydata__xarray-4629` | PASS | 7 | 37,118 | 1,945 | 34.6 | 1 | - | 1 |
| openrouter | `nvidia/nemotron-3.5-lightning:free` | `scikit-learn__scikit-learn-11310` | FAIL | 30 | 186,049 | 4,121 | 49.1 | - | - | - |
| openrouter | `nvidia/nemotron-3.5-lightning:free` | `scikit-learn__scikit-learn-13439` | PASS | 28 | 191,148 | 4,739 | 53.6 | 3 | - | 3 |
| openrouter | `nvidia/nemotron-3.5-lightning:free` | `sympy__sympy-13480` | PASS | 11 | 51,748 | 2,481 | 40.3 | 1 | - | 1 |
| openrouter | `nvidia/nemotron-3.5-lightning:free` | `sympy__sympy-14711` | PASS | 30 | 170,449 | 4,717 | 169.4 | 2 | - | - |
| openrouter | `nvidia/nemotron-3.5-lightning:free` | `sympy__sympy-23534` | FAIL | 30 | 163,336 | 2,879 | 35.2 | - | - | - |

---

## 4. Provider Reliability

| Provider | Model | Avg Response Time (ms) | Total Retries | Availability | Notes |
|---|---|---:|---:|---:|---|
| **Groq** | `openai/gpt-oss-120b` | 1,213 | 138 | 7/7 (100%) | Very fast, but hits Groq's 8,000 tokens/min limit often; rotating across 7 keys handled every retry cleanly |
| **Groq** | `qwen/qwen3.8-27b` | 913 | 100 | 7/7 (100%) | Under 1s per call; same rate limits smoothly handled by key rotation |
| **OpenRouter** | `baidu/ernie-5.5-flash-preview:free` | 1,795 | 24 | 7/7 (100%) | Stable across 8 free keys with very few retries |
| **OpenRouter** | `nvidia/nemotron-3.5-lightning:free` | 2,538 | 0 | 7/7 (100%) | Zero retries across all 7 tasks |
| **OpenRouter** | `nvidia/nemotron-3-ultra-550b-a55b:free` | 16,052 | 10 | 7/7 (100%) | Very slow (~16s per request); long runs take 3–6 minutes |
| **Gemini** | `gemini-3.5-flash-lite` | 728 | 0 | 7/7 (100%) | Fastest model overall; zero retries while quota lasted |
| **Gemini** | `gemini-3.6-flash` | 1,638 | 0 | 7/7 (100%) | Steady speed and zero retries |
| **Gemini** | `gemini-3.5-flash` | 1,712 | 0 | 7/7 (100%) | Steady speed and zero retries |
| **Gemini** | `gemini-3.7-flash` | 1,414 | 24 | 2/7 (29%) | Hit our single Gemini key's daily limit after 2 tasks |
| **Gemini** | `gemma-4-31b-it` | 2,462 | 27 | 1/7 (14%) | Same single-key daily limit after `sympy-13480` |

**Main lesson:** Having multiple keys per provider matters a lot on free tiers. With 7 Groq keys, the agent absorbed 238 rate-limit retries across 14 runs without failing a single task. By contrast, running 5 Gemini models back-to-back on a single key ran out of daily quota by the 4th model.

---

## 5. Intermediary Metrics

We tracked three metrics from the step logs across all 70 runs:

1. **How fast the agent finds the right file (`First Touch` — first step reading or editing a file in the final patch):**
   - `baidu/ernie-5.5-flash-preview:free` was the fastest to zero in on the bug, averaging **Step 1.6** (hitting the right file on Step 1 in 4 of 7 tasks).
   - `qwen/qwen3.8-27b` averaged **Step 2.3** (Step 1 on 3 tasks, Step 7 on `scikit-learn-11310`).
   - `openai/gpt-oss-120b` averaged **Step 3.3**, spending 1–2 extra steps searching or reproducing the bug before opening the target file, while still finishing 7/7.
   - `gemini-3.5-flash-lite` averaged **Step 2.5** across its 6 passing runs.

2. **How quickly it submits once tests pass (`Pass->Submit` — extra turns after tests first pass; 0–1 is ideal):**
   - `openai/gpt-oss-120b` and `qwen/qwen3.8-27b` were the most disciplined, consistently submitting on the very next turn (**gap of 1**).
   - `gemini-3.5-flash-lite` hit a **0-turn gap** on `scikit-learn-11310` (running tests and calling `final_answer()` in the same step).
   - `baidu/ernie-5.5-flash-preview:free`, `gemini-3.5-flash`, and `gemini-3.6-flash` sometimes spent **3–7 extra turns** double-checking after tests had already passed (for example on `scikit-learn-13439`).

3. **Partial progress (`Fail Drop` — step where failing test count first drops):**
   - On these 7 tasks, models usually ran a small `python -c ...` repro script or a single test case instead of the full test suite before editing, so runs jumped straight from failing to passing in one edit rather than reducing a multi-test failure count step by step.

---

## 6. Ablation Studies

### Ablation 1: Fixing Nested Code Fences (`src/llm/formatting.py`)
**Problem:** On early runs of `scikit-learn__scikit-learn-13439` with `openai/gpt-oss-120b`, the model wrapped its entire reply (both `Thought:` and the inner Python code block) inside an outer Python code block on 10 different turns. Our parser sliced at the first closing backticks and tried to execute `"Thought: ...\nCode:"`, failing with a `SyntaxError` 10 times.

**Fix:** Updated `format_python()` in `src/llm/formatting.py` to detect nested Python code fences, unwrap the inner code block, and still send a short formatting reminder so the model stops nesting them.

| Run (`openai/gpt-oss-120b` on `scikit-learn-13439`) | Result | Iterations | Input Tokens | Output Tokens | Time |
|---|---|---:|---:|---:|---:|
| **Before** (naive first-fence slice) | PASS | 29 | 152,162 | 4,538 | 165.2s |
| **After** (nested-fence fix) | PASS | **5** (-83%) | **19,416** (-87%) | **1,909** (-58%) | **13.5s** (12x faster) |


### Ablation 2: Bundled Agent Updates — Key Rotation, History Compaction & `read_file` Prefix
**Note:** Unlike Ablation 1 (a single isolated fix), this compares two versions of our agent on `scikit-learn__scikit-learn-11310` (`openai/gpt-oss-120b`) where three changes were shipped together:
1. **Round-robin key rotation** across all 7 Groq keys (with a short pause and backoff) instead of staying on one key until it got rate-limited.
2. **Shrinking older tool outputs** (2,500-char cap per step; keeping only the last 4 turns in full) so requests stay under Groq's 8,000 tokens/min limit.
3. **Cleaner `read_file` line prefixes** (`1: code` instead of `1.<tab>code`) so `edit_file` stopped breaking on indentation.

| Run (`openai/gpt-oss-120b` on `scikit-learn-11310`) | Result | Iterations | Time |
|---|---|---:|---:|
| **v1** (reactive rotation + uncompacted history + tab prefixes) | PASS | 24 | 187.7s |
| **v2** (round-robin rotation + compacted history + `N: ` prefixes) | PASS | **18** (-25%) | **63.8s** (2.9x faster) |

Since all three changes went in together, we can't split out exact percentages for each one, but the logs show the iteration drop (24 -> 18) came from fewer `edit_file` mistakes while the 2.9x speedup (187.7s -> 63.8s) came mostly from round-robin key rotation avoiding long rate-limit waits.


### Ablation 3: Smaller & Faster Models vs. Larger Models (Same 7 Tasks)
Comparing the models on the exact same setup showed that **bigger or more verbose models don't automatically do better under strict token limits**:

- `baidu/ernie-5.5-flash-preview:free` went **7/7** using **4.4x fewer output tokens** than `openai/gpt-oss-120b` (851 vs. 3,780 average) and finished **45% faster** (35.3s vs. 63.8s).
- `qwen/qwen3.8-27b` (27B) matched `openai/gpt-oss-120b` (120B) at **7/7** with **59% fewer output tokens** (1,558 vs. 3,780) and faster responses (913ms vs. 1,213ms).
- On Gemini, `gemini-3.5-flash-lite` beat `gemini-3.5-flash` (**6/7 vs. 4/7**) at less than half the latency (728ms vs. 1,712ms), because `gemini-3.5-flash` hit the 10,000 output-token limit on `sympy-23534`.

---

## 7. Token Usage & Limit Safety

All runs used free tiers (**\$0.00 cost**), so the real constraint is staying safely under the 300k input / 10k output token limits:

| Model | Total In Tokens (7 tasks) | Total Out Tokens (7 tasks) | Highest Single-Task Output (limit: 10,000) | Risk of Hitting Limit |
|---|---:|---:|---:|---|
| `baidu/ernie-5.5-flash-preview:free` | 300,401 | 5,958 | 1,515 (15%) | Very Low |
| `qwen/qwen3.8-27b` | 332,459 | 10,909 | 5,914 (59%) | Low |
| `openai/gpt-oss-120b` | 387,939 | 26,461 | 9,058 (91%) | Medium (close to cap on hard tasks) |
| `gemini-3.5-flash-lite` | 878,176 | 12,602 | 3,597 (36%) | Low |
| `gemini-3.5-flash` | 1,066,024 | 22,533 | 10,000 (100% — hit cap) | High |

---

## 8. Conclusions & Final Picks

### Conserved Models
1. **Groq — `qwen/qwen3.8-27b` and `openai/gpt-oss-120b`:**
   - Both went **7/7 (100%)** with fast responses and 100% availability using our 7-key Groq pool.
   - Between the two, `qwen/qwen3.8-27b` is the better default: same 7/7 score, faster (913ms vs. 1,213ms), fewer turns (8.7 vs. 10.6), and 59% fewer output tokens so it stays well below the 10k limit.
2. **OpenRouter — `baidu/ernie-5.5-flash-preview:free`:**
   - Best overall efficiency in the entire benchmark: **7/7 (100%)**, fewest average turns (8.6), lowest token usage (42.9k in / 851 out), and fastest average solve time (35.3s).
3. **Gemini — `gemini-3.5-flash-lite`:**
   - **6/7 (85.7%)** and fastest single-request latency (728ms) — a solid backup provider when quota is available.


### Dropped Models
- **`nvidia/nemotron-3-ultra-550b-a55b:free`:** Too slow (~16s per request, averaging 161.7s per task and up to 386s on one task) with only 5/7 passing.
- **`gemini-3.5-flash`:** Only passed 4/7 and hit the 10k output-token cap on `sympy-23534`; outperformed by both `gemini-3.5-flash-lite` (6/7) and `gemini-3.6-flash` (5/7).
- **`nvidia/nemotron-3.5-lightning:free`:** Passed 5/7 but regularly hit the 30-turn limit; clearly behind `ernie-5.5-flash-preview:free` on the same provider.
- **`gemini-3.7-flash` & `gemma-4-31b-it`:** Ran out of quota too quickly on a single free Gemini key (29% and 14% availability) to rely on without a multi-key pool.

---

## 9. Reproducibility

All 70 runs were generated using:
- Branch: `main` (Python 3.10, `uv sync`, Linux Docker Engine)
- Sandbox config: `configs/swebench.json`
- Validation: SWE-bench patch validation against `<task.json>` and `<solution.json>`
- Saved traces: `docs/benchmarks/<provider>__<model>/<task_id>/solution.json`
