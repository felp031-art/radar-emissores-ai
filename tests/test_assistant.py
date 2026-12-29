import asyncio
from types import SimpleNamespace as NS

import pytest

from assistant import agent, tools
from assistant.grounding import figures, unsupported
from evals.run import CASES, score

ITAU = "1000080099"


class ScriptedClient:
    """Plays fixed model turns, so the loop is tested without a key or a network."""

    def __init__(self, *turns):
        self.turns, self.requests = list(turns), []
        self.messages = self

    def create(self, **request):
        self.requests.append({**request, "messages": list(request["messages"])})
        blocks = self.turns.pop(0)
        return NS(content=blocks, usage=NS(input_tokens=100, output_tokens=20))


def call(tool, **arguments):
    return NS(type="tool_use", id=f"id-{tool}", name=tool, input=arguments)


def say(text):
    return NS(type="text", text=text)


BASEL = call("get_indicator", code=ITAU, indicator="basileia", date="latest")


def test_search_ignores_accents_and_finds_the_largest_first():
    assert tools.search_institutions("Itaú")["institutions"][0]["code"] == ITAU


def test_indicator_carries_date_and_source():
    result = tools.get_indicator(ITAU, "basileia", "202606")
    assert round(result["value"], 2) == 15.35
    assert result["reference_date"] == "jun/2026"
    assert "bcb.gov.br" in result["source"]


@pytest.mark.parametrize(
    "arguments",
    [
        {"code": "nope", "indicator": "basileia", "date": "latest"},
        {"code": ITAU, "indicator": "rating", "date": "latest"},
        {"code": ITAU, "indicator": "basileia", "date": "201012"},
        {"code": ITAU, "indicator": "basileia", "date": "1; DROP TABLE meta"},
    ],
)
def test_bad_arguments_become_a_message_the_model_can_use(arguments):
    with pytest.raises(tools.ToolError):
        tools.run("get_indicator", arguments)


def test_list_respects_segment_order_and_limit():
    result = tools.list_by_indicator("ativo", "S2", "highest", 3, "latest")
    values = [row["value"] for row in result["rows"]]
    assert len(values) == 3 and values == sorted(values, reverse=True)
    assert {row["segment"] for row in result["rows"]} == {"S2"}


def test_methodology_search_finds_the_right_passage():
    assert tools.search_methodology("como é calculado o índice de basileia?")["passages"][0]["title"] == "Índice de Basileia"
    assert tools.search_methodology("percentil é uma nota?")["passages"][0]["title"] == "Percentil"


@pytest.mark.parametrize(
    "text, value",
    [
        ("15,35%", 15.35),
        ("R$ 2,85 trilhões", 2.85e12),
        ("R$ 12.519.813.839,08", 12519813839.08),
        ("$1,234.5 million", 1234.5e6),
        ("-3,2%", -3.2),
    ],
)
def test_reads_brazilian_and_english_figures(text, value):
    assert figures(text)[0][1] == pytest.approx(value)


def test_dates_and_segments_are_not_figures():
    assert figures("Em jun/2026, no S1, entre 6 instituições (202606)") == []


def test_grounding_accepts_rounding_and_refuses_invention():
    results = [{"value": 15.3516}]
    assert unsupported("15,35% ou 15,4%", results) == []
    assert unsupported("15,5%", results) == ["15,5%"]


def test_loop_runs_the_tool_and_returns_a_grounded_answer():
    client = ScriptedClient([call("search_institutions", name="itau")], [BASEL], [say("15,35% em jun/2026 (IF.data).")])
    answer = agent.ask("Basileia do Itaú?", client=client)
    assert answer.grounded and answer.text.startswith("15,35%")
    assert [t["name"] for t in answer.tools] == ["search_institutions", "get_indicator"]
    assert answer.input_tokens == 300


def test_invented_figure_is_sent_back_once_and_then_fixed():
    client = ScriptedClient([BASEL], [say("É 18,9%.")], [say("É 15,35% em jun/2026.")])
    answer = agent.ask("Basileia do Itaú?", client=client)
    assert answer.grounded and "15,35%" in answer.text
    assert "18,9%" in client.requests[2]["messages"][-1]["content"]


def test_invented_figure_never_reaches_the_user():
    client = ScriptedClient([BASEL], [say("É 18,9%.")], [say("É 19%.")])
    answer = agent.ask("Basileia do Itaú?", client=client)
    assert not answer.grounded and answer.text == agent.SAFE_ANSWER


def test_tool_error_goes_back_to_the_model():
    client = ScriptedClient(
        [call("get_indicator", code=ITAU, indicator="basileia", date="201012")], [say("Não há dados de 2010.")]
    )
    answer = agent.ask("Basileia do Itaú em 2010?", client=client)
    reply = client.requests[1]["messages"][-1]["content"][0]
    assert reply["is_error"] and "Available reference dates" in reply["content"]
    assert answer.tools[0]["error"]


def test_loop_stops_at_the_step_limit():
    client = ScriptedClient(*[[BASEL] for _ in range(agent.MAX_STEPS)])
    answer = agent.ask("?", client=client)
    assert answer.steps == agent.MAX_STEPS and answer.text == agent.SAFE_ANSWER


def test_eval_cases_read_their_expected_value_from_the_base():
    ids = [case["id"] for case in CASES]
    assert len(ids) == len(set(ids))
    case = next(c for c in CASES if c["id"] == "basel-itau")
    good = agent.Answer(text="15,35%", tools=[{"name": "get_indicator", "input": {}, "error": False}])
    assert score(case, good) == []
    assert score(case, agent.Answer(text="16%", tools=[])) != []
    for item in CASES:
        if "expect" in item:
            assert tools.run(item["expect"]["call"], item["expect"]["args"])[item["expect"]["field"]] is not None


def test_mcp_server_exposes_the_same_tools():
    from assistant.mcp_server import server

    listed = asyncio.run(server.list_tools())
    names = {t.name for t in getattr(listed, "tools", listed)}
    assert names == set(tools.FUNCTIONS)
    asyncio.run(server.call_tool("search_institutions", {"name": "itau"}))
