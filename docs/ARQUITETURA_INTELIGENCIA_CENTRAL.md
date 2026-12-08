# BI Factory SEPPE — inteligência orientada pelo conhecimento

## Decisão de produto (08/12/2026)

O usuário solicitou interromper o ciclo de ajustes específicos de planilhas, preservar o trabalho anterior e provar uma inteligência central antes de mudar novamente a aplicação. O objetivo não é expor motores técnicos, mas reduzir o esforço do usuário para compreender material desconhecido e produzir informação utilizável.

A experiência desejada tem cinco áreas: Conhecimento, Entrada de dados, Modelagem, Produtos, Publicação. O chat é uma interface para aquisição e consulta de conhecimento, não uma interface para configurar cada algoritmo. Nenhum passo deve ser considerado homologado apenas por compilação ou regressão unitária.

## Estado e isolamento

Branch experimental: `lab/inteligencia-central-20261208`, ancestral `553cf9684782d5b4b35c1a1c8d7443094c725399`. O código operacional, o checkout do Codespaces, o acervo e as portas 8505/8506/8507 não serão alterados por esta prova. Não instalar a Modelagem V2 anterior por causa desta fase. Não enviar documentos, planilhas, registros pessoais ou conteúdo de conversas reais a um modelo hospedado externamente. Não usar Codex nem exigir novos procedimentos manuais de instalação durante o laboratório.

## Contratos de arquitetura

- Memória: escopo por projeto e sessão. Ensinamentos explícitos do usuário, trechos documentais, observações de dados e hipóteses devem ser distinguíveis. Histórico conversacional auxilia referências; respostas do modelo não viram evidência por si mesmas. Registrar fonte, versão e trecho literal. Revisar conflitos, vigência e desativação de documentos. Não confundir recuperação com treinamento dos pesos.
- Interpretador: o modelo de linguagem propõe entidades, atributos, eventos, relações, fatos, dimensões, medidas, indicadores e regras. Não limitar o vocabulário a contabilidade. Nome de campo, tipo físico, papel semântico, valor de dado e papel analítico são conceitos diferentes. Relações, cardinalidades e fórmulas precisam de evidência; substantivos/verbos são pistas, não regras absolutas.
- Orquestrador: reutilizar os leitores e motores existentes para observar, transformar, verificar e executar. Separar planos candidatos de ações; nenhum SQL/DDL, publicação, transferência externa ou modificação destrutiva por texto do modelo. Preservar originais e linhagem. O modelo não deve fazer aritmética fiscal por aproximação: o motor analítico calcula e reconcilia.
- Pesquisa: futuramente o orquestrador identifica lacunas e propõe consultas; para contabilidade priorizar os conectores oficiais já existentes. Consultas públicas só com termos não sensíveis, não valores/identificadores de pessoas. Registrar material e versão recuperados. Não afirmar vigência ou verdade só pela presença em um documento.
- Experiência: apresentar um resultado de negócio integrado e explicar apenas as ambiguidades que mudam o resultado. Detalhes técnicos em área avançada. Perguntas ao usuário devem ser pontuais, não reescrever o dicionário.

## Provas de aceitação, em ordem

| Porta | Teste | Critério mínimo |
| --- | --- | --- |
| 1. Memória | Ensinar informação fictícia desconhecida, fechar SQLite, retomar em sessão nova e fazer pergunta subsequente. Incluir outro projeto e documentos revisados. | Recuperar a informação correta, atribuí-la à fonte, não misturar projetos nem tratar respostas da IA como fatos. Depois ampliar para sinônimos, memória de correções e fontes conflitantes. |
| 2. Compreensão | Textos sintéticos de dois negócios diferentes; depois documentos inéditos, longos, com relações, atributos, medidas e regras. | Avaliar elementos, relações direcionais e significado contra referência humana; rejeitar citações inventadas, sem lista de respostas no prompt. Medir acertos e omissões, não só JSON válido. |
| 3. Entrada | Planilha original de receitas PMCG, e conjunto independente de formatos: matriz temporal, eventos por linha, cabeçalhos multiníveis, múltiplas abas. Mais tarde PDF OCR, API, banco. | Reconhecer estrutura e significado sem explicação campo a campo; verificar períodos e unidades, distinguir cabeçalho/valor/total/detalhe, preservar original e reconciliar. Não ajustar teste apenas para a planilha já conhecida. |
| 4. Modelagem | Produzir proposta relacional/multidimensional e contrato lógico coerente. | Grão, chaves, relações, aditividade e totais verificados pelo motor analítico; nenhuma cardinalidade inventada, sem duplicação de totais. Somente dúvida de negócio relevante requer confirmação. |
| 5. Produto | Gerar um dashboard simples a partir do modelo e reconciliar números com a origem. | Indicadores corretos, filtros temporais consistentes, esforço manual inferior ao Excel; publicação somente após validação e autorização. |

A etapa 1/2 inicial é pequena. A bateria com respostas simuladas verifica infraestrutura, não inteligência. A bateria real registra identificação/digest do modelo, resultados observados, erros e duração. O gate exige revisão dos resultados semânticos; palavras esperadas e citação literal são métricas aproximadas, não prova de entailment. Se o modelo falhar, não ajustar interface nem promover o código; medir alternativas locais compatíveis com hardware/licença antes de escolher. Não trocar modelo só pelo tamanho nominal.

## Implementação experimental inicial

- `scripts/bi_intelligence_lab.py`: SQLite exclusivo intelligence_lab.sqlite3; armazenamento de fontes/ensino/conversas/grafos candidatos; FTS5 lexical, com contexto recente e referências anteriores; importador read-only para índice de PDFs ativos com SHA; LLM local somente loopback 11434, sem pull automático. Resposta e grafo com contrato JSON e verificação de citação literal. Não valida automaticamente implicação semântica; não usa grafo candidato como fato. Ainda não faz extração automática de ensinamentos de conversa, busca semântica por embeddings, pesquisa web automática, OCR, interpretação de planilha, planejamento físico ou dashboard.
- `tests/test_intelligence_lab.py`: testes de infraestrutura com modelo simulado, incluindo persistência, escopo, revisão, evidência inválida e limite de contexto.
- `scripts/evaluate_intelligence_lab.py`: avaliação real mínima, com fatos e documentos sintéticos inéditos ao modelo, sem acesso a dados de produção. Inclui recuperação e retomada após reabrir SQLite, extração em contabilidade e biblioteca, isolamento. As referências esperadas ficam no avaliador, não no prompt. Ainda não é avaliação ampla, nem prova de retenção irrestrita.
- `.github/workflows/intelligence-lab.yml`: gates distintos. O runner temporário de CI executa Qwen3 1.7B (baseline, não escolha definitiva) via Ollama com versão/pacote verificado; baixa somente software e pesos públicos, sem dados reais. Execução limitada, sem instalação no Codespaces. Ollama MIT (https://github.com/ollama/ollama/blob/main/LICENSE); Qwen3 Apache 2.0 (https://ollama.com/library/qwen3:1.7b/blobs/d18a5cc71b84). A ferramenta local não depende de API paga.
- Nenhuma interface ou serviço operacional conectado. O laboratório ainda não está pronto para homologação pelo usuário. Critérios de desempenho serão definidos a partir das medições e do hardware, sem prometer latência.

## Próximo passo

Ler o resultado real da avaliação, identificar se a limitação é recuperação, prompt, interpretação ou capacidade do modelo. Registrar erros e métrica; só então ampliar provas e integrar leitores. Não pedir novo teste de interface enquanto os gates de inteligência não forem atendidos.
