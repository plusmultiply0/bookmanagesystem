"""由 main.py 加载 .env，在问答请求时读取配置。"""

import os
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


class RagConfig(BaseModel):
    model_config = ConfigDict(frozen=True, hide_input_in_errors=True, str_strip_whitespace=True)

    llm_provider: Literal["deepseek", "openai-compatible"] = "deepseek"
    llm_api_key: SecretStr = Field(default=SecretStr(""), repr=False)
    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = Field(default="deepseek-flash", min_length=1)
    llm_timeout: float = Field(default=30, gt=0, le=120)
    llm_temperature: float = Field(default=0.3, ge=0, le=2)
    llm_max_tokens: int = Field(default=800, ge=1, le=4096)
    rag_top_k: int = Field(default=5, ge=1, le=10)
    rag_min_score: float = Field(default=0.45, ge=-1, le=1)
    rag_enabled: bool = True

    @field_validator("llm_base_url")
    @classmethod
    def validate_endpoint(cls, value: str) -> str:
        url = urlsplit(value)
        local = url.hostname in {"localhost", "127.0.0.1", "::1"}
        if not url.hostname or url.username is not None or url.query or url.fragment:
            raise ValueError("请填写不带认证信息和查询参数的模型 API 地址")
        if url.scheme != "https" and not (local and url.scheme == "http"):
            raise ValueError("远程模型 API 需要使用 HTTPS")
        return value.rstrip("/")

    @property
    def can_generate(self) -> bool:
        return self.rag_enabled and bool(self.llm_api_key.get_secret_value().strip())

    @classmethod
    def from_env(cls) -> "RagConfig":
        return cls(**{key: os.environ[key.upper()] for key in cls.model_fields if key.upper() in os.environ})
