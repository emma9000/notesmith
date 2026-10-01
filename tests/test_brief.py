from types import SimpleNamespace

from notesmith.brief import (
    apply_research,
    assess_brief,
    build_brief,
    build_question,
    collect_source_text,
    default_undecided_to_vague,
    describe_note_types,
    render_brief_text,
)
from notesmith.voice import EMPTY_TEXT, load_voice_samples


def intake(fields, note_type="探店"):
    return {"note_type": note_type, "topic": "t", "fields": fields}


def f(name, value="", status="provided"):
    return {"name": name, "value": value, "status": status}


FULL_REQUIRED = [f("店名", "A"), f("地点", "B"), f("菜品或体验", "C")]
EXPERIENCE_REQUIRED = [f("主题", "实习"), f("亲身经历要点", "远程")]


def test_build_brief_lists_every_field_of_the_type():
    brief = build_brief(intake(FULL_REQUIRED), "src")
    assert list(brief["fields"]) == ["店名", "地点", "菜品或体验", "价格", "营业时间", "交通", "缺点"]
    assert brief["fields"]["价格"]["status"] == "missing"
    assert brief["source_text"] == "src"


def test_provided_without_a_value_counts_as_missing():
    brief = build_brief(intake([f("店名", "  ")]), "")
    assert brief["fields"]["店名"]["status"] == "missing"


def test_value_is_dropped_unless_provided():
    brief = build_brief(intake([f("价格", "99刀", "vague")]), "")
    assert brief["fields"]["价格"] == {"value": "", "status": "vague"}


def test_unknown_note_type_falls_back_to_default():
    brief = build_brief(intake([], note_type="不存在"), "")
    assert brief["note_type"] == "经验"


def test_missing_required_blocks_and_is_named_in_the_question():
    brief = build_brief(intake([f("店名", "A")]), "")
    assessment = assess_brief(brief, asked_optional=False)
    assert assessment["ready"] is False
    assert assessment["missing_required"] == ["地点", "菜品或体验"]
    question = build_question(assessment)
    assert "必须有的" in question and "地点、菜品或体验" in question
    assert "· 地点:城市或区域" in question  # every field comes with a hint


def test_undecided_optional_is_asked_once_only():
    brief = build_brief(intake(FULL_REQUIRED), "")
    first = assess_brief(brief, asked_optional=False)
    assert first["ready"] is False and first["ask_optional"] is True
    second = assess_brief(brief, asked_optional=True)
    assert second["ready"] is True
    assert build_question(second) == ""


def test_decided_optional_fields_do_not_trigger_a_question():
    fields = FULL_REQUIRED + [
        f("价格", "45刀"), f("营业时间", "", "vague"), f("交通", "", "omitted"), f("缺点", "", "vague"),
    ]
    assessment = assess_brief(build_brief(intake(fields), ""), asked_optional=False)
    assert assessment["ready"] is True


def test_default_undecided_to_vague():
    brief = default_undecided_to_vague(build_brief(intake(FULL_REQUIRED), ""))
    assert brief["fields"]["价格"]["status"] == "vague"
    assert brief["fields"]["店名"]["status"] == "provided"


def test_apply_research_fills_or_falls_back():
    fields = FULL_REQUIRED + [f("价格", "", "search_requested"), f("交通", "", "search_requested")]
    brief = build_brief(intake(fields), "")
    apply_research(brief, {"价格": "约 120刀", "交通": ""})
    assert brief["fields"]["价格"] == {"value": "约 120刀", "status": "searched"}
    assert brief["fields"]["交通"]["status"] == "vague"


def test_render_brief_text_shows_status_labels():
    brief = default_undecided_to_vague(build_brief(intake(FULL_REQUIRED), ""))
    text = render_brief_text(brief)
    assert "店名:A [用户提供]" in text
    assert "价格:(无) [模糊带过,不写具体数字]" in text


def test_collect_source_text_keeps_only_user_messages():
    def ev(author, text):
        return SimpleNamespace(author=author, content=SimpleNamespace(parts=[SimpleNamespace(text=text)]))

    events = [ev("user", "第一条"), ev("IntakeAgent", "json"), ev("user", "第二条"), SimpleNamespace(author="user", content=None)]
    assert collect_source_text(events) == "第一条\n第二条"


def test_describe_note_types_lists_required_and_optional():
    text = describe_note_types()
    assert "探店:必填 店名(店的名字,英文名按原样)、地点(城市或区域)" in text
    assert "经验:必填 主题" in text


def test_voice_samples_prefer_same_type_and_fall_back(tmp_path):
    (tmp_path / "探店__a.md").write_text("探店样本", encoding="utf-8")
    (tmp_path / "攻略__b.md").write_text("攻略样本", encoding="utf-8")
    (tmp_path / "README.md").write_text("not a sample", encoding="utf-8")
    assert "探店样本" in load_voice_samples("探店", tmp_path)
    assert "攻略样本" not in load_voice_samples("探店", tmp_path)
    fallback = load_voice_samples("避坑", tmp_path)
    assert "探店样本" in fallback and "攻略样本" in fallback
    assert "not a sample" not in fallback


def test_voice_samples_are_capped_and_empty_folder_is_handled(tmp_path):
    (tmp_path / "探店__long.md").write_text("字" * 500, encoding="utf-8")
    assert load_voice_samples("探店", tmp_path, max_chars=100).count("字") == 100
    assert load_voice_samples("探店", tmp_path / "nope") == EMPTY_TEXT


def test_optional_question_gives_examples_and_an_easy_way_out():
    brief = build_brief(intake(EXPERIENCE_REQUIRED, note_type="经验"), "")
    brief["fields"]["数据"]["status"] = "missing"
    brief["fields"]["时间线"]["status"] = "missing"
    assessment = assess_brief(brief, asked_optional=False)
    question = build_question(assessment)
    assert "你没提" in question
    assert "投了多少份简历" in question  # concrete example for 数据
    for phrase in ("帮我查", "模糊带过", "不写", "你看着办"):
        assert phrase in question


def test_follow_up_question_uses_a_different_intro():
    brief = build_brief(intake(EXPERIENCE_REQUIRED, note_type="经验"), "")
    brief["fields"]["数据"]["status"] = "missing"
    assessment = {**assess_brief(brief, asked_optional=True), "ask_optional": True, "again": True}
    assert "还剩下面这几项" in build_question(assessment)


def test_length_hint_per_type_and_fallback():
    from notesmith.brief import length_hint

    assert length_hint("经验") == "450 到 650"
    assert length_hint("探店") == "350 到 550"
    assert length_hint("不存在") == length_hint("经验")
