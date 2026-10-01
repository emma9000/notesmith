from types import SimpleNamespace

from notesmith.tools.review import (
    RERUN_PHRASE,
    build_final_output,
    build_user_message,
    coerce_note,
    exit_loop,
    run_checks,
)

BRIEF = {
    "source_text": "Secret Spot Hot Tubs 每人 45刀,森林私汤",
    "fields": {},
}
GOOD = {"title": "罗托鲁瓦森林私汤", "body": "每人 45刀,傍晚最美", "hashtags": ["温泉"]}


def fake_context(state):
    return SimpleNamespace(state=state, actions=SimpleNamespace(escalate=None))


def test_run_checks_passes_a_good_note():
    report = run_checks(coerce_note(GOOD), BRIEF)
    assert report["passed"] is True


def test_run_checks_fails_on_length_and_fact_together():
    note = coerce_note({"title": "字" * 23, "body": "每人 99刀", "hashtags": []})
    report = run_checks(note, BRIEF)
    assert report["passed"] is False
    assert len(report["format"]["violations"]) == 1
    assert len(report["facts"]["violations"]) == 1


def test_coerce_note_handles_fenced_json_and_string_hashtags():
    raw = '```json\n{"title": "T", "body": "B", "hashtags": "#咖啡 #新西兰"}\n```'
    note = coerce_note(raw)
    assert note == {"title": "T", "body": "B", "hashtags": ["咖啡", "新西兰"]}


def test_coerce_note_handles_garbage():
    note = coerce_note("not json at all")
    assert note == {"title": "", "body": "", "hashtags": []}


def test_exit_loop_approves_and_escalates_when_note_passes():
    ctx = fake_context({"note": GOOD, "brief": BRIEF})
    result = exit_loop(ctx)
    assert result["status"] == "approved"
    assert ctx.actions.escalate is True
    assert ctx.state["check_report"]["passed"] is True


def test_exit_loop_rejects_and_keeps_looping_when_note_fails():
    bad = dict(GOOD, body="每人 99刀")
    ctx = fake_context({"note": bad, "brief": BRIEF})
    result = exit_loop(ctx)
    assert result["status"] == "rejected"
    assert ctx.actions.escalate is None
    assert "99刀" in result["message"]


def test_exit_loop_does_not_trust_missing_note():
    ctx = fake_context({"brief": BRIEF})
    result = exit_loop(ctx)
    assert result["status"] == "rejected"
    assert ctx.actions.escalate is None


def test_failure_message_gives_concrete_numbers_and_rerun_option():
    note = coerce_note({"title": "字" * 23, "body": "字" * 995, "hashtags": ["咖啡", "新西兰"]})
    report = run_checks(note, BRIEF)
    message = build_user_message(report, exhausted=True)
    assert "标题 23 字,超出 3 字" in message
    assert "超出 3 字(上限 1000)" in message
    assert f"「{RERUN_PHRASE}」" in message
    assert "已用完修改轮数" in message


def test_passing_message_lists_verification_and_warnings():
    brief = {
        "source_text": "",
        "fields": {"价格": {"value": "约 120刀", "status": "searched"}},
    }
    note = coerce_note({"title": "标题", "body": "价格约 120刀,加我微信", "hashtags": []})
    report = run_checks(note, brief)
    message = build_user_message(report, exhausted=False)
    assert message.startswith("已通过")
    assert "发布前请核实" in message
    assert "「微信」" in message


def test_final_output_reports_unresolved_issues_only_when_failing():
    note = coerce_note({"title": "字" * 21, "body": "正文", "hashtags": []})
    out = build_final_output(note, run_checks(note, BRIEF), exhausted=True)
    assert len(out["unresolved_issues"]) == 1
    assert out["note"] is note
    ok = build_final_output(coerce_note(GOOD), run_checks(coerce_note(GOOD), BRIEF), False)
    assert ok["unresolved_issues"] == []


def test_warnings_are_grouped_by_category_with_a_label():
    note = coerce_note({"title": "标题", "body": "我负责DEFI模块,这是最好的经历", "hashtags": []})
    message = build_user_message(run_checks(note, BRIEF), exhausted=False)
    assert "- 加密货币或金融相关" in message and "「DEFI」" in message
    assert "- 绝对化用语:「最好」" in message
