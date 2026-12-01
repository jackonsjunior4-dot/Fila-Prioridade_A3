"""
Teste de estresse: 500 pacientes de uma vez, aging apos 240 minutos e 200 atendimentos.
Confere a ordem da fila, o limite do nivel 3, o log e o logs.sql executavel.

Rodar a partir da raiz do projeto:  python tests/test_estresse.py
"""

import sqlite3
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from src.fila_prioridade import FilaPrioridade
from src.metricas import Metricas
from src.repositorio_log import RepositorioLog
from src.servico_atendimento import ServicoAtendimento
from src.simulador import GeradorPacientes, RelogioSimulado


def testar_estresse():
    repo = RepositorioLog(":memory:")
    servico = ServicoAtendimento(FilaPrioridade(), repo)
    relogio = RelogioSimulado()

    inicio = time.time()
    for d in GeradorPacientes(semente=7).gerar(500):
        servico.cadastrar_e_triar(d["nome"], d["id"], d["nivel"], d["enfermeiro"],
                                  relogio.agora(), d["queixa"])
    tempo_cadastro = time.time() - inicio
    assert servico.tamanho_fila() == 500

    relogio.avancar(240)
    fila = servico.listar_fila(relogio.agora())
    alertas = servico.alertas_sla(relogio.agora())
    promovidos = sum(1 for l in fila if l["nivel_efetivo"] < l["nivel_original"])

    # fila ordenada por nivel efetivo; o aging nunca passa do nivel 3
    niveis = [l["nivel_efetivo"] for l in fila]
    assert niveis == sorted(niveis), "fila fora de ordem"
    assert all(l["nivel_efetivo"] >= 3 for l in fila if l["nivel_original"] >= 3), "aging passou do nivel 3"
    assert all(l["nivel_efetivo"] == l["nivel_original"] for l in fila if l["nivel_original"] <= 2)

    inicio = time.time()
    for _ in range(200):
        assert servico.chamar_proximo(relogio.agora()) is not None
    tempo_atendimento = time.time() - inicio
    assert servico.tamanho_fila() == 300

    metricas = Metricas.do_historico(repo.listar_historico()).calcular()
    assert metricas["total_atendidos"] == 200

    with tempfile.TemporaryDirectory() as pasta:
        arquivo = repo.exportar_sql(Path(pasta) / "logs.sql")
        banco = sqlite3.connect(":memory:")
        banco.executescript((RAIZ / "sql" / "schema.sql").read_text(encoding="utf-8"))
        banco.executescript(arquivo.read_text(encoding="utf-8"))
        total = {t: banco.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                 for t in ("pacientes", "log_entrada", "log_aging", "log_saida")}
    assert total["pacientes"] == 500 and total["log_entrada"] == 500 and total["log_saida"] == 200

    print(f"OK  500 cadastros em {tempo_cadastro:.2f}s | promovidos por aging: {promovidos} | alertas de SLA: {len(alertas)}")
    print(f"OK  200 atendimentos em {tempo_atendimento:.2f}s | % no prazo: {metricas['percentual_no_prazo']}%")
    print(f"OK  logs.sql executavel: {total}")


if __name__ == "__main__":
    testar_estresse()
    print("\nTodos os testes de estresse passaram.")
