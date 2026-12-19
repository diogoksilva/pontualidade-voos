"""Limpa o VRA e monta o modelo em estrela lido pelo Power BI.

Uso: python -m src.transformar
"""

import duckdb
import pandas as pd

from src import config as cfg

COLUNAS = {
    "Sigla ICAO Empresa Aérea": "empresa",
    "Número Voo": "numero_voo",
    "Código Tipo Linha": "tipo_linha",
    "Número de Assentos": "assentos",
    "Sigla ICAO Aeroporto Origem": "origem",
    "Descrição Aeroporto Origem": "origem_descricao",
    "Sigla ICAO Aeroporto Destino": "destino",
    "Descrição Aeroporto Destino": "destino_descricao",
    "Partida Prevista": "partida_prevista",
    "Partida Real": "partida_real",
    "Chegada Prevista": "chegada_prevista",
    "Chegada Real": "chegada_real",
    "Situação Voo": "situacao",
}
MINUSCULAS = {"de", "da", "do", "das", "dos", "e"}


def nome_proprio(texto: str) -> str:
    """'SÃO JOSÉ DOS PINHAIS' -> 'São José dos Pinhais'."""
    palavras = texto.lower().split()
    return " ".join(p if i and p in MINUSCULAS else p.capitalize() for i, p in enumerate(palavras))


def separar_descricao(descricao: str) -> tuple[str, str]:
    """A descrição da ANAC termina em '... - CIDADE - UF - BRASIL'. Devolve (cidade, uf)."""
    partes = [p.strip() for p in descricao.split(" - ")]
    if len(partes) < 4 or partes[-1] != "BRASIL" or partes[-2] not in cfg.REGIAO_UF:
        raise ValueError(f"Descrição de aeroporto fora do padrão: {descricao}")
    return nome_proprio(partes[-3]), partes[-2]


def ler_vra(con: duckdb.DuckDBPyConnection, arquivos: str) -> None:
    """Lê os CSVs como texto, tipa as colunas e cria a tabela vra."""
    tipos = {"assentos": "try_cast({} as integer)"}
    datas = {"partida_prevista", "partida_real", "chegada_prevista", "chegada_real"}
    selecao = []
    for original, novo in COLUNAS.items():
        col = f'"{original}"'
        if novo in datas:
            col = f"strptime({col}, '%d/%m/%Y %H:%M')"  # falha se o formato mudar
        elif novo in tipos:
            col = tipos[novo].format(col)
        selecao.append(f"{col} as {novo}")
    con.execute(
        f"""create or replace table vra as select {', '.join(selecao)}
        from read_csv('{arquivos}', delim=';', header=true, all_varchar=true, quote='', union_by_name=true)"""
    )


def dim_aeroporto(con: duckdb.DuckDBPyConnection, cadastro: pd.DataFrame) -> pd.DataFrame:
    """Um registro por aeroporto, com cidade, UF, região, fuso e coordenadas."""
    base = con.sql(
        """select icao, mode(descricao) as descricao from (
            select origem as icao, origem_descricao as descricao from voos
            union all select destino, destino_descricao from voos) group by 1 order by 1"""
    ).df()
    base[["cidade", "uf"]] = [separar_descricao(d) for d in base["descricao"]]
    base["regiao"] = base["uf"].map(cfg.REGIAO_UF)
    base["fuso"] = [cfg.FUSO_AEROPORTO.get(i, cfg.FUSO_UF.get(u, 0)) for i, u in zip(base["icao"], base["uf"])]
    cadastro = cadastro.drop_duplicates("icao").set_index("icao")
    for coluna in ("iata", "latitude", "longitude"):
        base[coluna] = base["icao"].map(cadastro[coluna])
    base["sigla"] = base["iata"].fillna(base["icao"])
    cidade = base["cidade"]
    repetida = cidade.duplicated(keep=False)
    nome = cidade.where(~repetida, cidade + " (" + base["sigla"] + ")")
    base["aeroporto"] = base["icao"].map(cfg.NOMES_CURTOS).fillna(nome)
    if base["aeroporto"].duplicated().any():
        raise ValueError("Há aeroportos com o mesmo nome de exibição.")
    base["id_aeroporto"] = range(1, len(base) + 1)
    return base[["id_aeroporto", "icao", "sigla", "aeroporto", "cidade", "uf", "regiao", "latitude", "longitude", "fuso"]]


def filtrar(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Aplica o recorte, uma regra por vez, e devolve quantos voos cada regra retirou."""
    regras = [
        ("Não é voo doméstico de passageiros ou misto", "tipo_linha = 'N'"),
        ("Voo não planejado (sem horário previsto)", "partida_prevista is not null and chegada_prevista is not null"),
        ("Sem assentos (carga ou deslocamento)", "coalesce(assentos, 0) > 0"),
        ("Origem igual ao destino", "origem <> destino"),
    ]
    con.execute("create or replace table voos as select * from vra")
    total = lambda: con.execute("select count(*) from voos").fetchall()[0][0]  # noqa: E731
    funil = {"Registros da ANAC": total()}
    for nome, condicao in regras:
        antes = total()
        con.execute(f"delete from voos where ({condicao}) is not true")
        funil[nome] = antes - total()
    antes = total()
    con.execute("create or replace table voos as select distinct * from voos")
    funil["Duplicados"] = antes - total()
    return funil


def fato_voos(con: duckdb.DuckDBPyConnection, aeroportos: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por voo planejado, no horário local da origem, com atrasos em minutos."""
    con.register("aeroportos", aeroportos)

    def atraso(previsto: str, real: str) -> str:
        minutos = f"datediff('minute', {previsto}, {real})"
        return f"case when {minutos} between {cfg.ATRASO_MIN_VALIDO} and {cfg.ATRASO_MAX_VALIDO} then {minutos} end"

    return con.sql(
        f"""with b as (
            select v.*, o.id_aeroporto as id_origem, d.id_aeroporto as id_destino,
                   v.partida_prevista + to_hours(o.fuso) as partida_local,
                   {atraso('partida_prevista', 'partida_real')} as atraso_partida,
                   {atraso('chegada_prevista', 'chegada_real')} as atraso_chegada
            from voos v join aeroportos o on o.icao = v.origem join aeroportos d on d.icao = v.destino)
        select cast(partida_local as date) as data, cast(hour(partida_local) as tinyint) as hora,
               empresa, cast(id_origem as smallint) as id_origem, cast(id_destino as smallint) as id_destino,
               cast(id_origem * 1000 + id_destino as integer) as id_rota,
               cast(assentos as smallint) as assentos,
               cast(situacao = 'CANCELADO' as tinyint) as cancelado,
               cast(atraso_partida as smallint) as atraso_partida_min,
               cast(atraso_chegada as smallint) as atraso_chegada_min
        from b where cast(partida_local as date) between date '{cfg.INICIO}' and date '{cfg.FIM}'
        order by data, empresa, id_origem, id_destino, hora"""
    ).df()


def dim_rota(fato: pd.DataFrame, aeroportos: pd.DataFrame) -> pd.DataFrame:
    a = aeroportos.set_index("id_aeroporto")
    rotas = fato[["id_rota", "id_origem", "id_destino"]].drop_duplicates().sort_values("id_rota")
    rotas["rota"] = [f"{a.at[o, 'sigla']} → {a.at[d, 'sigla']}" for o, d in zip(rotas["id_origem"], rotas["id_destino"])]
    rotas["rota_completa"] = [
        f"{a.at[o, 'aeroporto']} → {a.at[d, 'aeroporto']}" for o, d in zip(rotas["id_origem"], rotas["id_destino"])
    ]
    curto = {r.id_aeroporto: cfg.NOMES_ROTA.get(r.icao, r.aeroporto) for r in aeroportos.itertuples()}
    rotas["rota_cidades"] = [f"{curto[o]} → {curto[d]}" for o, d in zip(rotas["id_origem"], rotas["id_destino"])]
    return rotas[["id_rota", "rota", "rota_cidades", "rota_completa"]]


def dim_empresa(siglas: list[str]) -> pd.DataFrame:
    linhas = [(s, *cfg.EMPRESAS.get(s, (s, "Demais empresas"))) for s in sorted(siglas)]
    return pd.DataFrame(linhas, columns=["empresa", "nome", "grupo"])


def dim_calendario() -> pd.DataFrame:
    """Anos completos: a inteligência de tempo do DAX exige calendário sem buracos."""
    meses = "jan fev mar abr mai jun jul ago set out nov dez".split()
    dias = "seg ter qua qui sex sáb dom".split()
    d = pd.DataFrame({"data": pd.date_range(f"{cfg.INICIO.year}-01-01", f"{cfg.FIM.year}-12-31")})
    d["ano"] = d["data"].dt.year
    d["mes_num"] = d["data"].dt.month
    d["mes"] = d["mes_num"].map(lambda m: meses[m - 1])
    d["ano_mes_num"] = d["ano"] * 100 + d["mes_num"]
    d["ano_mes"] = d["mes"] + "/" + d["ano"].astype(str).str[2:]
    d["dia_semana_num"] = d["data"].dt.day_of_week + 1
    d["dia_semana"] = d["dia_semana_num"].map(lambda n: dias[n - 1])
    d["data"] = d["data"].dt.date
    return d


def dim_hora() -> pd.DataFrame:
    faixas = [(5, "Madrugada (0h–5h)"), (11, "Manhã (6h–11h)"), (17, "Tarde (12h–17h)"), (23, "Noite (18h–23h)")]
    linhas = []
    for h in range(24):
        ordem, (_, faixa) = next((i, f) for i, f in enumerate(faixas, 1) if h <= f[0])
        inicio = h // 3 * 3
        linhas.append((h, f"{h}h", faixa, ordem, f"{inicio}h–{inicio + 2}h", inicio))
    return pd.DataFrame(linhas, columns=["hora", "hora_rotulo", "periodo", "periodo_num", "faixa_3h", "faixa_3h_num"])


def ler_cadastro_aeroportos() -> pd.DataFrame:
    c = pd.read_csv(cfg.BRUTO / "airports.csv", keep_default_na=False, dtype=str)
    c = c[c["iso_country"] == "BR"]
    icao = c["icao_code"].where(c["icao_code"] != "", c["gps_code"])
    c["icao"] = icao.where(icao != "", c["ident"])
    c["iata"] = c["iata_code"].where(c["iata_code"] != "")
    c["latitude"] = c["latitude_deg"].astype(float)
    c["longitude"] = c["longitude_deg"].astype(float)
    return c[["icao", "iata", "latitude", "longitude"]]


def validar(fato: pd.DataFrame, aeroportos: pd.DataFrame, rotas: pd.DataFrame, empresas: pd.DataFrame) -> None:
    assert fato["data"].min() == pd.Timestamp(cfg.INICIO) and fato["data"].max() == pd.Timestamp(cfg.FIM)
    assert fato["data"].nunique() == (cfg.FIM - cfg.INICIO).days + 1, "há dias sem voo"
    assert set(fato["id_origem"]) | set(fato["id_destino"]) <= set(aeroportos["id_aeroporto"])
    assert rotas["id_rota"].is_unique and rotas["rota"].is_unique and rotas["rota_cidades"].is_unique
    assert set(fato["empresa"]) == set(empresas["empresa"])
    assert fato.loc[fato["cancelado"] == 1, "atraso_chegada_min"].isna().all(), "cancelado com atraso"


def main() -> None:
    cfg.PROCESSADO.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    ler_vra(con, (cfg.BRUTO / "VRA_*.csv").as_posix())
    funil = filtrar(con)
    aeroportos = dim_aeroporto(con, ler_cadastro_aeroportos())
    fato = fato_voos(con, aeroportos)
    rotas = dim_rota(fato, aeroportos)
    empresas = dim_empresa(list(fato["empresa"].unique()))
    validar(fato, aeroportos, rotas, empresas)
    funil["Data local fora do período"] = con.execute("select count(*) from voos").fetchall()[0][0] - len(fato)
    funil["Voos analisados"] = len(fato)

    tabelas = {
        "fato_voos": fato, "dim_aeroporto": aeroportos, "dim_rota": rotas, "dim_empresa": empresas,
        "dim_calendario": dim_calendario(), "dim_hora": dim_hora(),
    }
    fato["data"] = fato["data"].dt.date
    for nome, tabela in tabelas.items():
        tabela.to_parquet(cfg.PROCESSADO / f"{nome}.parquet", index=False, compression="snappy")
        print(f"{nome}: {len(tabela)} linhas")
    print("\nFunil:")
    for etapa, n in funil.items():
        print(f"  {etapa}: {n}")


if __name__ == "__main__":
    main()
