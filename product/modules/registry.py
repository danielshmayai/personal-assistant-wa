"""Product module catalog: what can be toggled per tenant.

module ids map to engine tool groups via
app/graph/tools_registry._MODULE_GROUPS — keep the two in sync.
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Module:
    id: str
    label: str
    description: str
    core: bool = False           # cannot be disabled
    default_on: bool = False
    owner_only: bool = False     # locked for non-owner tenants (skeleton)
    needs_oauth: bool = False    # requires the Google connect flow
    secret_keys: tuple[str, ...] = field(default_factory=tuple)


MODULES: list[Module] = [
    Module("chat", "Chat", "Conversational assistant with vision", core=True, default_on=True,
           secret_keys=("GEMINI_API_KEY",)),
    Module("memory", "Memory", "Long-term memory: facts, rules, notes vault", default_on=True),
    Module("web-search", "Web Search", "Web, Wikipedia and weather lookups", default_on=True,
           secret_keys=("TAVILY_API_KEY",)),
    Module("google", "Google Services", "Gmail, Calendar, Drive and Maps", needs_oauth=True),
    Module("nutrition", "Nutrition", "Meal and water tracking with macro analysis"),
    Module("fitness", "Fitness", "Workout logging, progressive overload, body metrics",
           secret_keys=("GARMIN_EMAIL", "GARMIN_PASSWORD")),
    Module("smart-home", "Smart Home", "Tuya device control",
           secret_keys=("TUYA_ACCESS_ID", "TUYA_ACCESS_KEY")),
    # P6.6 built the tenant-scoped scheduler (product-api runs its own
    # instance, scheduled_jobs.start(tenant_scope=True), delivering over
    # live WS + web push, never WhatsApp) and fixed the cross-process race +
    # the Tuya-credential-scope gap — but flipping this open is a deliberate
    # security-boundary decision (grants tenants scheduled device control)
    # that needs explicit owner sign-off, not an incidental step of a
    # broader task. Flip owner_only=False here once that's given.
    Module("scheduling", "Scheduling", "Reminders and scheduled actions (owner-only pending sign-off)",
           owner_only=True),
    Module("tts", "Text-to-Speech", "Voice replies", secret_keys=("GOOGLE_TTS_API_KEY",)),
    # Household finance (net worth, retirement forecast). Owner-only as a module:
    # tenants can never toggle it on. Besides the owner, only sign-in emails on
    # FINANCE_ALLOWED_EMAILS reach it, and only over the tailnet (see
    # product/routers/finance.py). No assistant tools, so no tool group.
    Module("finance", "Finance", "Household net worth and retirement forecast (tailnet only)",
           owner_only=True, default_on=True),
]

MODULES_BY_ID = {m.id: m for m in MODULES}


def default_enabled_ids() -> list[str]:
    # Owner-only modules are never seeded as rows; the owner gets default_on via
    # get_enabled_modules' fallback, and other tenants never get a row at all.
    return [m.id for m in MODULES if (m.default_on or m.core) and not m.owner_only]


def allowed_ids_for(is_owner: bool) -> set[str]:
    return {m.id for m in MODULES if is_owner or not m.owner_only}
