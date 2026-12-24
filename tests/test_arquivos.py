"""Testes de leitura e escrita.

O ponto que justifica este modulo existir: gravar o mesmo DataFrame duas vezes
tem que gerar dois arquivos com o mesmo hash. Sem isso o teste de
reprodutibilidade do MIS de Recuperação de Crédito nao teria como existir.
"""

from __future__ import annotations

import pandas as pd
import pytest

from shared.arquivos import (
    concatenar,
    gravar_parquet,
    hash_do_arquivo,
    hash_do_dataframe,
    ler_parquet,
    listar_csvs,
    tamanho_legivel,
)


@pytest.fixture
def df():
    return pd.DataFrame(
        {
            "id": range(100),
            "valor": [i * 1.5 for i in range(100)],
            "texto": [f"linha {i}" for i in range(100)],
        }
    )


class TestParquet:
    def test_grava_e_le_identico(self, df, tmp_path):
        destino = gravar_parquet(df, tmp_path / "t.parquet")
        pd.testing.assert_frame_equal(ler_parquet(destino), df)

    def test_duas_gravacoes_dao_o_mesmo_hash(self, df, tmp_path):
        """A razao de ser deste modulo."""
        a = gravar_parquet(df, tmp_path / "a.parquet")
        b = gravar_parquet(df, tmp_path / "b.parquet")
        assert hash_do_arquivo(a) == hash_do_arquivo(b)

    def test_dados_diferentes_dao_hashes_diferentes(self, df, tmp_path):
        a = gravar_parquet(df, tmp_path / "a.parquet")
        outro = df.copy()
        outro.loc[0, "valor"] = 999.0
        b = gravar_parquet(outro, tmp_path / "b.parquet")
        assert hash_do_arquivo(a) != hash_do_arquivo(b)

    def test_cria_a_pasta_se_nao_existe(self, df, tmp_path):
        destino = gravar_parquet(df, tmp_path / "a" / "b" / "c.parquet")
        assert destino.exists()

    def test_recusa_indice_nao_padrao(self, df, tmp_path):
        # Indice fora do padrao se perde na gravacao sem avisar. Melhor
        # recusar e obrigar quem chama a decidir o que fazer com a chave.
        com_indice = df.set_index("id")
        with pytest.raises(ValueError, match="indice nao padrao"):
            gravar_parquet(com_indice, tmp_path / "x.parquet")

    def test_recusa_indice_que_parece_padrao_mas_carrega_dado(self, tmp_path):
        """O caso que o pandas 3.0 trouxe e quase passou batido.

        ``set_index`` sobre coluna em progressao devolve RangeIndex, entao a
        checagem por tipo sozinha deixaria a chave sumir na gravacao.
        """
        progressao = pd.DataFrame({"id": [10, 20, 30], "valor": [1.0, 2.0, 3.0]}).set_index("id")
        assert isinstance(progressao.index, pd.RangeIndex)  # o pandas diz que sim
        with pytest.raises(ValueError, match="indice nao padrao"):
            gravar_parquet(progressao, tmp_path / "x.parquet")

    def test_aceita_o_indice_que_o_pandas_cria_sozinho(self, df, tmp_path):
        gravar_parquet(df, tmp_path / "ok.parquet")

    def test_aceita_indice_reposto(self, df, tmp_path):
        gravar_parquet(df.set_index("id").reset_index(), tmp_path / "x.parquet")

    def test_dataframe_vazio_funciona(self, tmp_path):
        vazio = pd.DataFrame({"a": pd.Series(dtype="int64")})
        destino = gravar_parquet(vazio, tmp_path / "v.parquet")
        assert len(ler_parquet(destino)) == 0

    def test_preserva_os_tipos(self, tmp_path):
        tipado = pd.DataFrame(
            {
                "inteiro": pd.Series([1, 2], dtype="int64"),
                "decimal": pd.Series([1.5, 2.5], dtype="float64"),
                "logico": pd.Series([True, False], dtype="bool"),
                "data": pd.to_datetime(["2026-01-01", "2026-02-01"]),
            }
        )
        lido = ler_parquet(gravar_parquet(tipado, tmp_path / "t.parquet"))
        assert lido.dtypes.to_dict() == tipado.dtypes.to_dict()

    def test_preserva_acento(self, tmp_path):
        acentuado = pd.DataFrame({"texto": ["negociação", "Cartão", "São Paulo"]})
        lido = ler_parquet(gravar_parquet(acentuado, tmp_path / "a.parquet"))
        assert lido["texto"].tolist() == ["negociação", "Cartão", "São Paulo"]

    def test_arquivo_faltando_da_mensagem_util(self, tmp_path):
        with pytest.raises(FileNotFoundError, match="Rode a etapa que gera"):
            ler_parquet(tmp_path / "nao_existe.parquet")


class TestHashes:
    def test_hash_do_dataframe_e_estavel(self, df):
        assert hash_do_dataframe(df) == hash_do_dataframe(df.copy())

    def test_hash_do_dataframe_muda_com_o_conteudo(self, df):
        outro = df.copy()
        outro.loc[0, "id"] = 9999
        assert hash_do_dataframe(df) != hash_do_dataframe(outro)

    def test_hash_do_dataframe_ignora_o_indice(self, df):
        # De proposito: o indice nao vai para o Parquet, entao nao pode
        # influenciar a comparacao. Aqui o indice vira 100..199 e as colunas
        # continuam as mesmas, entao o hash tem que ser identico.
        reindexado = df.copy()
        reindexado.index = pd.RangeIndex(start=100, stop=100 + len(df))
        assert hash_do_dataframe(df) == hash_do_dataframe(reindexado)

    def test_hash_tem_64_caracteres(self, df, tmp_path):
        caminho = gravar_parquet(df, tmp_path / "t.parquet")
        assert len(hash_do_arquivo(caminho)) == 64

    def test_hash_de_arquivo_grande_funciona(self, tmp_path):
        grande = tmp_path / "grande.bin"
        grande.write_bytes(b"x" * (3 << 20))  # 3 MB, forca mais de uma leitura
        assert len(hash_do_arquivo(grande)) == 64


class TestAuxiliares:
    @pytest.mark.parametrize(
        ("bytes_", "esperado"),
        [(500, "500 B"), (2048, "2.0 KB"), (5 << 20, "5.0 MB")],
    )
    def test_tamanho_legivel(self, bytes_, esperado, tmp_path):
        arquivo = tmp_path / "a.bin"
        arquivo.write_bytes(b"0" * bytes_)
        assert tamanho_legivel(arquivo) == esperado

    def test_listar_csvs_em_ordem_alfabetica(self, tmp_path):
        for nome in ["c.csv", "a.csv", "b.csv"]:
            (tmp_path / nome).write_text("x")
        assert [p.name for p in listar_csvs(tmp_path)] == ["a.csv", "b.csv", "c.csv"]

    def test_listar_csvs_ignora_outras_extensoes(self, tmp_path):
        (tmp_path / "a.csv").write_text("x")
        (tmp_path / "b.txt").write_text("x")
        assert len(listar_csvs(tmp_path)) == 1

    def test_listar_csvs_em_pasta_vazia(self, tmp_path):
        assert listar_csvs(tmp_path) == []

    def test_concatenar_empilha(self):
        resultado = concatenar([pd.DataFrame({"a": [1]}), pd.DataFrame({"a": [2]})])
        assert resultado["a"].tolist() == [1, 2]

    def test_concatenar_devolve_indice_limpo(self):
        resultado = concatenar([pd.DataFrame({"a": [1, 2]}), pd.DataFrame({"a": [3]})])
        assert resultado.index.tolist() == [0, 1, 2]

    def test_concatenar_pula_vazios(self):
        resultado = concatenar([pd.DataFrame({"a": [1]}), pd.DataFrame(), pd.DataFrame({"a": [2]})])
        assert len(resultado) == 2

    def test_concatenar_lista_vazia(self):
        assert concatenar([]).empty
