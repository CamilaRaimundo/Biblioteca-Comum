"""Testes do log.

Verifica o que importa na pratica: o formato JSON sai como JSON valido, os
campos extras entram no mesmo objeto e a saida vai para stderr, para nao se
misturar com dados quando alguem redireciona o comando.
"""

from __future__ import annotations

import json
import logging

import pytest

from shared.registro import FormatoJson, configurar, obter


@pytest.fixture(autouse=True)
def limpar_logging():
    """Cada teste comeca com o logging zerado, senao um contamina o outro."""
    yield
    raiz = logging.getLogger()
    for h in list(raiz.handlers):
        raiz.removeHandler(h)
    import shared.registro

    shared.registro._JA_CONFIGURADO = False


def _registro(mensagem: str = "teste", **extras: object) -> logging.LogRecord:
    registro = logging.LogRecord("mis_credito.teste", logging.INFO, "a.py", 1, mensagem, None, None)
    for chave, valor in extras.items():
        setattr(registro, chave, valor)
    return registro


class TestFormatoJson:
    def test_sai_json_valido(self):
        saida = json.loads(FormatoJson().format(_registro()))
        assert saida["mensagem"] == "teste"

    def test_tem_os_campos_basicos(self):
        saida = json.loads(FormatoJson().format(_registro()))
        assert {"momento", "nivel", "origem", "mensagem"} <= set(saida)

    def test_nivel_e_origem_corretos(self):
        saida = json.loads(FormatoJson().format(_registro()))
        assert saida["nivel"] == "INFO"
        assert saida["origem"] == "mis_credito.teste"

    def test_campos_extras_entram_no_objeto(self):
        saida = json.loads(FormatoJson().format(_registro(linhas=1500, etapa="silver")))
        assert saida["linhas"] == 1500
        assert saida["etapa"] == "silver"

    def test_nao_vaza_atributo_interno_do_logging(self):
        saida = json.loads(FormatoJson().format(_registro()))
        for interno in ("msg", "args", "pathname", "lineno", "funcName"):
            assert interno not in saida

    def test_acento_sai_legivel_e_nao_escapado(self):
        texto = FormatoJson().format(_registro("limpeza concluída"))
        assert "concluída" in texto

    def test_momento_em_iso_com_fuso(self):
        saida = json.loads(FormatoJson().format(_registro()))
        assert "T" in saida["momento"] and "+00:00" in saida["momento"]

    def test_valor_que_nao_serializa_vira_texto(self):
        saida = json.loads(FormatoJson().format(_registro(objeto=object())))
        assert isinstance(saida["objeto"], str)

    def test_excecao_entra_no_objeto(self):
        try:
            raise ValueError("deu ruim")
        except ValueError:
            import sys

            registro = logging.LogRecord(
                "mis_credito", logging.ERROR, "a.py", 1, "falhou", None, sys.exc_info()
            )
        saida = json.loads(FormatoJson().format(registro))
        assert "ValueError" in saida["excecao"]


class TestConfigurar:
    def test_instala_um_handler(self):
        configurar(forcar=True)
        assert len(logging.getLogger().handlers) == 1

    def test_escreve_em_stderr_e_nao_em_stdout(self, capsys):
        configurar("INFO", json_saida=False, forcar=True)
        obter("mis_credito.teste").info("mensagem de teste")
        capturado = capsys.readouterr()
        assert "mensagem de teste" in capturado.err
        assert capturado.out == ""

    def test_modo_json_sai_json(self, capsys):
        configurar("INFO", json_saida=True, forcar=True)
        obter("mis_credito.teste").info("evento", extra={"linhas": 7})
        assert json.loads(capsys.readouterr().err.strip())["linhas"] == 7

    def test_respeita_a_variavel_de_ambiente(self, monkeypatch, capsys):
        monkeypatch.setenv("LOG_JSON", "1")
        configurar("INFO", forcar=True)
        obter("mis_credito").info("x")
        json.loads(capsys.readouterr().err.strip())  # levanta se nao for JSON

    def test_nivel_filtra(self, capsys):
        configurar("WARNING", json_saida=False, forcar=True)
        obter("mis_credito").debug("nao deve aparecer")
        obter("mis_credito").warning("deve aparecer")
        saida = capsys.readouterr().err
        assert "nao deve aparecer" not in saida
        assert "deve aparecer" in saida

    def test_chamar_duas_vezes_nao_duplica_handler(self):
        configurar(forcar=True)
        configurar()
        assert len(logging.getLogger().handlers) == 1

    def test_forcar_substitui_sem_acumular(self):
        configurar(json_saida=False, forcar=True)
        configurar(json_saida=True, forcar=True)
        assert len(logging.getLogger().handlers) == 1

    def test_cala_as_bibliotecas_barulhentas(self):
        configurar(forcar=True)
        assert logging.getLogger("faker").level == logging.WARNING
        assert logging.getLogger("urllib3").level == logging.WARNING


class TestObter:
    def test_devolve_logger_com_o_nome_pedido(self):
        assert obter("mis_credito.pipeline.silver").name == "mis_credito.pipeline.silver"

    def test_mesmo_nome_mesmo_objeto(self):
        assert obter("mis_credito.x") is obter("mis_credito.x")
