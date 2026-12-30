"""Execution 应用层输入 DTO。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ResumeInput:
    """以 Command(resume=...) 继续被中断的 thread。"""

    resume_value: Any
