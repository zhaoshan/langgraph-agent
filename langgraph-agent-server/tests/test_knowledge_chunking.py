"""知识库切分与关键词打分单元测试（离线，AC-P3B-06）。"""

from __future__ import annotations

from app.contexts.assets.domain.knowledge import chunk_document, keyword_score


def test_markdown_chunking_keeps_context_and_merges_short_paragraphs__AC_P3B_06() -> None:
    content = """# 人工服务与投诉

当用户明确要求转人工、投诉、或系统无法处理复杂诉求时，应转接人工客服。

人工客服服务时间为每天 9:00～21:00。转接时请说明用户诉求摘要。

投诉建议请记录订单号/账户信息与问题描述，便于客服跟进。"""
    chunks = chunk_document(content, title="人工服务与投诉")
    assert len(chunks) == 1
    chunk = chunks[0]
    assert "当用户明确要求转人工、投诉" in chunk["content"]
    assert "投诉建议请记录订单号" in chunk["content"]
    assert not chunk["content"].startswith("#")
    assert chunk["metadata"]["section"] == "人工服务与投诉"

    long_content = "# 指南\n\n" + ("第一句内容。\n\n" * 80)
    long_chunks = chunk_document(long_content, title="指南", max_chars=120, overlap=20)
    assert len(long_chunks) >= 2
    assert all(len(c["content"]) <= 140 for c in long_chunks)
    assert all(c["metadata"]["section"] == "指南" for c in long_chunks)


def test_keyword_score_matches_chinese_tokens_and_phrase__AC_P3B_06() -> None:
    assert keyword_score("投诉", "当用户明确要求转人工、投诉时应转接人工客服") == 1.0
    assert keyword_score("投诉", "每个订单的可退金额不超过实际支付金额减已退金额") == 0.0
    assert keyword_score("提前结清", "提前结清办理流程") >= 0.9
    assert keyword_score("", "任何内容") == 0.0
