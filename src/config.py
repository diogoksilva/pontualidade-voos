"""Parâmetros do projeto."""

from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
BRUTO = RAIZ / "data" / "raw"
PROCESSADO = RAIZ / "data" / "processed"

URL_VRA = "https://siros.anac.gov.br/siros/registros/diversos/vra"
URL_AEROPORTOS = "https://davidmegginson.github.io/ourairports-data/airports.csv"

INICIO, FIM = date(2025, 1, 1), date(2026, 10, 31)
MESES = [
    (ano, mes)
    for ano in range(INICIO.year, FIM.year + 1)
    for mes in range(1, 13)
    if (INICIO.year, INICIO.month) <= (ano, mes) <= (FIM.year, FIM.month)
]

# Voo pontual: chega (ou parte) com menos de 15 minutos de atraso, o padrão do setor aéreo.
LIMITE_ATRASO_MIN = 15
# Diferenças fora desta faixa são tratadas como erro de registro e ficam sem atraso calculado.
ATRASO_MIN_VALIDO, ATRASO_MAX_VALIDO = -120, 1440

# Nome de exibição e grupo. Quem não está aqui entra como "Demais empresas".
EMPRESAS = {
    "AZU": ("Azul", "Azul"),
    "TAM": ("LATAM", "LATAM"),
    "GLO": ("GOL", "GOL"),
    "ACN": ("Azul Conecta", "Demais empresas"),
    "PTB": ("Voepass (Passaredo)", "Demais empresas"),
    "PAM": ("Voepass (MAP)", "Demais empresas"),
    "ABJ": ("Abaeté", "Demais empresas"),
    "CQB": ("Apuí", "Demais empresas"),
    "SID": ("Sideral", "Demais empresas"),
    "PLS": ("Placar", "Demais empresas"),
    "AEB": ("Avion Express Brasil", "Demais empresas"),
    "ARN": ("Aeronexus", "Demais empresas"),
}

# Diferença em horas para Brasília. A ANAC publica tudo em horário de Brasília, mas
# "melhor hora para voar" só faz sentido no horário local do aeroporto.
FUSO_UF = {"AC": -2, "AM": -1, "MT": -1, "MS": -1, "RO": -1, "RR": -1}
# Exceções: Fernando de Noronha e o extremo oeste do Amazonas.
FUSO_AEROPORTO = {"SBFN": 1, "SBTT": -2, "SWEI": -2}

REGIAO_UF = {
    **dict.fromkeys(["AC", "AM", "AP", "PA", "RO", "RR", "TO"], "Norte"),
    **dict.fromkeys(["AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"], "Nordeste"),
    **dict.fromkeys(["DF", "GO", "MS", "MT"], "Centro-Oeste"),
    **dict.fromkeys(["ES", "MG", "RJ", "SP"], "Sudeste"),
    **dict.fromkeys(["PR", "RS", "SC"], "Sul"),
}

# Nomes curtos para cidades com mais de um aeroporto ou aeroportos em município vizinho.
NOMES_CURTOS = {
    "SBGR": "São Paulo (Guarulhos)",
    "SBSP": "São Paulo (Congonhas)",
    "SBKP": "Campinas (Viracopos)",
    "SBGL": "Rio de Janeiro (Galeão)",
    "SBRJ": "Rio de Janeiro (Santos Dumont)",
    "SBCF": "Belo Horizonte (Confins)",
    "SBCT": "Curitiba",
    "SBCY": "Cuiabá",
    "SBMO": "Maceió",
    "SBSG": "Natal",
    "SBJP": "João Pessoa",
    "SBCM": "Criciúma (Forquilhinha)",
    "SBZM": "Juiz de Fora (Goianá)",
    "SBIP": "Ipatinga",
    "SBJE": "Jericoacoara",
    "SBJI": "Ji-Paraná",
    "SBSJ": "São José dos Campos",
}

# Nome curto de cada aeroporto no rótulo das rotas ("Guarulhos → Uberlândia"). Nas cidades com
# mais de um aeroporto, vale o nome do aeroporto; nas demais, o nome de exibição.
NOMES_ROTA = {
    "SBGR": "Guarulhos",
    "SBSP": "Congonhas",
    "SBKP": "Viracopos",
    "SBGL": "Galeão",
    "SBRJ": "Santos Dumont",
    "SBCF": "Confins",
    "SBBH": "Pampulha",
}
