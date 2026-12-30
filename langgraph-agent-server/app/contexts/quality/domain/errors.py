"""Quality（评测，阶段 5 预留）领域错误。"""

from __future__ import annotations

from app.shared.errors import DomainError


class DatasetNotFoundError(DomainError):
    code = "DATASET_NOT_FOUND"
    http_status = 404


class EvalNotAvailableError(DomainError):
    code = "EVAL_NOT_IMPLEMENTED"
    http_status = 501
