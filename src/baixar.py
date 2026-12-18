"""Baixa os arquivos mensais do Voo Regular Ativo (VRA), da ANAC, e o cadastro de aeroportos.

Uso: python -m src.baixar
"""

from pathlib import Path
from urllib.request import urlopen

from src.config import BRUTO, MESES, URL_AEROPORTOS, URL_VRA


def baixar(url: str, destino: Path) -> None:
    if destino.exists() and destino.stat().st_size > 0:
        print(f"{destino.name}: já existe")
        return
    parcial = destino.with_suffix(".parcial")
    with urlopen(url, timeout=300) as resposta, open(parcial, "wb") as arquivo:
        while bloco := resposta.read(1 << 20):
            arquivo.write(bloco)
    parcial.replace(destino)  # só vira definitivo se o download terminou
    print(f"{destino.name}: baixado")


def main() -> None:
    BRUTO.mkdir(parents=True, exist_ok=True)
    for ano, mes in MESES:
        nome = f"VRA_{ano}_{mes:02d}.csv"
        baixar(f"{URL_VRA}/{ano}/{nome}", BRUTO / nome)
    baixar(URL_AEROPORTOS, BRUTO / "airports.csv")


if __name__ == "__main__":
    main()
