"""从已清洗事件恢复指定时点仍有效的读者兴趣信号。"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from pydantic import Field, field_validator

from recommendation.events import Event
from services.rag_config import EnvConfig


DAY_MS = 86_400_000
WEIGHT_BOUNDS = dict(ge=0, le=100, allow_inf_nan=False)


class ProfileConfig(EnvConfig):
    # 验证集上 365 天在启用衰减的方案中最优。off 与离线不衰减对照组一致。
    recommend_half_life_days: int | None = Field(default=365, ge=1, le=3650)
    recommend_recent_days: int = Field(default=30, ge=1, le=3650)
    recommend_weight_borrow: float = Field(default=5, **WEIGHT_BOUNDS)
    recommend_weight_collect: float = Field(default=4, **WEIGHT_BOUNDS)
    recommend_weight_borrow_rejected: float = Field(default=2, **WEIGHT_BOUNDS)
    recommend_weight_search_click: float = Field(default=1.5, **WEIGHT_BOUNDS)
    recommend_weight_view: float = Field(default=1, **WEIGHT_BOUNDS)

    @field_validator("recommend_half_life_days", mode="before")
    @classmethod
    def allow_no_decay(cls, value):
        if isinstance(value, str) and value.strip().lower() == "off":
            return None
        return value

    @property
    def weights(self) -> dict[str, float]:
        return {key.removeprefix("recommend_weight_"): value
                for key, value in self.model_dump().items() if key.startswith("recommend_weight_")}


@dataclass(frozen=True, slots=True)
class Signal:
    isbn: str
    action: str
    age_days: float
    score: float


def weighted_signals(uid: str, events: Iterable[Event], cutoff: datetime,
                     config: ProfileConfig) -> list[Signal]:
    """只计入切点之前的行为。按时间和事件编号回放，收藏仅保留当前有效的一次。"""
    if cutoff.utcoffset() is None:
        raise ValueError("画像切点必须包含时区")
    end = int(cutoff.timestamp() * 1000)
    weights = config.weights
    half_life = config.recommend_half_life_days
    history = sorted((e for e in events if e.user_id == uid and e.timestamp_ms < end and e.isbn),
                     key=lambda e: (e.timestamp_ms, e.event_id))
    active = {}
    signals = []
    for event in history:
        if event.action == "uncollect":
            active.pop(event.isbn, None)
            continue
        weight = weights.get(event.action, 0)
        if weight == 0:
            continue
        age = (end - event.timestamp_ms) / DAY_MS
        score = weight if half_life is None else weight * 2 ** (-age / half_life)
        if score == 0:
            continue
        signal = Signal(event.isbn, event.action, age, score)
        if event.action == "collect":
            active[event.isbn] = signal
        else:
            signals.append(signal)
    signals.extend(active.values())
    return signals
