"""Testes das razoes e das formatacoes.

A regra que mais importa aqui: denominador zero devolve None, nunca zero. Um
zero devolvido no lugar de "nao da para calcular" aparece no painel como
desempenho pessimo de uma equipe que simplesmente nao teve acionamento no
periodo, e alguem toma decisao em cima disso.
"""

from __future__ import annotations

import math

import pandas as pd
import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from shared.indicadores import (
    dividir,
    dividir_series,
    formatar_percentual,
    formatar_reais,
    media_ponderada,
    pontos_percentuais,
    variacao_percentual,
)

# Numeros bem comportados: sem NaN, sem infinito, sem valor absurdo que so
# existe para estourar ponto flutuante.
FINITOS = st.floats(min_value=-1e9, max_value=1e9, allow_nan=False, allow_infinity=False)


class TestDividir:
    @pytest.mark.parametrize(
        ("numerador", "denominador", "esperado"),
        [
            (1, 2, 0.5),
            (0, 5, 0.0),
            (7, 7, 1.0),
            (-4, 2, -2.0),
            (3, -6, -0.5),
            (1, 3, 1 / 3),
            (1e6, 4, 250000.0),
        ],
    )
    def test_casos_normais(self, numerador, denominador, esperado):
        assert dividir(numerador, denominador) == pytest.approx(esperado)

    def test_denominador_zero_devolve_none(self):
        assert dividir(10, 0) is None

    def test_zero_sobre_zero_devolve_none(self):
        assert dividir(0, 0) is None

    def test_negativo_sobre_zero_devolve_none(self):
        assert dividir(-10, 0) is None

    def test_numerador_nulo_devolve_none(self):
        assert dividir(float("nan"), 5) is None

    def test_denominador_nulo_devolve_none(self):
        assert dividir(5, float("nan")) is None

    @given(FINITOS, FINITOS)
    def test_nunca_levanta_e_nunca_devolve_infinito(self, a: float, b: float):
        resultado = dividir(a, b)
        assert resultado is None or math.isfinite(resultado)

    @given(FINITOS, FINITOS)
    def test_bate_com_a_divisao_comum_quando_da_para_dividir(self, a: float, b: float):
        assume(abs(b) > 1e-6)
        assert dividir(a, b) == pytest.approx(a / b, rel=1e-9)

    @given(st.integers(min_value=0, max_value=10_000), st.integers(min_value=1, max_value=10_000))
    def test_taxa_de_parte_sobre_todo_fica_entre_zero_e_um(self, parte: int, total: int):
        # Invariante dos KPIs do MIS de Recuperação de Crédito: toda taxa e parte sobre todo, entao nunca
        # pode passar de 1 quando a parte esta contida no todo.
        assume(parte <= total)
        taxa = dividir(parte, total)
        assert taxa is not None
        assert 0.0 <= taxa <= 1.0


class TestDividirSeries:
    def test_vetorizado_bate_com_o_escalar(self):
        num = pd.Series([10.0, 20.0, 30.0])
        den = pd.Series([2.0, 4.0, 5.0])
        assert list(dividir_series(num, den)) == [5.0, 5.0, 6.0]

    def test_zero_no_denominador_vira_nulo_e_nao_infinito(self):
        resultado = dividir_series(pd.Series([10.0]), pd.Series([0.0]))
        assert pd.isna(resultado.iloc[0])

    def test_nao_sobra_infinito_na_serie(self):
        resultado = dividir_series(pd.Series([1.0, 2.0, 3.0]), pd.Series([0.0, 1.0, 0.0]))
        assert not resultado.isin([float("inf"), float("-inf")]).any()

    def test_serie_vazia_devolve_serie_vazia(self):
        assert len(dividir_series(pd.Series(dtype="float64"), pd.Series(dtype="float64"))) == 0


class TestVariacaoPercentual:
    @pytest.mark.parametrize(
        ("novo", "antigo", "esperado"),
        [
            (110, 100, 0.10),
            (90, 100, -0.10),
            (100, 100, 0.0),
            (200, 100, 1.0),
            (50, 200, -0.75),
        ],
    )
    def test_casos_conhecidos(self, novo, antigo, esperado):
        assert variacao_percentual(novo, antigo) == pytest.approx(esperado)

    def test_base_zero_devolve_none(self):
        # Crescer "do zero" nao tem variacao percentual definida. Devolver
        # infinito ou 100% aqui e o erro que vira manchete de relatorio.
        assert variacao_percentual(50, 0) is None

    def test_devolve_fracao_e_nao_porcentagem(self):
        assert variacao_percentual(112, 100) == pytest.approx(0.12)


class TestPontosPercentuais:
    def test_o_exemplo_do_documento_de_estatistica(self):
        # Taxa de quebra de 20% para 25%: 5 pontos percentuais.
        assert pontos_percentuais(0.25, 0.20) == pytest.approx(0.05)

    def test_nao_se_confunde_com_variacao_relativa(self):
        # A mesma mudanca e 25% em termos relativos. Sao numeros diferentes, e
        # e por isso que existem duas funcoes.
        assert pontos_percentuais(0.25, 0.20) != pytest.approx(variacao_percentual(0.25, 0.20) or 0)

    def test_queda_da_negativo(self):
        assert pontos_percentuais(0.18, 0.22) == pytest.approx(-0.04)


class TestMediaPonderada:
    def test_caso_calculado_a_mao(self):
        # (0.10*100 + 0.50*10) / 110 = 15/110 = 0.13636...
        assert media_ponderada([0.10, 0.50], [100, 10]) == pytest.approx(15 / 110)

    def test_difere_da_media_simples_quando_os_pesos_sao_desiguais(self):
        ponderada = media_ponderada([0.10, 0.50], [100, 10])
        simples = (0.10 + 0.50) / 2
        assert ponderada is not None
        assert abs(ponderada - simples) > 0.1

    def test_pesos_iguais_dao_a_media_simples(self):
        assert media_ponderada([2.0, 4.0], [1, 1]) == pytest.approx(3.0)

    def test_soma_de_pesos_zero_devolve_none(self):
        assert media_ponderada([1.0, 2.0], [0, 0]) is None

    def test_tamanhos_diferentes_levantam_erro(self):
        with pytest.raises(ValueError, match="tamanhos diferentes"):
            media_ponderada([1.0, 2.0], [1])

    @given(
        st.lists(st.floats(0, 1, allow_nan=False), min_size=1, max_size=20),
        st.lists(st.integers(1, 1000), min_size=1, max_size=20),
    )
    def test_fica_entre_o_menor_e_o_maior_valor(self, valores, pesos):
        assume(len(valores) == len(pesos))
        resultado = media_ponderada(valores, pesos)
        assert resultado is not None
        assert min(valores) - 1e-9 <= resultado <= max(valores) + 1e-9


class TestFormatacao:
    @pytest.mark.parametrize(
        ("valor", "esperado"),
        [
            (1234.5, "R$ 1.234,50"),
            (0, "R$ 0,00"),
            (1_000_000, "R$ 1.000.000,00"),
            (-50.25, "R$ -50,25"),
            (0.99, "R$ 0,99"),
        ],
    )
    def test_reais_no_padrao_brasileiro(self, valor, esperado):
        assert formatar_reais(valor) == esperado

    def test_reais_com_none(self):
        assert formatar_reais(None) == "nao aplicavel"

    @pytest.mark.parametrize(
        ("fracao", "casas", "esperado"),
        [
            (0.1234, 1, "12,3%"),
            (0.1234, 2, "12,34%"),
            (1.0, 0, "100%"),
            (0.0, 1, "0,0%"),
            (-0.055, 1, "-5,5%"),
        ],
    )
    def test_percentual_com_virgula(self, fracao, casas, esperado):
        assert formatar_percentual(fracao, casas) == esperado

    def test_percentual_com_none(self):
        assert formatar_percentual(None) == "nao aplicavel"
