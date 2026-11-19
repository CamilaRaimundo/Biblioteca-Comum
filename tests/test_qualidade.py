"""Testes da validacao que separa aprovados de rejeitados.

A propriedade que nao pode falhar nunca: entrada = aprovados + rejeitados.
Filtro que descarta linha em silencio e o defeito mais caro de um pipeline,
porque o total continua plausivel e ninguem percebe por semanas.
"""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa
import pytest
from hypothesis import given
from hypothesis import strategies as st

from shared.qualidade import (
    ResultadoDaValidacao,
    conferir_sem_perda,
    perfil_das_colunas,
    validar_separando,
)

ESQUEMA = pa.DataFrameSchema(
    {
        "id": pa.Column(int, pa.Check.gt(0)),
        "valor": pa.Column(float, pa.Check.ge(0)),
        "categoria": pa.Column(str, pa.Check.isin(["A", "B", "C"])),
    }
)


@pytest.fixture
def base_limpa():
    return pd.DataFrame(
        {"id": [1, 2, 3], "valor": [10.0, 20.0, 30.0], "categoria": ["A", "B", "C"]}
    )


@pytest.fixture
def base_com_tres_problemas():
    """Tres linhas boas e tres ruins, uma para cada regra do esquema."""
    return pd.DataFrame(
        {
            "id": [1, 2, -3, 4, 5, 6],
            "valor": [10.0, 20.0, 30.0, -40.0, 50.0, 60.0],
            "categoria": ["A", "B", "C", "A", "Z", "B"],
        }
    )


class TestValidarSeparando:
    def test_base_limpa_nao_rejeita_nada(self, base_limpa):
        resultado = validar_separando(base_limpa, ESQUEMA, nome="limpa")
        assert len(resultado.aprovados) == 3
        assert len(resultado.rejeitados) == 0
        assert resultado.taxa_de_rejeicao == 0.0

    def test_separa_as_tres_linhas_ruins(self, base_com_tres_problemas):
        resultado = validar_separando(base_com_tres_problemas, ESQUEMA, nome="suja")
        assert len(resultado.aprovados) == 3
        assert len(resultado.rejeitados) == 3

    def test_nenhuma_linha_desaparece(self, base_com_tres_problemas):
        resultado = validar_separando(base_com_tres_problemas, ESQUEMA)
        assert resultado.total_entrada == len(base_com_tres_problemas)

    def test_rejeitados_trazem_o_motivo_escrito(self, base_com_tres_problemas):
        resultado = validar_separando(base_com_tres_problemas, ESQUEMA)
        assert "motivo_rejeicao" in resultado.rejeitados.columns
        assert resultado.rejeitados["motivo_rejeicao"].notna().all()
        assert (resultado.rejeitados["motivo_rejeicao"].str.len() > 0).all()

    def test_motivo_cita_a_coluna_culpada(self, base_com_tres_problemas):
        resultado = validar_separando(base_com_tres_problemas, ESQUEMA)
        motivos = " | ".join(resultado.rejeitados["motivo_rejeicao"])
        assert "id" in motivos
        assert "valor" in motivos
        assert "categoria" in motivos

    def test_id_negativo_cai(self, base_com_tres_problemas):
        resultado = validar_separando(base_com_tres_problemas, ESQUEMA)
        assert -3 in resultado.rejeitados["id"].tolist()

    def test_valor_negativo_cai(self, base_com_tres_problemas):
        resultado = validar_separando(base_com_tres_problemas, ESQUEMA)
        assert -40.0 in resultado.rejeitados["valor"].tolist()

    def test_categoria_fora_da_lista_cai(self, base_com_tres_problemas):
        resultado = validar_separando(base_com_tres_problemas, ESQUEMA)
        assert "Z" in resultado.rejeitados["categoria"].tolist()

    def test_linha_boa_nao_cai_por_tabela(self, base_com_tres_problemas):
        resultado = validar_separando(base_com_tres_problemas, ESQUEMA)
        assert sorted(resultado.aprovados["id"].tolist()) == [1, 2, 6]

    def test_taxa_de_rejeicao(self, base_com_tres_problemas):
        resultado = validar_separando(base_com_tres_problemas, ESQUEMA)
        assert resultado.taxa_de_rejeicao == pytest.approx(0.5)

    def test_base_vazia_nao_quebra(self):
        vazia = pd.DataFrame({"id": [], "valor": [], "categoria": []})
        resultado = validar_separando(vazia, ESQUEMA)
        assert resultado.total_entrada == 0
        assert resultado.taxa_de_rejeicao == 0.0

    def test_todas_as_linhas_ruins(self):
        tudo_ruim = pd.DataFrame({"id": [-1, -2], "valor": [1.0, 2.0], "categoria": ["A", "B"]})
        resultado = validar_separando(tudo_ruim, ESQUEMA)
        assert len(resultado.aprovados) == 0
        assert resultado.taxa_de_rejeicao == 1.0

    def test_detalhes_contam_por_tipo_de_regra(self, base_com_tres_problemas):
        resultado = validar_separando(base_com_tres_problemas, ESQUEMA)
        assert sum(resultado.detalhes.values()) >= 3

    def test_resumo_e_legivel(self, base_com_tres_problemas):
        texto = validar_separando(base_com_tres_problemas, ESQUEMA, nome="acordos").resumir()
        assert "acordos" in texto and "3 aprovadas" in texto and "3 rejeitadas" in texto

    def test_uma_linha_com_dois_problemas_conta_uma_vez(self):
        dupla = pd.DataFrame({"id": [-1], "valor": [-1.0], "categoria": ["Z"]})
        resultado = validar_separando(dupla, ESQUEMA)
        assert len(resultado.rejeitados) == 1
        assert resultado.rejeitados.iloc[0]["motivo_rejeicao"].count(";") >= 1

    @given(st.lists(st.integers(min_value=-100, max_value=100), min_size=1, max_size=60))
    def test_soma_sempre_fecha(self, ids: list[int]):
        """A propriedade central, testada contra entrada sorteada."""
        df = pd.DataFrame(
            {
                "id": ids,
                "valor": [float(abs(i)) for i in ids],
                "categoria": ["A"] * len(ids),
            }
        )
        resultado = validar_separando(df, ESQUEMA)
        assert len(resultado.aprovados) + len(resultado.rejeitados) == len(df)


class TestConferirSemPerda:
    def test_passa_quando_fecha(self, base_com_tres_problemas):
        resultado = validar_separando(base_com_tres_problemas, ESQUEMA)
        conferir_sem_perda(base_com_tres_problemas, resultado)

    def test_aceita_contagem_em_vez_de_dataframe(self, base_com_tres_problemas):
        resultado = validar_separando(base_com_tres_problemas, ESQUEMA)
        conferir_sem_perda(6, resultado)

    def test_acusa_quando_sumiu_linha(self):
        mentiroso = ResultadoDaValidacao(
            aprovados=pd.DataFrame({"id": [1]}),
            rejeitados=pd.DataFrame({"id": []}),
            nome="etapa_com_defeito",
        )
        with pytest.raises(ValueError, match="descartou linha em silencio"):
            conferir_sem_perda(10, mentiroso)

    def test_mensagem_de_erro_cita_a_etapa(self):
        mentiroso = ResultadoDaValidacao(
            aprovados=pd.DataFrame({"id": [1]}),
            rejeitados=pd.DataFrame({"id": []}),
            nome="silver_acionamento",
        )
        with pytest.raises(ValueError, match="silver_acionamento"):
            conferir_sem_perda(99, mentiroso)


class TestPerfilDasColunas:
    def test_uma_linha_por_coluna(self, base_limpa):
        assert len(perfil_das_colunas(base_limpa)) == 3

    def test_conta_nulos(self):
        com_nulo = pd.DataFrame({"a": [1.0, None, 3.0]})
        perfil = perfil_das_colunas(com_nulo).iloc[0]
        assert perfil["nulos"] == 1
        assert perfil["pct_nulos"] == pytest.approx(33.33, abs=0.01)

    def test_conta_distintos_sem_contar_nulo(self):
        repetido = pd.DataFrame({"a": ["x", "x", "y", None]})
        assert perfil_das_colunas(repetido).iloc[0]["distintos"] == 2

    def test_traz_exemplo_nao_nulo(self):
        comeca_nulo = pd.DataFrame({"a": [None, "valor"]})
        assert perfil_das_colunas(comeca_nulo).iloc[0]["exemplo"] == "valor"

    def test_coluna_toda_nula_tem_exemplo_none(self):
        assert perfil_das_colunas(pd.DataFrame({"a": [None, None]})).iloc[0]["exemplo"] is None
