# Avaliação inicial da inteligência central — 08/12/2026

## Bateria controlada

Infraestrutura: GitHub Actions em runner isolado, Ollama 0.40.21, `think=false`, contexto 8192, temperatura 0, mesmas tarefas, critérios e prompt; nenhuma planilha ou documento real utilizado. Código de inferência b7310d1d13ab913cc08e860f5e75a48ef430d634, avaliação 2e002723084241db406fa7dd2298dd4030651aa9. As referências de resposta pertencem ao avaliador, não ao prompt. O benchmark não prova validade semântica geral.

## Qwen3 1.7B — NÃO APROVADO

[Execução 48176074759](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/48176074759), revisão 9311aec7fdafa0f9519e7128192c473935593ec5. O primeiro workflow 48175991400 não iniciou jobs por expressão de ambiente inválida; corrigido antes da execução real. Infraestrutura: oito testes PASS, compilação PASS. Avaliação real: FAIL, modelo digest `8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7`.

| Caso | Resultado | Segundos |
| --- | --- | ---: |
| Memória após reabrir banco | Recuperou violeta e citou fonte correta, mas marcou conflito inexistente | 6,70 |
| Pergunta subsequente | Recuperou limite 37 e citou fonte correta | 4,35 |
| Extração contábil | Identificou 3 entidades; inverteu 2 relações; omitiu número/data/valor empenhado | 12,98 |
| Extração biblioteca | Identificou 3 entidades e 2 relações direcionais corretas; chamou data de devolução de entidade e omitiu código/título | 14,00 |
| Outro projeto | Sem recuperação indevida; não chamou modelo | 0 |

Dois de cinco casos completos (um de quatro casos de inferência; o isolamento é da infraestrutura). As duas respostas de memória recuperaram os valores e a citação correta; apenas uma obteve status correto. Nenhum dos dois grafos passou integralmente. Exemplo observado: fonte sintética "A Unidade Gestora emite o Empenho." produziu Empenho — emite → Unidade Gestora. Citação literal e endpoints existentes NÃO garantem compreensão ou direção correta. O modelo não será aprovado nem instalado em produção como motor central.

## Comparação controlada

Qwen3 4B, licença Apache 2.0 (https://ollama.com/library/qwen3:4b/blobs/d18a5cc71b84), acionado pela revisão ceb07472f624a72762bc10e067d31dea54e21829. Somente a variante do modelo do runner muda; o avaliador e os prompts permanecem idênticos. Não haverá download/instalação no Codespaces nessa comparação. Resultados reais deverão ser revisados antes de concluir.

## Limitações e próximos gates

- O teste de memória é pequeno, não mede recuperação por sinônimo, conflitos reais, mudanças de contexto, conversa longa ou correções de ensinamentos. Histórico permanece distinto de fontes. A recuperação inicial é lexical (FTS5).
- Avaliação automática usa rótulos/nomes, direção e palavras esperadas, não avalia todas as relações, precisão dos predicados ou ausência de contradição. Revisão qualitativa adicional é obrigatória.
- A arquitetura só pode avançar depois de provar extração com qualidade suficiente e testar entradas reais e inéditas, preservando a aplicação operacional. Não criar outra sequência de ajustes da interface nem regras específicas de contabilidade para inflar métricas.
