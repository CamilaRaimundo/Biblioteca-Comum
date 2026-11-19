"""Testes do cliente do Banco Central.

A maior parte roda sem internet, com resposta gravada. Os testes marcados
`live` chamam a API de verdade e ficam de fora do CI: eles existem para
confirmar, quando alguém quiser, que a API continua respondendo no formato
esperado.

Essa separação importa. Teste que depende de rede falha por motivo que não
é defeito do código, e suíte que falha sozinha deixa de ser levada a sério.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
import requests

from shared.banco_central import (
    INADIMPLENCIA_PF,
    IPCA,
    SERIES_DO_PORTFOLIO,
    ErroDoBancoCentral,
    Serie,
    _converter,
    buscar,
    buscar_com_cache,
    ler_cache,
    salvar_cache,
)

# Resposta real da API, copiada de uma chamada de verdade em 16/10/2026.
# Guardar a resposta de verdade, e não uma inventada, é o que faz o teste
# valer: se o formato mudar, o teste live acusa e este continua passando com
# o formato antigo, deixando a diferença visível.
RESPOSTA_REAL = [
    {"data": "01/01/2025", "valor": "3.89"},
    {"data": "01/02/2025", "valor": "3.96"},
    {"data": "01/03/2025", "valor": "4.03"},
    {"data": "01/04/2025", "valor": "4.25"},
    {"data": "01/05/2025", "valor": "4.36"},
    {"data": "01/06/2025", "valor": "4.41"},
    {"data": "01/07/2025", "valor": "4.66"},
    {"data": "01/08/2025", "valor": "4.92"},
    {"data": "01/09/2025", "valor": "4.89"},
    {"data": "01/10/2025", "valor": "4.99"},
    {"data": "01/11/2025", "valor": "5.12"},
    {"data": "01/12/2025", "valor": "5.12"},
]


class RespostaFalsa:
    """Resposta HTTP controlada, para testar sem rede."""

    def __init__(self, texto: str, status: int = 200) -> None:
        self.text = texto
        self.status_code = status

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")

    def json(self) -> object:
        return json.loads(self.text)


class SessaoFalsa:
    def __init__(self, resposta: RespostaFalsa) -> None:
        self.resposta = resposta
        self.chamadas: list[tuple[str, dict]] = []

    def get(self, url: str, params: dict, timeout: int) -> RespostaFalsa:
        self.chamadas.append((url, params))
        return self.resposta


class TestSerie:
    def test_a_url_tem_o_codigo(self):
        assert "bcdata.sgs.21084" in INADIMPLENCIA_PF.url

    def test_o_ipca_e_a_serie_433(self):
        """Série mais citada em trabalho de BI no Brasil."""
        assert IPCA.codigo == 433

    @pytest.mark.parametrize("serie", SERIES_DO_PORTFOLIO, ids=lambda s: str(s.codigo))
    def test_toda_serie_tem_nome_e_unidade(self, serie):
        assert len(serie.nome) > 10
        assert serie.unidade

    def test_nenhum_codigo_repetido(self):
        codigos = [s.codigo for s in SERIES_DO_PORTFOLIO]
        assert len(codigos) == len(set(codigos))

    def test_a_serie_e_imutavel(self):
        with pytest.raises(Exception):  # noqa: B017 - frozen dataclass
            INADIMPLENCIA_PF.codigo = 1  # type: ignore[misc]


class TestConverter:
    def test_converte_a_resposta_real(self):
        df = _converter(RESPOSTA_REAL, INADIMPLENCIA_PF)
        assert len(df) == 12

    def test_a_data_vira_datetime(self):
        df = _converter(RESPOSTA_REAL, INADIMPLENCIA_PF)
        assert pd.api.types.is_datetime64_any_dtype(df["data"])
        assert df["data"].iloc[0] == pd.Timestamp("2025-01-01")

    def test_o_valor_vira_numero(self):
        """A API devolve texto. Somar sem converter daria concatenação."""
        df = _converter(RESPOSTA_REAL, INADIMPLENCIA_PF)
        assert pd.api.types.is_numeric_dtype(df["valor"])
        assert df["valor"].iloc[0] == pytest.approx(3.89)

    def test_o_decimal_vem_com_ponto(self):
        """A API usa ponto decimal mesmo sendo brasileira. Tratar como
        vírgula zeraria a coluna inteira."""
        df = _converter([{"data": "01/01/2025", "valor": "5.12"}], IPCA)
        assert df["valor"].iloc[0] == pytest.approx(5.12)

    def test_guarda_o_codigo_e_o_nome(self):
        df = _converter(RESPOSTA_REAL, INADIMPLENCIA_PF)
        assert (df["codigo_serie"] == 21084).all()
        assert df["nome_serie"].iloc[0] == INADIMPLENCIA_PF.nome

    def test_resposta_vazia_devolve_dataframe_vazio_com_tipos(self):
        df = _converter([], INADIMPLENCIA_PF)
        assert len(df) == 0
        assert pd.api.types.is_datetime64_any_dtype(df["data"])

    def test_valor_invalido_vira_nulo_sem_derrubar(self):
        df = _converter([{"data": "01/01/2025", "valor": "indisponivel"}], IPCA)
        assert pd.isna(df["valor"].iloc[0])

    def test_a_serie_sobe_ao_longo_de_2025(self):
        """Confere que a resposta gravada é coerente: a inadimplência subiu
        de 3,89% em janeiro para 5,12% em dezembro de 2025."""
        df = _converter(RESPOSTA_REAL, INADIMPLENCIA_PF)
        assert df["valor"].iloc[-1] > df["valor"].iloc[0]
        assert df["valor"].iloc[0] == pytest.approx(3.89)
        assert df["valor"].iloc[-1] == pytest.approx(5.12)


class TestBuscarSemRede:
    def test_busca_com_resposta_gravada(self):
        sessao = SessaoFalsa(RespostaFalsa(json.dumps(RESPOSTA_REAL)))
        df = buscar(INADIMPLENCIA_PF, sessao=sessao)
        assert len(df) == 12

    def test_monta_os_parametros_de_data(self):
        sessao = SessaoFalsa(RespostaFalsa(json.dumps(RESPOSTA_REAL)))
        buscar(INADIMPLENCIA_PF, date(2025, 1, 1), date(2025, 12, 31), sessao=sessao)
        _, parametros = sessao.chamadas[0]
        assert parametros["dataInicial"] == "01/01/2025"
        assert parametros["dataFinal"] == "31/12/2025"
        assert parametros["formato"] == "json"

    def test_sem_data_nao_manda_o_parametro(self):
        sessao = SessaoFalsa(RespostaFalsa(json.dumps(RESPOSTA_REAL)))
        buscar(INADIMPLENCIA_PF, sessao=sessao)
        _, parametros = sessao.chamadas[0]
        assert "dataInicial" not in parametros

    def test_corpo_vazio_devolve_dataframe_vazio(self):
        """Série sem dado no período devolve corpo vazio, não lista vazia.
        Tentar json() nele levantaria erro que não diz o que houve."""
        sessao = SessaoFalsa(RespostaFalsa(""))
        df = buscar(INADIMPLENCIA_PF, sessao=sessao)
        assert len(df) == 0

    def test_corpo_que_nao_e_json_levanta_erro_util(self):
        """Em erro, a API devolve HTML. O trecho do corpo ajuda a diagnosticar."""
        sessao = SessaoFalsa(RespostaFalsa("<html><body>Erro 500</body></html>"))
        with pytest.raises(ErroDoBancoCentral, match="nao e JSON"):
            buscar(INADIMPLENCIA_PF, sessao=sessao)

    def test_a_mensagem_de_erro_mostra_o_corpo(self):
        sessao = SessaoFalsa(RespostaFalsa("<html>pagina de erro</html>"))
        with pytest.raises(ErroDoBancoCentral, match="pagina de erro"):
            buscar(INADIMPLENCIA_PF, sessao=sessao)


class TestTentativas:
    def test_tenta_de_novo_e_desiste_com_erro_claro(self, monkeypatch):
        chamadas = {"total": 0}

        class SessaoQueFalha:
            def get(self, url, params, timeout):
                chamadas["total"] += 1
                raise requests.ConnectionError("sem rede")

        # Sem o sleep o teste leva 6 segundos à toa.
        monkeypatch.setattr("shared.banco_central.time.sleep", lambda _: None)

        with pytest.raises(ErroDoBancoCentral, match="apos 3 tentativas"):
            buscar(INADIMPLENCIA_PF, sessao=SessaoQueFalha())
        assert chamadas["total"] == 3

    def test_a_mensagem_diz_qual_serie_falhou(self, monkeypatch):
        class SessaoQueFalha:
            def get(self, url, params, timeout):
                raise requests.Timeout("demorou")

        monkeypatch.setattr("shared.banco_central.time.sleep", lambda _: None)
        with pytest.raises(ErroDoBancoCentral, match="21084"):
            buscar(INADIMPLENCIA_PF, sessao=SessaoQueFalha())

    def test_erro_http_tambem_tenta_de_novo(self, monkeypatch):
        monkeypatch.setattr("shared.banco_central.time.sleep", lambda _: None)
        sessao = SessaoFalsa(RespostaFalsa("", status=503))
        with pytest.raises(ErroDoBancoCentral):
            buscar(INADIMPLENCIA_PF, sessao=sessao)
        assert len(sessao.chamadas) == 3


class TestCache:
    def test_grava_e_le(self, tmp_path: Path):
        df = _converter(RESPOSTA_REAL, INADIMPLENCIA_PF)
        caminho = salvar_cache(df, tmp_path / "serie.parquet")
        pd.testing.assert_frame_equal(ler_cache(caminho), df)

    def test_cache_inexistente_devolve_none(self, tmp_path: Path):
        assert ler_cache(tmp_path / "nao_existe.parquet") is None

    def test_cria_a_pasta(self, tmp_path: Path):
        df = _converter(RESPOSTA_REAL, IPCA)
        caminho = salvar_cache(df, tmp_path / "a" / "b" / "serie.parquet")
        assert caminho.exists()

    def test_usa_o_cache_quando_existe(self, tmp_path: Path, monkeypatch):
        """O cache não é só otimização: ele é o que permite reproduzir o
        número publicado. A série do Banco Central é revisada, então a mesma
        consulta daqui a seis meses pode devolver valor diferente."""
        caminho = tmp_path / "serie.parquet"
        salvar_cache(_converter(RESPOSTA_REAL, INADIMPLENCIA_PF), caminho)

        def nao_deveria_chamar(*args, **kwargs):  # noqa: ANN002, ANN003
            raise AssertionError("buscou na rede tendo cache")

        monkeypatch.setattr("shared.banco_central.buscar", nao_deveria_chamar)
        df = buscar_com_cache(INADIMPLENCIA_PF, caminho)
        assert len(df) == 12

    def test_forcar_ignora_o_cache(self, tmp_path: Path, monkeypatch):
        caminho = tmp_path / "serie.parquet"
        salvar_cache(_converter(RESPOSTA_REAL[:3], INADIMPLENCIA_PF), caminho)

        monkeypatch.setattr(
            "shared.banco_central.buscar",
            lambda *a, **k: _converter(RESPOSTA_REAL, INADIMPLENCIA_PF),
        )
        df = buscar_com_cache(INADIMPLENCIA_PF, caminho, forcar=True)
        assert len(df) == 12

    def test_sem_cache_busca_e_grava(self, tmp_path: Path, monkeypatch):
        caminho = tmp_path / "serie.parquet"
        monkeypatch.setattr(
            "shared.banco_central.buscar",
            lambda *a, **k: _converter(RESPOSTA_REAL, IPCA),
        )
        buscar_com_cache(IPCA, caminho)
        assert caminho.exists()


@pytest.mark.live
class TestContraApiReal:
    """Chama a API de verdade.

    Fora do CI de propósito: depende de rede e da disponibilidade do Banco
    Central. Roda com `pytest -m live`.
    """

    def test_a_api_responde(self):
        df = buscar(INADIMPLENCIA_PF, date(2025, 1, 1), date(2025, 12, 31))
        assert len(df) == 12

    def test_o_formato_continua_o_mesmo(self):
        """Se a API mudar o formato, este teste acusa antes de o pipeline
        quebrar em produção."""
        df = buscar(IPCA, date(2026, 1, 1), date(2026, 6, 30))
        assert list(df.columns) == ["data", "valor", "codigo_serie", "nome_serie"]
        assert pd.api.types.is_numeric_dtype(df["valor"])

    def test_os_valores_gravados_batem_com_a_api(self):
        """Confronta a resposta gravada no topo deste arquivo com a API de
        hoje. Divergência aqui significa que a série foi revisada, o que
        acontece de verdade e vale saber."""
        df = buscar(INADIMPLENCIA_PF, date(2025, 1, 1), date(2025, 12, 31))
        gravado = _converter(RESPOSTA_REAL, INADIMPLENCIA_PF)
        pd.testing.assert_series_equal(
            df["valor"].reset_index(drop=True),
            gravado["valor"].reset_index(drop=True),
            check_names=False,
        )

    @pytest.mark.parametrize("serie", SERIES_DO_PORTFOLIO, ids=lambda s: str(s.codigo))
    def test_toda_serie_do_portfolio_existe(self, serie: Serie):
        df = buscar(serie, date(2025, 1, 1), date(2025, 3, 31))
        assert len(df) >= 1, f"serie {serie.codigo} nao devolveu dado"

    def test_a_inadimplencia_esta_na_faixa_esperada(self):
        """Sanidade: inadimplência de pessoa física no Brasil fica entre 2% e
        10%. Valor fora disso significaria série trocada."""
        df = buscar(INADIMPLENCIA_PF, date(2024, 1, 1), date(2026, 8, 31))
        assert 2.0 < df["valor"].min() < 10.0
        assert 2.0 < df["valor"].max() < 10.0
