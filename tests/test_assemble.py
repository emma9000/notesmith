from notesmith.assemble import AI_DISCLOSURE, assemble_note, pick_title, render_final_text


def test_pick_title_prefers_first_that_fits_else_shortest():
    assert pick_title(["字" * 25, "短标题"]) == "短标题"
    assert pick_title(["字" * 25, "字" * 22]) == "字" * 22
    assert pick_title([]) == ""


def test_assemble_note_cleans_body_and_tags():
    note, cover = assemble_note(
        "```\n正文内容\n```", {"titles": ["标题"], "hashtags": ["#温泉", " 新西兰 ", ""], "cover_text": " 封面 "}
    )
    assert note == {"title": "标题", "body": "正文内容", "hashtags": ["温泉", "新西兰"]}
    assert cover == "封面"


def test_render_final_text_contains_every_part():
    final = {
        "note": {"title": "T", "body": "B", "hashtags": ["a", "b"]},
        "cover_text": "C",
        "message": "已通过格式和事实检查。",
    }
    text = render_final_text(final)
    for expected in ["【标题】T", "B", "【话题标签】#a #b", "【封面文案】C", AI_DISCLOSURE, "已通过"]:
        assert expected in text


def test_render_separates_sections_with_blank_lines_and_adds_reply_and_notices():
    final = {
        "note": {"title": "T", "body": "B", "hashtags": ["a"]},
        "cover_text": "C",
        "message": "已通过格式和事实检查。\n平台敏感词提示:",
        "reply_to_user": "合规这块我只能给敏感词提示。",
        "notices": ["没有找到风格样本"],
    }
    text = render_final_text(final)
    assert text.startswith("【回复你的问题】合规这块我只能给敏感词提示。")
    assert "【话题标签】#a\n\n【封面文案】C\n\n【AI 披露建议】" in text
    assert "已通过格式和事实检查。\n\n平台敏感词提示:" in text
    assert text.rstrip().endswith("提示:没有找到风格样本")


def test_extract_dropped_is_tolerant_about_format():
    from notesmith.assemble import extract_dropped

    assert extract_dropped("要点:a\n4. 舍弃:\n- 次要背景\n- 重复感受") == ["次要背景", "重复感受"]
    assert extract_dropped("舍弃:路线细节;天气。") == ["路线细节", "天气"]
    assert extract_dropped("**舍弃**:1. 价格\n2. 交通") == ["价格", "交通"]
    assert extract_dropped("要点:只有三个要点") == []
    assert extract_dropped("") == []


def test_render_shows_alternative_titles_and_dropped_items():
    final = {
        "note": {"title": "T", "body": "B", "hashtags": []},
        "cover_text": "C",
        "message": "ok",
        "alt_titles": ["备选一"],
        "dropped": ["次要背景"],
    }
    text = render_final_text(final)
    assert text.index("【标题】T") < text.index("【备选标题】") < text.index("【正文】")
    assert "· 备选一" in text and "· 次要背景" in text
    assert text.index("【这篇没写进去的内容】") < text.index("---")
