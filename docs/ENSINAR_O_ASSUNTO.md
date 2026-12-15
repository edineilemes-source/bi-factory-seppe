# Ensinar o assunto

Fluxo único que junta dados e conhecimento para o sistema reconhecer uma tabela sem o usuário preencher dicionário campo a campo.

| Etapa | O que acontece | Onde fica |
|---|---|---|
| 1. Enviar | Planilhas (XLSX/CSV) e documentos (PDF/DOCX) juntos; documentos são lidos (índice de páginas) | intake de domínios + biblioteca |
| 2. Traduzir | Nome claro de cada coluna; siglas conhecidas traduzidas; desconhecidas perguntadas; respostas viram o **glossário do projeto** | `ensino/glossario.json` |
| 3. Limpar | Achados: linhas sem valor, negativos (anulações), duplicadas, código com vários nomes, brancos, grafias. Decisões viram regras aplicadas só no cubo | sessão `regras` |
| 4. Contar o contexto | Perguntas-guia (origem, grão, valores, objetivo) + narração livre tipo ata + documentos a consultar | sessão `contexto` |
| 5. Catálogo | Pacote/prompt para o Claude. **Modo manual**: o usuário copia o prompt, executa no Claude e cola a resposta; o sistema valida (colunas, tipos, dimensões) e mostra para revisão. Aprovado, alimenta a **memória do projeto** | sessão `catalogo`, `ensino/catalogo.json` |
| 6. Cubo | Cubo construído com o catálogo e as regras de limpeza; aprovação libera aos produtos | cubos do projeto |

Privacidade do prompt: só nomes de colunas, estatísticas e até 4 exemplos por coluna; CPF/CNPJ, e-mail e telefone mascarados; colunas de pessoas com exemplos omitidos; trechos de até 450 caracteres dos documentos. A planilha não é enviada.

Ligar a API depois: `montar_prompt` e `receber_resposta` já são o contrato; basta uma chamada que envie o prompt e passe o texto da resposta para `receber_resposta` com `origem="api"`.

API: ver cabeçalho de `scripts/bi_teach_api.py`. Testes: `tests/test_teach_flow.py`.
