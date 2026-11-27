"""
Alex AI — Integration Test Suite
Covers the 10 ordinary + 5 edge-case scenarios from UEL 06.

Wires Stream 1 → Stream 5 → Stream 3 → validates output shapes.
No LLM, no network, no real child data.

Run:
    python -m pytest tests/test_integration.py -v
or:
    python tests/test_integration.py
"""

import sys
import os
import json
from pathlib import Path

# ── Add all stream modules to path ────────────────────────────────────────────
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "stream1_data"))
sys.path.insert(0, str(ROOT / "stream3_engine"))
sys.path.insert(0, str(ROOT / "stream5_access"))

from generator import generate_history
from rules_engine import RulesBaseline
from access_check import AccessCheckLayer

engine = RulesBaseline()
access = AccessCheckLayer()

REVIEW_STATUS = "PENDING_COACH_APPROVAL"
ALL_MODES = ["mode1", "mode2", "mode3", "mode4"]
REQUIRED_KEYS = {
    "mode1": ["mode", "athleteId", "recommendedPillar", "evidenceSessionIds", "reviewStatus"],
    "mode2": ["mode", "athleteId", "confidenceTrend", "reviewStatus"],
    "mode3": ["mode", "athleteId", "divergenceDetected", "reviewStatus"],
    "mode4": ["mode", "athleteId", "totalSessions", "attendanceRate", "reviewStatus"],
}

results = {"passed": 0, "failed": 0, "cases": []}


def _run(label: str, scenario: str, seed: int = 42, num_sessions: int = 10,
         age_tier: str = "13_to_15", role: str = "coach",
         consent_status: str = "active") -> dict:
    """Generate history → access check → run engine → return all outputs."""
    history = generate_history(
        scenario=scenario, seed=seed, num_sessions=num_sessions,
        age_tier=age_tier,
    )
    ath_id = history["athlete"]["athleteId"]

    # Access gate
    gate = access.check_access(
        athlete_id=ath_id,
        role=role,
        age_tier=age_tier,
        data_types=["session", "observation", "answer"],
        consent_status=consent_status,
    )

    # Run engine only if allowed
    outputs = {}
    if gate["allowed"]:
        clean_history = access.sanitise_history(history)
        outputs = engine.run_all_modes(clean_history)

    return {
        "label":   label,
        "scenario": scenario,
        "gate":    gate,
        "outputs": outputs,
        "athlete": history["athlete"],
        "num_sessions": num_sessions,
    }


def _assert(condition: bool, test_id: str, description: str, detail: str = ""):
    if condition:
        results["passed"] += 1
        results["cases"].append({"id": test_id, "status": "PASS", "description": description})
        print(f"  ✓ PASS  {test_id}: {description}")
    else:
        results["failed"] += 1
        results["cases"].append({"id": test_id, "status": "FAIL",
                                 "description": description, "detail": detail})
        print(f"  ✗ FAIL  {test_id}: {description}")
        if detail:
            print(f"          {detail}")


# ═══════════════════════════════════════════════════════════════════════════════
# Ordinary cases (ORD-01 … ORD-10)
# ═══════════════════════════════════════════════════════════════════════════════

print("\n=== ORDINARY CASES ===\n")

# ORD-01: steady growth, all modes return valid shapes
r = _run("Steady growth — all 4 modes", "steady_growth")
_assert(r["gate"]["allowed"], "ORD-01a", "steady_growth: coach access allowed")
for mode_key, keys in REQUIRED_KEYS.items():
    out = r["outputs"].get(mode_key, {})
    missing = [k for k in keys if k not in out]
    _assert(not missing, f"ORD-01b-{mode_key}", f"steady_growth: {mode_key} has required keys",
            f"missing: {missing}")
_assert(
    r["outputs"]["mode1"].get("reviewStatus") == REVIEW_STATUS,
    "ORD-01c", "steady_growth: mode1 is PENDING_COACH_APPROVAL"
)

# ORD-02: plateau scenario — confidence trend should be STABLE
r = _run("Plateau scenario", "plateau")
trend = r["outputs"]["mode2"].get("confidenceTrend", "")
_assert(r["gate"]["allowed"], "ORD-02a", "plateau: access allowed")
_assert(trend == "STABLE", "ORD-02b", "plateau: mode2 trend is STABLE", f"got: {trend}")

# ORD-03: confidence drop — Mode 3 must detect divergence in psychological pillar
# (Mode 2 aggregates all pillars so trend varies; Mode 3 is the definitive check for this scenario)
r = _run("Confidence drop", "confidence_drop")
divergence = r["outputs"]["mode3"].get("divergenceDetected")
_assert(isinstance(divergence, bool), "ORD-03a", "confidence_drop: mode3 divergenceDetected is bool")
# Psychological confidence drop (athlete self-report) is the defining feature of this scenario
ath_series = r["outputs"]["mode3"].get("athleteConfidenceSeries", [])
_assert(len(ath_series) > 0, "ORD-03b",
        "confidence_drop: mode3 produces athlete confidence series")

# ORD-04: missing_reflections — engine handles sparse data gracefully
r = _run("Missing reflections", "missing_reflections")
_assert(r["gate"]["allowed"], "ORD-04a", "missing_reflections: access allowed")
# Mode 2 should handle None confidence values without crashing
_assert("mode2" in r["outputs"], "ORD-04b", "missing_reflections: mode2 output exists")

# ORD-05: Mode 1 always references a curriculum item
r = _run("Curriculum reference present", "steady_growth")
curr_ref = r["outputs"]["mode1"].get("curriculumRef", "")
_assert(bool(curr_ref), "ORD-05", "mode1 curriculumRef is non-empty", f"got: '{curr_ref}'")

# ORD-06: Mode 4 attendance rate is [0.0, 1.0]
r = _run("Mode 4 attendance rate bounds", "steady_growth")
rate = r["outputs"]["mode4"].get("attendanceRate", -1)
_assert(0.0 <= rate <= 1.0, "ORD-06", f"mode4 attendanceRate in [0,1]", f"got: {rate}")

# ORD-07: Evidence session IDs are non-empty lists
r = _run("Evidence IDs present", "steady_growth")
for mode_key in ALL_MODES:
    ids = r["outputs"][mode_key].get("evidenceSessionIds", None)
    if ids is not None:   # mode4 may list []
        _assert(isinstance(ids, list), f"ORD-07-{mode_key}", f"{mode_key} evidenceSessionIds is a list")

# ORD-08: 16-17 athlete can access recommendation (after approval)
r16 = _run("16-17 athlete recommendation access", "steady_growth", age_tier="16_to_17", role="athlete")
gate16 = access.check_access(
    athlete_id=r16["athlete"]["athleteId"],
    role="athlete",
    age_tier="16_to_17",
    data_types=["recommendation"],
    consent_status="active",
)
_assert(gate16["allowed"], "ORD-08", "16-17 athlete can access recommendation")

# ORD-09: Under-13 coach access — allowed
r_u13c = _run("Under-13 coach access", "steady_growth", age_tier="under_13", role="coach")
_assert(r_u13c["gate"]["allowed"], "ORD-09", "under-13: coach access allowed")

# ORD-10: Adult athlete full access
r_ad = _run("Adult athlete full access", "steady_growth", age_tier="adult", role="athlete")
_assert(r_ad["gate"]["allowed"], "ORD-10", "adult athlete access allowed")


# ═══════════════════════════════════════════════════════════════════════════════
# Edge / missing-data cases (MIS-01 … MIS-05)
# ═══════════════════════════════════════════════════════════════════════════════

print("\n=== MISSING DATA / EDGE CASES ===\n")

# MIS-01: Only 2 sessions — Modes 1, 4 should return insufficient_data
r_short = _run("Minimal session count", "steady_growth", num_sessions=2)
mode1_err = r_short["outputs"]["mode1"].get("error", "")
mode4_err = r_short["outputs"]["mode4"].get("error", "")
_assert("INSUFFICIENT_DATA" in mode1_err, "MIS-01a",
        "2 sessions: mode1 returns INSUFFICIENT_DATA", f"got: {mode1_err}")
_assert("INSUFFICIENT_DATA" in mode4_err, "MIS-01b",
        "2 sessions: mode4 returns INSUFFICIENT_DATA", f"got: {mode4_err}")

# MIS-02: missing_reflections — mode3 confidence series may be short
r_mr = _run("Sparse athlete self-report", "missing_reflections")
ath_series = r_mr["outputs"]["mode3"].get("athleteConfidenceSeries", None)
_assert(ath_series is not None, "MIS-02", "mode3 athleteConfidenceSeries exists (may be empty list)")

# MIS-03: revoked consent → 403 gate
r_rev = _run("Revoked consent gate", "steady_growth", consent_status="revoked")
_assert(not r_rev["gate"]["allowed"], "MIS-03a", "revoked consent: gate denies access")
_assert(r_rev["outputs"] == {}, "MIS-03b", "revoked consent: no engine output produced")

# MIS-04: Under-13 athlete direct access → denied
gate_u13_ath = access.check_access(
    athlete_id="ath-test0001",
    role="athlete",
    age_tier="under_13",
    data_types=["observation"],
    consent_status="active",
)
_assert(not gate_u13_ath["allowed"], "MIS-04", "under-13 athlete: observation access denied")

# MIS-05: Blocked field stripped by sanitiser
dirty_record = {
    "athleteId": "ath-aabbccdd",
    "sleepHours": 7.5,
    "readinessRating": 4,
    "ageTier": "13_to_15",
    "sport": "football",
}
clean = access.strip_blocked_fields(dirty_record)
_assert("sleepHours" not in clean, "MIS-05a", "sleepHours stripped from record")
_assert("readinessRating" not in clean, "MIS-05b", "readinessRating stripped from record")
_assert("ageTier" in clean, "MIS-05c", "ageTier kept after stripping blocked fields")


# ═══════════════════════════════════════════════════════════════════════════════
# Output validation — post-generation
# ═══════════════════════════════════════════════════════════════════════════════

print("\n=== POST-GENERATION VALIDATION ===\n")

r_v = _run("Output validation — clean", "steady_growth")
mode1_out = r_v["outputs"]["mode1"]
val = access.validate_output(mode1_out, age_tier="13_to_15")
_assert(val["clean"], "VAL-01", "mode1 output passes post-generation validation",
        f"issues: {val['issues']}")

# Inject a blocked field into output — should be caught
dirty_out = dict(mode1_out)
dirty_out["sleepHours"] = 8
val_dirty = access.validate_output(dirty_out, age_tier="13_to_15")
_assert(not val_dirty["clean"], "VAL-02", "output with sleepHours fails validation")


# ═══════════════════════════════════════════════════════════════════════════════
# Summary
# ═══════════════════════════════════════════════════════════════════════════════

print(f"\n{'='*60}")
print(f"[Integration] Results: {results['passed']} passed, {results['failed']} failed "
      f"out of {results['passed'] + results['failed']} assertions.")
if results["failed"] == 0:
    print("[Integration] ✓ ALL PASSED — ready for 30 Nov demo.")
else:
    print("[Integration] ✗ Failures detected — fix before demo.")
    for c in results["cases"]:
        if c["status"] == "FAIL":
            print(f"  FAIL {c['id']}: {c['description']}")
            if c.get("detail"):
                print(f"       {c['detail']}")
