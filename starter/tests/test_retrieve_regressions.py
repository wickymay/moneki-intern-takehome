from __future__ import annotations

import pytest

from kbqa.service import Service
from kbqa.tokenizer import tokenize


@pytest.fixture
def kb(tmp_path, monkeypatch):
    kb_dir = tmp_path / "kb"
    kb_dir.mkdir()
    monkeypatch.setenv("KB_DIR", str(kb_dir))
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    monkeypatch.setenv("TODAY", "2026-09-01")
    return kb_dir


def test_mixed_language_text_has_chinese_terms_and_whole_identifiers():
    terms = tokenize("Ｓ０１冷萃茶，Green Tea")
    assert {"s01", "冷萃", "萃茶", "green", "tea"} <= set(terms)


def test_retrieve_ranks_a_relevant_chinese_passage(kb):
    (kb / "KB-901_入场.md").write_text("入场时需要出示电子预约码。", encoding="utf-8")
    (kb / "KB-902_储物.md").write_text(
        "# 储物须知\n\n大件行李可以放到寄存柜。\n\n## 离场\n\n员工负责检查出口。",
        encoding="utf-8",
    )

    results = Service().retrieve("行李寄存柜在哪里", top_k=1)["results"]
    assert [result["doc_id"] for result in results] == ["KB-902"]
    assert "大件行李可以放到寄存柜" in results[0]["text"]


def test_retrieve_ranks_policy_at_requested_date(kb):
    (kb / "KB-901_旧版.md").write_text(
        "---\nstatus: 已废止\neffective_from: 2026-01-01\nsuperseded_by: KB-902\n---\n"
        "停车预约须提前两个工作日。", encoding="utf-8",
    )
    (kb / "KB-902_新版.md").write_text(
        "---\nstatus: 现行\neffective_from: 2026-07-01\n---\n"
        "停车预约可以当天办理。", encoding="utf-8",
    )
    service = Service()

    current = service.retrieve("现在停车怎么预约", top_k=1)["results"]
    past = service.retrieve("2026-04-12停车怎么预约", top_k=1)["results"]
    assert [result["doc_id"] for result in current] == ["KB-902"]
    assert [result["doc_id"] for result in past] == ["KB-901"]


def test_retrieve_fills_up_to_index_size_despite_version_filter(kb):
    (kb / "KB-901_旧版.md").write_text(
        "---\nsuperseded_by: KB-902\n---\n旧版预约申请。", encoding="utf-8",
    )
    (kb / "KB-902_新版.md").write_text(
        "---\neffective_from: 2026-07-01\n---\n新版预约申请。", encoding="utf-8",
    )

    results = Service().retrieve("预约申请", top_k=100)["results"]
    assert [result["doc_id"] for result in results] == ["KB-902", "KB-901"]
    assert len({result["chunk_id"] for result in results}) == 2
    assert all(result["text"] for result in results)
    assert results[0]["score"] >= results[1]["score"]
