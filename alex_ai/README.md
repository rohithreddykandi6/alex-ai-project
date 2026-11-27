# Alex AI — SHOT Clubhouse × UEL Starter Code

MSc placement project — Oct 2026 – Jan 2027  
**SYNTHETIC DATA ONLY. Never real children's records.**

---

## Team & Streams

| Stream | Owner | File | Status |
|--------|-------|------|--------|
| 1 — Synthetic History Generator | Rambabu | `stream1_data/generator.py` | ✅ Done |
| 1 — JSON Schemas | Rambabu | `stream1_data/schemas.py` | ✅ Done |
| 2 — FastAPI Service | Rohith | `stream2_api/main.py` | ✅ Done |
| 3 — Rules Baseline Engine | Deepthi | `stream3_engine/rules_engine.py` | ✅ Done |
| 5 — Access Check Layer | Sindhu | `stream5_access/access_check.py` | ✅ Done |
| Integration Tests | All | `tests/test_integration.py` | ✅ 32/32 |

---

## Quick start

```bash
# Generate synthetic fixtures (10 sessions × 4 scenarios)
python stream1_data/generator.py --outdir stream1_data/fixtures

# Run the rules engine smoke test
PYTHONPATH=stream1_data python stream3_engine/rules_engine.py

# Run Stream 5 access + injection tests (14 cases)
python stream5_access/access_check.py

# Run the full integration suite (32 assertions)
python tests/test_integration.py

# Start the FastAPI service (needs: pip install fastapi uvicorn pydantic)
cd stream2_api && uvicorn main:app --reload
# Then: GET http://localhost:8000/docs
```

---

## Architecture summary

```
REQUEST
  │
  ▼
Stream 5: AccessCheckLayer.check_access()
  │  ← age_tier policy table, consent gate (DETERMINISTIC, pre-retrieval)
  │  → HTTP 403 if denied — zero data enters engine
  ▼
Stream 1: generate_history()  ← synthetic fixture OR real Supabase query (Phase 3)
  │
  ▼
Stream 5: sanitise_history()
  │  ← strip blocked health fields (sleepHours, readinessRating, DOB…)
  │  ← wrap free text in <untrusted_observation_text> tags
  │  ← strip injection patterns
  ▼
Stream 3: RulesBaseline.run_all_modes()
  │  ← deterministic Python, <5ms, no network, no LLM
  │  → all outputs: reviewStatus = PENDING_COACH_APPROVAL
  ▼
Stream 2: FastAPI stores recommendation bundle
  │
  ▼
Coach reviews via POST /api/v1/recommendations/{id}/review
  │  → APPROVED | MODIFIED | REJECTED (state machine)
  ▼
Audit log (append-only) captures every action
```

---

## Key design rules (from UEL 04)

- **Safeguarding is enforced BEFORE any data enters the engine** — never by the LLM
- Under-13: guardian proxy required; athletes cannot access their own data directly
- 13–15: dual-consent; athletes see own answers only; recommendations need guardian approval
- 16–17: minor protections active; athletes can view APPROVED recommendations
- Revoked/expired consent → `HTTP 403 FORBIDDEN` immediately
- All free text → `<untrusted_observation_text>` XML encapsulation
- Blocked fields (`sleepHours`, `readinessRating`, `dateOfBirth`, medical data) are stripped at retrieval layer
- All recommendations start as `PENDING_COACH_APPROVAL`

---

## Fixtures (Stream 1 → Stream 4)

| File | Scenario | Sessions | Observations | Answers |
|------|----------|----------|--------------|---------|
| `history_steady_growth_seed42.json` | Steady growth | 10 | 50 | 100 |
| `history_plateau_seed42.json` | Plateau | 10 | 50 | 100 |
| `history_confidence_drop_seed42.json` | Confidence drop | 10 | 50 | 100 |
| `history_missing_reflections_seed42.json` | Missing reflections | 10 | 50 | 67 |

Stream 4: load these into your evaluation harness. All IDs are stable across seeds.

---

## Next steps (by 30 Nov demo)

- [ ] Stream 4: load fixtures into eval harness, run 40-case suite (ORD + MIS + CON + PER + ADV)  
- [ ] Stream 2: connect to Supabase dev schema (Zone 1)
- [ ] All: replace stub curriculum items with real UEL 02 curriculum catalogue  
- [ ] Phase 2: add RAG/LLM path behind feature flag (`USE_LLM=1`)
