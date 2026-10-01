import asyncio
import re

from tests.fakes import call, function_responses, j, run_turns, texts

SOURCE_MSG = (
    "写一篇探店笔记。店名 Secret Spot Hot Tubs,在 Rotorua,森林私汤两人木桶,"
    "每人 45刀,傍晚泡最美。"
)

PLACEHOLDER = re.compile(
    r"\{(brief_text|source_text|pillars|voice_samples|note|critique|user_feedback|research_request|length_hint)\}"
)

GOOD_NOTE = {"title": "森林私汤泡一次", "body": "每人45刀,傍晚泡最美,记得提前预约。", "hashtags": ["温泉", "新西兰"]}


def intake_result(price=("provided", "45刀/人"), optional_status="vague", **overrides):
    fields = [
        {"name": "店名", "value": "Secret Spot Hot Tubs", "status": "provided"},
        {"name": "地点", "value": "Rotorua", "status": "provided"},
        {"name": "菜品或体验", "value": "森林私汤两人木桶", "status": "provided"},
        {"name": "价格", "value": price[1], "status": price[0]},
        {"name": "营业时间", "value": "", "status": optional_status},
        {"name": "交通", "value": "", "status": optional_status},
        {"name": "缺点", "value": "", "status": optional_status},
    ]
    data = {"note_type": "探店", "topic": "Rotorua 森林私汤", "fields": fields}
    data.update(overrides)
    return data


def make_handler(
    intake=None,
    critic_approves=True,
    loop_note=None,
    revision_note=None,
    copy_text="每人45刀,傍晚泡最美,记得提前预约。",
    research=None,
):
    intake_queue = list(intake) if isinstance(intake, list) else None

    def handler(name, req):
        if name == "IntakeAgent":
            data = intake_queue.pop(0) if intake_queue and len(intake_queue) > 1 else (
                intake_queue[0] if intake_queue else intake
            )
            return j(data)
        if name == "ResearchAgent":
            return j(research or {})
        if name == "StrategistAgent":
            return "切入角度:傍晚泡森林私汤\n钩子:下班后直接去泡\n要点:预约、价格、时间\n4. 舍弃:\n- 次要的路线背景\n- 重复的感受"
        if name == "CopyAgent":
            return copy_text
        if name == "MetaAgent":
            return j({"titles": ["森林私汤泡一次真的值", "这是一个明显超过二十个字的标题候选写法一二三", "傍晚泡私汤"],
                      "hashtags": ["温泉", "新西兰"], "cover_text": "傍晚私汤"})
        if name == "CriticAgent":
            if not critic_approves:
                return "问题:标题过长,请缩短。"
            n = len(function_responses(req))
            if n == 0:
                return call("format_check", title="t", body="b", hashtags=[])
            if n == 1:
                return call("fact_check", title="t", body="b")
            if n == 2:
                return call("exit_loop")
            return "审稿通过。"
        if name == "LoopReviserAgent":
            return j(loop_note or GOOD_NOTE)
        if name == "RevisionReviserAgent":
            return j(revision_note or GOOD_NOTE)
        raise AssertionError(f"unexpected agent {name}")

    return handler


def names(log):
    return [n for n, _ in log]


def run(handler, messages):
    return asyncio.run(run_turns(handler, messages))


def test_incomplete_brief_asks_and_stops():
    fields = [{"name": "店名", "value": "Secret Spot Hot Tubs", "status": "provided"}]
    handler = make_handler(intake={"note_type": "探店", "topic": "泡温泉", "fields": fields})
    events, state, log = run(handler, ["写一篇泡温泉的探店笔记"])
    message = "\n".join(texts(events[0]))
    assert "必须有的" in message and "地点" in message and "菜品或体验" in message
    assert names(log) == ["IntakeAgent"]
    assert "pillars" not in state and "final_note" not in state


def test_happy_path_runs_every_stage_and_exits_loop_early():
    events, state, log = run(make_handler(intake=intake_result()), [SOURCE_MSG])
    ran = names(log)
    assert ran[0] == "IntakeAgent" and ran[1] == "StrategistAgent"
    assert {"CopyAgent", "MetaAgent"} <= set(ran)
    assert "LoopReviserAgent" not in ran  # critic approved, loop ended before the reviser
    final = state["final_note"]
    assert final["unresolved_issues"] == []
    assert final["note"]["title"] == "森林私汤泡一次真的值"  # picked the candidate that fits
    assert final["cover_text"] == "傍晚私汤"
    message = texts(events[0])[-1]
    assert "【标题】森林私汤泡一次真的值" in message and "已通过" in message
    assert state["check_report"]["passed"] is True


def test_prompts_get_state_injected_before_each_call():
    _, _, log = run(make_handler(intake=intake_result()), [SOURCE_MSG])
    for name, system in log:
        assert not PLACEHOLDER.search(system), f"{name} still has an unfilled placeholder"
    strategist = dict(log)["StrategistAgent"]
    assert "价格:45刀/人 [用户提供]" in strategist
    assert "营业时间:(无) [模糊带过,不写具体数字]" in strategist


def test_undecided_optional_fields_are_asked_once_then_default_to_vague():
    handler = make_handler(intake=intake_result(optional_status="missing"))
    events, state, log = run(handler, [SOURCE_MSG, "你看着办"])
    assert "你没提" in "\n".join(texts(events[0]))
    assert "StrategistAgent" not in [n for n, _ in log][:1]
    assert state["asked_optional"] is True
    assert state["brief"]["fields"]["营业时间"]["status"] == "vague"
    assert "final_note" in state  # second message proceeded


def test_required_fields_still_block_after_optional_was_asked():
    fields = [{"name": "店名", "value": "X", "status": "provided"}]
    handler = make_handler(intake={"note_type": "探店", "topic": "t", "fields": fields})
    events, state, _ = run(handler, ["第一条", "第二条"])
    second = "\n".join(texts(events[1]))
    assert "必须有的" in second
    assert "你没有提到" not in second  # optional fields are not asked twice


def test_search_requested_field_is_filled_and_flagged_for_verification():
    handler = make_handler(
        intake=intake_result(price=("search_requested", "")),
        research={"价格": "约 120刀(来源 example.com)"},
        copy_text="大概 120刀一位,具体以官网为准。",
    )
    events, state, log = run(handler, ["写探店,价格帮我检索"])
    assert "ResearchAgent" in names(log)
    assert state["brief"]["fields"]["价格"]["status"] == "searched"
    message = texts(events[0])[-1]
    assert "发布前请核实" in message and "已通过" in message


def test_failed_search_falls_back_to_vague():
    handler = make_handler(intake=intake_result(price=("search_requested", "")), research={"价格": ""})
    _, state, _ = run(handler, ["写探店,价格帮我检索"])
    assert state["brief"]["fields"]["价格"]["status"] == "vague"


def test_invented_number_is_caught_and_loop_reports_unresolved_issues():
    bad_note = {"title": "字" * 25, "body": "每人99刀", "hashtags": []}
    handler = make_handler(
        intake=intake_result(), critic_approves=False, loop_note=bad_note
    )
    events, state, log = run(handler, [SOURCE_MSG])
    ran = names(log)
    assert ran.count("CriticAgent") == 3 and ran.count("LoopReviserAgent") == 3
    final = state["final_note"]
    assert len(final["unresolved_issues"]) == 2
    message = texts(events[0])[-1]
    assert "已用完修改轮数" in message
    assert "标题 25 字,超出 5 字" in message
    assert "99刀" in message
    assert "再跑一轮" in message


def test_rerun_after_exhaustion_goes_through_revision_path():
    bad_note = {"title": "字" * 25, "body": "每人99刀", "hashtags": []}
    handler = make_handler(
        intake=intake_result(), critic_approves=False, loop_note=bad_note
    )
    # first turn exhausts; for the second turn we need the critic to approve
    state_box = {"turn": 0}
    base = handler

    def switching(name, req):
        if name == "CriticAgent" and state_box["turn"] == 1:
            return make_handler(intake=intake_result())(name, req)
        return base(name, req)

    async def two_turns():
        from tests import fakes
        llm = fakes.ScriptedLlm(handler=switching, log=[])
        from google.adk.runners import InMemoryRunner
        from google.genai import types
        from notesmith.agent import build_root_agent

        runner = InMemoryRunner(agent=build_root_agent(llm), app_name="t")
        session = await runner.session_service.create_session(app_name="t", user_id="u")
        outputs = []
        for turn, text in enumerate([SOURCE_MSG, "再跑一轮"]):
            state_box["turn"] = turn
            msg = types.Content(role="user", parts=[types.Part(text=text)])
            evs = [e async for e in runner.run_async(user_id="u", session_id=session.id, new_message=msg)]
            outputs.append(evs)
        final = await runner.session_service.get_session(app_name="t", user_id="u", session_id=session.id)
        return outputs, final.state, llm.log

    events, state, log = asyncio.run(two_turns())
    assert names(log).count("IntakeAgent") == 1  # no second intake on the revision turn
    assert "RevisionReviserAgent" in names(log)
    assert state["final_note"]["unresolved_issues"] == []
    assert "已通过" in texts(events[1])[-1]
    revision_prompt = dict(log)["RevisionReviserAgent"]
    assert "标题 25 字,超出 5 字" in revision_prompt  # previous issues were handed to the reviser
    assert "再跑一轮" in revision_prompt  # and so was the user's message


def test_revision_turn_applies_feedback_without_repeating_intake():
    revised = {"title": "更口语的标题", "body": "每人45刀,傍晚去最舒服。", "hashtags": ["温泉"]}
    handler = make_handler(intake=intake_result(), revision_note=revised)
    events, state, log = run(handler, [SOURCE_MSG, "再口语一点"])
    assert names(log).count("IntakeAgent") == 1
    assert names(log).count("StrategistAgent") == 1
    assert "RevisionReviserAgent" in names(log)
    assert state["final_note"]["note"]["title"] == "更口语的标题"
    assert "再口语一点" in dict(log)["RevisionReviserAgent"]
    assert "【标题】更口语的标题" in texts(events[1])[-1]


def test_user_question_is_answered_and_open_fields_are_asked_again():
    first = intake_result(optional_status="missing")
    second = intake_result(optional_status="missing", reply_to_user="营业时间就是几点开到几点。")
    third = intake_result()
    handler = make_handler(intake=[first, second, third])
    events, state, log = run(handler, [SOURCE_MSG, "营业时间你想要什么信息?", "你看着办"])
    answer = "\n".join(texts(events[1]))
    assert "营业时间就是几点开到几点。" in answer and "还剩下面这几项" in answer
    assert names(log).count("StrategistAgent") == 1  # only after the third message
    assert state["clarify_rounds"] == 1
    assert "final_note" in state  # the third message went through
    assert "【回复你的问题】" not in texts(events[2])[-1]


def test_answering_stops_after_two_rounds_and_reply_reaches_the_final_message():
    always = intake_result(optional_status="missing", reply_to_user="数据指的是时长、次数这类数字。")
    events, state, _ = run(make_handler(intake=always), [SOURCE_MSG, "什么数据?", "还是不懂", "好吧"])
    assert state["clarify_rounds"] == 2
    assert "final_note" in state
    assert "【回复你的问题】数据指的是时长、次数这类数字。" in texts(events[2])[-1]
    assert state["pending_reply"] == ""


def test_side_request_is_answered_in_the_final_message_and_not_repeated_on_revision():
    handler = make_handler(intake=intake_result(reply_to_user="合规这块我只能给敏感词提示。"))
    events, state, _ = run(handler, [SOURCE_MSG, "再口语一点"])
    assert "【回复你的问题】合规这块我只能给敏感词提示。" in texts(events[0])[-1]
    assert "【回复你的问题】" not in texts(events[1])[-1]


def test_missing_style_samples_are_reported(monkeypatch):
    from notesmith.voice import EMPTY_TEXT

    monkeypatch.setattr("notesmith.orchestrator.load_voice_samples", lambda note_type: EMPTY_TEXT)
    events, _, _ = run(make_handler(intake=intake_result()), [SOURCE_MSG])
    assert "没有找到风格样本" in texts(events[0])[-1]
    monkeypatch.setattr("notesmith.orchestrator.load_voice_samples", lambda note_type: "--- 样本 ---")
    events, _, _ = run(make_handler(intake=intake_result()), [SOURCE_MSG])
    assert "没有找到风格样本" not in texts(events[0])[-1]


def test_target_length_reaches_writer_critic_and_reviser():
    handler = make_handler(intake=intake_result(), critic_approves=False)
    _, state, log = run(handler, [SOURCE_MSG])
    systems = {}
    for name, system in log:
        systems.setdefault(name, system)
    for agent in ("CopyAgent", "CriticAgent", "LoopReviserAgent"):
        assert "350 到 550" in systems[agent], agent  # 探店 range
    assert state["length_hint"] == "350 到 550"


def test_strategist_is_told_to_choose_and_drop():
    _, _, log = run(make_handler(intake=intake_result()), [SOURCE_MSG])
    assert "舍弃" in dict(log)["StrategistAgent"]


def test_first_draft_shows_alternative_titles_and_dropped_content_but_revisions_do_not():
    handler = make_handler(intake=intake_result())
    events, state, _ = run(handler, [SOURCE_MSG, "再口语一点"])
    first = texts(events[0])[-1]
    assert "【备选标题】" in first and "· 傍晚泡私汤" in first
    assert "超过二十个字" not in first  # candidates over the limit are not offered
    assert "【这篇没写进去的内容】" in first and "· 次要的路线背景" in first and "· 重复的感受" in first
    second = texts(events[1])[-1]
    assert "【备选标题】" not in second and "【这篇没写进去的内容】" not in second
