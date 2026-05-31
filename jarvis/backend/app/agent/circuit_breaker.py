"""
circuit_breaker.py — Service-specific circuit breakers for Jarvis.

Each external service (LLM, Weather, News, Search, Stocks, Memory) gets its
own independent breaker so that a failure in one subsystem does NOT cascade
and disable unrelated features.
"""

import time
import logging

logger = logging.getLogger(__name__)


class CircuitBreaker:
    """
    A single circuit breaker instance for one service.
    States: CLOSED (healthy) → OPEN (tripped) → HALF-OPEN (probing).
    """

    def __init__(self, name: str, failure_threshold: int = 3, cooldown_seconds: float = 60.0):
        self.name = name
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds

        self.consecutive_failures = 0
        self.last_failure_time = 0.0
        self.is_open = False

    def record_success(self):
        if self.is_open:
            logger.info("[CircuitBreaker:%s] CLOSED (healthy again).", self.name)
        self.consecutive_failures = 0
        self.is_open = False

    def record_failure(self):
        self.consecutive_failures += 1
        self.last_failure_time = time.time()
        if self.consecutive_failures >= self.failure_threshold and not self.is_open:
            self.is_open = True
            logger.warning(
                "[CircuitBreaker:%s] TRIPPED OPEN after %d failures. Cooldown: %ds",
                self.name, self.consecutive_failures, self.cooldown_seconds,
            )

    def can_execute(self) -> bool:
        if not self.is_open:
            return True
        if time.time() - self.last_failure_time > self.cooldown_seconds:
            logger.info("[CircuitBreaker:%s] Cooldown elapsed. HALF-OPEN.", self.name)
            self.is_open = False
            return True
        return False

    @property
    def state(self) -> str:
        if not self.is_open:
            return "CLOSED"
        if time.time() - self.last_failure_time > self.cooldown_seconds:
            return "HALF-OPEN"
        return "OPEN"


class CircuitBreakerRegistry:
    """
    Central registry that lazily creates and tracks per-service breakers.
    Usage:
        breakers = CircuitBreakerRegistry()
        if breakers.get("llm").can_execute(): ...
        breakers.get("weather").record_failure()
    """

    def __init__(self):
        self._breakers: dict[str, CircuitBreaker] = {}
        # Default configs per service (threshold, cooldown_seconds)
        self._defaults: dict[str, tuple[int, float]] = {
            "llm":     (3, 120.0),   # LLM errors are expensive — long cooldown
            "weather": (5,  60.0),
            "news":    (5,  60.0),
            "search":  (5,  60.0),
            "stocks":  (5,  90.0),   # AlphaVantage has tight rate limits
            "memory":  (3,  30.0),
        }

    def get(self, service: str) -> CircuitBreaker:
        if service not in self._breakers:
            threshold, cooldown = self._defaults.get(service, (3, 60.0))
            self._breakers[service] = CircuitBreaker(service, threshold, cooldown)
        return self._breakers[service]

    def all_statuses(self) -> dict[str, str]:
        """Returns a snapshot of every registered breaker's state."""
        return {name: cb.state for name, cb in self._breakers.items()}


# ── Module-level singleton ─────────────────────────────────────────────────────
breakers = CircuitBreakerRegistry()

# Backward-compatible alias so existing imports don't break
circuit_breaker = breakers.get("llm")
