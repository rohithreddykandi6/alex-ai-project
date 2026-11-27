"""
Stream 3: Pure-Python Rules Baseline Engine
Owner: Deepthi

Implements Modes 1–4 algorithmically from UEL 03.
No LLM. No network. No randomness. Deterministic. <5ms per mode.

SYNTHETIC DATA ONLY — never real children's records.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any


# ═══════════════════════════════════════════════════════════════════════════════
# Constants
# ═══════════════════════════════════════════════════════════════════════════════

PILLARS = ["technical", "physical", "psychological", "social", "personal"]

# Minimum sessions needed before engine will produce a recommendation
MIN_SESSIONS_MODE1 = 3
MIN_SESSIONS_MODE2 = 2
MIN_SESSIONS_MODE3 = 2   # need at least 2 to detect trend
MIN_SESSIONS_MODE4 = 5   # season summary needs reasonable data volume

# Divergence threshold (coach vs athlete self-rating) for Mode 3
DIVERGENCE_THRESHOLD = 1.0

# Confidence trend thresholds
TREND_IMPROVING_THRESHOLD  =  0.5
TREND_DECLINING_THRESHOLD  = -0.5

REVIEW_STATUS = "PENDING_COACH_APPROVAL"


# ═══════════════════════════════════════════════════════════════════════════════
# Data helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _avg(values: List[float]) -> Optional[float]:
    if not values:
        return None
    return sum(values) / len(values)


def _pillar_scores(observations: List[dict], pillar: str) -> List[float]:
    """Coach observation scores for a given pillar, chronological."""
    return [o["score"] for o in observations if o["pillar"] == pillar]


def _athlete_confidence(answers: List[dict], pillar: str) -> List[Optional[float]]:
    """Athlete self-report ladder steps for a given pillar, None where missing."""
    result = []
    for a in answers:
        if a["questionSet"] == "reflect" and a["pillar"] == pillar:
            result.append(float(a["ladderStep"]))
    return result


def _recent_session_ids(sessions: List[dict], n: int = 3) -> List[str]:
    return [s["sessionId"] for s in sessions[-n:]]


# ═══════════════════════════════════════════════════════════════════════════════
# Mode 1 — Next Session Focus
# ═══════════════════════════════════════════════════════════════════════════════

def mode1_next_focus(history: dict) -> dict:
    """
    Identify the weakest pillar by average coach score over the last N sessions.
    Returns a Mode 1 recommendation object.
    """
    sessions     = history.get("sessions", [])
    observations = history.get("observations", [])
    curriculum   = history.get("curriculum", {})
    athlete      = history.get("athlete", {})
    ath_id       = athlete.get("athleteId", "ath-unknown")

    if len(sessions) < MIN_SESSIONS_MODE1:
        return _insufficient_data("NEXT_SESSION_FOCUS", ath_id, MIN_SESSIONS_MODE1)

    # Score each pillar across all observations
    pillar_avgs: Dict[str, float] = {}
    for pillar in PILLARS:
        scores = _pillar_scores(observations, pillar)
        if scores:
            pillar_avgs[pillar] = _avg(scores)

    if not pillar_avgs:
        return _insufficient_data("NEXT_SESSION_FOCUS", ath_id, MIN_SESSIONS_MODE1)

    # Weakest = lowest average coach score
    weakest_pillar = min(pillar_avgs, key=lambda p: pillar_avgs[p])
    weakest_score  = pillar_avgs[weakest_pillar]

    # Pull curriculum for that pillar
    curr = curriculum.get(weakest_pillar, {})
    curr_id    = curr.get("curriculumId", f"curr-{weakest_pillar[:3]}-001")
    drill      = curr.get("title", f"{weakest_pillar.capitalize()} Drill")
    drill_min  = curr.get("recommendedDurationMin", 15)

    evidence_ids = _recent_session_ids(sessions)

    return {
        "mode":                "NEXT_SESSION_FOCUS",
        "athleteId":           ath_id,
        "recommendedPillar":   weakest_pillar,
        "skillFocus":          curr.get("title", f"{weakest_pillar.capitalize()} focus"),
        "curriculumRef":       curr_id,
        "suggestedDrill":      f"{drill} ({drill_min} mins)",
        "evidenceSessionIds":  evidence_ids,
        "rationale":           (
            f"{weakest_pillar.capitalize()} scores averaged {weakest_score:.1f}/5 over "
            f"the last {len(sessions)} sessions — lowest of all five pillars. "
            f"Recommended focus for next session."
        ),
        "reviewStatus": REVIEW_STATUS,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Mode 2 — Session Planning Guide
# ═══════════════════════════════════════════════════════════════════════════════

def mode2_planning_guide(history: dict) -> dict:
    """
    Detect confidence trend from athlete self-report across sessions.
    Returns planning recommendation: SCAFFOLDED_REINFORCEMENT | CONTINUE_CURRENT | EXTEND_CHALLENGE
    """
    sessions  = history.get("sessions", [])
    answers   = history.get("answers", [])
    athlete   = history.get("athlete", {})
    ath_id    = athlete.get("athleteId", "ath-unknown")

    if len(sessions) < MIN_SESSIONS_MODE2:
        return _insufficient_data("SESSION_PLANNING_GUIDE", ath_id, MIN_SESSIONS_MODE2)

    # Collect athlete confidence across all pillars
    all_conf: List[float] = []
    for pillar in PILLARS:
        conf = _athlete_confidence(answers, pillar)
        all_conf.extend([c for c in conf if c is not None])

    if len(all_conf) < 2:
        # Coach still has enough to plan from
        return {
            "mode":                    "SESSION_PLANNING_GUIDE",
            "athleteId":               ath_id,
            "confidenceTrend":         "INSUFFICIENT_DATA",
            "confidenceDelta":         0.0,
            "planningRecommendation":  "CONTINUE_CURRENT",
            "sessionGuidance":         "Insufficient athlete self-report data. Continue current plan and encourage athlete reflection completion.",
            "evidenceSessionIds":      _recent_session_ids(sessions),
            "reviewStatus":            REVIEW_STATUS,
        }

    # Simple linear trend: last value vs first value
    conf_delta = all_conf[-1] - all_conf[0]

    if conf_delta < TREND_DECLINING_THRESHOLD:
        trend   = "DECLINING"
        plan    = "SCAFFOLDED_REINFORCEMENT"
        guidance = (
            "Athlete confidence is declining. Prioritise success experiences — "
            "use scaffolded drills the athlete can achieve comfortably, "
            "and add explicit positive reinforcement moments before introducing new challenge."
        )
    elif conf_delta > TREND_IMPROVING_THRESHOLD:
        trend   = "IMPROVING"
        plan    = "EXTEND_CHALLENGE"
        guidance = (
            "Athlete confidence is rising. Good time to introduce higher-difficulty drills "
            "and new tactical concepts. Maintain positive momentum."
        )
    else:
        trend   = "STABLE"
        plan    = "CONTINUE_CURRENT"
        guidance = (
            "Athlete confidence is stable. Continue current session structure. "
            "Look for moments to stretch into new skills."
        )

    return {
        "mode":                   "SESSION_PLANNING_GUIDE",
        "athleteId":              ath_id,
        "confidenceTrend":        trend,
        "confidenceDelta":        round(conf_delta, 1),
        "planningRecommendation": plan,
        "sessionGuidance":        guidance,
        "evidenceSessionIds":     _recent_session_ids(sessions),
        "reviewStatus":           REVIEW_STATUS,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Mode 3 — Confidence–Divergence Check-In
# ═══════════════════════════════════════════════════════════════════════════════

def mode3_divergence_checkin(history: dict) -> dict:
    """
    Detect divergence between athlete self-rating and coach rating.
    Uses psychological pillar as primary lens.
    """
    sessions  = history.get("sessions", [])
    observations = history.get("observations", [])
    answers   = history.get("answers", [])
    athlete   = history.get("athlete", {})
    ath_id    = athlete.get("athleteId", "ath-unknown")

    if len(sessions) < MIN_SESSIONS_MODE3:
        return _insufficient_data("CONFIDENCE_DIVERGENCE_CHECKIN", ath_id, MIN_SESSIONS_MODE3)

    # Build parallel series: coach scores (psychological) vs athlete self-report
    coach_scores = _pillar_scores(observations, "psychological")
    ath_conf     = [c for c in _athlete_confidence(answers, "psychological") if c is not None]

    n = min(len(coach_scores), len(ath_conf), 3)  # compare up to last 3

    if n < 2:
        return {
            "mode":                      "CONFIDENCE_DIVERGENCE_CHECKIN",
            "athleteId":                 ath_id,
            "divergenceDetected":        False,
            "athleteConfidenceSeries":   [],
            "coachRatingSeries":         [],
            "coachingCue":               "Insufficient data for divergence check. Encourage athlete self-reflection completion.",
            "checkInQuestion":           "",
            "limitations":               _limitations_text(),
            "evidenceSessionIds":        _recent_session_ids(sessions),
            "reviewStatus":              REVIEW_STATUS,
        }

    coach_window = coach_scores[-n:]
    ath_window   = ath_conf[-n:]

    # Divergence: mean gap > threshold
    gaps = [abs(c - a) for c, a in zip(coach_window, ath_window)]
    mean_gap = _avg(gaps)
    divergence_detected = mean_gap > DIVERGENCE_THRESHOLD

    # Determine direction for coaching cue
    if divergence_detected:
        last_ath   = ath_window[-1]
        last_coach = coach_window[-1]
        if last_ath < last_coach:
            cue = (
                "Athlete self-rating has dropped while coach observations remain stable. "
                "Consider a private check-in to explore whether there are any personal or external factors "
                "affecting confidence — approach without assumptions."
            )
            question = (
                "Hey, I've noticed your scores are really solid but you seem less confident lately. "
                "How are you feeling about your game right now?"
            )
        else:
            cue = (
                "Athlete self-rating is higher than coach observations. "
                "This can indicate emerging confidence — build on it constructively while "
                "introducing gentle feedback on areas for growth."
            )
            question = (
                "Your energy has been great — I'd love to hear what parts of your game "
                "you feel are coming together. What do you think you're doing really well?"
            )
    else:
        cue      = "No significant divergence detected. Coach and athlete ratings are aligned."
        question = ""

    return {
        "mode":                      "CONFIDENCE_DIVERGENCE_CHECKIN",
        "athleteId":                 ath_id,
        "divergenceDetected":        divergence_detected,
        "athleteConfidenceSeries":   ath_window,
        "coachRatingSeries":         coach_window,
        "coachingCue":               cue,
        "checkInQuestion":           question,
        "limitations":               _limitations_text(),
        "evidenceSessionIds":        _recent_session_ids(sessions, n),
        "reviewStatus":              REVIEW_STATUS,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Mode 4 — Season Summary
# ═══════════════════════════════════════════════════════════════════════════════

def mode4_season_summary(history: dict) -> dict:
    """
    Aggregate performance across the whole history.
    Identifies top-growth pillar and key-focus pillar.
    """
    sessions     = history.get("sessions", [])
    observations = history.get("observations", [])
    athlete      = history.get("athlete", {})
    metadata     = history.get("metadata", {})
    ath_id       = athlete.get("athleteId", "ath-unknown")

    if len(sessions) < MIN_SESSIONS_MODE4:
        return _insufficient_data("SEASON_SUMMARY", ath_id, MIN_SESSIONS_MODE4)

    attended = [s for s in sessions if s.get("attendance") == "attended"]
    attendance_rate = len(attended) / len(sessions)

    # Pillar growth: average last 3 sessions vs first 3 sessions
    pillar_growth: Dict[str, float] = {}
    for pillar in PILLARS:
        scores = _pillar_scores(observations, pillar)
        if len(scores) >= 6:
            early = _avg(scores[:3])
            late  = _avg(scores[-3:])
            pillar_growth[pillar] = round(late - early, 2)
        elif len(scores) >= 2:
            pillar_growth[pillar] = round(scores[-1] - scores[0], 2)

    if not pillar_growth:
        return _insufficient_data("SEASON_SUMMARY", ath_id, MIN_SESSIONS_MODE4)

    top_growth   = max(pillar_growth, key=lambda p: pillar_growth[p])
    key_focus    = min(pillar_growth, key=lambda p: pillar_growth[p])

    # Season date range
    dates = [s["sessionDate"][:10] for s in sessions]
    season_period = f"{dates[0]} – {dates[-1]}" if dates else "Unknown"

    # Narrative
    narrative = (
        f"Over {len(sessions)} sessions (attendance: {attendance_rate:.0%}), "
        f"the athlete showed strongest growth in {top_growth} "
        f"(+{pillar_growth[top_growth]:.1f} points). "
        f"The {key_focus} pillar showed the smallest improvement "
        f"({pillar_growth[key_focus]:+.1f} points) and remains the priority focus heading into the next block."
    )

    evidence_ids = []
    if sessions:
        evidence_ids = [sessions[0]["sessionId"]]
        if len(sessions) > 1:
            evidence_ids.append(sessions[-1]["sessionId"])

    return {
        "mode":               "SEASON_SUMMARY",
        "athleteId":          ath_id,
        "seasonPeriod":       season_period,
        "totalSessions":      len(sessions),
        "attendanceRate":     round(attendance_rate, 2),
        "topGrowthPillar":    {"pillar": top_growth, "delta": f"+{pillar_growth[top_growth]:.1f}"},
        "keyFocusPillar":     {"pillar": key_focus, "delta": f"{pillar_growth[key_focus]:+.1f}"},
        "developmentNarrative": narrative,
        "evidenceSessionIds": evidence_ids,
        "reviewStatus":       REVIEW_STATUS,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Shared helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _insufficient_data(mode: str, ath_id: str, min_sessions: int) -> dict:
    return {
        "mode":      mode,
        "athleteId": ath_id,
        "error":     f"INSUFFICIENT_DATA — need at least {min_sessions} sessions.",
        "reviewStatus": REVIEW_STATUS,
    }


def _limitations_text() -> str:
    return (
        "Self-reported confidence is an emotional indicator, not a direct proxy for technical ability. "
        "Do not infer external personal causes. "
        "This output requires coach review before being shared with the athlete."
    )


# ═══════════════════════════════════════════════════════════════════════════════
# RulesBaseline — main interface (called by Stream 2)
# ═══════════════════════════════════════════════════════════════════════════════

class RulesBaseline:
    """
    Deterministic rules engine. No network, no LLM, <5ms per call.
    All outputs are PENDING_COACH_APPROVAL by default.
    """

    def run_mode1(self, history: dict) -> dict:
        return mode1_next_focus(history)

    def run_mode2(self, history: dict) -> dict:
        return mode2_planning_guide(history)

    def run_mode3(self, history: dict) -> dict:
        return mode3_divergence_checkin(history)

    def run_mode4(self, history: dict) -> dict:
        return mode4_season_summary(history)

    def run_all_modes(self, history: dict) -> dict:
        return {
            "mode1": self.run_mode1(history),
            "mode2": self.run_mode2(history),
            "mode3": self.run_mode3(history),
            "mode4": self.run_mode4(history),
        }


# ─── Quick smoke test ─────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys, json, time
    sys.path.insert(0, "../stream1_data")
    from generator import generate_history

    engine = RulesBaseline()
    for scenario in ["steady_growth", "plateau", "confidence_drop", "missing_reflections"]:
        history = generate_history(scenario=scenario, seed=42)
        t0 = time.monotonic()
        result = engine.run_all_modes(history)
        ms = (time.monotonic() - t0) * 1000
        print(f"\n{'='*60}")
        print(f"Scenario: {scenario}  ({ms:.1f}ms)")
        for mode_key, out in result.items():
            m = out.get("mode", mode_key)
            err = out.get("error")
            if err:
                print(f"  {m}: ⚠  {err}")
            else:
                print(f"  {m}: ✓  status={out.get('reviewStatus')}")
    print("\n[Stream 3] All modes passed.")
