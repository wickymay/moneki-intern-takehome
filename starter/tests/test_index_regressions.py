from __future__ import annotations

from kbqa.config import load_settings
from kbqa.index import build_index, load_index
from kbqa.loader import load_knowledge_base


def test_loader_indexes_numbered_markdown_txt_and_html(tmp_path):
    (tmp_path / "README.md").write_text("---\ndoc_id: KB-099\n---\n目录说明", encoding="utf-8")
    (tmp_path / "KB-901_制度.md").write_text(
        "---\ndoc_id: KB-999\n---\n# 新客政策\n\n从九月生效。", encoding="utf-8-sig"
    )
    (tmp_path / "KB-902_旧通知.txt").write_bytes("周末分批入场。".encode("gb18030"))
    (tmp_path / "KB-903_帮助.HTML").write_text(
        "<title>帮助</title><p>现场出示凭证。</p><script>hideMe()</script>", encoding="utf-8"
    )

    documents, _ = load_knowledge_base(tmp_path)
    by_id = {document.doc_id: document for document in documents}
    assert set(by_id) == {"KB-901", "KB-902", "KB-903"}
    assert by_id["KB-901"].title == "新客政策"
    assert "周末分批入场" in by_id["KB-902"].text
    assert by_id["KB-903"].text == "现场出示凭证。"


def test_index_keeps_every_section_in_a_document(tmp_path):
    (tmp_path / "KB-901_指南.md").write_text(
        "# 安装\n\n停车须出示预约码。\n\n## 离场\n\n请从北门离开。", encoding="utf-8"
    )

    index = build_index(tmp_path)
    sections = index.chunks_of("KB-901")
    assert any("预约码" in chunk.source_text for chunk in sections)
    assert any("北门离开" in chunk.source_text for chunk in sections)
    assert len({chunk.chunk_id for chunk in sections}) == len(sections)


def test_index_cache_detects_content_changes_and_renames(tmp_path):
    kb = tmp_path / "kb"
    kb.mkdir()
    doc = kb / "KB-901_运营.md"
    cache = tmp_path / "index.json"
    doc.write_text("从东门进场", encoding="utf-8")
    first = load_index(kb, cache)

    doc.write_text("从西门进场", encoding="utf-8")
    updated = load_index(kb, cache)
    assert updated.key != first.key
    assert updated.texts == {"KB-901": "从西门进场"}

    doc.rename(kb / "KB-902_运营.md")
    renamed = load_index(kb, cache)
    assert renamed.texts == {"KB-902": "从西门进场"}


def test_health_counts_indexed_documents(tmp_path, monkeypatch):
    from kbqa.config import Settings
    from kbqa.service import Service

    kb = tmp_path / "kb"
    kb.mkdir()
    (kb / "README.md").write_text("目录说明", encoding="utf-8")
    (kb / "KB-901_指南.md").write_text("# 停车指南\n\n一车一卡。", encoding="utf-8")
    monkeypatch.setenv("KB_DIR", str(kb))
    monkeypatch.setenv("VAR_DIR", str(tmp_path))
    monkeypatch.setattr(Settings, "index_path", property(lambda settings: settings.var_dir / "index.json"))

    assert Service(load_settings()).health()["kb_docs"] == 1
