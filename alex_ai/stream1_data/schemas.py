"""
Stream 1: JSON Schema Field Dictionary
Owner: Rambabu Dama

Canonical schemas for all PERFORM data entities (UEL 02).
Used by all streams for validation.

SYNTHETIC DATA ONLY — never real children's records.
"""

# ─── Athlete entity ───────────────────────────────────────────────────────────
ATHLETE_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Athlete",
    "type": "object",
    "required": ["athleteId", "displayName", "ageTier", "consentStatus", "sport", "stage"],
    "properties": {
        "athleteId":     {"type": "string", "pattern": "^ath-[0-9a-f]{8}$"},
        "displayName":   {"type": "string", "minLength": 1},
        "ageTier":       {"type": "string", "enum": ["under_13", "13_to_15", "16_to_17", "adult"]},
        "guardianId":    {"type": ["string", "null"], "pattern": "^guard-[0-9a-f]{8}$"},
        "consentStatus": {"type": "string", "enum": ["active", "revoked", "pending", "expired"]},
        "sport":         {"type": "string", "enum": ["football", "basketball", "tennis", "boxing", "volleyball", "athletics"]},
        "stage":         {"type": "integer", "minimum": 1, "maximum": 7},
    },
    "additionalProperties": False,
}

# ─── TrainingSession entity ───────────────────────────────────────────────────
SESSION_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "TrainingSession",
    "type": "object",
    "required": [
        "sessionId", "athleteId", "coachId", "clubId",
        "sport", "frameworkId", "stage", "sessionDate",
        "authorId", "authorRole", "frameworkVersion",
    ],
    "properties": {
        "sessionId":        {"type": "string", "pattern": "^sess-[0-9a-f]{8}$"},
        "athleteId":        {"type": "string", "pattern": "^ath-[0-9a-f]{8}$"},
        "coachId":          {"type": "string", "pattern": "^coach-[0-9a-f]{8}$"},
        "clubId":           {"type": "string", "pattern": "^club-[0-9a-f]{8}$"},
        "sport":            {"type": "string", "enum": ["football", "basketball", "tennis", "boxing", "volleyball", "athletics"]},
        "frameworkId":      {"type": "string"},
        "stage":            {"type": "integer", "minimum": 1, "maximum": 7},
        "sessionDate":      {"type": "string", "format": "date-time"},
        "sessionType":      {"type": "string", "enum": ["training", "match", "individual_skills", "recovery"]},
        "block":            {"type": ["integer", "null"]},
        "attendance":       {"type": "string", "enum": ["attended", "did_not_attend", "late", "unknown"]},
        "authorId":         {"type": "string"},
        "authorRole":       {"type": "string", "enum": ["coach", "athlete", "admin"]},
        "frameworkVersion": {"type": "string"},
    },
    "additionalProperties": False,
}

# ─── Observation entity ───────────────────────────────────────────────────────
OBSERVATION_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Observation",
    "type": "object",
    "required": [
        "observationId", "sessionId", "pillar", "skillCode",
        "scaleType", "score", "observerRole", "provenance",
        "authorId", "authorRole", "frameworkVersion",
    ],
    "properties": {
        "observationId":    {"type": "string", "pattern": "^obs-[0-9a-f]{8}$"},
        "sessionId":        {"type": "string", "pattern": "^sess-[0-9a-f]{8}$"},
        "pillar":           {"type": "string", "enum": ["technical", "physical", "psychological", "social", "personal"]},
        "skillCode":        {"type": "string"},
        "skillTitle":       {"type": ["string", "null"]},
        "scaleType":        {"type": "string", "enum": ["1-5_scale", "1-100_percentile", "pass_fail", "rubric_band"]},
        "score":            {"type": "number", "minimum": 1.0, "maximum": 5.0},
        "observerRole":     {"type": "string", "enum": ["coach", "athlete_self", "scout", "physio"]},
        "provenance":       {"type": "string", "enum": ["pitchside_app", "video_review", "self_report"]},
        "answeredBy":       {"type": ["string", "null"]},
        "completedAt":      {"type": ["string", "null"], "format": "date-time"},
        "authorId":         {"type": "string"},
        "authorRole":       {"type": "string", "enum": ["coach", "athlete", "admin"]},
        "frameworkVersion": {"type": "string"},
    },
    "additionalProperties": False,
}

# ─── Answer entity ────────────────────────────────────────────────────────────
ANSWER_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Answer",
    "type": "object",
    "required": [
        "answerId", "sessionId", "pillar", "questionSet",
        "ladderStep", "answeredBy", "authorId", "authorRole", "frameworkVersion",
    ],
    "properties": {
        "answerId":         {"type": "string", "pattern": "^ans-[0-9a-f]{8}$"},
        "sessionId":        {"type": "string", "pattern": "^sess-[0-9a-f]{8}$"},
        "pillar":           {"type": "string", "enum": ["technical", "physical", "psychological", "social", "personal"]},
        "topic":            {"type": ["string", "null"]},
        "questionSet":      {"type": "string", "enum": ["prepare", "reflect", "coach"]},
        "ladderStep":       {"type": "integer", "minimum": 1, "maximum": 5},
        "answeredBy":       {"type": "string"},
        "completedAt":      {"type": ["string", "null"], "format": "date-time"},
        "coachComment":     {"type": ["string", "null"]},
        "authorId":         {"type": "string"},
        "authorRole":       {"type": "string", "enum": ["coach", "athlete", "admin"]},
        "frameworkVersion": {"type": "string"},
    },
    "additionalProperties": False,
}

# ─── CurriculumItem entity ────────────────────────────────────────────────────
CURRICULUM_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "CurriculumItem",
    "type": "object",
    "required": ["curriculumId", "sport", "frameworkVersion", "stage", "pillar", "skillCode", "title", "drillSummary"],
    "properties": {
        "curriculumId":          {"type": "string", "pattern": "^curr-[0-9a-f-a-z]{4,}$"},
        "sport":                 {"type": "string", "enum": ["football", "basketball", "tennis", "boxing", "volleyball", "athletics"]},
        "frameworkVersion":      {"type": "string"},
        "stage":                 {"type": "integer", "minimum": 1, "maximum": 7},
        "pillar":                {"type": "string", "enum": ["technical", "physical", "psychological", "social", "personal"]},
        "skillCode":             {"type": "string"},
        "title":                 {"type": "string"},
        "drillSummary":          {"type": "string"},
        "recommendedDurationMin": {"type": ["integer", "null"]},
        "coachingCues":          {"type": ["array", "null"], "items": {"type": "string"}},
        "governingBodySource":   {"type": ["string", "null"]},
    },
    "additionalProperties": False,
}

ALL_SCHEMAS = {
    "Athlete":        ATHLETE_SCHEMA,
    "TrainingSession": SESSION_SCHEMA,
    "Observation":    OBSERVATION_SCHEMA,
    "Answer":         ANSWER_SCHEMA,
    "CurriculumItem": CURRICULUM_SCHEMA,
}
