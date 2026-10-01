from notesmith.tools.fact_check import (
    check_facts,
    coerce_brief,
    extract_latin_names,
    extract_numbers,
)

SOURCE = (
    "Secret Spot Hot Tubs Rotorua 森林私汤,两人木桶 45🔪/人,啤酒13🔪。"
    "08:30 出发,Cambridge Farmers’ Market 周六 8am–12pm。"
    "运输 30-40天,23kg 约 38刀。The Cabbage Tree Café 午餐78.5🔪。"
)


def brief(**fields):
    return {
        "note_type": "探店",
        "source_text": SOURCE,
        "fields": {k: {"value": v[0], "status": v[1]} for k, v in fields.items()},
    }


def texts(result, rule):
    return [v["text"] for v in result["violations"] if v["rule"] == rule]


def test_number_from_source_passes():
    result = check_facts("标题", "泡温泉每人 45🔪,很值", brief())
    assert result["passed"] is True


def test_invented_price_is_flagged():
    result = check_facts("标题", "泡温泉每人 55🔪", brief())
    assert result["passed"] is False
    assert texts(result, "unsupported_number") == ["55🔪"]


def test_vague_field_cannot_carry_a_number():
    b = brief(价格=("", "vague"))
    b["source_text"] = "Secret Spot Hot Tubs 森林私汤,价格适中"
    result = check_facts("标题", "价格大约 30刀", b)
    assert texts(result, "unsupported_number") == ["30刀"]


def test_omitted_field_cannot_carry_a_number():
    b = brief(价格=("", "omitted"))
    b["source_text"] = "Secret Spot Hot Tubs 森林私汤"
    result = check_facts("标题", "人均 60元", b)
    assert texts(result, "unsupported_number") == ["60元"]


def test_provided_field_value_is_allowed():
    b = brief(价格=("每人99刀", "provided"))
    b["source_text"] = ""
    result = check_facts("标题", "每人 99刀", b)
    assert result["passed"] is True
    assert result["needs_verification"] == []


def test_searched_number_is_allowed_but_needs_verification():
    b = brief(价格=("约 120刀", "searched"))
    b["source_text"] = ""
    result = check_facts("标题", "价格约 120刀", b)
    assert result["passed"] is True
    assert len(result["needs_verification"]) == 1
    assert result["needs_verification"][0]["fields"] == ["价格"]


def test_number_in_both_source_and_searched_is_trusted():
    b = brief(价格=("45刀", "searched"))
    result = check_facts("标题", "每人 45刀", b)
    assert result["needs_verification"] == []


def test_range_unit_applies_to_both_ends():
    ok = check_facts("标题", "海运 30-40天", brief())
    assert ok["passed"] is True
    bad = check_facts("标题", "海运 30-50天", brief())
    assert texts(bad, "unsupported_number") == ["30-50天"]


def test_time_formats_are_normalised():
    result = check_facts("标题", "8:30 出发", brief())
    assert result["passed"] is True
    result = check_facts("标题", "9:15 出发", brief())
    assert texts(result, "unsupported_number") == ["9:15"]


def test_ordinal_day_is_ignored_but_total_days_is_checked():
    assert check_facts("标题", "第3天去泡温泉", brief())["passed"] is True
    result = check_facts("标题", "一共玩了3天", brief())
    assert texts(result, "unsupported_number") == ["3天"]


def test_small_bare_integers_are_ignored():
    result = check_facts("标题", "Day 2 的第3站,分3点说明\n1. 先看路线", brief())
    assert result["passed"] is True


def test_decimal_and_comma_numbers_are_normalised():
    b = brief()
    b["source_text"] = "总共 1,000 次,单价 7.50刀"
    result = check_facts("标题", "共 1000次,每个 7.5刀", b)
    assert result["passed"] is True


def test_supported_latin_name_passes_ignoring_case_and_accent():
    result = check_facts("标题", "午餐在 the cabbage tree cafe 吃的", brief())
    assert result["passed"] is True
    result = check_facts("标题", "午餐在 The Cabbage Tree Cafe", brief())
    assert result["passed"] is True


def test_invented_latin_name_is_flagged():
    result = check_facts("标题", "晚餐去了 Blue Door Bistro", brief())
    assert texts(result, "unsupported_name") == ["Blue Door Bistro"]


def test_ignore_words_are_not_names():
    result = check_facts("标题", "Tips: 提前预约", brief())
    assert result["passed"] is True


def test_empty_brief_flags_checked_numbers():
    result = check_facts("标题", "每人 45刀", {})
    assert texts(result, "unsupported_number") == ["45刀"]


def test_coerce_brief_accepts_fenced_json():
    value = '```json\n{"source_text": "45刀"}\n```'
    assert coerce_brief(value) == {"source_text": "45刀"}
    assert coerce_brief("not json") == {}
    assert coerce_brief(None) == {}


def test_extract_helpers():
    nums = extract_numbers("NZD 250–300 / 人,23kg,第3天")
    checked = [n["value"] for n in nums if n["checked"]]
    assert "250" in checked and "300" in checked and "23" in checked
    assert "3" not in checked
    assert extract_latin_names("在 Cambridge Farmers’ Market 买蜂蜜") == [
        "Cambridge Farmers’ Market"
    ]


def test_invented_relative_time_is_flagged():
    brief = {"source_text": "最后他们给我寄了文化衫和巧克力", "fields": {}}
    result = check_facts("标题", "前几天我收到了他们寄来的文化衫", brief)
    assert [v["rule"] for v in result["violations"]] == ["unsupported_time"]
    assert "前几天" in result["violations"][0]["message"]


def test_relative_time_is_fine_when_the_material_says_it():
    brief = {"source_text": "前几天收到了文化衫", "fields": {}}
    assert check_facts("标题", "前几天我收到了文化衫", brief)["passed"] is True
