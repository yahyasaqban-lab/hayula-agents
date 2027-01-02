import threading

from hayula.agent import Agent, PlanAgent, parse_plan
from hayula.memory import MemoryStore
from hayula.providers import ModelResponse, ProviderError
from hayula.trace import Tracer, read_events, summarize
from tests.conftest import FakeProvider, call, final, tool_turn


def _agent(cfg, script, **kw):
    p = FakeProvider(script)
    return Agent(cfg, provider=p, tracer=Tracer(), **kw), p


def test_tool_loop_completes_and_traces(cfg, isolated_home):
    agent, p = _agent(cfg, [
        tool_turn(call("write_file", {"path": "report.md", "content": "# BTC"}), text="Writing the report."),
        final("Report saved to report.md"),
    ])
    res = agent.run("make a report")
    assert res.ok and res.result == "Report saved to report.md" and res.steps == 2
    assert (isolated_home["ws"] / "report.md").read_text() == "# BTC"
    # the model saw its own tool call and the result
    second = p.calls[1]["messages"]
    assert second[1]["role"] == "assistant" and second[2]["role"] == "tool_results"
    assert second[2]["results"][0]["is_error"] is False
    types = [e["type"] for e in read_events(agent.tracer.path)]
    assert types[0] == "run_start" and types[-1] == "run_end"
    assert {"tool_call", "tool_result", "model_response"} <= set(types)
    assert summarize(agent.tracer.path)["status"] == "completed"


def test_parentheses_in_arguments_survive(cfg, isolated_home):
    code = "def f(x):\n    return (x * (x + 1)) // 2\nprint(f(10))"
    agent, _ = _agent(cfg, [tool_turn(call("write_file", {"path": "f.py", "content": code})), final()])
    agent.run("write f")
    assert (isolated_home["ws"] / "f.py").read_text() == code


def test_unknown_tool_and_bad_json_reported_to_model(cfg):
    agent, p = _agent(cfg, [tool_turn(call("nope", {}, id="a"), call("list_dir", {"_invalid_json": "{"}, id="b")), final()])
    agent.run("x")
    results = p.calls[1]["messages"][-1]["results"]
    assert all(r["is_error"] for r in results)
    assert "Unknown tool" in results[0]["content"] and "not valid JSON" in results[1]["content"]


def test_word_done_in_text_does_not_end_run(cfg):
    agent, _ = _agent(cfg, [tool_turn(call("list_dir", {}), text="Once DONE listing I will write."), final("finished")])
    res = agent.run("x")
    assert res.result == "finished" and res.steps == 2


def test_max_tokens_with_tool_calls_does_not_execute(cfg, isolated_home):
    agent, p = _agent(cfg, [
        ModelResponse("", [call("write_file", {"path": "half.txt", "content": "trunc"})], "max_tokens"),
        final(),
    ])
    agent.run("x")
    assert not (isolated_home["ws"] / "half.txt").exists()
    assert "output limit" in p.calls[1]["messages"][-1]["results"][0]["content"]


def test_refusal_stops(cfg):
    agent, _ = _agent(cfg, [ModelResponse("", [], "refusal", detail="cyber")])
    res = agent.run("x")
    assert res.status == "refused" and "cyber" in res.result


def test_provider_error_ends_with_error_status(cfg):
    agent, _ = _agent(cfg, [ProviderError("rate limited for good")])
    res = agent.run("x")
    assert res.status == "error" and "rate limited" in res.result
    assert summarize(agent.tracer.path)["status"] == "error"


def test_max_iterations(cfg):
    cfg["execution"]["max_iterations"] = 3
    agent, _ = _agent(cfg, [tool_turn(call("list_dir", {}, id=f"c{i}")) for i in range(10)])
    res = agent.run("loop forever")
    assert res.status == "max_iterations" and res.steps == 3


def test_cancel(cfg):
    ev = threading.Event()
    ev.set()
    agent, _ = _agent(cfg, [final()], cancel=ev)
    assert agent.run("x").status == "cancelled"


def test_compaction_starts_fresh_conversation(cfg):
    cfg["execution"]["compact_at_chars"] = 200
    big = "x" * 500
    agent, p = _agent(cfg, [
        tool_turn(call("write_file", {"path": "big.txt", "content": big})),
        ModelResponse("SUMMARY: wrote big.txt"),  # the compaction call
        final("ok"),
    ])
    res = agent.run("task")
    assert res.ok
    compaction_call, after = p.calls[1], p.calls[2]
    assert compaction_call["tools"] == []
    assert len(after["messages"]) == 1 and after["messages"][0]["role"] == "user"
    assert "SUMMARY: wrote big.txt" in after["messages"][0]["content"]
    assert any(e["type"] == "compaction" for e in read_events(agent.tracer.path))


def test_language_and_persona_in_system_prompt(cfg):
    cfg["agent"].update(language="ar", system_prompt="أنت محلل بيانات.")
    agent, p = _agent(cfg, [final()])
    agent.run("x")
    system = p.calls[0]["system"]
    assert "أنت محلل بيانات." in system and "Arabic" in system and "وكيل" in system
    assert "fake/fake-1" in system and "product-self-knowledge" in system

    cfg["agent"].update(language="en", system_prompt="")
    agent_en, p_en = _agent(cfg, [final()])
    agent_en.run("x")
    sys_en = p_en.calls[0]["system"]
    assert "fake/fake-1" in sys_en and "product-self-knowledge" in sys_en


def test_memory_recalled_into_prompt(cfg, isolated_home):
    store = MemoryStore(isolated_home["home"] / "m.db")
    store.add("The user prefers reports in Markdown")
    agent, p = _agent(cfg, [final()], memory=store)
    agent.run("write the weekly reports")
    assert "prefers reports in Markdown" in p.calls[0]["system"]
    assert "remember" in p.calls[0]["tools"]


def test_spawn_agents_runs_sub_agents_in_parallel(cfg):
    def sub_script(system, messages, tools):
        return final("sub result for: " + messages[0]["content"])

    main_script = [
        tool_turn(call("spawn_agents", {"tasks": [{"id": "a", "task": "alpha"}, {"id": "b", "task": "beta"}]})),
        final("combined"),
    ]
    main = FakeProvider(main_script)
    subs = []

    def factory(c):
        sp = FakeProvider([sub_script])
        subs.append(sp)
        return sp

    agent = Agent(cfg, provider=main, provider_factory=factory, tracer=Tracer())
    assert "spawn_agents" in [t.name for t in agent.tools]
    res = agent.run("research two things")
    assert res.ok and len(subs) == 2
    result_text = main.calls[1]["messages"][-1]["results"][0]["content"]
    assert "sub result for: alpha" in result_text and "sub result for: beta" in result_text
    # sub-agents cannot spawn further
    assert all("spawn_agents" not in s.calls[0]["tools"] for s in subs)
    agents = {e["agent"] for e in read_events(agent.tracer.path)}
    assert {"main", "a", "b"} <= agents


def test_parse_plan_variants():
    fenced = '```json\n{"plan": [{"id": "1", "description": "a"}, {"id": "2", "description": "b"}]}\n```'
    assert [s["task"] for s in parse_plan(fenced)] == ["a", "b"]
    assert parse_plan("no json here") == []
    assert parse_plan('{"plan": [{"id": "x"}]}') == []


def test_plan_agent(cfg):
    plan = ModelResponse('{"plan": [{"id": "t1", "description": "do A"}, {"id": "t2", "description": "do B"}]}')
    main = FakeProvider([plan, final("final deliverable")])

    def factory(c):
        return FakeProvider([lambda s, m, t: final("part done")])

    agent = PlanAgent(cfg, provider=main, provider_factory=factory, tracer=Tracer())
    res = agent.run("big task")
    assert res.ok and res.result == "final deliverable"
    assert "part done" in main.calls[1]["messages"][0]["content"]
    s = summarize(agent.tracer.path)
    assert s["task"] == "big task" and s["status"] == "completed"


def test_keep_history_continues_conversation(cfg):
    agent, p = _agent(cfg, [final("Paris"), final("About 2.1 million")])
    agent.run("capital of France?")
    agent.run("its population?", keep_history=True)
    msgs = p.calls[1]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[0]["content"] == "capital of France?" and msgs[2]["content"] == "its population?"


def test_keep_history_after_tool_results_appends(cfg):
    cfg["execution"]["max_iterations"] = 1
    agent, p = _agent(cfg, [tool_turn(call("list_dir", {"path": "."})), final("ok")])
    assert agent.run("first").status == "max_iterations"
    agent.run("second", keep_history=True)
    roles = [m["role"] for m in p.calls[-1]["messages"]]
    assert roles == ["user", "assistant", "tool_results", "user"]


def test_keep_history_after_dangling_tool_call_compacts(cfg):
    agent, p = _agent(cfg, [final("summary of earlier work"), final("ok")])
    agent.messages = [{"role": "user", "content": "first"},
                      {"role": "assistant", "text": "", "tool_calls": [call("list_dir", {"path": "."})]}]
    agent.run("second", keep_history=True)
    msgs = p.calls[-1]["messages"]
    assert len(msgs) == 1 and msgs[0]["role"] == "user"
    assert "second" in msgs[0]["content"] and "summary of earlier work" in msgs[0]["content"]


def test_fresh_run_resets_history(cfg):
    agent, p = _agent(cfg, [final("a"), final("b")])
    agent.run("one")
    agent.run("two")
    assert len(p.calls[1]["messages"]) == 1


def test_restricted_tools_mean_no_memory_and_no_sub_agents(cfg, isolated_home):
    store = MemoryStore(isolated_home["home"] / "m.db")
    store.add("owner's private note")
    cfg["tools"]["enabled"] = ["search", "filesystem", "code"]
    agent, p = _agent(cfg, [final()], memory=store)
    agent.run("what did the owner note?")
    names = set(p.calls[0]["tools"])
    assert not names & {"remember", "recall", "spawn_agents"}
    assert "owner's private note" not in p.calls[0]["system"]  # no auto-recall either
