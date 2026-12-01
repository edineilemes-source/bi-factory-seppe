# Instruções permanentes — BI Factory SEPPE

**Primeiro passo obrigatório:** ler `docs/ESTADO_ATUAL.md` e `docs/DIARIO_TECNICO.md`, depois verificar o código e o estado do Git antes de alterar o projeto.

- Repositório: `edineilemes-source/bi-factory-seppe`. Branch de trabalho conhecida: `feat/unificar-8504-8510` (confirmar).
- Não presumir que GitHub e Codespaces estejam sincronizados. Não afirmar acesso ao terminal do Codespaces quando só há acesso ao GitHub.
- Priorizar o estado efetivo do código, dos dados e dos testes sobre a memória de conversas.
- Preservar todos os dados, arquivos não rastreados, produtos e layouts. Não executar operações destrutivas.
- Antes de commit, push, merge, rebase ou reset, avisar e verificar riscos; não realizar silenciosamente.
- Usar somente dependências Open Source com licença identificada.
- Não substituir ECharts nem reescrever módulos funcionais sem justificativa e aprovação.
- Agrupar diagnósticos/testes em uma bateria; informar resultados consolidados, sem solicitar uma sequência de comandos individuais.
- Toda entrega deve atualizar `docs/ESTADO_ATUAL.md` e acrescentar entrada em `docs/DIARIO_TECNICO.md` com fatos confirmados, pendências, testes e SHA.
- Não armazenar segredos, credenciais, tokens, dados pessoais ou dumps de produção na documentação versionada.

## Ponte GitHub ↔ Codespaces V2 (30/11/2026)
- Fonte do protocolo: `docs/PROTOCOLO_GITHUB_CODESPACES_FONTE_UNICA.md`.
- Trabalho em branch isolada `feat/ponte-fonte-unica-codespaces-bi-20261130`, sem merge nem substituição do checkout local.
- O agente `scripts/bi_factory_snapshot_agent.py` aceita apenas Issues `[BI-BRIDGE] DIAGNOSTICO`, `VALIDAR` e `ABRIR`; `VALIDAR` testa um commit remoto em snapshot temporário. Nunca aceitar shell arbitrário, patch local, migração ou deploy.
- Antes de afirmar que a ponte está ativa, comprovar bootstrap real no Codespaces e resposta de uma Issue. Sucesso em CI não comprova execução local.
- O diagnóstico das portas 8505/8506 não comprova que o código remoto novo foi aplicado. Preservar estado local personalizado e dados operacionais.

## Ponte V2 — extensão de conciliação (30/11/2026)
- Evidência real da Ponte: Issues #28–#33, inclusive PREVIEW_READY na porta 8520 e perfil full SUCCESS em snapshot.
- CONCILIAR, perfil full, compara apenas hashes de código do ancestral comum, commit remoto e checkout local sem enviar conteúdos nem ler storage.
- Nunca realizar merge, checkout, git apply, reset ou deploy automaticamente com o diagnóstico; preservar customizações.
- A cópia residente do agente no Codespaces exige upgrade de bootstrap antes de reconhecer CONCILIAR.

## Ponte V2 — candidato local isolado (01/12/2026)
- Ação fixa `[BI-BRIDGE] CANDIDATO` aceita JSON branch, SHA e profile `ui` e requer branch local `teste/cadastro-filtros-20261113`.
- Combina cópia dos arquivos permitidos de código da árvore local, incluindo personalizações não rastreadas, com os dois arquivos novos remotos previamente identificados. NÃO altera nenhum dos 10 arquivos conflitantes nem o checkout original.
- Executa sintaxe Python e npm ci/Vite build em diretório temporário separado, sem variáveis secretas do processo; preview temporário na porta 8521 com dados sintéticos, CSP connect-src self, gravações 403 e TTL 30 minutos.
- Ação requer upgrade do agente instalado para reconhecimento. CI não comprova execução real no Codespaces; confirmar retorno da Issue e abertura do navegador.

## Integração unificada controlada (01/12/2026)
- O usuário autorizou explicitamente integrar a aplicação e abandonar múltiplas versões de teste. Isso NÃO autoriza sobrescrever customizações do checkout nem dados/arquivos PDF.
- Ação `[BI-BRIDGE] INTEGRAR` exige author proprietário, commit SHA remoto autorizado, profile `full` e checkout local na branch conhecida. Instala exclusivamente sete caminhos fixos de código, incluindo duas adições UI/semântica e catálogo fiscal read-only.
- Antes da promoção deve copiar código para candidato isolado, adicionar componentes pontuais, compilar sintaxe Python e React, verificar API 8505/React 8506/editor 8507; deve fazer backup de todos os arquivos alterados em `.git/bi-factory-bridge-v2/backups/issue-N` e rollback em erro.
- Arquivos divergentes não autorizados, produtos, PDFs, layouts, dados, storage, ECharts e Editor Visual não podem ser substituídos. Não afirmar integração de todos os dez arquivos conflitantes quando apenas ligações pontuais estiverem aplicadas.
- O agente instalado precisa ser atualizado via bootstrap versionado. GitHub Actions SUCCESS é validação de código, não execução nem homologação da aplicação local.

## Conhecimento: interface em 3 áreas (01/12/2026)
- A nova interface de Conhecimento é `web/bi_factory/src/KnowledgeWorkspace.jsx`, com `KnowledgeChat.jsx`, `KnowledgeSourceSearch.jsx`, `KnowledgeLibraryOverview.jsx` e CSS isolado `knowledge-workspace.css`.
- A navegação é **Pesquisar documentos**, **Biblioteca de PDFs**, **Conversar com o conhecimento**, com a conversa selecionada ao abrir para tornar evidente o prompt de perguntas. Fonte e página devem estar disponíveis na resposta. Sem Ollama configurado, a aplicação exibe somente trechos documentais e NÃO afirma haver uma síntese feita por IA.
- `web/bi_factory/src/main.jsx` remoto usa uma única rota `<KnowledgeWorkspace>`. No Codespaces o checkout personalizado pode ter mudanças locais: instalação somente por `scripts/bi_factory_knowledge_ui_install.py`, substituição pontual do import/mount antigo com verificação, Vite build de snapshot isolado, backup e rollback. **Jamais sobrescrever os componentes antigos locais `OfficialKnowledgeSearch.jsx`, `KnowledgeLibrary.jsx`, `KnowledgeStart.jsx` ou storage.**
- Priorizar modelo IA local somente se estiver configurado e autorizado; nunca enviar PDFs a provedores externos sem consentimento.
