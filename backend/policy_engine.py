"""Policy Engine — reads configurations from DB and evaluates rules."""
from typing import Any, Optional


class ConfigCache:
    """Simple in-memory cache for configurations. Refreshed on read miss."""
    def __init__(self):
        self._cache: dict = {}
        self._loaded = False

    async def load_all(self, db):
        rows = await db.configurations.find({}, {"_id": 0}).to_list(500)
        self._cache = {r["key"]: r["value"] for r in rows}
        self._loaded = True

    async def get(self, db, key: str, default: Any = None) -> Any:
        if not self._loaded:
            await self.load_all(db)
        return self._cache.get(key, default)

    async def set(self, db, key: str, value: Any, category: str = "general", description: str = ""):
        from datetime import datetime, timezone
        await db.configurations.update_one(
            {"key": key},
            {"$set": {
                "key": key, "value": value, "category": category,
                "description": description,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }},
            upsert=True,
        )
        self._cache[key] = value

    def invalidate(self):
        self._loaded = False
        self._cache = {}


_cache = ConfigCache()


async def get_config(db, key: str, default: Any = None) -> Any:
    return await _cache.get(db, key, default)


async def set_config(db, key: str, value: Any, category: str = "general", description: str = ""):
    await _cache.set(db, key, value, category, description)


def invalidate_config_cache():
    _cache.invalidate()


# ---------- LinkedIn Policy ----------
async def evaluate_linkedin_requirement(db, role: str, years_experience: int) -> dict:
    """Returns {required: bool, reason: str, can_request_exception: bool}"""
    threshold = await get_config(db, "linkedin.experience_threshold_years", 3)
    exception_enabled = await get_config(db, "linkedin.exception_enabled", True)

    role_normalized = (role or "").lower()

    # Always mandatory roles
    if role_normalized in ("recruitment_expert", "career_mentor", "expert"):
        return {
            "required": True,
            "reason": "LinkedIn إلزامي للخبراء والمرشدين",
            "can_request_exception": exception_enabled,
        }

    # Conditional roles
    if role_normalized in ("candidate", "career_guidance_seeker"):
        if (years_experience or 0) >= threshold:
            return {
                "required": True,
                "reason": f"LinkedIn إلزامي لمن لديه {threshold} سنوات خبرة أو أكثر",
                "can_request_exception": exception_enabled,
            }
        return {
            "required": False,
            "reason": "LinkedIn اختياري — موصى به لتعزيز التحقق",
            "can_request_exception": False,
        }

    # Other roles (employer, training_provider, admin) — N/A for LinkedIn
    return {"required": False, "reason": "غير مطلوب لهذا الدور", "can_request_exception": False}


# ---------- Career Readiness Score ----------
async def calculate_crs(db, expert_score: float, ai_score: float, assessment_score: float) -> dict:
    w_expert = await get_config(db, "crs.weight.expert", 0.50)
    w_ai = await get_config(db, "crs.weight.ai_video", 0.30)
    w_assess = await get_config(db, "crs.weight.assessment", 0.20)
    final = round(w_expert * expert_score + w_ai * ai_score + w_assess * assessment_score, 2)

    passed_threshold = await get_config(db, "crs.threshold.passed", 80)
    needs_dev_threshold = await get_config(db, "crs.threshold.needs_development", 60)

    if final >= passed_threshold:
        decision = "passed"
    elif final >= needs_dev_threshold:
        decision = "needs_development"
    else:
        decision = "failed"

    return {
        "final_score": final,
        "decision": decision,
        "breakdown": {
            "expert": {"score": expert_score, "weight": w_expert, "contribution": round(w_expert * expert_score, 2)},
            "ai_video": {"score": ai_score, "weight": w_ai, "contribution": round(w_ai * ai_score, 2)},
            "assessment": {"score": assessment_score, "weight": w_assess, "contribution": round(w_assess * assessment_score, 2)},
        },
        "thresholds": {"passed": passed_threshold, "needs_development": needs_dev_threshold},
    }
