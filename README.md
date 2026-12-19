# Pontualidade dos voos no Brasil

Painel em Power BI sobre atrasos e cancelamentos dos voos domésticos de passageiros no Brasil,
com 1,45 milhão de voos de janeiro de 2025 a outubro de 2026. Ele mostra quais empresas,
aeroportos, rotas e horários mais atrasam, e qual a melhor hora para voar.

- **Dados:** [Voo Regular Ativo (VRA)](https://www.gov.br/anac/pt-br/acesso-a-informacao/dados-abertos/areas-de-atuacao/voos-e-operacoes-aereas/voo-regular-ativo-vra),
  da ANAC: um registro por voo, com horário previsto e real de partida e de chegada.
- **Ferramentas:** Python e SQL (DuckDB) para limpar os dados e montar o modelo; Power BI
  (modelo em estrela, DAX e Power Query) para o painel.
- **Pontual:** voo que chegou com menos de 15 minutos de atraso, o padrão internacional do
  setor aéreo. A ANAC, nos próprios registros, chama de pontual o voo com até 30 minutos de
  atraso. Por essa régua mais folgada, a pontualidade de 2026 (jan–out) seria 91,6%.

![Visão geral do painel](docs/img/1_visao_geral.png)

## Principais conclusões

1. **A pontualidade piorou em 2026.** De janeiro a outubro, 83,2% dos voos chegaram no
   horário, contra 86,3% no mesmo período de 2025 (−3,1 pontos percentuais). A queda
   aconteceu nas três grandes empresas: GOL (89,2% → 85,9%), Azul (86,5% → 84,5%) e
   LATAM (84,3% → 79,6%).
2. **A LATAM atrasa mais vezes, mas atrasa menos tempo.** Em 2026 ela teve a menor
   pontualidade das três grandes, mas o menor atraso médio entre os voos atrasados
   (38 minutos, contra 46 da GOL e 51 da Azul). Parte da diferença para a GOL vem da malha:
   22% dos voos da LATAM partem de Guarulhos, o aeroporto que mais atrasa, contra 12% dos
   da GOL. No período todo, a diferença entre as duas é de 5,6 pontos. Comparando só nas
   mesmas rotas, no mesmo horário e no mesmo mês, ela cai para 4,4 pontos, mas não
   desaparece.
3. **Guarulhos é o gargalo.** Em 2026, 29,3% dos voos que partiram de lá chegaram atrasados,
   o pior resultado entre os 15 maiores aeroportos. Congonhas vem em seguida, com 19,1%. As
   8 rotas que mais atrasam (com pelo menos 3 voos por dia) saem todas de Guarulhos. No
   período todo, as piores são Guarulhos → Uberlândia (30,6%) e Guarulhos → Manaus (30,1%).
   Só em 2026, Guarulhos → Manaus chega a 38,7%.
4. **Voar cedo é a melhor escolha.** Voos que partem entre 4h e 6h atrasam em 7% a 8% das
   vezes. Entre 18h e 19h, em 21% a 22%. O atraso se acumula ao longo do dia, porque cada avião
   faz vários voos seguidos. O pior momento da semana é a sexta-feira das 18h às 20h, com
   26,1% de atrasos, seguida de perto pela quinta no mesmo horário (25,6%).
5. **Dezembro de 2025 foi o pior mês da série, por causa do clima.** Só 73,2% dos voos
   chegaram no horário. Nos dias 10 e 11, um ciclone extratropical atingiu São Paulo e
   levou a 785 cancelamentos no país nesses dois dias, contra uma média de 38 por dia. Em 2026, o pior mês foi setembro: 79,5% no horário
   e 3,0% dos voos cancelados.

## O painel

São três páginas. Os filtros de ano, empresa e região mudam todos os gráficos da página.

| Página | Pergunta que responde |
|---|---|
| **Visão geral** | Como está a pontualidade do país e de cada empresa, comparada ao ano anterior? |
| **Empresas e aeroportos** | Onde os voos mais atrasam e como as empresas se comparam? |
| **Melhor hora para voar** | Em que horário e dia da semana o voo tem menos chance de atrasar? Quais rotas são piores e melhores? |

![Empresas e aeroportos](docs/img/2_empresas_aeroportos.png)

![Melhor hora para voar](docs/img/3_melhor_hora.png)

A explicação de cada gráfico e de cada medida DAX está em
[`docs/documentacao.md`](docs/documentacao.md).

## Como os dados foram tratados

Os arquivos da ANAC trazem 1.858.486 registros no período. O recorte, aplicado em
[`src/transformar.py`](src/transformar.py), deixa 1.448.455 voos:

| Regra | Voos retirados | Por quê |
|---|---:|---|
| Só voos domésticos | 378.090 | Nos voos internacionais, os "cancelamentos" são em boa parte horários reservados que não foram vendidos, e não voos cancelados |
| Só voos com horário previsto | 26.975 | Sem horário previsto não há como medir atraso |
| Só voos com assentos | 4.959 | Sem assentos, o voo não levou passageiros (carga ou deslocamento do avião) |
| Registros duplicados | 6 | Mesmo voo informado duas vezes |
| Fora do período | 1 | A data da partida, no horário local, fica fora de jan/2025 a out/2026 |

Outras decisões:

- **Horário local.** A ANAC informa os horários no horário de Brasília. Para a análise por
  hora, cada voo foi convertido para o horário local do aeroporto de partida. Um voo das
  6h em Manaus aparece às 6h, e não às 7h.
- **Atrasos absurdos.** Atrasos fora do intervalo de −2 a +24 horas foram tratados como
  erro de registro e ficam de fora do cálculo, sem retirar o voo da contagem.
- **Volume mínimo.** Rankings de aeroportos e rotas só mostram quem tem pelo menos 3 voos
  por dia, em média. Na análise por hora, só entram combinações com 100 voos ou mais. Sem
  isso, uma rota com 2 voos no ano poderia aparecer como "100% pontual".

## Modelo de dados

Modelo em estrela, com uma tabela de fatos (um registro por voo) e seis dimensões. O
aeroporto aparece duas vezes, como origem e como destino, para que os dois possam ser
filtrados ao mesmo tempo.

```mermaid
erDiagram
    Voos }o--|| Calendario : data
    Voos }o--|| Horario : hora
    Voos }o--|| Empresa : empresa
    Voos }o--|| Origem : id_origem
    Voos }o--|| Destino : id_destino
    Voos }o--|| Rota : id_rota
```

| Tabela | Linhas | Conteúdo |
|---|---:|---|
| Voos (fatos) | 1.448.455 | Data, hora local, empresa, origem, destino, rota, assentos, cancelado, atraso na partida e na chegada (min) |
| Calendário | 730 | Datas de 2025 e 2026, com ano, mês e dia da semana |
| Horário | 24 | Hora da partida, período do dia e faixa de 3 horas |
| Empresa | 12 | Nome e grupo (LATAM, Azul, GOL e demais) |
| Origem e Destino | 167 cada | Aeroporto, cidade, UF, região e coordenadas |
| Rota | 1.206 | Par origem → destino, com siglas (GRU → UDI) e nomes (Guarulhos → Uberlândia) |

As coordenadas e os códigos IATA dos aeroportos vêm do [OurAirports](https://ourairports.com/data/).

## Como reproduzir

Requer Python 3.12 e Power BI Desktop.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

python -m src.baixar        # baixa os 22 arquivos mensais da ANAC (cerca de 570 MB)
python -m src.transformar   # limpa os dados e grava as tabelas em data/processed
python -m unittest          # testes das regras de limpeza
```

Para abrir o painel não é preciso rodar nada disso: o Power BI lê as tabelas de
`data/processed` direto deste repositório.

1. Baixe o repositório (**Code > Download ZIP**) e descompacte.
2. Abra `powerbi/PontualidadeVoos.pbip` no Power BI Desktop.
3. Clique em **Atualizar**. Se o Power BI pedir credenciais para o endereço do GitHub,
   escolha **Anônimo** e **Conectar**.

## Estrutura

```
src/
  config.py          período, regras de limpeza, empresas, fusos e nomes de aeroportos
  baixar.py          download dos arquivos da ANAC e do cadastro de aeroportos
  transformar.py     limpeza, validações e montagem do modelo em estrela
tests/               testes das regras de limpeza
data/processed/      tabelas do modelo em parquet (lidas pelo Power BI)
powerbi/             projeto do Power BI (.pbip): modelo em TMDL e relatório em PBIR
docs/                documentação e imagens do painel
```

## Limitações

- O VRA informa o atraso, mas não o motivo (clima, controle de tráfego, manutenção).
- Os dados de 2026 vão até outubro. As comparações com 2025 usam sempre o mesmo período
  (janeiro a outubro), para não comparar um ano incompleto com um ano inteiro.
- As "demais empresas" somam só 2% dos voos. Os percentuais delas oscilam mais e servem
  apenas de referência.
