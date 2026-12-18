import tempfile
import unittest
from pathlib import Path

import duckdb
import pandas as pd

from src import transformar as t

CABECALHO = list(t.COLUNAS)


def linha(**mudancas):
    base = {
        "Sigla ICAO Empresa Aérea": "GLO", "Número Voo": "1", "Código Tipo Linha": "N", "Número de Assentos": "180",
        "Sigla ICAO Aeroporto Origem": "SBEG", "Descrição Aeroporto Origem": "EDUARDO GOMES - MANAUS - AM - BRASIL",
        "Sigla ICAO Aeroporto Destino": "SBBR", "Descrição Aeroporto Destino": "JK - BRASÍLIA - DF - BRASIL",
        "Partida Prevista": "10/01/2025 08:00", "Partida Real": "10/01/2025 08:20",
        "Chegada Prevista": "10/01/2025 11:00", "Chegada Real": "10/01/2025 11:10", "Situação Voo": "REALIZADO",
    }
    return {**base, **mudancas}


def processar(linhas):
    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "vra.csv"
        corpo = [";".join(CABECALHO)] + [";".join(x[c] for c in CABECALHO) for x in linhas]
        arquivo.write_text("\n".join(corpo) + "\n", encoding="utf-8")
        con = duckdb.connect()
        t.ler_vra(con, arquivo.as_posix())
        funil = t.filtrar(con)
    cadastro = pd.DataFrame({"icao": ["SBEG", "SBBR"], "iata": ["MAO", "BSB"], "latitude": [0.0, 0.0], "longitude": [0.0, 0.0]})
    return funil, t.fato_voos(con, t.dim_aeroporto(con, cadastro))


class TestTransformar(unittest.TestCase):
    def test_atraso_e_hora_local(self):
        _, fato = processar([linha()])
        self.assertEqual(fato.loc[0, "hora"], 7)  # Manaus está 1 h atrás de Brasília
        self.assertEqual(fato.loc[0, "atraso_partida_min"], 20)
        self.assertEqual(fato.loc[0, "atraso_chegada_min"], 10)

    def test_recorte_e_duplicados(self):
        funil, fato = processar([
            linha(), linha(),
            linha(**{"Código Tipo Linha": "I"}),
            linha(**{"Partida Prevista": "", "Chegada Prevista": ""}),
            linha(**{"Número de Assentos": "0"}),
        ])
        self.assertEqual(len(fato), 1)
        self.assertEqual(funil["Duplicados"], 1)

    def test_cancelado_nao_tem_atraso(self):
        _, fato = processar([linha(**{"Partida Real": "", "Chegada Real": "", "Situação Voo": "CANCELADO"})])
        self.assertEqual(fato.loc[0, "cancelado"], 1)
        self.assertTrue(pd.isna(fato.loc[0, "atraso_chegada_min"]))

    def test_horario_absurdo_vira_nulo(self):
        _, fato = processar([linha(**{"Chegada Real": "20/01/2025 11:00"})])
        self.assertTrue(pd.isna(fato.loc[0, "atraso_chegada_min"]))

    def test_descricao_aeroporto(self):
        self.assertEqual(t.separar_descricao("AFONSO PENA - SÃO JOSÉ DOS PINHAIS - PR - BRASIL"), ("São José dos Pinhais", "PR"))
        with self.assertRaises(ValueError):
            t.separar_descricao("MIAMI - FLORIDA - ESTADOS UNIDOS")


if __name__ == "__main__":
    unittest.main()
