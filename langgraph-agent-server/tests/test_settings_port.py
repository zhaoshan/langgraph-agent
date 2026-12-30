"""Server Settings 端口 env 别名测试（AC-P0-08 环境配置相关）。"""

from app.config.settings import Settings


def test_server_port_alias__AC_P0_08(monkeypatch) -> None:
    monkeypatch.setenv("SERVER_PORT", "8099")
    s = Settings()
    assert s.port == 8099
    monkeypatch.delenv("SERVER_PORT", raising=False)
    monkeypatch.setenv("PORT", "8100")
    s2 = Settings()
    assert s2.port == 8100
