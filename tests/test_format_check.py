from notesmith.tools.format_check import (
    check_note,
    count_chars,
    format_check,
    load_rules,
    render_hashtags,
)


def rule_names(result):
    return [v["rule"] for v in result["violations"]]


def test_title_at_limit_passes():
    result = format_check("一" * 20, "正文", [])
    assert result["passed"] is True
    assert result["metrics"]["title_chars"] == 20


def test_title_over_limit_reports_exact_overage():
    result = format_check("一" * 23, "正文", [])
    assert result["passed"] is False
    assert rule_names(result) == ["title_too_long"]
    assert result["violations"][0]["over_by"] == 3


def test_emoji_variation_selector_is_not_counted():
    # "☕️" is U+2615 + U+FE0F, which should count as one character
    assert count_chars("☕️") == 1


def test_hashtags_count_toward_total_length():
    tags = ["咖啡", "新西兰"]  # renders to "#咖啡 #新西兰" = 3 + 1 + 4 = 8 chars
    assert count_chars(render_hashtags(tags)) == 8
    # body 995 + 8 = 1003, over by 3
    result = format_check("标题", "字" * 995, tags)
    assert result["passed"] is False
    assert rule_names(result) == ["total_too_long"]
    assert result["violations"][0]["over_by"] == 3


def test_total_exactly_at_limit_passes():
    # 992 + 8 = 1000
    result = format_check("标题", "字" * 992, ["咖啡", "新西兰"])
    assert result["passed"] is True


def test_no_hashtag_count_limit():
    tags = [f"t{i}" for i in range(40)]
    result = format_check("标题", "正文", tags)
    assert result["passed"] is True
    assert result["metrics"]["hashtag_count"] == 40


def test_leading_hash_in_tag_is_tolerated():
    assert render_hashtags(["#咖啡", "新西兰"]) == "#咖啡 #新西兰"


def test_empty_title_and_body_are_violations():
    result = format_check("", "   ", [])
    assert result["passed"] is False
    assert set(rule_names(result)) == {"title_empty", "body_empty"}


def test_soft_words_warn_but_do_not_fail():
    result = format_check("标题", "想要的话我发链接给你", [])
    assert result["passed"] is True
    categories = {w["category"] for w in result["warnings"]}
    assert "off_platform" in categories


def test_single_char_zui_does_not_false_positive():
    result = format_check("标题", "最后给大家一个小建议,最惊艳的是这个", [])
    assert result["warnings"] == []


def test_absolute_phrase_is_flagged():
    result = format_check("标题", "这是最好的选择", [])
    assert [w["match"] for w in result["warnings"]] == ["最好"]


def test_comment_for_link_sentence_hits_both_lists():
    # Real sentence from one of the user's notes
    result = format_check("标题", "感兴趣的评论区告诉我,我把链接发给你", [])
    categories = {w["category"] for w in result["warnings"]}
    assert {"off_platform", "engagement"} <= categories
    assert result["passed"] is True


def test_default_config_matches_verified_values():
    rules = load_rules()
    assert rules["title"]["max_chars"] == 20
    assert rules["total"]["max_chars"] == 1000
    assert rules["hashtags"]["max_count"] is None


def test_rules_are_config_driven():
    rules = load_rules()
    rules["title"]["max_chars"] = 5
    result = check_note("一二三四五六", "正文", [], rules=rules)
    assert rule_names(result) == ["title_too_long"]
    assert result["violations"][0]["over_by"] == 1


def test_crypto_finance_words_warn_but_plain_blockchain_does_not():
    flagged = format_check("标题", "我负责DEFI模块,做区块链金融方向", [])
    assert flagged["passed"] is True
    assert {w["category"] for w in flagged["warnings"]} == {"crypto_finance"}
    assert {w["match"] for w in flagged["warnings"]} == {"DEFI", "区块链金融"}
    assert format_check("标题", "公司做区块链教育,我写智能合约", [])["warnings"] == []
