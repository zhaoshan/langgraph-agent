"""Tools infrastructure：secret_ref 环境变量解析（不记录密钥值）。"""

from __future__ import annotations

import os

from app.shared.logging import log_warning


class EnvSecretResolver:
    def resolve(self, secret_ref: str) -> str | None:
        raw = (secret_ref or "").strip()
        if not raw:
            return None
        if raw.startswith("env:"):
            name = raw[4:].strip()
        elif raw.startswith("secret://env/"):
            name = raw[len("secret://env/") :].strip()
        elif raw.startswith("secret://"):
            name = raw[len("secret://") :].strip()
        else:
            log_warning("tool:secret", "unsupported secret_ref format", secret_ref_prefix=raw[:24])
            return None
        if not name:
            return None
        candidates = [name, name.upper(), name.upper().replace("-", "_").replace(".", "_")]
        for candidate in candidates:
            value = os.environ.get(candidate)
            if value:
                return value
        log_warning("tool:secret", "secret_ref env var missing", env_name=candidates[-1][:64])
        return None
