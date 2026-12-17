# Pergunta do gráfico (Editor Visual 8507 + cubo)

Cada gráfico de um produto ligado a um cubo guarda uma **pergunta**. O cubo responde no servidor
(`POST /api/projects/<pid>/cubes/<cid>/ask`, `core/cube/query.py::perguntar`); o ECharts só desenha
(`engine.js::buildQuestion`). Assim qualquer dimensão do cubo pode ser usada, inclusive as de muitos
valores (contrato, empenho), que não cabem nos filtros do editor.

| Campo | O que faz |
|---|---|
| Medida | soma da medida, média por lançamento, % do total, contagem de lançamentos ou **Nº de … (distintos)**, com combinação (ex.: Empenho + Ano, porque a numeração recomeça a cada ano) |
| Eixo (agrupar por) | 1 a 3 níveis (ex.: Ano › UG › Contrato) |
| Séries / cor por | quebra cada categoria por outra dimensão (o "Z" que faltava) |
| Ignorar em branco | tira "(não informado)" do eixo e das séries (ex.: empenho sem contrato) |
| Filtros deste gráfico | valores fixos por dimensão; os filtros da página valem nas demais dimensões (opcional) |
| Ordenar e limitar | todos (ordem natural ou por valor) ou os N maiores/menores — no total, nas séries ou **dentro de cada** nível do eixo; resto em "Demais" |
| Rótulo | o antigo Z: valor, categoria, nome da série ou nenhum |

Perguntas prontas: Evolução no tempo · Os N maiores de… · Os N maiores dentro de cada… · Composição · Indicador.

Exemplos (painel de exemplo do cubo): valor por ano com as 10 maiores UGs em séries + Demais; maiores
contratos do último ano; UGs com mais empenhos (distintos por ano); maior contrato de cada ano (tabela).

Compatibilidade: gráficos sem `question` (antigos e o RREO) continuam no modelo X/Y/Z anterior; dá para
alternar o modo no ECharts. "Demais" dentro de cada grupo só é calculado para somas e contagens.
