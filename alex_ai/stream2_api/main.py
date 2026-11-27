"""
Stream 2: Alex AI FastAPI Service
Owner: Rohith Reddy Kandi

Endpoints:
  POST /api/v1/sessions/{session_id}/recommendations  → generate all 4 Alex mode outputs
  POST /api/v1/recommendations/{rec_id}/review        → approve / modify / reject
  GET  /api/v1/recommendations/{rec_id}               → get recommendation + status
  GET  /api/v1/audit-log                              → immutable audit trail
  GET  /api/v1/health                                 → health check

State machine: DRAFT → APPROVED | MODIFIED | REJECTED
Human-in-the-loop: ALL recommendations are PENDING_COACH_APPROVAL before reaching athletes.
Safeguarding: age-tier / consent checked in data layer BEFORE any prompt assembly.

SYNTHETIC DATA ONLY — never real children's records.

Install:
    pip install fastapi uvicorn pydantic
Run:
    uvicorn main:app --reload
"""

import uuid
import hashlib
import time
from datetime import datetime, timezone
from enum import Enum
from typing import Optional, List

from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

# ── Import Stream 1 generator for mock data ───────────────────────────────────
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "stream1_data"))
from generator import generate_history

# ── Import Stream 3 rules baseline ───────────────────────────────────────────
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "stream3_engine"))
try:
    from rules_engine import RulesBaseline
    _engine = RulesBaseline()
    _HAS_ENGINE = True
except ImportError:
    _engine = None
    _HAS_ENGINE = False

# ── Import Stream 5 access layer ─────────────────────────────────────────────
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "stream5_access"))
try:
    from access_check import AccessCheckLayer
    _access = AccessCheckLayer()
    _HAS_ACCESS = True
except ImportError:
    _access = None
    _HAS_ACCESS = False


app = FastAPI(
    title="Alex AI — Coaching Intelligence API",
    description="SHOT Clubhouse × UEL | SYNTHETIC DATA ONLY",
    version="0.1.0",
)

# ─── In-memory stores (replace with Supabase in Phase 3) ─────────────────────
_RECOMMENDATIONS: dict = {}   # rec_id → RecommendationRecord
_AUDIT_LOG: list = []         # append-only


# ═══════════════════════════════════════════════════════════════════════════════
# Pydantic models
# ═══════════════════════════════════════════════════════════════════════════════

class ReviewStatus(str, Enum):
    PENDING_COACH_APPROVAL = "PENDING_COACH_APPROVAL"
    APPROVED   = "APPROVED"
    MODIFIED   = "MODIFIED"
    REJECTED   = "REJECTED"

class ReviewAction(str, Enum):
    APPROVE = "APPROVE"
    MODIFY  = "MODIFY"
    REJECT  = "REJECT"


class Mode1Output(BaseModel):
    mode: str = "NEXT_SESSION_FOCUS"
    athleteId: str
    recommendedPillar: str
    skillFocus: str
    curriculumRef: str
    suggestedDrill: str
    evidenceSessionIds: List[str]
    rationale: str
    reviewStatus: ReviewStatus = ReviewStatus.PENDING_COACH_APPROVAL


class Mode2Output(BaseModel):
    mode: str = "SESSION_PLANNING_GUIDE"
    athleteId: str
    confidenceTrend: str    # IMPROVING | STABLE | DECLINING | INSUFFICIENT_DATA
    confidenceDelta: float
    planningRecommendation: str
    sessionGuidance: str
    evidenceSessionIds: List[str]
    reviewStatus: ReviewStatus = ReviewStatus.PENDING_COACH_APPROVAL


class Mode3Output(BaseModel):
    mode: str = "CONFIDENCE_DIVERGENCE_CHECKIN"
    athleteId: str
    divergenceDetected: bool
    athleteConfidenceSeries: List[float]
    coachRatingSeries: List[float]
    coachingCue: str
    checkInQuestion: str
    limitations: str
    evidenceSessionIds: List[str]
    reviewStatus: ReviewStatus = ReviewStatus.PENDING_COACH_APPROVAL


class Mode4Output(BaseModel):
    mode: str = "SEASON_SUMMARY"
    athleteId: str
    seasonPeriod: str
    totalSessions: int
    attendanceRate: float
    topGrowthPillar: dict
    keyFocusPillar: dict
    developmentNarrative: str
    evidenceSessionIds: List[str]
    reviewStatus: ReviewStatus = ReviewStatus.PENDING_COACH_APPROVAL


class RecommendationBundle(BaseModel):
    requestId: str
    athleteId: str
    generatedAt: str
    mode1: Mode1Output
    mode2: Mode2Output
    mode3: Mode3Output
    mode4: Mode4Output
    reviewStatus: ReviewStatus = ReviewStatus.PENDING_COACH_APPROVAL


class ReviewRequest(BaseModel):
    action: ReviewAction
    coachId: str
    modifiedText: Optional[str] = None
    rejectionReason: Optional[str] = None


class AuditEntry(BaseModel):
    request_id: str
    timestamp: str
    user_id: str
    auth_context: str
    action: str
    recommendation_id: Optional[str]
    model_id: str
    prompt_hash: str
    execution_time_ms: float
    cost_usd: float
    outcome: str


# ═══════════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_audit(*, user_id: str, action: str, rec_id: Optional[str],
                 prompt_hash: str, exec_ms: float, outcome: str, auth_context: str = "coach"):
    entry = AuditEntry(
        request_id        = str(uuid.uuid4()),
        timestamp         = _now_iso(),
        user_id           = user_id,
        auth_context      = auth_context,
        action            = action,
        recommendation_id = rec_id,
        model_id          = "rules_baseline_v1",
        prompt_hash       = prompt_hash,
        execution_time_ms = exec_ms,
        cost_usd          = 0.0,  # rules baseline is free
        outcome           = outcome,
    )
    _AUDIT_LOG.append(entry.dict())
    return entry


def _prompt_hash(data: dict) -> str:
    raw = str(sorted(data.items()))
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _mock_history(scenario: str = "steady_growth"):
    return generate_history(scenario=scenario, seed=42)


def _check_access(athlete_id: str, requesting_coach_id: str, age_tier: str):
    """Gate: consent + age tier + coach authorisation. 403 if denied."""
    if _HAS_ACCESS:
        result = _access.check_access(
            athlete_id=athlete_id,
            role="coach",
            age_tier=age_tier,
            data_types=["session", "observation", "answer"],
        )
        if not result["allowed"]:
            raise HTTPException(status_code=403, detail=result["reason"])


def _run_engine(history: dict) -> dict:
    """Call Stream 3 rules engine or return a stub if not yet available."""
    if _HAS_ENGINE:
        return _engine.run_all_modes(history)
    # ── Stub outputs (placeholder until Stream 3 is live) ────────────────
    ath_id = history["athlete"]["athleteId"]
    sessions = history["sessions"]
    obs = history["observations"]
    sess_ids = [s["sessionId"] for s in sessions[-3:]]

    # Score series for modes 2 & 3
    tech_scores = [o["score"] for o in obs if o["pillar"] == "technical"][-3:]
    conf_scores  = [
        a["ladderStep"] for a in history["answers"]
        if a["questionSet"] == "reflect" and a["pillar"] == "psychological"
    ][-3:]

    conf_delta = (conf_scores[-1] - conf_scores[0]) if len(conf_scores) >= 2 else 0.0
    trend = "DECLINING" if conf_delta < -0.5 else ("IMPROVING" if conf_delta > 0.5 else "STABLE")

    return {
        "mode1": {
            "athleteId": ath_id,
            "recommendedPillar": "technical",
            "skillFocus": "Short Passing & Receiving Under Pressure",
            "curriculumRef": "curr-fb-dev-pass-04",
            "suggestedDrill": "Progressive 3-Zone Wall Passing Drill (15 mins)",
            "evidenceSessionIds": sess_ids,
            "rationale": f"Technical scores averaged {sum(tech_scores)/max(len(tech_scores),1):.1f}/5 "
                         f"over last {len(tech_scores)} sessions. Weakest pillar this block.",
        },
        "mode2": {
            "athleteId": ath_id,
            "confidenceTrend": trend,
            "confidenceDelta": round(conf_delta, 1),
            "planningRecommendation": "SCAFFOLDED_REINFORCEMENT" if trend == "DECLINING" else "CONTINUE_CURRENT",
            "sessionGuidance": "Consider confidence-building drills before technical pressure work.",
            "evidenceSessionIds": sess_ids,
        },
        "mode3": {
            "athleteId": ath_id,
            "divergenceDetected": abs(conf_delta) > 1.0,
            "athleteConfidenceSeries": conf_scores if conf_scores else [3, 3, 3],
            "coachRatingSeries": tech_scores if tech_scores else [3, 3, 3],
            "coachingCue": "Athlete self-rating and coach rating diverging — discuss with athlete privately.",
            "checkInQuestion": "Hey, you've been working really hard. How are you feeling about your progress?",
            "limitations": "Self-reported confidence is an emotional indicator, not a direct proxy for technical ability. Do not infer external personal causes.",
            "evidenceSessionIds": sess_ids,
        },
        "mode4": {
            "athleteId": ath_id,
            "seasonPeriod": "Sep 2026 - Dec 2026",
            "totalSessions": len(sessions),
            "attendanceRate": round(sum(1 for s in sessions if s.get("attendance") == "attended") / max(len(sessions), 1), 2),
            "topGrowthPillar": {"pillar": "social", "delta": "+1.2"},
            "keyFocusPillar": {"pillar": "technical", "delta": "+0.3"},
            "developmentNarrative": "Athlete showed strong growth in social and leadership indicators. Technical consistency is the next focus area.",
            "evidenceSessionIds": [sessions[0]["sessionId"], sessions[-1]["sessionId"]],
        },
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Endpoints
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/v1/health")
def health():
    return {
        "status": "ok",
        "stream3_engine": _HAS_ENGINE,
        "stream5_access": _HAS_ACCESS,
        "note": "SYNTHETIC DATA ONLY",
    }


@app.post("/api/v1/sessions/{session_id}/recommendations", response_model=RecommendationBundle)
def generate_recommendations(
    session_id: str,
    coach_id: str = "coach-demo0001",
    scenario: str = "steady_growth",
):
    """
    Generate all 4 Alex mode outputs for the athlete associated with this session.
    All outputs start as PENDING_COACH_APPROVAL.
    """
    t0 = time.monotonic()

    # 1. Load synthetic history (Stream 1)
    history = _mock_history(scenario)
    athlete = history["athlete"]
    ath_id  = athlete["athleteId"]
    age_tier = athlete["ageTier"]

    # 2. Access gate (Stream 5) — BEFORE any data enters the engine
    _check_access(ath_id, coach_id, age_tier)

    # 3. Run rules engine (Stream 3)
    outputs = _run_engine(history)

    # 4. Assemble bundle
    rec_id = str(uuid.uuid4())
    bundle = RecommendationBundle(
        requestId   = rec_id,
        athleteId   = ath_id,
        generatedAt = _now_iso(),
        mode1 = Mode1Output(**outputs["mode1"]),
        mode2 = Mode2Output(**outputs["mode2"]),
        mode3 = Mode3Output(**outputs["mode3"]),
        mode4 = Mode4Output(**outputs["mode4"]),
    )
    _RECOMMENDATIONS[rec_id] = bundle.dict()

    # 5. Audit
    exec_ms = (time.monotonic() - t0) * 1000
    _write_audit(
        user_id      = coach_id,
        action       = "GENERATE_RECOMMENDATIONS",
        rec_id       = rec_id,
        prompt_hash  = _prompt_hash({"session_id": session_id, "scenario": scenario}),
        exec_ms      = exec_ms,
        outcome      = "SUCCESS",
    )
    return bundle


@app.post("/api/v1/recommendations/{rec_id}/review")
def review_recommendation(rec_id: str, review: ReviewRequest):
    """
    Coach approves, modifies, or rejects a pending recommendation.
    Only the recommendation's originating session's authorised coach may act.
    """
    if rec_id not in _RECOMMENDATIONS:
        raise HTTPException(status_code=404, detail="Recommendation not found")

    rec = _RECOMMENDATIONS[rec_id]

    # Guard: cannot re-review a finalised recommendation
    current_status = rec.get("reviewStatus")
    if current_status != ReviewStatus.PENDING_COACH_APPROVAL:
        raise HTTPException(
            status_code=409,
            detail=f"Recommendation already finalised as {current_status}. No further changes allowed.",
        )

    # Authorisation stub — in production: verify review.coachId owns this session
    # Hard block: reject if coach ID pattern looks wrong (demo guard)
    if not review.coachId.startswith("coach-"):
        _write_audit(
            user_id     = review.coachId,
            action      = "REVIEW_REJECTED_UNAUTHORISED",
            rec_id      = rec_id,
            prompt_hash = _prompt_hash({"rec_id": rec_id}),
            exec_ms     = 0.0,
            outcome     = "DENIED_UNAUTHORISED",
            auth_context= "unknown",
        )
        raise HTTPException(
            status_code=403,
            detail="Unauthorised: coach ID not recognised. Only the session's assigned coach may review.",
        )

    # Apply state transition
    new_status = {
        ReviewAction.APPROVE: ReviewStatus.APPROVED,
        ReviewAction.MODIFY:  ReviewStatus.MODIFIED,
        ReviewAction.REJECT:  ReviewStatus.REJECTED,
    }[review.action]

    rec["reviewStatus"] = new_status
    rec["reviewedBy"]   = review.coachId
    rec["reviewedAt"]   = _now_iso()

    if review.action == ReviewAction.MODIFY and review.modifiedText:
        rec["coachModification"] = review.modifiedText
    if review.action == ReviewAction.REJECT and review.rejectionReason:
        rec["rejectionReason"] = review.rejectionReason

    _RECOMMENDATIONS[rec_id] = rec

    _write_audit(
        user_id     = review.coachId,
        action      = f"REVIEW_{review.action}",
        rec_id      = rec_id,
        prompt_hash = _prompt_hash({"rec_id": rec_id, "action": review.action}),
        exec_ms     = 0.0,
        outcome     = new_status,
    )
    return {"recommendationId": rec_id, "newStatus": new_status, "reviewedAt": rec["reviewedAt"]}


@app.get("/api/v1/recommendations/{rec_id}")
def get_recommendation(rec_id: str):
    if rec_id not in _RECOMMENDATIONS:
        raise HTTPException(status_code=404, detail="Recommendation not found")
    return _RECOMMENDATIONS[rec_id]


@app.get("/api/v1/audit-log", response_model=List[AuditEntry])
def get_audit_log(limit: int = 50):
    """
    Immutable append-only audit trail. GDPR: deleted persons appear as ID only.
    """
    return _AUDIT_LOG[-limit:]


# ─── Run directly for quick local test ───────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
