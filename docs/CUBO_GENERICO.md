# Cubo genérico por projeto — elo entre Modelagem e Produtos

## Objetivo

Tornar a BI Factory aplicável a qualquer assunto (contabilidade pública, folha de pagamento, contratos...). O fluxo é:

**Projeto → Conhecimento → Entrada de dados → Modelagem (cubo) → Produtos (Editor Visual 8507)**

Até esta entrega, o Editor Visual 8507 tinha fixas as dimensões `ano`/`bimestre` e as 7 medidas do RREO. Agora ele lê dimensões e medidas do **manifesto de um cubo aprovado** do projeto. O modo RREO continua sendo o padrão quando o produto não tem cubo vinculado, com o mesmo comportamento.

## Como usar

1. **Modelagem → Cubo do projeto.** Informe o nome, escolha o pacote de domínio (Genérico ou Contabilidade pública) e envie um CSV.
2. **Revisão dos papéis.** O sistema propõe sem IA, em segundos, o papel de cada coluna:
   - **dimensão**
   - **tempo**: uma dimensão só (`dim_tempo`), do dia ao ano; a fato guarda a chave do menor período
     (Ano, Mês e Dia em colunas separadas são juntados numa data só)
   - **medida**, que é somada
   - **documento/chave**: CPF/CNPJ mascarado, que gera a dimensão "Tipo de pessoa"
   - **atributo de detalhe**
   - **ignorar**

   Você pode corrigir papel, chave técnica, rótulo e se a dimensão aparece no editor.
3. **Construir cubo.** Grava `storage/working/projects/<projeto>/cubes/<cubo>/` com `manifest.json`, `cube.sqlite` (tabela `fato`) e o `source.csv` original. O status passa a ser **proposta**.
4. **Aprovar para produtos.** Exige confirmação explícita e o nome do responsável. Medidas e fórmulas não são publicadas automaticamente.
5. **Produtos.** Na ficha (ou em "Novo produto"), escolha **Fonte de dados (cubo aprovado)** e abra o Editor Visual. O editor oferece:
   - as dimensões e medidas do cubo;
   - escopo fixo, filtrável ou "todos" por dimensão;
   - filtros, KPIs, ranking, linhas, mapa de calor e tabela;
   - o botão **Exemplo**, que monta um painel inicial a partir do cubo.

   O layout salvo guarda o vínculo `cube: {project_id, id}`.

## Pacotes de domínio (`core/cube/packs.py`)

O núcleo não conhece o assunto. Um pacote acrescenta:

- **Conceitos**, com sinônimos de nome de coluna e padrão de valores. Exemplo: a coluna `Categoria` com `33903026` é reconhecida como natureza da despesa pelo padrão dos valores.
- **Derivações**, por exemplo:
  - natureza da despesa → categoria econômica, grupo e modalidade de aplicação;
  - fonte → grupo de fonte.
- **Hierarquias**: natureza, estrutura organizacional e fonte.
- **Medidas calculadas**, por exemplo:
  - `a_pagar = liquidado − pago`;
  - `% pago = pago ÷ empenhado`, recalculada depois da soma.

Para criar um pacote de folha de pagamento ou de contratos, basta acrescentar um dicionário em `PACKS`. Não é preciso mudar o núcleo, a API nem o editor.

## API (`scripts/bi_cube_api.py`)

| Método | Rota | Uso |
|---|---|---|
| GET | `/api/cube-packs` | Pacotes disponíveis |
| GET | `/api/cubes?approved=1` | Cubos de todos os projetos (o seletor de produtos usa só os aprovados) |
| GET | `/api/projects/<pid>/cubes` | Cubos do projeto |
| POST | `/api/projects/<pid>/cubes?name=&pack=&file=` | Corpo: CSV bruto (até 100 MB). Resultado: perfil e proposta (status rascunho) |
| GET | `/api/projects/<pid>/cubes/<cid>` | Manifesto |
| POST | `/api/projects/<pid>/cubes/<cid>/build` | `{"mapping":[...]}` → status proposta |
| POST | `/api/projects/<pid>/cubes/<cid>/approve` | `{"confirm":true,"by":"..."}` → status aprovado |
| POST | `/api/projects/<pid>/cubes/<cid>/query` | `{"dimensions":[],"measures":[],"filters":{},"limit":100}` |
| GET | `/api/projects/<pid>/cubes/<cid>/editor-rows` | Base do editor, agregada no grão das dimensões do editor, em formato colunar (somente cubo aprovado; senão 409) |

Os identificadores SQL vêm apenas do manifesto, validados por expressão regular. Os valores de filtro são sempre parâmetros.

## Segurança e dados pessoais

- O CPF é gravado no cubo apenas mascarado (`***.757.771-**`). O CNPJ de empresa aparece formatado.
- As amostras de colunas de documento são mascaradas no manifesto. O `source.csv` original fica só no storage local, que já é ignorado pelo Git.
- Não há dependência nova: o cubo usa SQLite, da biblioteca padrão.
- Nenhum dado sai da máquina e não há chamada de IA nesta etapa.

## Desempenho medido (CSV real de 43.639 linhas e 17 colunas, Codespaces-like de 2 CPUs)

| Etapa | Resultado |
|---|---|
| Perfil, proposta e construção do cubo | cerca de 9 s |
| `editor-rows` | 5.439 combinações em 0,3 s (cerca de 490 KB) |
| Totais conferidos contra a planilha | empenhado R$ 12.874.206.839,64 |

## Limites conhecidos

- **Entrada só em CSV.** XLSX e bancos entram em próxima etapa, reaproveitando `core/ingestion`.
- **Uma tabela fato por cubo.** Fatos múltiplos e dimensões conformadas ainda não existem.
- **Dimensões com mais de 400 membros não vão para o editor** (credor, por exemplo), para manter leve a base do navegador. Elas continuam consultáveis pela API.
- **Escopo do editor lista todas as dimensões.** Quando há muitas dimensões, a lista fica longa. Agrupá-la por hierarquia é a próxima melhoria de interface.
- **IA opcional ainda não ligada à proposta de papéis.** O refinamento por IA (Ollama local por padrão ou Claude via API quando autorizado no projeto) é a próxima etapa.
