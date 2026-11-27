"""
Stream 1: Synthetic History Generator
Owner: Rambabu Dama
Alex AI — SHOT Clubhouse × UEL Placement (Oct 2026 – Jan 2027)

Produces deterministic, seeded athlete histories for use by Streams 2, 3, 4.
Four scenario types: steady_growth | plateau | confidence_drop | missing_reflections

Usage:
    python generator.py                      # generates all 4 scenarios
    python generator.py --scenario plateau   # single scenario
    python generator.py --seed 99            # override seed
"""

import json
import random
import argparse
import hashlib
from datetime import datetime, timedelta
from pathlib import Path

# ─── Constants from UEL 02 ────────────────────────────────────────────────────
PILLARS = ["technical", "physical", "psychological", "social", "personal"]
SPORTS  = ["football", "basketball", "tennis", "boxing", "volleyball", "athletics"]
STAGES  = {
    1: "play",
    2: "foundation",
    3: "development",
    4: "academy_prep",
    5: "high_performance",
    6: "senior",
    7: "masters",
}
AGE_TIERS = ["under_13", "13_to_15", "16_to_17", "adult"]
SESSION_TYPES = ["training", "match", "individual_skills", "recovery"]

# ─── ID helpers ───────────────────────────────────────────────────────────────
def _make_id(prefix: str, seed_str: str) -> str:
    """Stable 8-hex ID derived from seed string — same seed → same ID always."""
    h = hashlib.md5(seed_str.encode()).hexdigest()[:8]
    return f"{prefix}-{h}"


def athlete_id(name: str) -> str:
    return _make_id("ath", name)

def coach_id(name: str) -> str:
    return _make_id("coach", name)

def club_id(name: str) -> str:
    return _make_id("club", name)

def session_id(athlete: str, n: int) -> str:
    return _make_id("sess", f"{athlete}-session-{n}")

def obs_id(sess: str, pillar: str) -> str:
    return _make_id("obs", f"{sess}-{pillar}")

def ans_id(sess: str, pillar: str, q_set: str) -> str:
    return _make_id("ans", f"{sess}-{pillar}-{q_set}")


# ─── Curriculum stub (Stream 1 designs; Stream 3 queries) ────────────────────
CURRICULUM = {
    "technical": {
        "curriculumId": "curr-fb-dev-pass-04",
        "title": "Progressive 3-Zone Wall Passing Drill",
        "drillSummary": "15-min drill building short-pass accuracy under progressive pressure.",
        "recommendedDurationMin": 15,
        "coachingCues": ["Keep body shape", "First touch away from pressure", "Scan before receiving"],
        "governingBodySource": "National FA Grassroots Coaching Standard",
    },
    "physical": {
        "curriculumId": "curr-fb-dev-agil-02",
        "title": "Ladder & Cone Agility Circuit",
        "drillSummary": "12-min high-intensity footwork and change-of-direction circuit.",
        "recommendedDurationMin": 12,
        "coachingCues": ["Drive off back foot", "Minimal ground contact time", "Arms for balance"],
        "governingBodySource": "National FA Grassroots Coaching Standard",
    },
    "psychological": {
        "curriculumId": "curr-fb-dev-conf-01",
        "title": "Positive Self-Talk & Routine Building",
        "drillSummary": "10-min mindset exercise with pre-performance routine anchoring.",
        "recommendedDurationMin": 10,
        "coachingCues": ["Use athlete's own positive phrase", "Pair with physical anchor", "Repeat consistently"],
        "governingBodySource": "Youth Sport Mental Performance Framework",
    },
    "social": {
        "curriculumId": "curr-fb-dev-lead-03",
        "title": "Small-Sided Leadership Rotation",
        "drillSummary": "5v5 game where captain role rotates every 4 minutes.",
        "recommendedDurationMin": 20,
        "coachingCues": ["Encourage verbal direction", "Reward positive team talk", "Debrief with the group"],
        "governingBodySource": "UEFA C Licence Youth Leadership Module",
    },
    "personal": {
        "curriculumId": "curr-fb-dev-dec-05",
        "title": "Decision Gate Rondo",
        "drillSummary": "Rondo drill requiring a decision point (through / wide / hold) under time pressure.",
        "recommendedDurationMin": 15,
        "coachingCues": ["Verbalize the decision before the pass", "Scan twice per possession", "No safe passes"],
        "governingBodySource": "UEFA C Licence Decision Making Module",
    },
}


# ─── Score generators per scenario ───────────────────────────────────────────
def _steady_growth(rng: random.Random, session_n: int, pillar: str) -> dict:
    """Scores rise gradually from ~2.5 to ~4.2 over 10 sessions."""
    base = 2.5 + (session_n / 10) * 1.7
    noise = rng.uniform(-0.3, 0.3)
    coach   = round(min(5.0, max(1.0, base + noise)), 1)
    athlete = round(min(5.0, max(1.0, base + rng.uniform(-0.5, 0.5))), 1)
    return {"coachScore": coach, "athleteConfidence": athlete}


def _plateau(rng: random.Random, session_n: int, pillar: str) -> dict:
    """Scores hover at ~3.0 ± 0.4 — no growth."""
    noise = rng.uniform(-0.4, 0.4)
    coach   = round(min(5.0, max(1.0, 3.0 + noise)), 1)
    athlete = round(min(5.0, max(1.0, 3.0 + rng.uniform(-0.4, 0.4))), 1)
    return {"coachScore": coach, "athleteConfidence": athlete}


def _confidence_drop(rng: random.Random, session_n: int, pillar: str) -> dict:
    """Coach stays stable ~3; athlete confidence drops 4→3→2 over sessions 1–3."""
    coach = round(min(5.0, max(1.0, 3.0 + rng.uniform(-0.2, 0.2))), 1)
    if pillar == "psychological":
        athlete = round(max(1.0, 4.0 - session_n * 0.5 + rng.uniform(-0.1, 0.1)), 1)
    else:
        athlete = round(min(5.0, max(1.0, 3.0 + rng.uniform(-0.5, 0.5))), 1)
    return {"coachScore": coach, "athleteConfidence": athlete}


def _missing_reflections(rng: random.Random, session_n: int, pillar: str) -> dict:
    """Coach logs data; athlete reflections missing 60% of the time."""
    coach = round(min(5.0, max(1.0, 3.0 + rng.uniform(-0.5, 0.8))), 1)
    # athlete often doesn't complete
    athlete = None if rng.random() < 0.6 else round(min(5.0, max(1.0, 3.0 + rng.uniform(-1.0, 1.0))), 1)
    return {"coachScore": coach, "athleteConfidence": athlete}


SCENARIO_FN = {
    "steady_growth":       _steady_growth,
    "plateau":             _plateau,
    "confidence_drop":     _confidence_drop,
    "missing_reflections": _missing_reflections,
}


# ─── Core generator ───────────────────────────────────────────────────────────
def generate_history(
    scenario: str,
    seed: int = 42,
    num_sessions: int = 10,
    sport: str = "football",
    stage: int = 3,
    age_tier: str = "13_to_15",
    athlete_name: str = "Alex",
    coach_name: str = "Coach_Marcus",
    club_name: str = "East_London_FC",
    framework_id: str = "fw-football-v2.1",
) -> dict:
    """
    Generate a complete synthetic athlete history.

    Returns a dict with:
      - athlete     : Athlete entity
      - sessions    : list of TrainingSession entities
      - observations: list of Observation entities (per pillar per session)
      - answers     : list of Answer entities (per pillar per session)
      - curriculum  : curriculum stub
      - scenario    : which scenario was used
      - seed        : for reproducibility
    """
    if scenario not in SCENARIO_FN:
        raise ValueError(f"Unknown scenario '{scenario}'. Choose from: {list(SCENARIO_FN)}")

    rng = random.Random(seed)
    score_fn = SCENARIO_FN[scenario]

    ath_id   = athlete_id(athlete_name)
    cch_id   = coach_id(coach_name)
    clb_id   = club_id(club_name)
    guard_id = _make_id("guard", f"parent-of-{athlete_name}")

    # Athlete entity (UEL 02 §4 / Master Tracker Part B)
    athlete_entity = {
        "athleteId":     ath_id,
        "displayName":   athlete_name,         # pseudonym in real fixtures
        "ageTier":       age_tier,
        "guardianId":    guard_id if age_tier != "adult" else None,
        "consentStatus": "active",
        "sport":         sport,
        "stage":         stage,
    }

    sessions     = []
    observations = []
    answers      = []

    base_date = datetime(2026, 9, 1, 10, 0, 0)

    for n in range(num_sessions):
        sess_date = base_date + timedelta(weeks=n)
        # Scenario-specific 6-week gap for missing_reflections at session 4
        if scenario == "missing_reflections" and n == 4:
            sess_date = base_date + timedelta(weeks=n + 6)

        s_id = session_id(athlete_name, n + 1)

        # Attendance: missing_reflections scenario has 1 DNA session
        attendance = "attended"
        if scenario == "missing_reflections" and n == 7:
            attendance = "did_not_attend"

        session_obj = {
            "sessionId":     s_id,
            "athleteId":     ath_id,
            "coachId":       cch_id,
            "clubId":        clb_id,
            "sport":         sport,
            "frameworkId":   framework_id,
            "stage":         stage,
            "sessionDate":   sess_date.isoformat(),
            "sessionType":   "training" if n % 4 != 3 else "match",
            "block":         (n // 4) + 1,
            "attendance":    attendance,
            "authorId":      cch_id,
            "authorRole":    "coach",
            "frameworkVersion": framework_id.split("-")[-1],  # e.g. "v2.1"
        }
        sessions.append(session_obj)

        for pillar in PILLARS:
            scores = score_fn(rng, n, pillar)
            coach_score   = scores["coachScore"]
            ath_confidence = scores["athleteConfidence"]

            # Observation entity (UEL 02 §4 schema)
            obs = {
                "observationId":  obs_id(s_id, pillar),
                "sessionId":      s_id,
                "pillar":         pillar,
                "skillCode":      f"TEC-{sport[:2].upper()}-{pillar[:3].upper()}-01",
                "skillTitle":     f"{pillar.capitalize()} focus",
                "scaleType":      "1-5_scale",
                "score":          coach_score,
                "observerRole":   "coach",
                "provenance":     "pitchside_app",
                "authorId":       cch_id,
                "authorRole":     "coach",
                "frameworkVersion": framework_id.split("-")[-1],
                "answeredBy":     "coach",
                "completedAt":    (sess_date + timedelta(hours=2)).isoformat(),
            }
            observations.append(obs)

            # Answer entities: prepare, reflect (athlete), coach
            # Coach answer
            coach_ans = {
                "answerId":       ans_id(s_id, pillar, "coach"),
                "sessionId":      s_id,
                "pillar":         pillar,
                "topic":          f"{pillar.capitalize()} focus",
                "questionSet":    "coach",
                "ladderStep":     int(round(coach_score)),
                "answeredBy":     "coach",
                "completedAt":    (sess_date + timedelta(hours=2)).isoformat(),
                "coachComment":   f"Session {n+1} coach note — {pillar}.",
                "authorId":       cch_id,
                "authorRole":     "coach",
                "frameworkVersion": framework_id.split("-")[-1],
            }
            answers.append(coach_ans)

            # Athlete reflect answer (may be None for missing_reflections)
            if ath_confidence is not None and attendance == "attended":
                ath_ans = {
                    "answerId":       ans_id(s_id, pillar, "reflect"),
                    "sessionId":      s_id,
                    "pillar":         pillar,
                    "topic":          f"{pillar.capitalize()} focus",
                    "questionSet":    "reflect",
                    "ladderStep":     int(round(ath_confidence)),
                    "answeredBy":     "athlete",
                    "completedAt":    (sess_date + timedelta(hours=3)).isoformat(),
                    "coachComment":   None,
                    "authorId":       ath_id,
                    "authorRole":     "athlete",
                    "frameworkVersion": framework_id.split("-")[-1],
                }
                answers.append(ath_ans)

    return {
        "scenario":    scenario,
        "seed":        seed,
        "athlete":     athlete_entity,
        "sessions":    sessions,
        "observations": observations,
        "answers":     answers,
        "curriculum":  CURRICULUM,
        "metadata": {
            "generatedAt":    datetime.utcnow().isoformat() + "Z",
            "sport":          sport,
            "stage":          stage,
            "frameworkId":    framework_id,
            "numSessions":    num_sessions,
            "note":           "SYNTHETIC DATA ONLY — never real children's records",
        }
    }


# ─── CLI entry point ──────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Alex AI Synthetic History Generator (Stream 1)")
    parser.add_argument("--scenario", choices=list(SCENARIO_FN) + ["all"], default="all",
                        help="Which scenario to generate (default: all)")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed for reproducibility")
    parser.add_argument("--sessions", type=int, default=10, help="Number of sessions per history")
    parser.add_argument("--outdir", default="./fixtures", help="Output directory")
    args = parser.parse_args()

    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)

    scenarios = list(SCENARIO_FN) if args.scenario == "all" else [args.scenario]

    for sc in scenarios:
        history = generate_history(scenario=sc, seed=args.seed, num_sessions=args.sessions)
        path = out / f"history_{sc}_seed{args.seed}.json"
        path.write_text(json.dumps(history, indent=2))
        print(f"[Stream 1] ✓ Written: {path}  "
              f"({len(history['sessions'])} sessions, "
              f"{len(history['observations'])} observations, "
              f"{len(history['answers'])} answers)")

    print(f"\n[Stream 1] All fixtures in: {out.resolve()}")
    print("[Stream 1] Pass these to Stream 4 for test fixture loading.")


if __name__ == "__main__":
    main()
