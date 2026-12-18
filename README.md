# S&P 500 AI Kalecki–Levy Profit Equation & Local Hugging Face GraphRAG

Identifies unprofitable and CapEx-flow-negative S&P 500 AI businesses using the **Kalecki–Levy profit equation**, constructs a persisted typed property knowledge graph (`NetworkX` + SQLite WAL), and runs a grounded local **Hugging Face GraphRAG** pipeline (`all-MiniLM-L6-v2` + `Qwen/Qwen2.5-0.5B-Instruct`) inside an 8 GiB Apple Silicon memory budget.

## Kalecki–Levy Operationalization

Macroeconomic identity:

$$\Pi_{\text{macro}} = I + D - S_h - S_g - S_f$$

Firm-level flow mapping:
- **Investment Flow ($I_i$):** `CapEx_i` and `Net Investment_i = CapEx_i - D&A_i` (R&D tracked separately)
- **Shareholder Distributions ($D_i$):** `Dividends Paid_i + Share Repurchases_i` (monotonic lower bound preserved when partially reported)
- **Computed Free Cash Flow ($\text{FCF}_i$):** `OCF_i - CapEx_i`
- **Kalecki–Levy Net Financial Balance ($\text{KL\_Net\_Balance}_i$):** `OCF_i - CapEx_i - D_i = FCF_i - D_i`

Dual unprofitability lenses (3-valued Kleene logic):
1. **GAAP Unprofitable:** TTM GAAP Net Income `< 0` OR Operating Income `< 0`
2. **Kalecki–Levy CapEx-Flow Negative:** `FCF < 0` (**CapEx Cash Burner**) OR `KL_Net_Balance < 0` (**Distribution Dissaver**)

## Local Hugging Face Budget (8 GiB M1)

- **Embeddings:** `sentence-transformers/all-MiniLM-L6-v2` (CPU, `~90 MB`)
- **LLM:** `Qwen/Qwen2.5-0.5B-Instruct` (MPS `float16` / CPU `float32`, pinned to `MPS_STATIC_SEQ_BUCKET=768` with `cache_implementation="static"` and `GeneratedOnlyRepeatGuard`)
- **Budgets:** Process physical footprint `<= 2560 MB`, MPS driver `<= 1792 MB`

## Quick Start

```bash
# 1. Install dependencies (if not already installed)
make setup

# 2. Verify/prefetch local ungated Hugging Face models (no HF_TOKEN needed)
make models

# 3. Ingest live S&P 500 constituents (Wikipedia) & TTM financials (yfinance)
make ingest

# 4. Build frontend & start single-process production server at http://127.0.0.1:8000
make start
```

For hot-reload development (`:8000` backend + `:5173` Vite):

```bash
make dev
```

## Verification Commands

```bash
make test           # Offline unit & integration tests (backend pytest + frontend vitest)
make test-live      # Live Wikipedia + yfinance ingestion test
make test-model     # Local Hugging Face MiniLM + Qwen2.5-0.5B & 503 failure tests
make e2e            # Playwright Chromium E2E + visual audit + 503 recovery tests
make verify-memory  # 10-query live RAM & MPS driver budget verification
```
