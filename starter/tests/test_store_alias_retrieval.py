import shutil
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from kbqa.config import load_settings
from kbqa.service import Service


@pytest.fixture(scope="module")
def service_with_store_notices(tmp_path_factory):
    root = Path(__file__).resolve().parents[2]
    workspace = tmp_path_factory.mktemp("store_alias")
    kb = workspace / "knowledge_base"
    shutil.copytree(root / "knowledge_base", kb)

    dictionary = next(kb.rglob("KB-003_*.md"))
    text = dictionary.read_text(encoding="utf-8")
    text = text.replace("阿里嘎多、AS", "阿里嘎多、AS、三明治店")
    text = text.replace("JBB、包包店", "JBB、包包店、蒸笼店")
    dictionary.write_text(text, encoding="utf-8")
    for doc_id, store_id, effective, closes in (
        ("KB-901", "S04", "2026-08-22", "22:00"),
        ("KB-902", "S03", "2026-08-21", "21:15"),
    ):
        (kb / "notices" / f"{doc_id}_营业时间调整.md").write_text(
            f"---\ntype: 通知\nstores: [{store_id}]\n---\n\n"
            f"自 {effective} 起周五、周六营业至 {closes}。\n",
            encoding="utf-8",
        )

    settings = replace(
        load_settings(), kb_dir=kb, data_dir=root / "data",
        var_dir=workspace / "var", today=date(2026, 9, 1),
    )
    service = Service(settings)
    with closing(service.tools):
        yield service


@pytest.mark.parametrize(
    ("store", "notice_id", "other_notice_id", "closes"),
    [
        ("S04", "KB-901", "KB-902", "22:00"),
        ("Arigato Sando", "KB-901", "KB-902", "22:00"),
        ("三明治店", "KB-901", "KB-902", "22:00"),
        ("Ｓ０３", "KB-902", "KB-901", "21:15"),
        ("Juicy Bao Bao", "KB-902", "KB-901", "21:15"),
        ("蒸笼店", "KB-902", "KB-901", "21:15"),
    ],
)
def test_store_scoped_notice_is_retrieved_by_code_name_and_alias(
    service_with_store_notices, store, notice_id, other_notice_id, closes,
):
    results = service_with_store_notices.retrieve(f"{store}周五开到几点", top_k=5)["results"]
    by_doc = {hit["doc_id"]: hit for hit in results}

    assert len(results) == 5
    assert notice_id in by_doc, list(by_doc)
    assert f"营业至 {closes}" in by_doc[notice_id]["text"]
    assert other_notice_id not in by_doc


def test_comparison_query_does_not_filter_to_one_store(service_with_store_notices):
    query = "三明治店和蒸笼店周五分别开到几点"
    assert service_with_store_notices.catalog.scope_store_query(query) == (query, None)
