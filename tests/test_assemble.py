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
