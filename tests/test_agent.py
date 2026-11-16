"""El bucle del agente con un modelo FALSO de respuestas guionizadas.

No necesitan Ollama ni datos reales: comprueban la lógica del agente (herramientas, reintento
por cifras sin respaldo, límite de pasos, fuera de alcance) en milisegundos.
"""

import duckdb
import pytest

from football_analyst.agent import MAX_STEPS, Agent
from football_analyst.db import ReadOnlyDB
from football_analyst.llm import LLMError, Profile, Reply, ToolCall


class FakeLLM:
    def __init__(self, script: list[Reply]):
        self.script = list(script)
        self.seen: list[list[dict]] = []  # mensajes recibidos en cada llamada
        self.profile = Profile(name="fake", base_url="", model="fake-model", context_window=1000)

    def chat(self, messages, tools=None):
        self.seen.append([dict(m) for m in messages])
        if not self.script:
            raise AssertionError("El agente llamó al modelo más veces de las guionizadas")
        return self.script.pop(0)

    def cost_usd(self, i, o):
        return 0.0


def say(text: str) -> Reply:
    return Reply(
        content=text,
        tool_calls=[],
        raw_message={"role": "assistant", "content": text},
        input_tokens=100,
        output_tokens=10,
    )


def call(name: str, **args) -> Reply:
    tc = ToolCall(id=f"c-{name}", name=name, arguments=args)
    raw = {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {"id": tc.id, "type": "function", "function": {"name": name, "arguments": "{}"}}
        ],
    }
    return Reply(content="", tool_calls=[tc], raw_message=raw, input_tokens=100, output_tokens=10)


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "tiny.duckdb"
    with duckdb.connect(str(path)) as con:
        con.execute(
            "CREATE TABLE matches AS SELECT 'La Liga' AS competition, "
            "'2015/2016' AS season, 'Barcelona' AS home_team"
        )
        con.execute("CREATE TABLE goals AS SELECT 'Luis Suárez' AS player, 40 AS goals")
    ro = ReadOnlyDB(path)
    yield ro
    ro.close()


def agent(db, tmp_path, script):
    llm = FakeLLM(script)
    return Agent(llm, db, out_dir=tmp_path / "out"), llm


def test_tool_then_supported_answer(db, tmp_path):
    a, _ = agent(
        db,
        tmp_path,
        [
            call("run_sql", sql="SELECT player, goals FROM goals"),
            say("Luis Suárez marcó 40 goles en La Liga 2015/16."),
        ],
    )
    ans = a.ask("¿Cuántos goles marcó Suárez?")
    assert ans.stopped_reason == "answered"
    assert ans.text.startswith("Luis Suárez marcó 40")
    assert ans.warnings == [] and ans.unsupported_numbers == []
    assert ans.queries[0]["rows"] == [["Luis Suárez", 40]]


def test_invented_number_triggers_one_correction(db, tmp_path):
    a, llm = agent(
        db,
        tmp_path,
        [
            call("run_sql", sql="SELECT player, goals FROM goals"),
            say("Suárez marcó 42 goles."),  # inventado
            say("Suárez marcó 40 goles."),  # corregido tras el aviso
        ],
    )
    ans = a.ask("¿Cuántos goles marcó Suárez?")
    assert ans.text == "Suárez marcó 40 goles."
    assert ans.warnings == []
    retry_msg = llm.seen[-1][-1]
    assert retry_msg["role"] == "user" and "42" in retry_msg["content"]


def test_number_still_unsupported_after_retry_is_flagged(db, tmp_path):
    a, _ = agent(
        db,
        tmp_path,
        [
            call("run_sql", sql="SELECT player, goals FROM goals"),
            say("Suárez marcó 42 goles."),
            say("Suárez marcó 42 goles, seguro."),
        ],
    )
    ans = a.ask("¿Cuántos goles marcó Suárez?")
    assert ans.unsupported_numbers == ["42"]
    assert any("sin respaldo" in w for w in ans.warnings)


def test_out_of_scope_never_calls_the_model(db, tmp_path):
    a, llm = agent(db, tmp_path, [])  # si llama al modelo, FakeLLM falla
    ans = a.ask("¿Quién marcó más goles en la Premier 2024?")
    assert ans.stopped_reason == "out_of_scope"
    assert "No puedo responder" in ans.text and llm.seen == []


def test_tool_errors_go_back_to_the_model(db, tmp_path):
    a, llm = agent(
        db,
        tmp_path,
        [
            call("delete_everything"),
            call("run_sql", sql="DROP TABLE goals"),
            say("No he podido hacerlo."),
        ],
    )
    ans = a.ask("Borra los datos")
    tool_msgs = [m for m in llm.seen[-1] if m["role"] == "tool"]
    assert "no existe" in tool_msgs[0]["content"]
    assert "Solo se permiten consultas de lectura" in tool_msgs[1]["content"]
    assert ans.stopped_reason == "answered"


def test_max_steps_stops_an_endless_loop(db, tmp_path):
    a, _ = agent(db, tmp_path, [call("run_sql", sql="SELECT 1")] * MAX_STEPS)
    ans = a.ask("¿Algo?")
    assert ans.stopped_reason == "max_steps"


def test_context_window_warning(db, tmp_path):
    big = say("Hola.")
    big.input_tokens = 950  # 95 % de la ventana de 1000 del FakeLLM
    a, _ = agent(db, tmp_path, [big])
    ans = a.ask("¿Algo?")
    assert any("Contexto casi lleno" in w for w in ans.warnings)


def test_model_failure_is_a_controlled_result(db, tmp_path):
    class Boom(FakeLLM):
        def chat(self, messages, tools=None):
            if len(self.seen) == 1:
                raise LLMError("El modelo no respondió en 180 s (fake).")
            return super().chat(messages, tools)

    llm = Boom([call("run_sql", sql="SELECT player, goals FROM goals")])
    ans = Agent(llm, db, out_dir=tmp_path / "out").ask("¿Cuántos goles marcó Suárez?")
    assert ans.stopped_reason == "llm_error"
    assert "no respondió" in ans.text
    assert ans.queries  # lo hecho antes del fallo queda en la traza
