from __future__ import annotations

import json
import logging

import pytest

from shared.execucao import FiltroDeExecucao, NomeInvalido, execucao
from shared.registro import FormatoJson


def _ler(caminho):
    return caminho.read_text(encoding="utf-8")


def test_sucesso_grava_metricas_e_marco_de_sucesso(tmp_path):
    with execucao("p1", "executar", tmp_path, relogio=lambda: 1_700_000_000.0) as ex:
        ex.contar("lidas", 1200)
        ex.contar("gravadas", 1190)
        ex.rejeitar("data_invalida", 10)

    texto = _ler(tmp_path / "p1_executar.prom")
    assert 'pipeline_linhas{etapa="executar",projeto="p1",tipo="lidas"} 1200.0' in texto
    assert (
        'pipeline_linhas_rejeitadas{etapa="executar",motivo="data_invalida",projeto="p1"} 10.0'
        in texto
    )
    assert 'status="sucesso"' in texto
    assert "pipeline_execucao_duracao_segundos" in texto
    assert "1.7e+09" in _ler(tmp_path / "p1_executar_sucesso.prom")


def test_falha_nao_apaga_o_ultimo_sucesso(tmp_path):
    with execucao("p2", "fechar", tmp_path, relogio=lambda: 100.0):
        pass
    with pytest.raises(RuntimeError), execucao("p2", "fechar", tmp_path, relogio=lambda: 200.0):
        raise RuntimeError("origem fora do ar")

    assert 'status="falha"} 200.0' in _ler(tmp_path / "p2_fechar.prom")
    assert "100.0" in _ler(tmp_path / "p2_fechar_sucesso.prom")


def test_id_da_execucao_entra_em_todo_log(caplog):
    caplog.handler.addFilter(FiltroDeExecucao())
    caplog.set_level(logging.INFO)
    with execucao("p3", "rodar") as ex:
        logging.getLogger("p3.qualquer").info("passo intermediário")
    ids = {getattr(r, "execucao", None) for r in caplog.records}
    assert ids == {ex.id}


def test_log_fora_da_execucao_nao_carrega_id(caplog):
    caplog.handler.addFilter(FiltroDeExecucao())
    caplog.set_level(logging.INFO)
    logging.getLogger("p3").info("solto")
    assert not hasattr(caplog.records[-1], "execucao")


def test_log_json_traz_o_id(caplog):
    caplog.handler.addFilter(FiltroDeExecucao())
    caplog.set_level(logging.INFO)
    with execucao("p4", "construir") as ex:
        logging.getLogger("p4").info("ok")
    evento = json.loads(FormatoJson().format(caplog.records[-1]))
    assert evento["execucao"] == ex.id


@pytest.mark.parametrize("nome", ["p1/../x", "P1", "com espaço", "", "a" * 41])
def test_rotulo_fora_do_padrao_e_recusado(nome, tmp_path):
    with pytest.raises(NomeInvalido), execucao(nome, "etapa", tmp_path):
        pass


def test_contagem_negativa_e_recusada():
    with execucao("p5", "treinar") as ex, pytest.raises(ValueError):
        ex.contar("lidas", -1)
