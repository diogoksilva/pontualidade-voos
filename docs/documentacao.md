# Documentação do projeto

Este documento explica como o painel foi construído: de onde vêm os dados, como foram
tratados, como o modelo está organizado, o que cada medida DAX calcula e como ler cada
gráfico. A visão geral e as conclusões estão no [README](../README.md).

**Sumário**

1. [Perguntas que o painel responde](#1-perguntas-que-o-painel-responde)
2. [Caminho dos dados](#2-caminho-dos-dados)
3. [Regras de tratamento](#3-regras-de-tratamento)
4. [Modelo de dados](#4-modelo-de-dados)
5. [Medidas DAX](#5-medidas-dax)
6. [Páginas e gráficos](#6-páginas-e-gráficos)
7. [Como os números foram conferidos](#7-como-os-números-foram-conferidos)
8. [Decisões de método](#8-decisões-de-método)
9. [Limitações](#9-limitações)

---

## 1. Perguntas que o painel responde

1. A pontualidade dos voos no Brasil está melhorando ou piorando?
2. Quais empresas e aeroportos atrasam mais?
3. Qual é a melhor hora e o melhor dia da semana para voar?
4. Quais rotas mais e menos atrasam?

Cada página do painel responde a uma ou duas dessas perguntas.

## 2. Caminho dos dados

```
ANAC (22 arquivos CSV mensais)  ─┐
                                 ├─> src/baixar.py ─> data/raw/
OurAirports (cadastro)          ─┘
                                        │
                                        ▼
                     src/transformar.py (DuckDB + pandas)
                     limpeza, horário local, validações
                                        │
                                        ▼
                     data/processed/*.parquet (modelo em estrela)
                                        │
                                        ▼
                     Power BI: Power Query lê os parquet,
                     DAX calcula as medidas, relatório com 3 páginas
```

- **ANAC, Voo Regular Ativo (VRA):** um registro por voo, com empresa, número do voo,
  aeroportos de origem e destino, horários previstos e reais, situação (realizado ou
  cancelado) e número de assentos. Os horários estão no horário de Brasília.
- **OurAirports:** cadastro mundial de aeroportos, usado para trazer o código IATA (GRU,
  CGH) e as coordenadas de cada aeroporto. A ANAC identifica os aeroportos pelo código
  ICAO (SBGR, SBSP).

A limpeza é feita em Python com SQL (DuckDB), e não no Power Query. Assim, as regras
ficam testadas ([`tests/test_transformar.py`](../tests/test_transformar.py)) e o Power BI
recebe tabelas prontas e leves: 7 MB em parquet, contra 570 MB dos CSV originais.

## 3. Regras de tratamento

### Quais voos entram

| Regra | Registros | Motivo |
|---|---:|---|
| Registros da ANAC, jan/2025 a out/2026 | 1.858.486 | |
| Retira voos que não são domésticos | −378.090 | Nos voos internacionais, a ANAC registra como "cancelados" muitos horários reservados que não chegaram a ser vendidos. A Iberia, por exemplo, passa de cerca de 6 para cerca de 400 cancelamentos por mês. Isso distorceria a taxa de cancelamento |
| Retira voos sem horário previsto | −26.975 | Voos extras, sem horário planejado, não têm como ser pontuais ou atrasados |
| Retira voos sem assentos | −4.959 | Voos sem passageiros (carga ou deslocamento do avião) |
| Retira registros duplicados | −6 | Mesmo voo informado duas vezes |
| Retira voos fora do período | −1 | A data da partida, no horário local, fica fora de jan/2025 a out/2026 |
| **Voos analisados** | **1.448.455** | |

### Como o atraso é medido

- **Atraso na chegada** = chegada real − chegada prevista, em minutos. Valor negativo
  significa que o voo chegou adiantado.
- **Pontual** = chegou com **menos de 15 minutos** de atraso. É o padrão internacional
  do setor aéreo. A ANAC usa outra régua nos próprios registros (ver a seção 8).
- **Voos cancelados** não têm atraso. Eles contam para a taxa de cancelamento, mas ficam
  fora da pontualidade.
- **Atrasos absurdos** (antes de −2 horas ou depois de +24 horas) são tratados como erro de
  registro: o atraso fica em branco, mas o voo continua na contagem de voos planejados.

### Horário local

O painel diz "a melhor hora para voar é às 5h". Para isso ser verdade em todo o país, a
hora precisa ser a do relógio do aeroporto de partida. Por isso cada voo é convertido do
horário de Brasília para o horário local da origem:

| Fuso | Onde |
|---|---|
| −2 h | Acre e aeroportos do extremo oeste do Amazonas |
| −1 h | Amazonas, Mato Grosso, Mato Grosso do Sul, Rondônia e Roraima |
| +1 h | Fernando de Noronha |

O teste `test_atraso_e_hora_local` confere esse cálculo com um voo de Manaus.

### Validações automáticas

Antes de gravar as tabelas, `validar()` confere que:

- o período vai de 1º de janeiro de 2025 a 31 de outubro de 2026, sem nenhum dia faltando;
- todo aeroporto dos voos está no cadastro de aeroportos;
- não há rota repetida;
- toda empresa dos voos está na tabela de empresas;
- nenhum voo cancelado tem atraso.

Se alguma regra falhar, o script para com erro, em vez de gerar um painel com números
errados.

## 4. Modelo de dados

### Por que um modelo em estrela

A tabela de fatos (Voos) guarda só números e chaves, uma linha por voo. As descrições
(nome do aeroporto, região, nome da empresa, mês) ficam nas dimensões. Isso deixa o
modelo menor e mais rápido, e é o formato que o Power BI espera para que os filtros
funcionem de forma previsível.

### Tabelas

| Tabela | Linhas | Colunas visíveis | Observação |
|---|---:|---|---|
| **Voos** | 1.448.455 | nenhuma (só medidas usam) | data, hora, empresa, id_origem, id_destino, id_rota, assentos, cancelado, atraso_partida_min, atraso_chegada_min |
| **Calendário** | 730 | Data, Ano, Mês, Ano-mês, Dia da semana | Anos completos (2025 e 2026), exigência das funções de comparação com o ano anterior |
| **Horário** | 24 | Hora da partida, Período do dia, Faixa de 3h | |
| **Empresa** | 12 | Empresa aérea, Grupo | Grupo junta as empresas pequenas em "Demais empresas" |
| **Origem** | 167 | Origem, sigla, cidade, UF, região, latitude, longitude | Mesma lista de aeroportos que Destino |
| **Destino** | 167 | Destino, sigla, cidade, UF, região, latitude, longitude | |
| **Rota** | 1.206 | Rota (GRU → MAO), Rota (cidades) (Guarulhos → Manaus), Rota completa (São Paulo (Guarulhos) → Manaus) | |
| **_Medidas** | – | – | Tabela vazia que só guarda as medidas, organizadas em pastas |

### Relacionamentos

Todos são de muitos para um, com filtro em uma direção (da dimensão para os fatos):

| De (Voos) | Para |
|---|---|
| data | Calendário[Data] |
| hora | Horário[hora] |
| empresa | Empresa[empresa] |
| id_origem | Origem[id_aeroporto] |
| id_destino | Destino[id_aeroporto] |
| id_rota | Rota[id_rota] |

**Por que Origem e Destino são tabelas separadas:** um voo tem dois aeroportos. Se houvesse
só uma tabela de aeroportos, ela teria duas ligações com a tabela de voos e o Power BI só
deixaria uma ativa. Com duas cópias (técnica chamada de *role-playing dimension*), é
possível filtrar "saindo de Brasília" e "chegando em Salvador" ao mesmo tempo, como faz a
página 3.

### Configurações

- **Data/hora automática desligada:** o Power BI cria uma tabela de datas escondida para
  cada coluna de data. Como o modelo tem o próprio Calendário, isso só pesaria o arquivo.
- **Idioma pt-BR:** números com vírgula decimal e meses em português.
- **Colunas ordenadas:** Mês, Dia da semana, Hora e Faixa de 3h são ordenadas por uma
  coluna numérica escondida, para que "fev" venha depois de "jan" e não em ordem alfabética.
- **Parâmetro `PastaDados`:** caminho da pasta com os parquet. Quem baixar o projeto só
  precisa trocar esse parâmetro.

## 5. Medidas DAX

As medidas ficam na tabela `_Medidas`, em quatro pastas. Cada uma tem uma descrição, que
aparece ao passar o mouse sobre ela no painel de campos do Power BI.

### Pasta 1. Volume

| Medida | O que calcula | Fórmula |
|---|---|---|
| **Voos planejados** | Total de voos no filtro | `COUNTROWS(Voos)` |
| **Voos cancelados** | Voos que não aconteceram | `SUM(Voos[cancelado])` (a coluna vale 1 ou 0) |
| **Voos realizados** | Voos que decolaram | `[Voos planejados] - [Voos cancelados]` |
| **% Cancelamento** | Parcela dos voos planejados que foi cancelada | `DIVIDE([Voos cancelados], [Voos planejados])` |

`DIVIDE` é usado no lugar de `/` porque devolve vazio, e não erro, quando o denominador é
zero (um filtro sem voos, por exemplo).

### Pasta 2. Pontualidade

**% Pontualidade**, a medida principal:

```dax
VAR Medidos = COUNT(Voos[atraso_chegada_min])
VAR Pontuais =
    CALCULATE(
        COUNT(Voos[atraso_chegada_min]),
        KEEPFILTERS(Voos[atraso_chegada_min] < 15)
    )
RETURN DIVIDE(Pontuais, Medidos)
```

- `COUNT` conta só as linhas com atraso preenchido. Assim, voos cancelados e atrasos
  absurdos ficam fora do denominador automaticamente.
- `KEEPFILTERS` faz a condição "menos de 15 minutos" se somar aos filtros que já existem
  (ano, empresa, aeroporto), em vez de substituí-los.

| Medida | O que calcula |
|---|---|
| **% Pontualidade na partida** | Mesma lógica, com o atraso na decolagem. Mostra se o atraso nasce no solo ou no ar |
| **% Voos atrasados** | `1 - [% Pontualidade]`. É a mesma informação vista pelo outro lado, usada nos rankings ("quem mais atrasa") |
| **Voos atrasados** | Quantidade de voos com 15 minutos ou mais de atraso na chegada |
| **% Atraso de 1h ou mais** | Parcela dos voos com 60 minutos ou mais de atraso. Separa o atraso que incomoda do que faz perder conexão |
| **Atraso médio dos atrasados (min)** | Média de minutos de atraso, **só entre os voos atrasados**. Se incluísse os pontuais (muitos com atraso zero ou negativo), a média pareceria pequena e não diria nada |

### Pasta 3. Comparações

**% Pontualidade ano anterior:** mesmo período do ano anterior, para o cartão e a tabela.

```dax
VAR UltimoDia = CALCULATE(MAX(Voos[data]), REMOVEFILTERS())
VAR DiasComDados =
    CALCULATETABLE(
        VALUES('Calendário'[Data]),
        KEEPFILTERS('Calendário'[Data] <= UltimoDia)
    )
RETURN
    IF(
        HASONEVALUE('Calendário'[Ano]),
        CALCULATE([% Pontualidade], SAMEPERIODLASTYEAR(DiasComDados))
    )
```

- Os dados de 2026 vão até 31 de outubro. Se a comparação usasse 2025 inteiro, dezembro de
  2025 (o pior mês, por causa do ciclone) entraria só de um lado. Por isso a medida corta
  o período no último dia com dados: 2026 é comparado com janeiro a outubro de 2025.
- `HASONEVALUE` devolve vazio quando há mais de um ano no filtro, porque "ano anterior" só
  faz sentido para um ano.
- `SAMEPERIODLASTYEAR` exige um calendário com anos completos, por isso o Calendário tem
  730 dias, mesmo sem dados em novembro e dezembro de 2026.

| Medida | O que calcula |
|---|---|
| **% Pontualidade ano anterior (ano todo)** | Mesmo mês do ano anterior, sem o corte no último dia. Usada no gráfico de linhas, em que cada ponto já é um mês e a linha cinza deve mostrar 2025 inteiro |
| **Variação da pontualidade (p.p.)** | Diferença entre o ano selecionado e o anterior, em pontos percentuais. De 86,3% para 83,2% são −3,1 p.p. (e não −3,6%, que seria a variação relativa) |
| **% Pontualidade Brasil** | Pontualidade do país no mesmo período, ignorando os filtros de empresa, aeroporto, rota e horário (`REMOVEFILTERS`). Serve de régua para comparar um item com a média |
| **% Voos atrasados Brasil** | `1 - [% Pontualidade Brasil]` |
| **Diferença para o Brasil (p.p.)** | Quanto um item está acima ou abaixo da média do país |

### Pasta 4. Apoio ao painel

São medidas que não são indicadores por si só, mas controlam o que cada gráfico mostra.

**Filtros de volume mínimo**

| Medida | Regra | Por quê |
|---|---|---|
| **Tem volume mínimo** | Vale 1 quando o item tem, em média, 3 voos por dia ou mais no período | Um aeroporto com 2 voos no ano pode ter 0% ou 100% de atrasos por acaso. A regra tira esses casos dos rankings e do mapa |
| **% Atrasados (volume mínimo)** | `% Voos atrasados` só quando `Tem volume mínimo = 1` | Base dos rankings de rotas |
| **% Atrasados (mín. 100 voos)** | `% Voos atrasados` só com 100 voos ou mais | Usada nos gráficos por hora e dia. Sem ela, ao filtrar Brasília, a hora 2h aparecia como a melhor, com 0% de atraso, porque teve só 3 voos |

**Rankings**

| Medida | Regra |
|---|---|
| **% Atrasados (15 maiores aeroportos)** | Mostra o valor só para os 15 aeroportos de origem com mais voos (`RANKX` por volume). O gráfico fica legível e o filtro de região continua funcionando: ao escolher "Sul", aparecem os 15 maiores do Sul |
| **% Atrasados (8 piores rotas)** | Ordena as rotas com volume mínimo pela % de atrasos, do maior para o menor, e mostra as 8 primeiras |
| **% Atrasados (8 melhores rotas)** | Mesma lógica, do menor para o maior. O `FILTER` antes do `RANKX` tira as rotas sem volume mínimo, senão elas (vazias) ocupariam as primeiras posições |

O `RANKX` percorre a tabela `Rota` inteira (`ALLSELECTED(Rota)`), e não uma coluna. Assim o
ranking funciona com qualquer coluna de rota no eixo do gráfico, seja a de siglas, seja a
de nomes.

**Dica dos gráficos de rotas**

| Medida | O que mostra |
|---|---|
| **Aeroportos da rota** | Nome completo dos aeroportos, por exemplo "São Paulo (Guarulhos) → Manaus" |
| **Siglas da rota** | Códigos IATA, por exemplo "GRU → MAO" |

`ALLSELECTED` dentro do `RANKX` faz o ranking respeitar os filtros da página. Se o usuário
escolhe "Origem: Brasília", o ranking passa a ser das rotas que saem de Brasília.

**Mapa**

| Medida | Regra |
|---|---|
| **Longitude no mapa** e **Latitude no mapa** | Coordenadas do aeroporto, só quando ele tem volume mínimo. Sem coordenada, o ponto não aparece |

**Textos dos cartões**

| Medida | Exemplo do que mostra |
|---|---|
| **Texto pontualidade** | "−3,1 p.p. vs. ano anterior" |
| **Texto voos** | "+1,0% vs. ano anterior" |
| **Texto cancelamento** | "ano anterior: 1,7%" |
| **Texto atraso 1h** | "ano anterior: 2,5%" |
| **Texto atraso médio** | "só entre os voos atrasados" |

Quando não há ano anterior (filtro em 2025, primeiro ano da série), os textos mostram "sem
ano anterior", em vez de um campo vazio. `FORMAT(..., "pt-BR")` garante a vírgula decimal.

**Cores**

As cores são definidas por medidas e aplicadas com **formatação condicional > valor do
campo**. Assim a regra fica no modelo, documentada, e não espalhada em cada gráfico.

| Medida | Regra |
|---|---|
| **Cor empresa** | Cor fixa por grupo: LATAM vermelho, Azul azul, GOL amarelo, demais cinza. A cor segue a empresa em qualquer filtro |
| **Cor aeroporto** | Azul quando o aeroporto atrasa mais que a média do país, cinza quando não |
| **Cor variação** | Verde quando a pontualidade melhorou, vermelho quando piorou, cinza quando não há comparação |
| **Cor mapa** | Seis tons de azul, do claro (até 12% de atrasos) ao escuro (24% ou mais) |
| **Cor calor** | Seis tons de azul para a matriz de dia e horário. Célula sem 100 voos fica branca |
| **Cor texto calor** | Texto branco nas células escuras, para manter a leitura |
| **Cor horário** | Azul nas 3 horas com menos atrasos, vermelho nas 3 com mais, cinza nas demais. Horas com menos de 100 voos ficam de fora do ranking |

As cores das empresas foram testadas para daltonismo: os quatro tons continuam distintos
para quem não diferencia vermelho e verde.

## 6. Páginas e gráficos

Todas as páginas têm o mesmo cabeçalho, com botões para navegar entre elas, a mesma linha
de filtros e a fonte dos dados no rodapé.

### Página 1. Visão geral

![Visão geral](img/1_visao_geral.png)

**Filtros:** Ano (abre em 2026), Empresa (grupo) e Região do aeroporto de partida. O filtro
de ano é sincronizado com a página 2: escolher 2025 aqui muda as duas.

| Gráfico | O que mostra | Como ler |
|---|---|---|
| **Cinco cartões** | Pontualidade, voos planejados, cancelamento, atraso de 1h ou mais e atraso médio | O número grande é o ano selecionado. A linha de baixo compara com o mesmo período do ano anterior. No cartão de pontualidade, a linha fica vermelha quando piorou e verde quando melhorou |
| **Pontualidade por mês** (linhas) | `% Pontualidade` do ano selecionado (azul) e do ano anterior (cinza), mês a mês | O eixo começa em 70% para que as diferenças apareçam; o subtítulo avisa isso. A queda de dez/25 é o ciclone em São Paulo |
| **Pontualidade por empresa** (barras) | `% Pontualidade` por grupo, ordenado do melhor para o pior | Cada empresa tem sempre a mesma cor. Ao passar o mouse, aparecem o número de voos e a variação |
| **Cancelamento por mês** (colunas) | `% Cancelamento` mês a mês no ano selecionado | Mostra se algum mês fugiu do padrão (setembro de 2026, com 3,0%) |
| **Destaques de 2026** | Texto com as três conclusões principais | É um texto fixo, escrito a partir dos dados. Não muda com os filtros |

**Por que linhas para os meses:** o objetivo é ver a tendência e comparar dois anos no
mesmo eixo, e a linha mostra isso melhor que colunas lado a lado.

### Página 2. Empresas e aeroportos

![Empresas e aeroportos](img/2_empresas_aeroportos.png)

**Filtros:** os mesmos da página 1.

| Gráfico | O que mostra | Como ler |
|---|---|---|
| **Onde os voos mais atrasam** (mapa) | Um ponto por aeroporto de partida com pelo menos 3 voos por dia. A cor é a `% Voos atrasados` | Quanto mais escuro, mais atrasa. Ao passar o mouse, aparecem o nome, a % e o número de voos |
| **Voos atrasados nos 15 maiores aeroportos** (barras) | `% Atrasados (15 maiores aeroportos)`, do pior para o melhor | Barra azul: atrasa mais que a média do país. Cinza: igual ou abaixo. Guarulhos lidera, com 29,3% em 2026 |
| **Comparação entre empresas** (tabela) | Pontualidade no ano anterior e no selecionado, variação, cancelamento e atraso médio | A variação fica vermelha quando piorou. Dá para ver que a LATAM tem a menor pontualidade, mas o menor atraso médio |

**Como o mapa foi feito:** os mapas nativos do Power BI dependem de um serviço online e,
no Power BI Desktop, de uma opção de segurança que vem desligada. Para o painel funcionar
em qualquer computador, o mapa é um gráfico de
dispersão: longitude no eixo X, latitude no eixo Y e o contorno do Brasil (dados do IBGE)
como imagem de fundo, com os eixos fixos nos limites do país. Os pontos têm o mesmo
tamanho e a cor mostra a % de atrasos. Com bolhas proporcionais ao número de voos,
Congonhas e Viracopos cobriam Guarulhos.

### Página 3. Melhor hora para voar

![Melhor hora para voar](img/3_melhor_hora.png)

**Filtros:** Ano (abre em "Todos", para ter mais voos por hora), Origem e Destino. Com
Origem e Destino, o usuário vê a melhor hora para a própria viagem, por exemplo Brasília →
Salvador.

| Gráfico | O que mostra | Como ler |
|---|---|---|
| **Chance de chegar atrasado, por hora da partida** (colunas) | `% Atrasados (mín. 100 voos)` para cada hora, no horário local | Azul: as 3 horas com menos atrasos. Vermelho: as 3 com mais. No país, o melhor é sair entre 4h e 6h (7% a 8%) e o pior, às 18h, 19h e 23h (21% a 22%) |
| **Dia da semana e horário** (matriz) | % de atrasados por dia da semana e faixa de 3 horas | Funciona como mapa de calor: quanto mais escuro, pior. A sexta das 18h às 20h é a pior combinação (26,1%), seguida da quinta no mesmo horário (25,6%) |
| **Rotas que mais atrasam** (barras vermelhas) | As 8 rotas com maior % de atrasos, com pelo menos 3 voos por dia. O rótulo usa o nome curto dos aeroportos; a dica mostra o nome completo e as siglas | Sem filtro, todas saem de Guarulhos |
| **Rotas que menos atrasam** (barras azuis) | As 8 rotas com menor % de atrasos, mesma regra | Várias passam por Brasília. Santos Dumont → Brasília é a melhor, com 6,8% |

**Por que a % de atrasados, e não a de pontualidade, nesta página:** a pergunta é "qual a
chance de eu atrasar?". Barras maiores para o pior resultado são lidas mais rápido.

**Por que faixas de 3 horas na matriz:** com 24 colunas e 7 linhas, muitas células ficariam
com poucos voos. Em faixas de 3 horas, a matriz fica legível e cada célula tem volume para
ser confiável.

## 7. Como os números foram conferidos

Os principais resultados do painel foram calculados também em Python (DuckDB), direto nos
parquet, e comparados com as medidas DAX, com e sem filtros:

| Verificação | Python | Power BI |
|---|---:|---:|
| Pontualidade geral (jan/25 a out/26) | 84,2% | 84,2% |
| Pontualidade jan–out 2025 | 86,3% | 86,3% |
| Pontualidade jan–out 2026 | 83,2% | 83,2% |
| LATAM em 2026 | 79,6% | 79,6% |
| Voos atrasados em Guarulhos, 2026 | 29,3% | 29,3% |
| Pior rota (Guarulhos → Uberlândia) | 30,6% | 30,6% |
| Melhor rota (Santos Dumont → Brasília) | 6,8% | 6,8% |

Depois, uma auditoria independente refez o recorte direto nos CSVs brutos da ANAC, sem usar
o código do projeto, e recalculou todos os números do README. Ela também confirmou que:

- os 22 arquivos têm o mesmo cabeçalho e somam 1.858.486 registros;
- a ANAC grava os horários no horário de Brasília (as durações previstas de ida e volta,
  como Guarulhos ↔ Manaus, são iguais), o que justifica converter para o horário local;
- o atraso calculado bate, faixa por faixa, com a classificação da própria ANAC ("Pontual",
  "Atraso 30-60" etc.);
- há só 24 voos repetidos por duas empresas e 4 voos com dois registros (um realizado e
  um cancelado), um efeito desprezível no resultado.

Também foram testados os casos de borda: filtro em 2025 (os textos mostram "sem ano
anterior"), região Norte, região Sul e Origem = Brasília (ranking de horas e rotas).

## 8. Decisões de método

**Por que medir na chegada, e não na partida?**
Para o passageiro, o que importa é a hora em que chega. Além disso, 21% dos voos que
partiram atrasados conseguiram chegar no horário, recuperando o tempo no ar. A
pontualidade na partida está disponível como medida, para quem quiser comparar.

**Por que 15 minutos?**
É o limite usado pelas consultorias de aviação (como OAG e Cirium), pelo Departamento de
Transportes dos EUA e pela maioria dos estudos. Usar o mesmo limite permite comparar com
outras fontes. A ANAC, nos próprios registros, chama de pontual o voo com até 30 minutos de
atraso. Por essa régua, a pontualidade de jan–out cairia menos: de 93,3% em 2025 para
91,6% em 2026.

**Por que tirar os voos internacionais?**
Os cancelamentos internacionais registrados no VRA incluem horários reservados que não
foram vendidos, e não só voos cancelados de fato. Misturá-los com os domésticos inflaria a
taxa de cancelamento sem refletir o que o passageiro vive.

**A LATAM é pior porque voa mais em Guarulhos?**
Em parte. 22% dos voos da LATAM partem de Guarulhos, contra 12% dos da GOL. Para separar
o efeito da malha, as duas foram comparadas só nas mesmas rotas, no mesmo horário e no
mesmo mês: a diferença cai de 5,6 para 4,4 pontos (média das diferenças em cada
combinação de rota, hora e mês, pesada pelo número de voos). Ou seja, a malha explica
cerca de um quinto da diferença, e o restante vem da própria operação.

**Por que comparar com "o mesmo período do ano anterior"?**
Os dados de 2026 vão até outubro. Comparar 10 meses de 2026 com 12 meses de 2025 misturaria
a diferença real com a diferença de calendário, ainda mais porque dezembro de 2025 foi um
mês atípico.

**Por que limpar os dados em Python, e não no Power Query?**
As regras de limpeza ficam testadas, versionadas no Git e reproduzíveis sem abrir o Power
BI. O Power BI recebe só o que precisa, em parquet, e o arquivo abre rápido.

**Por que o projeto está em .pbip, e não em .pbix?**
O formato de projeto do Power BI salva o modelo (TMDL) e o relatório (PBIR) como arquivos
de texto. No GitHub, dá para ler cada medida e ver o que mudou entre versões.

## 9. Limitações

- O VRA informa o atraso, mas não o motivo. Não é possível separar clima, controle de
  tráfego aéreo e problemas da própria empresa.
- O painel trata cada voo de forma independente. Um passageiro com conexão sente o atraso
  do primeiro voo no segundo, e isso não aparece aqui.
- As "demais empresas" somam 2% dos voos e incluem empresas regionais com operação muito
  diferente das grandes (taxas de cancelamento acima de 10%). Os números delas oscilam
  mais e servem apenas de referência.
- O texto "Destaques de 2026" é fixo. Se os dados forem atualizados, ele precisa ser
  revisto.
