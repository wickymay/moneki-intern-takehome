"""在独立的运行目录里测试真实服务。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def client(tmp_path_factory):
    from fastapi.testclient import TestClient

    from kbqa import server

    with pytest.MonkeyPatch.context() as env:
        env.setenv("VAR_DIR", str(tmp_path_factory.mktemp("var")))
        for key in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
            env.delenv(key, raising=False)
        env.setattr(server, "_service", None)
        with TestClient(server.app) as test_client:
            yield test_client
