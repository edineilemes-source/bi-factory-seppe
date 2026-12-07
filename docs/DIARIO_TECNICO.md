# DIÁRIO TÉCNICO — BI Factory SEPPE

## 2026-11-10 — Marco de continuidade
**Objetivo:** impedir perda de contexto entre conversas, sessões e ferramentas.

**Decisão:** GitHub é o registro versionado canônico de código, arquitetura, decisões, testes e pendências; dados locais e estado operacional do Codespaces exigem verificação separada. `docs/ESTADO_ATUAL.md` é a primeira leitura em toda retomada.

**Observações anteriores confirmadas por saída do terminal enviada pelo usuário:** inserção dos objetos, movimentação de GridStack e retângulo, presença de controle de resize e ausência de erros JS nesses testes. Não há comprovação de resize funcional, z-order interativo, filtros reais ou persistência API.

**GitHub:** branch de desenvolvimento `feat/unificar-8504-8510`. Correção JS em commit local `607951a`, ainda não confirmada no remoto. Branch de testes `test/editor-playwright-ci` criada com correção isolada e workflow Playwright; resultado de execução não confirmado.

**Riscos abertos:** divergência local/remoto; dados não versionados em `storage/`; configuração Vite 8504 versus porta 8506 observada; dependências Playwright instaladas em `/tmp`; ausência de terminal remoto nesta integração.

**Próxima ação:** inventário não destrutivo do Codespaces, reconciliar histórico sem perda de dados, consolidar inicialização e executar testes integrados.

### Modelo obrigatório para entradas futuras
- Data/hora e objetivo
- Branch e SHA local/remoto
- Arquivos e dados alterados
- Decisões técnicas e motivos
- Testes: PASS / FAIL / BLOCKED e evidências
- Riscos, pendências e próxima ação
- Estado de commit/push e sincronização

## 2026-11-10 — Missão de backup seguro e recuperação

- Data/hora: 2026-11-10, 21:33 UTC (validação consolidada).
- Objetivo: backup consistente de SQLite e artefatos persistidos, criptografia
  autenticada, manifesto SHA-256, recuperação isolada e preparação sem envio.
- Branch: `feat/unificar-8504-8510`; SHA local e upstream armazenado:
  `60e34d8f7e23b58b5142eb59ad18ba1ab6df9e3c` (0/0). GitHub ao vivo não consultado.
- Arquivos: `scripts/secure_backup.py`, `requirements-backup.txt`,
  `tests/test_secure_backup.py`, `.gitignore`, `docs/ESTADO_ATUAL.md`, este diário
  e `docs/missoes/RELATORIO_BACKUP_SEGURO.md`.
- Decisões: ferramenta offline independente; pausa dos gravadores declarada pelo
  operador; inventário antes/depois; cópias privadas dos bancos e journals antes
  da API SQLite para preservar até SHM operacional; AES-256-GCM e manifesto interno;
  destino de recuperação novo e externo; preparação cifrada com upload desabilitado.
- Testes: PASS, 17 testes direcionados sintéticos; pip check e git diff --check
  PASS. Falha inicial de preservação SHM corrigida e coberta. Sem E2E ou teste
  de envio. Bateria e detalhes constam no relatório.
- Dados: nenhuma captura/restauração operacional, nenhuma migração, exclusão ou
  sobrescrita. Arquivos não rastreados preexistentes preservados.
- Riscos/pendências: pausa real, limite 256 MiB/10.000 entradas, temporários
  plaintext privados, custódia de chaves, inventário externo, ensaio de recuperação,
  retenção/RPO/RTO e validação futura do remoto privado.
- Commit/push: não executados, conforme solicitação; entrega no working tree.

## 2026-11-10, 21:55 UTC — Missão 2: auditoria do backup

- Objetivo: auditar segurança e selecionar arquivos publicáveis, sem publicar.
- Branch `feat/unificar-8504-8510`; SHA local e upstream armazenado
  `e2ddc98e1d189d2c10b930c04c8eb5d2668b1ca8`; 0/0, sem consulta viva ao GitHub.
- Arquivos: script e testes de backup, requirements-backup.txt, registros de
  continuidade, nota no relatório anterior e novo RELATORIO_AUDITORIA_BACKUP.md.
  .gitignore da missão anterior revisado e mantido.
- Correções comprovadas: patch cryptography 46.0.7 para CVE-2026-39892;
  validação comum de nomes na captura/verificação, incluindo recusa de alias de raiz.
- Testes PASS: 17 originais antes, 20 após; pip check e git diff --check.
  Licenças OSS identificadas; candidatos sem indícios na triagem de dados sensíveis.
- Resultado APROVADO somente para os oito arquivos enumerados no relatório.
  Arquivos operacionais excluídos e preservados; dados/módulos BI não alterados.
- Pendências: ensaio real, custódia/retenção/RPO/RTO, origens externas, scanner
  abrangente de advisories e verificação de privacidade remota.
- Sem backup real, interrupção de serviços, staging, commit, push ou migração.

## 2026-11-10 — Missão 3: pré-validação operacional (UTC)

- Objetivo: preparar ensaio sem interromper BI; inspeção local somente de leitura.
- Branch `feat/unificar-8504-8510`; SHA local/upstream armazenado
  `df31b6adb699cdbd7e56efeac579517540ae5290`; 0/0, GitHub vivo não consultado.
- Arquivos alterados: relatório novo RELATORIO_PREVALIDACAO_BACKUP.md e os dois
  documentos de continuidade. Nenhum dado/banco/módulo operacional alterado.
- Confirmados: 2.646.921.208 bytes/55 entradas em storage; dois SQLite por cabeçalho;
  ausência local de artifacts/staged; gravadores pelo código; sem serviços BI
  ou portas esperadas observados. Limitações de processos/externos no relatório.
- Decisão BLOQUEADO: 9,86 vezes o limite, sem barreira global validada de escrita,
  referências externas e requisitos de destino/custódia/RPO/RTO pendentes.
- Testes PASS: 20 sintéticos em 0,97 s; pip check; diff --check final. Nenhuma
  execução de testes com dados reais, conexão SQLite operacional ou backup real.
- Procedimento proposto: resolver capacidade, coordenar somente escritas com
  disponibilidade comprovada, capturar conjunto íntegro, verificar offline,
  restaurar em ambiente isolado sem acesso à origem e liberar barreira em falha.
- Sem chaves operacionais, rede/envio, parada/início de serviço, staging, commit
  ou push; todos os não rastreados preexistentes preservados.

## 2026-11-10 UTC — Missão 4: arquitetura sustentável de recuperação

- Objetivo: separar A/B/C/D e preparar recuperação de código completo e dados
  escaláveis sem executar operação real. Instruções e três relatórios lidos.
- Branch `feat/unificar-8504-8510`; SHA local/upstream armazenado
  `b61f7fde3b63bb58e43c9eb3c3914cf117f76e1a`, 0/0. Sem consulta viva ao GitHub.
- Arquivos novos: config/backup/policy.json, scripts/backup_architecture.py,
  ops/backup/schedule.cron.disabled, tests/test_backup_architecture.py e
  docs/missoes/RELATORIO_ARQUITETURA_BACKUP.md. Atualizados ESTADO_ATUAL e diário,
  preservando modificações preexistentes. Nenhum dado ou módulo BI alterado.
- Decisão: Git mirror independente com gerações/bundles; Restic BSD-2-Clause
  avaliado na documentação oficial para incrementais/deduplicação e multigiB.
  Planejador emite somente argumentos simbólicos; execução/rede/agenda bloqueadas.
  Sem runner/barreira/staging operacional implementado; risco explicitado.
- Política proposta: retenção 14/8/12, recuperação isolada com ID explícito,
  RPO 24 h e RTO 2 h código/8 h completo, sem comprovação operacional.
- Testes PASS: bateria consolidada 47 testes em 4,35 s (20 anteriores e 27 novos),
  pip check, CLI offline e git diff --check. Streaming >4 GiB simulado com memória
  limitada; não é benchmark ou teste Restic real. Restic ausente no ambiente.
- BLOQUEADO para produção: barreira global, produtor/runner, inventário externo,
  revisão privada de segredos/histórico, destinos/custódia, lock de ambiente e
  ensaio completo com medição. Relatório detalha licenças e recuperação periódica.
- Sem backup real, transferência, abertura de SQLite operacional, instalação ou
  interrupção de serviço, exclusão, staging Git, commit ou push. Próxima ação:
  homologar executor e coordenação somente em dados sintéticos antes de ativar.

## 2026-11-11 — Início da correção urgente do editor visual
- Trabalho direto via GitHub em branch isolada `fix/editor-visual-navegacao-pastas-20261111` a partir de `feat/unificar-8504-8510`.
- Commit de código `2a451da584e5b3b5e83f1512d637d1260fa9a39d`: caminho completo das pastas no cadastro e retirada dos botões externos que alternavam `iframe` edit/preview e causavam remount.
- Sem acesso ao terminal do Codespaces; sem teste de execução real; nenhuma alteração em dados persistidos. CI ainda a verificar.
- Próximo: inspecionar editor `/visual-editor`, resolver visualização em branco e controles de objetos; manter PR draft até testes.

## 2026-11-11 — Correções incrementais do editor via GitHub
- Branch isolada `fix/editor-visual-navegacao-pastas-20261111`, PR #2 draft.
- Editor: controles de texto e bordas, histórico básico, limpeza confirmada, fechamento contextual, não recriar iframe ao salvar; React: caminhos hierárquicos das pastas.
- Workflow `.github/workflows/editor-visual-ci.yml` valida sintaxe JS inline e build React. Execução CI e homologação visual ainda não confirmadas.
- Sem acesso ao Codespaces; nenhum arquivo de dados alterado, nenhuma migração, nenhum merge. Próxima ação: checar CI, corrigir regressões e integrar para teste após validação.

## 2026-11-10, 22:51 UTC — Missão 5: homologação sintética Restic

- Objetivo: executar incremental e recuperação escalável apenas em fixtures,
  incluindo falhas, coordenação SQLite+JSON e reconstrução Git bundle.
- Branch `feat/unificar-8504-8510`; SHA local/upstream armazenado
  `b09fffaf2b341b71b3c2f10f7840f79448080312`, 0/0. Sem fetch/consulta viva do
  remoto do projeto. Instruções, quatro relatórios e código anterior lidos.
- Criados `scripts/homologate_backup_synthetic.py` e relatório obrigatório
  `docs/missoes/RELATORIO_HOMOLOGACAO_BACKUP.md`; atualizados ESTADO_ATUAL e diário.
  Política, ferramenta anterior e serviços mantidos; três flags false.
- Restic 0.19.1 oficial (go1.26.4 linux/amd64), BSD-2-Clause confirmada na tag;
  SHA-256 do bz2 comparado ao SHA256SUMS antes de executar. Sem assinatura GPG
  independente, instalação global ou serviço. Download público somente de
  ferramenta/metadados, sem envio de dados. Ensaios sem rede.
- PASS final: 18 verificações / 36 subprocessos em 33,819 s. Arquivo esparso
  2.164.260.864 bytes, incremental de 802.311 bytes lógicos novos/1.055 empacotados,
  terceira captura zero novos blocos; versões v1/v2 restauradas e hashes iguais.
  Senha errada código 12, init existente 1, backend ausente 10, parcial 3 com
  snapshot criado e rejeitado, corrupção 1; repositório original íntegro.
  Mudança concorrente retornou 0 no Restic e foi rejeitada pelo inventário.
- Coordenação: escritor em processo separado, 40 gerações, 31 capturas coerentes;
  intervalo SQLite/JSON incoerente sem lock demonstrado, lock comum eficaz,
  liberação em exceção e restauração Restic conjunta da geração 40 confirmadas.
  Bundle privado gerado do zero: duas branches/tags, refs iguais, fsck e versões
  recuperadas. Commits somente nesse Git sintético, nunca no projeto.
- Primeira tentativa (30,274 s) interrompida por pack copiado somente leitura;
  corrigido chmod apenas na cópia sintética de corrupção. Laboratórios mantidos
  em /tmp; evidência final em /tmp/seppe-m5-lab-xif380iz/evidence.json, sem senhas.
- Regressão PASS: 47 testes direcionados em 5,47 s; pip check; diff --check final.
  Nenhum teste operacional, startup de aplicação ou leitura de dados reais.
- Decisão: APROVADO para escopo sintético; BLOQUEADO para produção. Pendentes:
  barreira real global, timeout/crash recovery, staging/runner/catálogo, inventário
  externo/revisão de segredos, custódia/destino e carga/RPO/RTO representativos.
  Dados esparsos compressíveis não são benchmark de produção.
- Dados e não rastreados preservados. Sem backup real, alteração de banco
  existente, exclusão, parada de serviços, cron, staging, commit/push do projeto.

## 2026-11-12 — Correção de persistência e consolidação

- Identificada falha HTTP 400 no PUT de layout: KeyError 'version'.
- Causa: produtos legados sem campo version no registro.
- Corrigidas update_product e sync_product_components para iniciar
  a versão em zero quando ausente e incrementá-la.
- Commit da correção e inicializador: 105255d.
- Merge das atualizações remotas: 73900fa.
- Teste funcional: HTTP 200 e reabertura do produto com alterações preservadas.
- Inicializador: sintaxe validada e quatro rotas HTTP aprovadas.
- Servidores existentes não foram reiniciados durante o teste.
- Teste de partida a frio permanece pendente.
- Missão 5 Restic: documentação sintética restaurada.
- Backup operacional/produção continua bloqueado.
- Nenhum dado operacional alterado nesta consolidação.

## 2026-11-13 — Pacote de homologação cadastro e filtros ECharts
- Branch isolada `homolog/cadastro-filtros-echarts-20261113`, PR #4 draft; sem merge na branch de desenvolvimento.
- Alterados: `web/bi_factory/src/main.jsx`, `scripts/bi_factory_catalog.py`, `prototypes/editor-visual/index.html`.
- Cadastro: pasta criada a partir do campo Pasta, projeto/responsável técnico no formulário inicial, abrir editor ao salvar, prévia apenas quando houver layout salvo.
- ECharts: aviso de um objeto por vez; filtros de dimensões/medidas vinculados a objetos, sem substituir Despesa por Receita; opção de criar objeto para medida não utilizada.
- Testes: BLOCKED — sem terminal Codespaces e sem validação visual/CI confirmada. Não afirmar homologação concluída.
- Dados operacionais: nenhuma edição; mudanças apenas no código versionado. Próxima ação: validar build, teste de regressão e liberar branch de homologação em Codespaces sem tocar produção.


## 2026-11-16 — Aplicacao recuperada no Codespaces
Acesso privado, implantacao do cadastro e recuperacao do frontend confirmados. Fonte ba06f86, main blob da298ea; detalhes e bloqueio de automacao em docs/missoes/RECUPERACAO_OPERACIONAL_20261116.md. Nenhum dado operacional alterado.


## 2026-11-16 — Agente permanente instalado e reinicio aprovado
Autorizacao especifica recebida; agente e monitor e984357 instalados. Nove testes de guardas e cinco E2E PASS. Reinicio completo com hooks automaticos, estado persistido e 11 JSONs preservados PASS. Issue #17 rejeitada conforme esperado. Rebuild nao ensaiado. Detalhes: docs/missoes/AGENTE_PERMANENTE_20261116.md.


## MARCO CONGELADO — Editor Visual e ficha de produtos — 2026-11-16
- Por decisão de homologação do usuário, a versão de referência é o código efetivamente em execução no Codespaces, branch local teste/cadastro-filtros-20261113.
- O módulo Editor Visual/ficha de produtos está suficientemente maduro para avançar aos módulos de dados; congelado funcionalmente salvo correções de defeitos.
- Próxima etapa: entrada, modelagem, transformação e conexão de dados aos gráficos e produtos.
- A branch remota marco/editor-visual-homologado-20261116 reproduz o commit do Codespaces; branches experimentais anteriores não são consideradas homologadas automaticamente.
- Dados operacionais, layouts persistidos, bancos, builds e node_modules ficam fora do Git. Nenhum merge/reset/rebase ou limpeza de dados.
- Validação do marco: build React e verificações HTTP 8506, /api/overview, /visual-editor; testes funcionais adicionais podem ser necessários.
- Registro gerado em UTC: 2026-11-16T23:02:02.127347+00:00.


## 2026-11-17 — Testes amplos e primeira integração React dos motores recuperados
- Criados scripts/bi_factory_analytics_adapter.py, API analytics, web/bi_factory/src/DataWorkspace.jsx e testes unitários/HTTP/Playwright. Mantidos catálogo/Editor Visual congelados.
- Execução CI #44186453294 aprovou 417 testes principais, um slow e nove PostgreSQL; cinco skips devido a condições da suíte/ambiente. Corrigido skip de fixture PMCG ausente e configuração PGPASSWORD em testes sintéticos. E2E browser em validação na workflow posterior.
- Arquivos originais dos uploads serão armazenados em storage/working/react_analytics por análise, não versionados no Git; uploads de terceiros e dados operacionais não foram processados.
- Documentação: docs/RELATORIO_VALIDACAO_MOTORES_20261117.md; branch isolada, sem implantação Codespaces e sem alteração do marco homologado.

## 2026-11-17 — Consolidação da bateria de verificação
- Execução validada https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/44187616806: 418 testes principais aprovados, um slow aprovado, nove PostgreSQL aprovados, um E2E Chromium aprovado, cinco ignorados por condições; quatro jobs verdes. Novo teste de inicialização direta da API criado após o erro real encontrado no E2E.
- Installer criado na branch feat/integracao-react-pipeline-legado-20261117, sem implantação Codespaces nem mutação de dados. O código dos quatro arquivos de aplicação alvo é o mesmo do SHA testado 10c68b71. O Editor Visual do marco 751e292d permanece congelado.
- npm ci informa quatro alertas high de segurança nas dependências; relatório técnico registra risco, sem alteração automática das dependências.


## 2026-11-24 — Implementação de pesquisa oficial em Conhecimento

- **Objetivo:** atender consulta por tema antes da modelagem de Receita/Despesa, com descoberta de leis, normas, MCASP, MDF, PCASP, Siconfi e aprovação manual de documentos originais para cada projeto.
- **Origem:** branch `feat/conhecimento-pesquisa-oficial-20261124`, baseada no estado do GitHub `fix/editor8507-integrado-catalogo-8506-20261124`; Codespaces local não foi acessado.
- **Alterações:** novo `scripts/bi_knowledge_official.py`, rotas GET/POST em `scripts/serve_bi_factory_api.py`, interface `web/bi_factory/src/KnowledgeStart.jsx`, testes Python, CI, documentação e instalador não destrutivo.
- **Decisões:** sem dependência paga para buscar; fontes somente oficiais, documentos com links auditáveis, seleção e aprovação antes de baixar PDFs, 25 MiB por PDF, SHA-256 e deduplicação. Sem `git push` de PDFs; dado operacional fica sob storage/working/projects. IA local Ollama opcional apenas para termos auxiliares, não para fabricar fontes. Teste real com internet condicionado ao Codespaces.
- **Testes:** primeiro CI apresentou falha no caminho relativo quando usando pasta temporária; corrigido. GitHub Actions `45415488183` concluiu com sucesso, incluindo cinco testes Python e build React. CI adicional com verificação de sintaxe do instalador disparado após esse resultado.
- **Risco:** a pesquisa inicial não é busca exaustiva; bloqueios de portal, páginas JS ou PDF sem extensão podem reduzir cobertura, e os resultados relatam essas limitações.
- **Segurança:** nenhum dado do usuário nem segredo versionado; URLs oficiais com validação de domínio/redirecionamento; somente alterações de código na branch separada; nenhuma migração de dados nem serviço reiniciado.
- **Próxima etapa:** executar instalador no Codespaces, confirmar API/React, experimentar pesquisas e importações aprovadas, e depois vincular normas selecionadas a medidas da modelagem.

- **CI final confirmado:** GitHub Actions [execução 45416126373](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/45416126373), commit do código `dd1e17f35232950a9ee6d3502985b8cf86ba5402`: sintaxe Python, cinco testes offline, `npm ci` e build React, todos PASS. Sem teste de navegação/HTTP a partir do Codespaces nesta entrega.

## 2026-11-24 — Instalação de Conhecimento: conflito local preservado e compatibilidade criada

- **Evidência do Codespaces fornecida pelo operador:** na branch local `teste/cadastro-filtros-20261113`, o instalador anterior interrompeu antes de qualquer escrita por conflito 3-way em `web/bi_factory/src/KnowledgeStart.jsx`. O `serve_bi_factory_api.py` apresentava diferenças conciliáveis; não há confirmação de instalação.
- **Correção no GitHub:** branch `fix/conhecimento-preservar-knowledge-local-20261124`; componente independente `web/bi_factory/src/OfficialKnowledgeSearch.jsx` e instalador `scripts/instalar_conhecimento_oficial_compat.py`. O instalador passa a preservar o JSX existente, inserindo uma importação e um componente na área da tela, sem substituir `KnowledgeStart.jsx` completo. Conserva backup, validação, rollback e mescla da API.
- **Testes confirmados:** [GitHub Actions 45438701588](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/45438701588), aprovação de sintaxe Python, pesquisa documental offline, simulações de tela local divergente e idempotência, validação JSX e build React.
- **Pendente:** execução do novo instalador no Codespaces, confirmação da tela Conhecimento e testes reais de download HTTPS. Se a tela local não corresponder à estrutura JSX conhecida, o instalador interrompe sem sobrescrever o arquivo. Nenhum serviço do Codespaces foi iniciado a partir desta conversa.

## 2026-11-24 — Correção do autodiagnóstico de instalação do módulo Conhecimento
- **Evidência real do Codespaces:** na branch local `teste/cadastro-filtros-20261113`, execução via `git show` do instalador `fix/conhecimento-preservar-knowledge-local-20261124` abortou no pré-teste com `ERRO AO INSTALAR PESQUISA OFICIAL: Código local foi perdido`. A falha ocorreu **antes da gravação** dos arquivos, não comprova perda real dos arquivos locais.
- **Causa:** a rotina incluía `import OfficialKnowledgeSearch` antes do comentário no topo do arquivo e depois exigia `merged_view.startswith(b"// comentario local")`. A condição contradizia a própria transformação. A análise revelou ainda que o teste `test_knowledge_compat_installer.py` importava o instalador, mas o instalador não o copiava para o Codespaces antes de rodar o teste.
- **Correções:** branch `fix/conhecimento-installer-autoteste-preservacao-20261124`; posicionamento do novo import após imports existentes, preservando cabeçalhos e comentários; inclusão de `scripts/instalar_conhecimento_oficial_compat.py` na lista de artefatos instalados; fortalecimento do teste para reconstrução byte a byte do conteúdo original ao retirar apenas as inserções; manutenção da idempotência e do backup/rollback. O instalador aponta agora para a nova branch.
- **Evidência de testes:** [GitHub Actions 45440486028](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/45440486028) **SUCCESS** no commit `47591aa6fb91274dd42c59b3b13bc341f7ec506e`: sintaxe Python, testes offline, preservação de KnowledgeStart, JSX e build React. Nenhuma instalação foi executada no Codespaces por esta conversa.
- **Próximo passo:** instalar a partir da nova branch e validar no Codespaces (API 8505, frontend do catálogo, pesquisa online), sem sobrescrever o editor 8507 nem os produtos existentes.

## 2026-11-25 — Biblioteca de Conhecimento, leitura e RAG da Modelagem

- **Objetivo:** a pesquisa oficial de CAPAG e demais temas deve permitir conferir PDFs aprovados, excluir/restaurar, selecionar documentos para leitura, e expor conceitos com referência documental à área Modelagem.
- **Código no GitHub:** branch \`feat/conhecimento-biblioteca-leitura-modelagem-20261125\`. Arquivos novos \`scripts/bi_knowledge_library.py\`, \`scripts/test_knowledge_library.py\`, \`web/bi_factory/src/KnowledgeLibrary.jsx\`, \`web/bi_factory/src/ModelKnowledgeContext.jsx\`, \`requirements-knowledge.txt\`, \`scripts/instalar_biblioteca_ia_modelagem.py\`, testes de compatibilidade e documento em \`docs/CONHECIMENTO_BIBLIOTECA_MODELAGEM_20261125.md\`. Adaptados \`serve_bi_factory_api.py\`, \`bi_factory_projects.py\`, \`bi_knowledge_official.py\`, \`OfficialKnowledgeSearch.jsx\` e o ponto de entrada de Modelagem.
- **Decisões:** distinguir URL de referência/HTML de PDF efetivo (não inferir PDF nos endereços THOT sem sufixo); abrir e baixar apenas arquivo com hash SHA-256 íntegro; exclusão em lixeira recuperável; indexação por página de PDFs aprovados com \`pypdf\` (BSD-3), limites e aviso de OCR necessário; consulta textual compartilhada por ID de projeto; Ollama opcional em loopback para interpretação RAG não homologada. CAPAG buscada prioritariamente em fontes oficiais e separada de documentos RGF/DCA sem pertinência.
- **Dados:** nenhuma alteração/remoção real no Codespaces foi executada nesta sessão. O índice proposto fica em \`storage/working/projects/<id>/document_index.json\`; originais e lixeira permanecem sob o mesmo projeto. Não enviar PDFs para Git automático.
- **Testes de CI confirmados:** [GitHub Actions 45640641188](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/45640641188) SUCCESS: sintaxe, extração pypdf de PDF sem texto, integridade, isolamento, remoção/restauração, recuperação de conceitos, inserção compatível em DataWorkspace, validação JSX e build React. Falhas detectadas em execuções anteriores foram corrigidas e testadas novamente.
- **Pendente:** ativar o instalador no Codespaces pela branch, conferir que a rota e os links de visualização abrem na 8506; testar downloads CAPAG/STN reais, PDF grande, arquivo digitalizado e Ollama local (não configurado). Testes de CI não equivalem a homologação no navegador.

## 2026-11-25 — Correção de dependência isolada pypdf na instalação de Conhecimento/Modelagem

- **Evidência do Codespaces fornecida pelo operador:** execução do instalador `scripts/instalar_biblioteca_ia_modelagem.py` em `teste/cadastro-filtros-20261113` instalou pypdf 6.21.4 com `pip --target /workspaces/bi-factory-seppe/.git/knowledge-deps`; testes de pesquisa oficial (5/5) passaram; biblioteca documental falhou em `test_real_pypdf_read_without_text_reports_ocr_pending` com `ModuleNotFoundError: No module named 'pypdf'`. Instalador restaurou os arquivos de código alterados ao encontrar falha no teste, **antes de reiniciar a API**. Não há evidência de perda de PDF, produto ou layout; a dependência no diretório isolado pode permanecer.
- **Causa técnica:** o instalador não adicionava `.git/knowledge-deps` ao `PYTHONPATH` dos subprocessos Python, apesar de instalar o pacote nesse destino com `pip --target`. O pacote instalado não fica automaticamente disponível no `sys.path` global.
- **Correção no GitHub:** branch `fix/biblioteca-pypdf-isolado-codespaces-20261125`, baseada em `feat/conhecimento-biblioteca-leitura-modelagem-20261125`. O instalador propagará `PYTHONPATH` aos subprocessos; reaproveitará a cópia de pypdf já presente na pasta isolada; verificará a importação de pypdf antes de avançar. Acrescentado teste unitário de propagação de ambiente e job específico de CI para execução com `pip --target` **sem instalação global**.
- **Validação confirmada:** [GitHub Actions 45641927969](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/45641927969), ambos jobs `knowledge-and-frontend` e `isolated-pypdf-codespaces` **SUCCESS**. Passaram: sintaxe Python, testes funcionais, preservação da Modelagem, build React, `pip --target`, `import pypdf` e teste real de PDF sob `PYTHONPATH` isolado.
- **Pendente:** executar a branch corrigida no Codespaces; checar reinício API 8505, catálogo 8506 e Biblioteca/Modelagem no navegador. Não há confirmação de que esta versão já esteja instalada no Codespaces.

## 2026-11-25 — Download automático em pesquisas oficiais, com foco CAPAG

- **Solicitação do operador:** não exigir abertura manual de sites oficiais para baixar PDFs; pesquisa por CAPAG exibia dezenas de documentos de RGF/DCA pouco relacionados e referências HTML em vez dos arquivos esperados. No navegador, a biblioteca continha documentos DCA/RGF e duas referências CAPAG sem PDF baixado.
- **Implementação no GitHub:** branch `feat/conhecimento-download-automatico-capag-20261125`; pesquisa CAPAG agora foca CAPAG/análise fiscal; adiciona Manual de Análise Fiscal de Estados e Municípios 2026 do Tesouro (URL de PDF original oficialmente verificada), além da página de publicação; backend `auto_download_for_project` usa apenas referências da pesquisa, percorre páginas de download/iframe em domínios oficiais, verifica assinatura PDF e limita cinco documentos por rodada. A interface traz **Baixar PDFs automaticamente** habilitado por padrão no clique em **Pesquisar fontes oficiais**, atualização imediata da Biblioteca e botão para retrobaixar PDFs de pesquisas antigas.
- **Verificação e governança:** PDF só é mostrado como armazenado após receber bytes `%PDF-` válidos, salvar em `storage/working/projects/<id>/originals/<SHA256>.pdf` e registrar URL, tópico e tamanho. Sem novo `git push` de dados. Documentos previamente excluídos não são reimportados automaticamente. O usuário pode abrir, excluir/restaurar e, separadamente, acionar a leitura/indexação.
- **Ressalvas:** portais com JavaScript, bloqueios, autenticação ou arquivo inexistente podem impedir recuperação; resposta lista falhas e não marca HTML como PDF. Primeira implantação real no Codespaces ainda pendente, bem como verificação de download dos documentos CAPAG do portal a partir da rede do Codespaces.
- **Instalador:** `scripts/instalar_download_automatico_conhecimento.py` (via `git fetch`/ `git show` da branch), altera apenas motor de pesquisa, API, interface de pesquisa e seus testes; faz backup/rollback e testes; não altera dados STN, catálogo de produtos, editor visual nem a porta 8507.


## 2026-11-25 — Pesquisa normativa multifontes (PR #27)
- Objetivo: busca por tema/número da norma, fontes oficiais marcadas por padrão, seleção direta de até 10 documentos e normas antes dos manuais.
- Arquivos: scripts/bi_knowledge_federated.py, scripts/bi_knowledge_official.py, scripts/test_knowledge_federated.py, web/bi_factory/src/OfficialKnowledgeSearch.jsx, web/bi_factory/src/KnowledgeStart.jsx e scripts/instalar_pesquisa_multifontes.py.
- CAPAG: Portaria Normativa MF 1.583/2023 em fonte DOU e lista oficial de alterações no Tesouro. LexML consultado via SRU quando disponível.
- Testes: GitHub Actions bem-sucedidos na branch; instalador local ainda não executado no Codespaces. Dados e layouts não alterados.
- Limite: cobertura de fontes cadastradas, sem garantia de exaustividade ou vigência automática.


### 2026-11-25 — Correção do instalador para KnowledgeStart local personalizado
- Evidência Codespaces, branch local teste/cadastro-filtros-20261113: o instalador abortou antes de qualquer escrita com a mensagem 'Tela local personalizada desconhecida; preservada integralmente.'. A simulação exibiu 'PREPARADO' para cinco arquivos, sem gravação.
- Causa: adapt_parent exigia três marcadores textuais específicos da página KnowledgeStart versionada, ausentes na tela local.
- Correção: inserir somente import e componente OfficialKnowledgeSearch após a abertura da raiz JSX da função KnowledgeStart, preservando campos locais. Se a pesquisa já existir, não inserir novamente. Telas não reconhecidas continuam protegidas por erro sem alteração.
- Testes: scripts/test_instalar_pesquisa_multifontes.py contém cenários de tela personalizada, fragmento JSX, idempotência e formato não reconhecido, integrados ao workflow e ao instalador.
- Pendência: confirmar execução corrigida no Codespaces; Actions valida código versionado, não arquivos não commitados.


### 2026-11-25 — PDFs comprovadamente gravados, mas pouco visíveis
- Usuário apresentou dois documentos disponíveis na biblioteca do projeto pmcg-financas-publicas: Portaria MF 1.583/2023 (2,75 MB) e Manual de Análise Fiscal 2026 (2,42 MB), ambos com link /view, /download e hash SHA-256. São arquivos internos ao Codespaces, não cópias no computador do usuário.
- Interface ajustada: KnowledgeLibrary destaca PDFs localmente armazenados, com Abrir/Baixar no topo; referências sem arquivo são identificadas; resultados da pesquisa separam candidatos PDF e páginas sem PDF direto. Botão de incorporação explica a ação; leitura e indexação esclarecidas como etapa diferente.
- Instalador atualizado para incluir KnowledgeLibrary, reconhecer versão multifontes anterior e não falhar com sua cópia local antiga do próprio instalador. Não houve sincronização ou exclusão do acervo.
- Testes remotos: GitHub Actions de compilação e conhecimento passaram para commit 5fe6b1886f, testes do último ajuste de texto pendentes de verificação. Executar novamente no Codespaces para disponibilizar esta revisão.


### 2026-11-25 — Refazer pesquisa após exclusão: corrigir PDF preso na Lixeira
- Evidência Codespaces relatada pelo usuário: após remover 10 documentos, a biblioteca exibia 0 PDFs e a pesquisa antiga seguia mostrando resultados.
- Causa comprovada no backend: approve_for_project considerava registros com deleted_at como 'já consta no acervo', de modo que a aprovação de uma nova pesquisa não recuperava o PDF.
- Correção: aprovação explícita separa documentos ativos e excluídos; se o PDF da nova pesquisa tem o mesmo SHA-256 de um excluído, restaura da Lixeira com mesmo ID; páginas de referência também podem ser recuperadas. Se conteúdo do PDF mudou mantendo URL, cria uma versão ativa com novo hash, conservando a excluída no histórico. download automático só restaura itens excluídos com restore_deleted=true enviado por ação de nova pesquisa do usuário.
- UI: alteração do tema, das fontes ou abrangência invalida os resultados antigos; exclusão notifica a pesquisa, e o acervo vazio exibe botão Refazer pesquisa para recuperar PDFs.
- Testes: scripts/test_knowledge_research_again.py (regressão de exclusão/restauração, autorização de auto-restauração e versão alterada); executado pelo CI. Instalador scripts/instalar_pesquisa_multifontes.py inclui teste e reconhece versões remotas anteriores para atualizar sem sobrescrever personalizações locais.
- Dados: nenhuma exclusão ou migração automática; itens da Lixeira permanecem recuperáveis. Aplicação no Codespaces ainda exige execução do instalador e validação local.


### 2026-11-26 — Página Conhecimento única e histórico CAPAG sem repetição
- Evidência relatada no Codespaces: duas telas de Conhecimento, pesquisa antiga ainda visível após a nova, oito ou mais linhas CAPAG no acervo antigo, biblioteca vazia e lixeira com 10 itens.
- Diagnóstico do GitHub: main.jsx montava KnowledgeStart, que por sua vez montava OfficialKnowledgeSearch e também renderizava o formulário e o histórico legado. Histórico completo de research_result aparecia novamente na página antiga; tais registros não são documentos ativos.
- Decisão: main.jsx passa a montar OfficialKnowledgeSearch diretamente na seção Conhecimento. KnowledgeStart.jsx não é apagado nem alterado no Codespaces; permanece como cópia legada de código, mas não é montado. O instalador adapt_main altera apenas o import e a tag JSX no main.jsx local, com backup e verificação de montagem única. A instalação não toca em storage, produtos ou lixeira.
- OfficialKnowledgeSearch: histórico consolidado por assunto (última pesquisa por tema, máximo 5, colapsado); upload manual de documentos preservado em seção opcional; sequência de busca, resultados, biblioteca.
- KnowledgeLibrary: administração e indexação opcionais recolhidas; arquivos PDF continuam destacados, lixeira recuperável.
- Testes: scripts/test_conhecimento_pagina_unica.py e workflow Pesquisa de Conhecimento Oficial; compilar React e preservar main.jsx local diferente. Não há confirmação de instalação no Codespaces até o usuário executar o instalador e testar a porta 8506.


### 2026-11-26 — Instalador recusou atualização da Biblioteca no Codespaces
- Evidência informada pelo usuário (branch local teste/cadastro-filtros-20261113): "JÁ INSTALADO: scripts/bi_knowledge_official.py", "PREPARADO: web/bi_factory/src/OfficialKnowledgeSearch.jsx", "ERRO: Conflito: web/bi_factory/src/KnowledgeLibrary.jsx. Nada foi instalado.". Nenhum arquivo foi modificado nessa tentativa (falha na etapa de preparação).
- Causa: a versão local da KnowledgeLibrary havia sido instalada em entregas anteriores, mas não correspondia à base antiga usada pelo merge de três vias; o instalador não tinha no catálogo a revisão f7a8e40112a81ed1fde7b7a7e0e63b9eb11a8e3b (biblioteca com botão Refazer pesquisa, antes do recolhimento dos controles).
- Correção: reconhece explicitamente a revisão f7a8. Se a biblioteca local tiver personalizações que provoquem conflito, adapt_library aplica apenas a abertura/fechamento do bloco colapsável de gerenciamento, sem reescrever os demais elementos. Preserva-se integralmente e aborta com erro se os marcadores seguros não forem encontrados. Adicionada atualização segura de testes e módulos previamente instalados apenas quando iguais a uma revisão GitHub conhecida; cópias personalizadas são preservadas.
- Regressão: scripts/test_instalar_pesquisa_multifontes.py inclui testes de revisão histórica, personalização, idempotência e recusa de estrutura desconhecida. Workflow GitHub Actions inclui o teste já existente. A instalação/compilação no Codespaces permanece pendente de execução após atualizar o instalador remoto.


### 2026-11-26 — Corrigida incompatibilidade entre instalador antigo e novos testes
- Evidência trazida do terminal Codespaces, branch teste/cadastro-filtros-20261113: após preparar biblioteca, JSX e testes, testes de compatibilidade falharam com quatro AttributeError: scripts/test_instalar_pesquisa_multifontes.py importava scripts/instalar_pesquisa_multifontes.py local que não possuía adapt_library e KNOWN_PREVIOUS_REFS.
- Causa verificada: a opção anterior de preservar SEMPRE a cópia local do próprio instalador (new=local) criou um desacoplamento entre os testes novos e o instalador antigo, mesmo quando a execução via stdin já estava utilizando a revisão GitHub.
- Correção: prepare_added sempre instala a versão remota atual do próprio script instalador (além dos testes correspondentes), preservando backup automático em .git/backups e rollback se qualquer teste/compilação falhar. Para módulos e testes diferentes do próprio instalador, mantém-se a política de permitir apenas versões históricas conhecidas ou arquivos novos; não sobrescrever personalizações desconhecidas.
- Testes de regressão: autoatualização da cópia local antiga, idempotência e recusa de sobrescrita de outro arquivo personalizado em scripts/test_instalar_pesquisa_multifontes.py. Observação: a tentativa anterior foi revertida no bloco de falha de testes; aguarda nova instalação e confirmação do Codespaces. Nenhum banco, PDF ou produto foi alterado.


### 2026-11-30 — Memória documental persistente do projeto para Modelagem
- Demanda: PDFs oficiais já incorporados devem alimentar conhecimento reutilizável automaticamente sobre empenho, liquidação, despesa, CAPAG, medidas e colunas, sem digitar definições manualmente em cada análise.
- Diagnóstico: já existia indexador por PDF, documento/página/SHA-256 em scripts/bi_knowledge_library.py, query_concepts e ModelKnowledgeContext, porém leitura era manual (até 6 documentos por rodada) e reconhecimento automático limitado aos oito primeiros campos. Modelo Ollama local é opcional e não configurado por esse trabalho.
- Entrega na branch feat/conhecimento-busca-multifontes-simples-20261125: novo scripts/bi_knowledge_memory.py reaproveita índice document_index.json do projeto e read_selected; indexa até 30 PDFs ativos por acionamento, pula PDFs com SHA já indexado, relata OCR pendente e limitações de extração. resolve_context reconhece automaticamente nomes de campos/medidas, oferece aliases documentais sem inventar definições e retorna trechos com doc, página, SHA e URL. Dados excluídos da biblioteca não participam da recuperação. Consulta separada por projeto.
- A API em scripts/serve_bi_factory_api.py oferece GET /api/projects/{id}/knowledge-memory, POST /index-knowledge, POST /knowledge-context (requer project_id coincidente). KnowledgeLibrary exibe botão visível 'Ler PDFs e incorporar conhecimento' e status; ModelKnowledgeContext consulta até 30 campos automaticamente quando uma análise é aberta e mostra evidências em painel recolhível, mantendo interpretação via Ollama optativa e validação humana obrigatória.
- Testes offline: scripts/test_knowledge_memory.py verifica extração, persistência, idempotência, aliases, isolamento entre projetos, bloqueio de documento excluído e parâmetros. scripts/test_instalar_memoria_conhecimento.py cobre merge não destrutivo, conflito e rotas. CI Pesquisa de Conhecimento Oficial executa testes. Instalador separado scripts/instalar_memoria_conhecimento.py atualiza apenas três arquivos existentes e inclui três arquivos novos, faz backup/rollback e teste/build antes de reiniciar API 8505, sem trocar branch nem alterar storage/ ou porta 8507.
- Limites: índice documental não modifica pesos do LLM; não confere vigência jurídica; PDF digitalizado pode exigir OCR, páginas acima de 240 ou texto acima de 7 mil caracteres por página ficam truncados na implementação de extração vigente; modelo de IA local exige configuração separada. A implantação Codespaces e leitura dos PDFs reais dependem de execução do instalador local; não foram acessados os bytes locais dos PDFs via GitHub.


### 2026-11-30 — Campo "Pergunte aos PDFs do projeto" na tela Conhecimento
- Pedido: pesquisar em linguagem natural o conteúdo incorporado dos PDFs ("O que é CAPAG?", "O que é despesa?", "O que é empenho?", "Como funciona a liquidação?") diretamente na mesma tela de Conhecimento, sem outra página ou questionário.
- Implementação: web/bi_factory/src/KnowledgeQuestions.jsx (novo componente) montado em OfficialKnowledgeSearch.jsx antes dos filtros da pesquisa oficial. Input de pergunta, exemplos, indicador de PDFs indexados, estado de ausência de dados, resposta com fonte/documento/página, botão Abrir PDF original, link à origem e SHA-256.
- Backend: scripts/bi_knowledge_memory.py acrescenta ask_question() com validação do projeto/pergunta, normalização do assunto, remoção de palavras da pergunta, aliases e sugestão explícita de "PAPAG" para CAPAG, recuperação apenas de PDFs ativos/indexados e retorno separado de interpretação IA local e trecho literal dos documentos. scripts/serve_bi_factory_api.py registra POST /api/projects/{id}/ask-knowledge com verificação de project_id.
- Integração de IA: reaproveita interpret_for_model existente (Ollama local somente quando configurado); sem Ollama não afirma que houve compreensão semântica ou síntese, mostrando trecho e referência. Sem PDFs lidos, informa como acionar a indexação. A fonte não homologa vigência, fórmulas ou conceitos automaticamente.
- Cobertura: scripts/test_knowledge_memory.py ampliado com perguntas, referências, papag, ausência de evidências, isolamento entre projetos e exclusões. scripts/test_instalar_memoria_conhecimento.py valida componente e API. Instalador scripts/instalar_memoria_conhecimento.py atualizado para servir tanto a usuários que ainda não instalaram a Memória quanto à versão anterior já instalada, com backup, rollback e merge seguro; também inclui OfficialKnowledgeSearch.jsx, KnowledgeQuestions.jsx e os testes.
- CI em GitHub Actions Pesquisa de Conhecimento Oficial e build. Dados efetivos do Codespaces e leitura real dos PDFs não verificados remotamente. Instalação local pendente.


### 2026-11-30 — Compatibilidade da Memória com a API personalizada do Codespaces
- Evidência terminal usuário: comando remoto scripts/instalar_memoria_conhecimento.py interrompeu na etapa de preparação: "ERRO: Conflito de personalização preservado: scripts/serve_bi_factory_api.py. Nenhum arquivo foi modificado.". Branch local teste/cadastro-filtros-20261113; não há acesso remoto aos arquivos não commitados, processos ou banco.
- Causa comprovável: o instalador tentava merge 3-vias da API inteira; alterações locais divergentes da base remota produziam conflito antes de escrever arquivos. Não é seguro sobrescrever a API personalizada.
- Correção: scripts/instalar_memoria_conhecimento.py acrescenta adapt_api, inserindo um bloco independente BI_MEMORY_COMPAT_HOOK_V1 no início do handler _projects_dispatch da API local, identificado por AST. O bloco intercepta exclusivamente GET knowledge-memory e POST index-knowledge, knowledge-context e ask-knowledge, valida id/projeto e tamanho do corpo, utiliza bi_knowledge_memory e o emissor JSON existente. Rejeita API sem handler único/sintaxe válida, preserva todo o conteúdo original, é idempotente e não altera outras rotas. Para versões oficiais reconhecidas usa alvo direto. Backup/rollback preservados.
- scripts/test_instalar_memoria_conhecimento.py: casos adicionais para API personalizada, quatro rotas efetivas, rejeição de projeto divergente, preservação de /api/products e /api/analytics, idempotência e reversibilidade da inserção. Testes de execução remota via GitHub Actions. Codespaces ainda não atualizado; nenhuma modificação ocorreu na tentativa relatada.


### 2026-11-30 — Diagnóstico: busca lexical não é memória conceitual
- O usuário perguntou por que "O que é CAPAG" apenas devolve menção à palavra e como a Modelagem distinguiria numero_empenho de valor_empenhado.
- Revisão de scripts/bi_knowledge_library.py e scripts/bi_knowledge_memory.py: query_concepts é correspondência de tokens e aliases, snippets_for_concepts extrai trechos. Nenhum significado normativo derivado do texto é persistido como definição homologada, e ModelKnowledgeContext mostrava evidências, não uma classificação semântica estruturada. interpret_for_model depende de Ollama configurado e executa rascunho pontual, sem catálogo persistido.
- Implementação inicial de apoio: scripts/bi_business_semantics.py classifica heurística e conservadoramente identificadores de transação (ex. numero_empenho, não somar, dimensão degenerada candidata), valores monetários (SUM depende do grão e da natureza acumulada), datas e indicadores compostos CAPAG (fórmula e vigência não presumidas). resolve_context inclui semantic_suggestion. UI de Modelagem destaca hipóteses separadas das fontes e requer revisão. Testes de nomes, papéis, agregação e invariantes; instalador de Memória foi atualizado para incluir script/teste e reconhecer revisões anteriores conhecidas.
- Pendente para a **verdadeira memória semântica**: processo de leitura e interpretação por LLM ancorado em trechos e páginas, vocabulário/versionamento por projeto, gravação de definição, atributos, relações e regras com validação explícita; resolver nomes/aliases de colunas e propor grão/esquema com ligação ao conceito aprovado. Não é correto dizer que essa aprendizagem a partir dos PDFs já funciona só por agregar classificadores. Sem modelo de linguagem configurado, não gerar definição conceitual fictícia.
- GitHub remoto atualizado, mas nenhum acesso à API local, aos PDFs do Codespaces ou prova de instalação local desta melhoria. Documentos e dados preservados.


### 2026-11-30 — Memória semântica versionada, separada da busca lexical
- Criada camada no script scripts/bi_business_semantics.py que diferencia hipótese técnica (papel e não agregação de numero_empenho) de conceito normativo guardado em business_concepts.json por projeto.
- learn_concepts só cria definições quando interpret_for_model responde com IA Ollama local efetivamente ativa, explicação não vazia e referências documentais coerentes. Usa PDFs já indexados, armazena até 4 rascunhos por lote, preserva modelos aprovados e avisa se a IA local não estiver configurada. IA nunca aprova seus próprios conceitos.
- approve_concept exige confirmed=true, rascunho e PDFs ainda ativos com hash original; marca approved. get_approved só disponibiliza definição de fonte ativa; exclusão ou substituição de documento invalida o uso sem excluir o histórico.
- Integração sem rotas novas: POST /index-knowledge com learn_semantics:true ou approve_concept, GET /knowledge-memory devolve semantic_catalog, POST /knowledge-context devolve business_concept aprovado por campo. A consulta ask_question retorna definição aprovada antes de trechos. Interfaces KnowledgeLibrary, ModelKnowledgeContext e KnowledgeQuestions atualizadas.
- Compatibilidade: o instalador scripts/instalar_memoria_conhecimento.py inclui arquivos e testes da camada, suporta versões anteriores conhecidas e mantém inserção cirúrgica em APIs locais personalizadas, backup, rollback, sem tocar em dados persistentes.
- Testes controlados simulam o retorno do LLM, verificam aprovação, persistência em arquivo, reaproveitamento na pergunta e Modelagem, inativação por lixeira, impedimento de fonte falsa e ausência de aprovação sem autorização. Não se pode afirmar que as definições reais dos PDFs foram interpretadas ou que o modelo local está configurado até testar no Codespaces; classificação por nome continua hipótese e confirmação da regra da tabela fato, grão, ligação e soma depende de avaliação da fonte de dados.


### 2026-11-30 — Verificação da conexão real entre IA, Codespaces e BI Factory
- Pergunta do usuário: como ter certeza se a IA está conectada no Codespaces? A existência de arquivos no GitHub ou variável no terminal não confirma que o backend usa um modelo real.
- scripts/diagnosticar_ia_codespaces.py faz diagnóstico somente leitura em um comando: identifica processo de scripts/serve_bi_factory_api.py (cwd do Codespaces), lê apenas BI_KNOWLEDGE_OLLAMA_MODEL e BI_KNOWLEDGE_OLLAMA_URL do ambiente do processo, consulta API 8505 e índice do projeto legado, valida endereço loopback Ollama na porta 11434, lista modelos do GET /api/tags, tenta geração JSON em POST /api/generate e, se houver documentos indexados, envia consulta CAPAG à rota POST /interpret para confirmar evidência+interpretação. Diferencia instalada/configurada da integração ponta a ponta. Nunca grava dados nem instala dependências.
- scripts/test_diagnosticar_ia_codespaces.py contém testes com respostas simuladas para configuração ausente, Ollama funcionando com integração completa, integração parcial (modelo responde mas API não comprovada), e bloqueio de URLs não locais. CI Pesquisa de Conhecimento Oficial executa os testes e compila sintaxe.
- Evidência local pendente: precisa execução no Codespaces por usuário. Resultado do comando é necessário para escolher entre instalar Ollama, baixar modelo, definir variável no serviço da API ou corrigir indexação. Não declarar ambiente com IA ativo por testes GitHub.


### 2026-11-30 — Diagnóstico confirmado sem Ollama; instalador controlado da IA
- Resultado verdadeiro de scripts/diagnosticar_ia_codespaces.py executado pelo usuário: binário Ollama NÃO; 11434 Connection refused; 0 modelos; BI_KNOWLEDGE_OLLAMA_MODEL ausente no processo da API 8505; API responde; 2 PDFs indexados; 5 trechos recuperados; nenhuma resposta de IA. Assim, ausência de conceito explicado pela falta de modelo de linguagem.
- Documentação oficial Ollama: instalação Linux por https://ollama.com/install.sh; catálogo qwen3:1.7b aproximadamente 1,4 GB. GitHub Codespaces pode variar de 2 CPUs/8 GB/32 GB para máquinas maiores. Escolhido modelo reduzido para o primeiro teste, sujeito a revisão da qualidade de português e de finanças públicas. Na CPU a latência pode ser alta.
- Criado scripts/instalar_ia_ollama_codespaces.sh que somente executa em /workspaces/bi-factory-seppe, valida recursos, inicia serviço Ollama local, baixa qwen3:1.7b, testa geração real, grava configuração no diretório .git e adiciona hook isolado e idempotente ao start_bi_factory_codespaces.sh, com backup e sem sobrescrever scripts/serve_bi_factory_api.py. O inicializador existente é chamado pelo monitor de Codespaces; sem recriar container. Reinicia apenas API de PID/cwd conhecidos e valida variável no seu ambiente.
- scripts/bi_knowledge_library.py atualizado remotamente para think:false, timeout de 100s e limite de contexto para CPU. Instalador novo aplica somente patch literal equivalente em cópia local com backup e valida sintaxe, sem substituir resto da biblioteca.
- scripts/test_instalar_ia_ollama_codespaces.py: validação estática de Bash, modelo/endereço local, backups, não execução de git reset/checkout, reinício restrito de API e patch pontual. CI sem execução de Ollama externo.
- Pendente até comando de instalação local: confirmação de instalação do sistema, pull do modelo, memória real, processo API herdando a variável e interpretação CAPAG amarrada às páginas. Respostas de IA permanecem rascunhos sujeitos à revisão e não autorizam fórmulas automaticamente.


### 2026-11-30 — Dependência zstd ausente bloqueou instalação Ollama no Codespaces
- Execução real pelo usuário do instalador de IA na branch local teste/cadastro-filtros-20261113: passou preflight inicial, RAM 7942 MiB, disco livre 24414 MiB; download do instalador oficial em https://ollama.com/install.sh ocorreu, mas script oficial interrompeu com "This version requires zstd for extraction". A API e os PDFs permaneceram preservados, e não há Ollama confirmado instalado.
- Corrigido scripts/instalar_ia_ollama_codespaces.sh para verificar o comando zstd **antes** de baixar/rodar o script oficial. Em Codespaces Debian/Ubuntu com apt-get: se root usa env DEBIAN_FRONTEND=noninteractive apt-get; caso contrário exige sudo -n e instala zstd via apt-get update -qq e apt-get install -y --no-install-recommends zstd. Valida executável após instalar, evita instalar se já disponível, interrompe com erro explícito se não houver apt/sudo autorizados. Nenhuma alteração a dados de projetos, PDFs ou editor.
- Teste scripts/test_instalar_ia_ollama_codespaces.py ampliado para validar pré-requisito e ordem antes do instalador Ollama, Bash -n e comportamento preservador. CI GitHub executa testes estáticos; execução real depende de rerun no Codespaces.

### 2026-11-30 — Infraestrutura de ponte ChatGPT ↔ GitHub ↔ Codespaces no BI Factory
- Demanda: reduzir Ctrl+C/Ctrl+V e transportar metodologia do UpPulse sem perder customizações de ECharts, Editor Visual 8507, Knowledge e documentos PDF.
- Verificado no GitHub: ponte anterior e autostart existem, porém o patch agent aceita só `web/bi_factory/src/main.jsx` em branch local `teste/cadastro-filtros-20261113`; demais alterações dependiam de instaladores específicos. Status do Codespace real não foi consultado.
- Nova branch remota `feat/ponte-fonte-unica-codespaces-bi-20261130`: agente V2 restrito + instalador único + testes + CI + protocolo. Nenhum patch foi aplicado ao checkout local; sem migrações, deploy ou conexão com banco/IA paga.
- Evidência de teste: GitHub Actions `46525936195` SUCCESS para agente/bootstrap/contratos offline no SHA `424ed6cad32af045eaf0f6be8dad4e20c7aa72c7`; nenhum teste real do agente residente ainda.
- Pendente: bootstrap único no terminal pelo usuário, Issue DIAGNOSTICO processada, persistência após pausa/rebuild e preview isolado. Não declarar `HOMOLOGADO` nem `ATIVO` até esses gates.

### 2026-11-30 — Bootstrap real e retorno autônomo do agente V2
- Usuário confirmou bootstrap no Codespaces. Consulta direta ao GitHub demonstrou Issue #28 fechada com DIAGNOSTICO e HTTP 200 em 8505/8506, branch local `teste/cadastro-filtros-20261113` com modificações mantidas.
- Em seguida ChatGPT abriu Issue #29 VALIDAR basic para commit `96cb8687086ec24b2d0a5745cdcf916e1b96fc08`, recebendo SUCCESS / PYTHON_SYNTAX do agente em snapshot isolado. Não houve cópia de logs pelo usuário.
- A automação de coordenação via Issues está comprovada para DIAGNOSTICO e VALIDAR basic. Preview de versão remota e outras validações ainda precisam ser homologadas.

### 2026-11-30 — Validação knowledge por Issue #30
- O agente V2 respondeu automaticamente à Issue https://github.com/edineilemes-source/bi-factory-seppe/issues/30 com `SUCCESS`, para o SHA `96cb8687086ec24b2d0a5745cdcf916e1b96fc08`.
- Etapas: `PYTHON_SYNTAX`, `TEST_KNOWLEDGE_FEDERATED`, `TEST_KNOWLEDGE_MEMORY`. Snapshot temporário removido; checkout e dados preservados.
- Comprova execução de testes offline da camada Conhecimento a partir do SHA remoto; não comprova execução de Ollama, API Conhecimento em ambiente real, preview isolado nem teste visual do editor.


### 2026-11-30 — Teste vivo Bridge UI e implementação PREVIEW sem dados reais
- GitHub Issue #31 [BI-BRIDGE] VALIDAR profile ui foi criada diretamente via conector GitHub para SHA 115ca1f45bf51724cbf3cb74ead9d7096650c441; agente residente respondeu SUCCESS, com PYTHON_SYNTAX,NPM_CI,VITE_BUILD em snapshot temporário, checkout e dados originais preservados. Fonte https://github.com/edineilemes-source/bi-factory-seppe/issues/31
- Verificada a configuração original Vite proxy /api para porta 8505: risco inaceitável de executar preview nessa configuração. Por isso criado servidor independente e restrito em 8520, servindo apenas dist compilado e endpoints /api artificiais, negando toda escrita com HTTP 403, sem proxy, sem storage e com banner de alerta, duração máxima 30 min.
- Agente novo reconhece [BI-BRIDGE] PREVIEW com JSON branch/commit/profile ui, SHA validado e npm ci/build em cópia isolada; não altera 8505, 8506 ou checkout. O bootstrap atualizado instala preview_server.py junto ao agent.py em .git e reinicia exclusivamente o agente antigo com PID/cwd/cmdline verificados.
- Testes do preview executaram HTTP real loopback: saúde, banner, dados sintéticos, recursos estáticos, bloqueio de POST/PATCH/PUT/DELETE, arquivos privados não servidos e restrições de path; GitHub CI voltou SUCCESS após correção dos testes.
- Pendente: atualizar bootstrap no Codespaces e receber comentário PREVIEW_READY de uma Issue PREVIEW, depois abrir URL privado da porta 8520 e homologar visualmente; não afirmar preview instalado antes disso.

### 2026-11-30 — Conciliação 3 vias sem sobrescrever personalizações
- Evidências de Codespaces: Issue #32 respondeu PREVIEW_READY 8520 com dados sintéticos e read-only; Issue #33 retornou full SUCCESS para sintaxe, knowledge e Vite.
- Criado scripts/bi_factory_reconcile.py: classifica hashes de arquivos permitidos do ancestral comum, SHA remoto e checkout local. Resume contagens, alterações exclusivas remotas, personalizações locais e conflitos, sem enviar conteúdo ou acessar storage.
- Agente snapshot atualizado com [BI-BRIDGE] CONCILIAR para profile full; valida SHA autorizado, exige branch local teste/cadastro-filtros-20261113, arquiva commit/ancestral temporariamente e não modifica checkout.
- Bootstrap instala reconcile.py na pasta privada .git da ponte; testes test_bi_factory_reconcile.py e workflow cobrem segurança, conflitos e symlinks.
- Gate seguinte: atualização da cópia residente do agente, processamento da Issue de auditoria e decisão sobre aplicação pontual com backup/rollback; não há deploy nem alteração da porta 8506.

### 2026-11-30 — Bridge VALIDAR full aprovado, CONCILIAR aguardando upgrade
- Issue #34 processada pelo agente residente com SUCCESS profile=full, SHA 1553f1070fb0298e188e4174a4466b26756609df, incluindo testes de API/Knowledge e build React em snapshot removido no final; checkout e dados preservados.
- Issue #35 criada como [BI-BRIDGE] CONCILIAR para o mesmo SHA, corpo JSON branch/commit/profile full; o agente instalado ainda não reconhece esse título e a Issue segue aberta, sem execução local.
- Pendente: usuário atualizar Ponte V2 pelo comando bootstrap único (fetch/git show), para que Issue #35 seja processada automaticamente e possamos planejar aplicação protegida à porta 8506. Sem claims de deploy.

### 2026-11-30 — Auditoria #35: 10 conflitos; triagem automática textual criada
- Evidência real da Issue #35: CONCILIACAO_REQUER_REVISAO, ancestral 751e292d4b06f41d79a3e7a1fc18b82e34c0ebcc, commit 1553f1070fb0298e188e4174a4466b26756609df, 24 arquivos auditados, 12 iguais, 2 remotos novos, 10 arquivos divergentes, 0 remoções, checkout alterado localmente preservado.
- 10 conflitos concentram API Python, biblioteca de conhecimento, página inicial React, DataWorkspace, estilos e componentes de Conhecimento. Não se pode simplesmente aplicar a versão remota na 8506 sem perder personalizações.
- Melhorado scripts/bi_factory_reconcile.py com simulate_three_way_merges: cópias temporárias dos três arquivos, git merge-file --diff3 -p, stdout descartado, sem alteração no arquivo original ou inclusão de código privado em Issue pública. Limite de 2 MB por arquivo; binários, arquivos externos/symlink, remoções e falhas são bloqueados. Resultado só agrega nomes de arquivos e categorias; nenhum conteúdo.
- test_bi_factory_reconcile.py ampliado com casos mescla textual limpa, edições sobrepostas e bloqueio de symlinks. GitHub Actions da ponte aprovado no commit de testes. Atualizado bootstrap para exigir módulo de simulação e instalar arquivos apenas na pasta de agente .git.
- Pendente nova instalação do agente via bootstrap já conhecido e execução de uma segunda Issue CONCILIAR. Ainda sem aplicação na 8506 nem confirmação de resolução funcional de conflitos. Não instalar via comando arbitrário da Issue.

### 2026-11-30 — Controle de corrida entre Issue nova e agente antigo
- Issue #37 [BI-BRIDGE] VALIDAR full foi processada com SUCCESS em snapshot remoto SHA 75c4d8fb4150d912b6d57adf671cb93d4b43198d. Evidência https://github.com/edineilemes-source/bi-factory-seppe/issues/37.
- Issue #36 [BI-BRIDGE] CONCILIAR foi processada pela versão antiga do agente antes de receber o módulo de simulação: resultado sem SIMULACAO_MERGE_3VIAS, ainda 10 conflitos e 2 novas adições, sem sobrescrita. Evidência https://github.com/edineilemes-source/bi-factory-seppe/issues/36.
- Evitar emitir nova CONCILIAR até verificar BOOTSTRAP_OK da atualização no Codespaces; emitir Issue fresca e confirmar que o comentário inclui SIMULACAO_MERGE_3VIAS. Não há plano de aplicação confirmado para a porta 8506.

### 2026-11-30 — Triagem real de merge #38, plano de integração #39
- Após bootstrap `BI_BRIDGE_V2_BOOTSTRAP_OK` com CONCILIAR, a Issue #38 [BI-BRIDGE] CONCILIAR foi emitida com SHA 19b1d53be00e741e155c6aa6b075185922ef95ab. O agente residente retornou 24 arquivos: 12 iguais, 2 novos remotos e 10 conflitos manuais; simulação git merge-file --diff3 encontrou 0 mesclas automáticas e 0 bloqueios. Issue fechada com checkout/API/storage preservados.
- Os 10 conflitos são API, biblioteca de Conhecimento/Modelagem, componentes React Conhecimento/Modelagem, main.jsx e style.css. Os dois arquivos novos não funcionam isoladamente, pois são referenciados por módulos conflitantes.
- Criado `docs/PLANO_CONCILIACAO_BI_8506_20261130.md` contendo ordenação da integração em quatro etapas, gates de regressão, cuidado com PDF/lixeira, produtos/pastas/layouts, e necessidade de backup/rollback antes de qualquer promoção para 8506.
- Issue #39 de acompanhamento criada, sem título de comando do agente e sem autorização de patch. Link https://github.com/edineilemes-source/bi-factory-seppe/issues/39.
- Não houve mudança em arquivos do Codespaces. Pendência: obter meio autorizado para reconciliar conteúdo de arquivos localmente sem revelar dados privados em Issue pública; planejar integrações pontuais, testá-las em candidato isolado e só então promover.

### 2026-12-01 — Preparação de candidato real sem alterar código do Codespaces
- Após 0 mesclas automáticas de 10 conflitos na Issue #38, criado `scripts/bi_factory_local_candidate.py` para copiar somente arquivos de código permitidos da árvore local (inclui arquivos personalizados não rastreados, evita storage, .env, symlinks, node_modules), acrescentando apenas dois módulos de código remoto ausentes.
- `scripts/bi_factory_snapshot_agent.py` passou a aceitar `[BI-BRIDGE] CANDIDATO` com commit SHA e profile ui; exige checkout na branch conhecida, valida commit, compila snapshot local com Vite/Python e abre preview 8521 read-only com dados fictícios. O preview protege acessos externos via CSP connect-src self.
- O bootstrap de ponte instala `local_candidate.py` junto ao agente em `.git/bi-factory-bridge-v2`; nenhum arquivo rastreado do checkout é substituído. Foram ampliados testes de segurança `test_bi_factory_local_candidate.py`, `test_bi_factory_snapshot_agent.py` e `test_bi_factory_preview_server.py`, integrados a `.github/workflows/bi-bridge-v2.yml`.
- GitHub Actions aprovou testes offline do novo candidato: https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46685560429. Testes não substituem execução real do candidato no Codespaces.
- Pendente bootstrap atualizador e Issue de CANDIDATO para testar a compilação da árvore local, mensurar importações e liberar uma visualização de homologação sintética sem API 8505. Nenhuma promoção para a porta 8506.

### 2026-12-01 — Issue #41 aprovada, candidato #40 aguarda atualização da Ponte
- GitHub Issue #40 criada com [BI-BRIDGE] CANDIDATO, SHA 042811632bfa648adabb4440182395f2688e69e6 e profile ui, para testar árvore de código local mais dois módulos remotos, com preview 8521 sintético; ainda sem execução pelo agente residente.
- GitHub Issue #41 [BI-BRIDGE] VALIDAR foi recebida e fechada com SUCCESS profile full para o mesmo commit: PYTHON_SYNTAX, TEST_KNOWLEDGE_FEDERATED, TEST_KNOWLEDGE_MEMORY, NPM_CI, VITE_BUILD. Validação de snapshot remoto não prova que código local + overlay compila.
- Pendente: um bootstrap restrito da Ponte V2, comando já conhecido git fetch + git show do instalador, para habilitar CANDIDATO no agente. Depois, ler Issue #40 e usar indicadores de imports do código local para preparar reconciliação pontual. Não alterar 8505, 8506, editor 8507, PDFs ou layouts antes da validação de candidato.

### 2026-12-01 — Reparação de dependência indevida de FETCH_HEAD no bootstrap V2
- Execução real fornecida pelo usuário resultou em `BLOCKED: RuntimeError FETCH_HEAD nao corresponde a branch autorizada` no bootstrap. Verificação antiga comparava `git rev-parse FETCH_HEAD` com `git ls-remote`, sujeita à concorrência de outras buscas e a atualizações do branch head; evento específico não pôde ser reconstruído apenas por esse erro.
- Atualizado bootstrap para validar URL origin canônica e buscar branch autorizada via ref privada `refs/bi-factory-bridge-v2/bootstrap`, sem depender do `FETCH_HEAD`. Instalação do agente continua confinada ao diretório `.git/bi-factory-bridge-v2`, sem modificação de checkout/produtos/layouts/PDFs.
- Criado `scripts/test_bi_factory_bridge_bootstrap.py` com testes de origem HTTPS/SSH, refspec estável, SHA inválido, bloqueio de repositório desconhecido. Workflow de ponte atualizado para executar nova suíte e corrigir paths glob malformatados. CI SUCCESS em https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46689752078; refspec validada em repo temporário fora do Codespaces.
- Próxima execução segura no terminal Codespaces troca as referências globais `FETCH_HEAD` por `refs/bi-factory-bridge-v2/installer`; depois verificar status da Issue #40 `[BI-BRIDGE] CANDIDATO`. Ainda NÃO executado com sucesso no Codespaces.

### 2026-12-01 — Evidência real de CANDIDATO_READY e diagnóstico dos serviços
- Usuário executou instalador atualizado via ref independente e obteve `BI_BRIDGE_V2_BOOTSTRAP_OK` com CANDIDATO, PREVIEW, CONCILIAR ativados, sem trocar a branch local.
- Issue #40 fechada pelo agente com `CANDIDATO_READY`: 78 arquivos locais de código copiados, dois módulos novos injetados somente no snapshot, testes sintaxe Python/npm ci/Vite build OK, preview sintético `8521`, TTL 30 minutos, leitura apenas, dados e checkout preservados.
- Flags da inspeção real: `fiscal_picker_imported=nao`; `semantic_module_imported=nao`; `fiscal_catalog_route_present=nao`; `knowledge_memory_route_present=sim`. A árvore remota importa esses módulos e serve a rota, mas essa diferença não autoriza substituir os dez arquivos locais conflitantes.
- Issue #42 `[BI-BRIDGE] DIAGNOSTICO` processada e fechada: `8505=200`, `8506=200`, branch `teste/cadastro-filtros-20261113`, checkout_modificado=sim. É confirmação de endpoints saudáveis, não de integração dos novos recursos.
- Issue #39 atualizada com plano de três contratos técnicos pendentes e cautela de preservar Editor 8507, produtos, PDFs, layout, Knowledge. Nenhum arquivo de produção/checkout foi alterado durante estas operações.

### 2026-12-01 — Integração protegida preparada após autorização de versão única
- Usuário pediu integração total em uma única aplicação. Preserve as customizações locais (branch teste/cadastro-filtros-20261113) e não faça merge remoto amplo porque Issue #38 confirmou dez conflitos manuais.
- Criado `scripts/bi_factory_fiscal_catalog.py`: catálogo STN/SICONFI read-only com leitura de períodos realmente importados do CSV, medidas e dimensões, sem supor bimestres ainda não disponíveis.
- Criado `scripts/bi_factory_integrate_unified.py`: adiciona exatamente os módulos sem conflito e liga três contratos ausentes (`FiscalSourcePicker` no React, `bi_business_semantics` na memória, `/api/fiscal-catalog` na API), com CSS pontual. Transforma somente arquivos do candidato e compila antes de alterar checkout.
- Processo de implantação com allowlist de sete caminhos, SHA de conteúdo antes de escrita, backup byte-a-byte e manifesto em .git, trocas atômicas, reinício somente da API 8505 de PID/cwd/args verificados, verificação HTTP em 8505/8506/editor8507, rollback de arquivos/processo em erro. Nenhum comando Git de mutação de checkout nem leitura de dados sensíveis enviado via Issue.
- Novos testes `scripts/test_bi_factory_integrate_unified.py` cobrem rota fiscal, preservação de handlers locais, extensão da memória, injeção no formulário, CSS, falha fechada em fonte desconhecida, backups, rollback, processo não identificado e períodos fiscais reais sem invenção.
- Ampliação do agente e bootstrap para ação `[BI-BRIDGE] INTEGRAR` controlada, profile full, branch local explícita e SHA autorizado. O agente atual do Codespaces ainda não possui a nova ação; executar upgrade de bootstrap antes de emitir a ação.
- Gate: testes CI + validação full por Issue + bootstrap no Codespaces + Issue INTEGRAR com resposta real. Até lá nenhuma mudança ocorreu no checkout local, API 8505 ou UI 8506. Mesmo execução confirmada não implica substituição dos sete outros arquivos em conflito.

### 2026-12-01 — Validação real #43 OK; integração #44 pendente de upgrade
- Issue #43 VALIDAR full concluída SUCCESS para SHA e09f884f9d7dd856053a966478c704acd90251b2, com testes Python, federated knowledge, knowledge memory e Vite; sem alteração ao checkout.
- Workflows CI de integração com 10 testes específicos de backup, rollback, mudanças idempotentes e leitura fiscal aprovados no commit df2413b74bdc58036979e5b11f727a9c82761fb2, run https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46694904447.
- Aberta Issue #44 `[BI-BRIDGE] INTEGRAR`, profile full, SHA e09f884f9d7dd856053a966478c704acd90251b2. Não será processada pelo agente antigo até atualizar o bootstrap; nenhuma alteração local feita até emissão do comando de atualização.
- Após bootstrap, verificar comentário da #44: `INTEGRACAO_APLICADA` ou `BLOCKED`. Só declarar sucesso e unificação parcial dos recursos fiscais/semânticos quando houver confirmação real de endpoints e backup. Persistem diferenças de versão nos outros sete módulos personalizados, que não podem ser sobrescritos cegamente.

### 2026-12-01 — #44 BLOCKED, sem escrita; parser tolerante e fail-closed
- Issue #44 `[BI-BRIDGE] INTEGRAR` foi processada pelo agente, mas bloqueada por `FORMULARIO_PRODUTO_NAO_RECONHECIDO`. A verificação de formulário ocorreu no candidato temporário, ANTES de escrita/backup da aplicação real. Reporte garantiu dados e checkout intocados.
- A causa técnica observável é o uso de único seletor literal `<label>Responsável técnico` para localizar JSX do produto no arquivo local divergente; não há cópia do JSX local nos resultados públicos da Issue.
- `scripts/bi_factory_integrate_unified.py` agora identifica pontos de inserção conservadores por estado `draft`/`setDraft`, condição `creation===product` e rótulos alternativos, com prioridade para campos do produto. Recusa múltiplos ou nenhum ponto comprovável. Relata só contagens de marcadores de código predefinidos para diagnóstico, jamais o conteúdo local.
- `test_bi_factory_integrate_unified.py` cobre campo técnico, Nome do produto, formulários desconhecidos, resposta sem dados privados, preservação de pastas/produtos e rollback. CI da Ponte aprovado em https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46696748288.
- Pendente executar bootstrap atualizado no Codespaces e criar nova Issue INTEGRAR com SHA atual após o bootstrap. Não declarar integração concluída sem mensagem `INTEGRACAO_APLICADA` ou `INTEGRACAO_JA_PRESENTE` e verificação de funcionalidades.

### 2026-12-01 — CI e VALIDAR full comprovados para correção do formulário
- GitHub Actions de segurança, candidato e integração #46696748288 concluiu success em SHA 7138c535ba62107fe8619e25dacf82d9a01e9d8a; suíte da nova identificação do cadastro e rollback passou.
- Issue #45 do agente V2 retornou SUCCESS profile full para SHA ac9d79179d1370229ebf96e7d4a65734651ab664 após correção, com syntax/knowledge/npm/Vite. É validação remota, não implantação no checkout.
- A próxima Issue INTEGRAR deve ser criada somente depois que bootstrap for atualizado; usar SHA efetivamente buscado pelo bootstrap e não `FETCH_HEAD`, evitando corrida com consultas concorrentes.
- Gate de aceitação: `INTEGRACAO_APLICADA` ou `INTEGRACAO_JA_PRESENTE`; qualquer `BLOCKED` mantém aplicação atual intacta e exige leitura do diagnóstico antes de novas tentativas. Mesmo sucesso requer verificação visual e funcional dos produtos/filtros/editor.

### 2026-12-01 — Issue #46 bloqueada; parser JSX sem rótulos ambíguos
- Issue #46 processada com BLOCKED; diagnóstico estrutural do formulário no Codespaces reportou muitos campos `draft`, `setDraft`, `creation_product`, `label_name`. Sem alterações de código, data, PDFs ou layout: a recusa ocorreu no candidato isolado.
- Em `scripts/bi_factory_integrate_unified.py`, substituída seleção por campos Nome/Responsável por seleção de JSX condicionado à criação de produto, exigindo contrato `draft` e ponto único. Fallback usa contêiner do cadastro compartilhado e adiciona guarda `creation===product` ao componente. Diante de ambiguidade, bloqueia sem escrita.
- Atualizado `scripts/test_bi_factory_integrate_unified.py` com casos de muitos nomes, fragmentos, fallback e duas expressões de criação conflitantes, além do caso representativo completo da UI remota sem seletor. CI success https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46752106475.
- Próximo gate: validação full do commit no agente residente e posterior bootstrap atualizado; somente então nova Issue INTEGRAR, sem reutilizar Issue #46. Não presumir que o código local foi mesclado ou que a tela foi testada visualmente.

### 2026-12-01 — Issue #47 confirma validação full do reparo do formulário
- Issue #47 `[BI-BRIDGE] VALIDAR` executou com SUCCESS em SHA df630737a19e256f67e55f232b4ed5141060d454: Python syntax, Knowledge Federated, Knowledge Memory, NPM_CI, VITE_BUILD, sem modificação no checkout.
- GitHub Actions run 46752106475 concluiu SUCCESS: identificação do container JSX específico de produto e fallback com condição de produto sobre cadastro compartilhado; rótulos repetidos não são tratados como âncora, casos ambíguos bloqueiam.
- A última Issue de integração real #46 continua BLOCKED e não houve alteração da porta 8506 ou dados. Futuro gate: bootstrap atualizado com ref Git exclusiva, depois nova Issue INTEGRAR. Só declarar aplicação quando comentário do agente comprovar `INTEGRACAO_APLICADA` ou `INTEGRACAO_JA_PRESENTE`.

### 2026-12-01 — Issue #48 INTEGRACAO_APLICADA, 7 destinos, backup preservado
- Atualização de bootstrap realizada pelo usuário via `refs/bi-factory-bridge-v2/installer`; criou Issue #48 de integração remota SHA de branch autorizada.
- A Ponte residente processou Issue #48 com `INTEGRACAO_APLICADA`, modificando 7 arquivos permitidos no checkout real. Verificações Python, Vite, endpoint fiscal, 8505, 8506, Editor Visual 8507 responderam OK; Issue fechada. URL https://github.com/edineilemes-source/bi-factory-seppe/issues/48.
- Backup confirmado pelo agente em `.git/bi-factory-bridge-v2/backups/issue-48` (não no repositório remoto), mantido para rollback se necessário.
- Integrado à árvore personalizada: seletor fiscal `FiscalSourcePicker` no cadastro, `/api/fiscal-catalog`, `bi_business_semantics` na memória, CSS correspondente. Não houve substituição integral dos 10 arquivos conflitantes; os demais módulos foram preservados.
- A execução preservou arquivos não permitidos, storage, produtos, pastas, PDFs e layouts. Ainda falta homologação funcional no navegador e decisão sobre versão Git canônica da árvore local atualizada; CI/health checks não validam todos os cliques.
- Aberta Issue #49 DIAGNOSTICO pós-integração para segunda conferência HTTP independente. Não alterar checkout para registrar documentos nesta etapa.

### 2026-12-01 — Diagnóstico de abertura externa 8506 e correção conservadora do Vite
- Issue #50 ABRIR: SUCCESS, serviços 8505 e 8506 iniciados e verificados localmente. Issue #51 DIAGNOSTICO: 8505=200, 8506=200, branch local personalizada preservada. Ainda sem observação da URL externa a partir do navegador do usuário.
- Repositório remoto inclui `scripts/bi_factory_repair_browser_8506.py`: sonda 8506 local e com Host exato `${CODESPACE_NAME}-8506.app.github.dev`; testa frontend `/src/main.jsx`, aplica patch em `vite.config.js` só mediante HTTP 403 de Vite conhecido e com arquivo/estrutura validada; backup SHA e rollback local, sem alterar API/storage/produtos/layouts/PDFs. Resposta 200 com Host orienta Ports/Private/abrir URL; servidor local indisponível ou host desconhecido bloqueia sem escrita.
- Testes isolados em `scripts/test_bi_factory_repair_browser_8506.py` garantem allowedHosts específico, rejeição de input host inválido, config preexistente respeitada, backup e rollback, ausência de modificação de storage e bloqueio em 403 não correspondente ao Vite. CI success https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46768617980.
- Não foi executado o script no Codespaces neste turno; a execução precisa de um único comando no terminal, evitando inventar diagnóstico de encaminhamento externo. Browser privado exige sessão autenticada no GitHub e link da aba Ports.

### 2026-12-01 — Conhecimento V2: modularização da pesquisa, biblioteca e consulta
- Observação real fornecida pelo usuário: 2 PDFs indexados, 90 páginas e 8 itens na lixeira; na tela antiga o resultado do PDF aparecia acima da pesquisa de novos documentos, misturando três processos.
- Criado `KnowledgeWorkspace.jsx` com três áreas navegáveis por tabs acessíveis; `KnowledgeChat.jsx` com prompt de perguntas por linguagem natural, mensagens sequenciais em tela, sugestões e provas documentais por documento/página/links; `KnowledgeSourceSearch.jsx` derivado do componente de pesquisa oficial removendo chat/biblioteca embutidos; `KnowledgeLibraryOverview.jsx` mostrando PDFs e memória de forma sucinta, expondo a tela administrativa original apenas ao expandir detalhes; `knowledge-workspace.css` responsivo.
- Atualizado `main.jsx` na branch remota para usar exclusivamente `KnowledgeWorkspace` na rota Conhecimento. Preservado `OfficialKnowledgeSearch` legado, `KnowledgeStart`, `KnowledgeQuestions` e `KnowledgeLibrary`; nenhum PDF ou dados foram modificados.
- Novo script `scripts/bi_factory_knowledge_ui_install.py`: aceita somente ref Git e branch local conhecidos, usa allowlist dos cinco novos arquivos + `main.jsx`, compila snapshot de todo código local selecionado antes de qualquer escrita, verifica URLs essenciais, guarda originais e hash SHA256 em backups privados dentro de .git, escreve por atomic replace, reverte em erro. Testes `scripts/test_bi_factory_knowledge_ui_install.py` cobrem patch mínimo/idempotente, import alternativo, ambiguidades, links simbólicos, allowlist de dados e endpoint de consulta.
- Atenção: backend atual responde `excerpt` quando não há Ollama; não dizer que existe IA gerativa configurada. Chat é a UI de consulta pronta para usar a IA local se conectada, com aviso claro de que a indexação não é treinamento.
- CI da Ponte #46770867054 SUCCESS com npm ci/Vite build + segurança, backend não alterado. **Pendente instalar no checkout personalizado do Codespaces**, homologar visualmente, conferir perguntas sobre os 2 PDFs reais e verificar que buscar/baixar/indexar continuam funcionais.

### 2026-12-01 — Conhecimento V2 compilado e validado pelo agente real
- Workflow CI 46770867054 concluiu sucesso com testes de roteamento e preservação de código local e build React/Vite.
- Issue #52 VALIDAR full no Codespaces concluiu SUCCESS em SHA 9fe849328bfc89101a077893a31491b4c603cf74, incluindo sintaxe, testes da memória e busca federada, npm ci e Vite build em snapshot. Checkout e dados originais preservados.
- O script de instalação segura no checkout `scripts/bi_factory_knowledge_ui_install.py` aguarda execução do usuário; sem saída real dele não alegar que a tela 8506 já está com novo layout.

### 2026-12-01 — Prompt visível no topo e CI final aprovado
A pedido do usuário, o campo para perguntar aos PDFs foi movido para antes da lista de mensagens, garantindo que o prompt apareça imediatamente ao abrir a aba padrão Conversar com o conhecimento, inclusive em telas menores. CSS adaptado com separação por borda. A última execução do GitHub Actions da ponte, https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46771279285, concluiu SUCCESS incluindo os testes de segurança e build Vite da UI final. O instalador do Codespaces ainda deve ser executado para promover o código local real; nenhuma alteração de documentos/PDFs foi feita por esta mudança remota.


### 2026-12-01 — Correção sem enfraquecer APT: Yarn sem chave bloqueava instalação do Ollama
- Terminal do usuário mostrou tentativa local do instalador interrompida ao instalar `zstd`: Yarn `NO_PUBKEY 62D54FD4003F6525`, `apt-get update` falhou; sem prova de Ollama/modelo instalado. Recursos informados: 7942 MiB RAM, 24405 MiB livres.
- Atualizado apenas `scripts/instalar_ia_ollama_codespaces.sh` na branch Git da Ponte (commit `f97d793846306cc50e95eac93f8d32a9bcc21062`): fallback de fontes APT temporárias que descarta linhas/estâncias Yarn; opção isolada usada apenas para `apt-get update/install zstd`. Preserva configuração APT original, assinaturas, dados e componentes de BI, sem permitir instalação não autenticada; bloqueia se não houver fontes válidas.
- Teste complementar em `scripts/test_instalar_ia_ollama_codespaces.py`, commit `a9391e22b8b0ffb4b0e12fd058f7ea4c157e12ff`; valida regras estáticas de isolamento/assinatura e execução `bash -n`. CI do commit inicial `46777233692` SUCCESS e do teste de regressão `46777295509` SUCCESS, incluindo sintaxe Bash, segurança da instalação e build/Knowledge. CI não executa a instalação real do Ollama.
- Nenhuma alteração executada neste turno no terminal Codespaces, nenhuma reinicialização de API/modelo, alteração de storage, PDFs, produtos ou checkout local. Próximo passo: usuário rodar comando único contra ref dedicada `ollama` e verificar saída de sucesso; confirmar resposta interpretada na consulta CAPAG.


### 2026-12-01 — RAG assíncrono evita timeout de conexão e distingue erro HTTP
- Observado pelo usuário: após instalação real de Ollama/Qwen3 e configuração da API 8505, nova tela de Conhecimento mostra 2 PDFs/90 páginas, mas `ask-knowledge` retorna `Falha ao consultar os documentos`. Falha visível compatível com resposta HTTP não JSON no proxy, não necessariamente com falha de IA. Status HTTP/log de execução real ainda não coletados.
- Implementados `scripts/bi_knowledge_async.py`, `web/bi_factory/src/KnowledgeChat.jsx`, instalador versionado `scripts/bi_factory_knowledge_async_install.py`. O frontend exibe código HTTP e mensagem, acompanha job por GET curta; backend executa consulta longa em ThreadPoolExecutor CPU limitado, guarda resultado em memória efêmera e verifica projeto antes de revelar status. API existente só recebe import e duas rotas via patch seguro; endpoint síncrono antigo permanece.
- Testes `scripts/test_bi_knowledge_async.py`, `scripts/test_bi_factory_knowledge_async_install.py` e ajuste contratual `scripts/test_bi_factory_knowledge_ui_install.py`; workflow `.github/workflows/bi-bridge-v2.yml` atualizado. CI [#46779623973](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46779623973) SUCCESS com py_compile, testes, npm build.
- GitHub remoto atualizado, mas Codespaces real **não alterado nesta entrega**. Nenhuma operação local de PDF, banco, produto, layout, storage, merge ou reset. Gate para uso: `git fetch` da branch canônica em ref dedicada `knowledge-async` e `git show` do instalador; validar `CONHECIMENTO_ASYNC_APLICADO` e a resposta CAPAG com fontes na porta 8506. Problemas reais remanescentes dependem de log HTTP local, sem inventar diagnóstico.


### 2026-12-02 — Compatibilidade de rota assíncrona com API personalizada da 8505
- Usuário rodou o comando único anterior para implantar jobs RAG; retorno local `BLOCKED: ANCORAS_API_DESCONHECIDAS`, sem provas de escrita ou reinício. Instalador falhava por comparação literal do código contra branch Git, que não reflete a API personalizada local. 
- Patch restrito em `scripts/bi_factory_knowledge_async_install.py`: remoção da exigência de `discovery`; busca única, dentro de `_projects_dispatch`, por GET `knowledge-memory` e POST `ask-knowledge`, incluindo chamadas conhecidas de `knowledge_memory`. Aceita espaços/aspas alternativos; continua fail-closed se rota, import ou estrutura não puderem ser confirmados. Não sobrescreve a API da versão remota, nem altera PDFs/produtos/layouts/storage.
- Testes com API original do GitHub e variações de formatação em `scripts/test_bi_factory_knowledge_async_install.py`; CI [#46780324818](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46780324818) SUCCESS. Correção Git ainda não aplicada ao Codespaces. Nova ref precisa ser buscada e instalada; caso a API local seja diferente de modo semântico, bloqueio específico possibilita diagnóstico sem divulgar código ou dados.


### 2026-12-02 — Diagnóstico `IMPORT_2` e correção compatível com imports repetidos
- Entrada local do usuário: `BLOCKED: ANCORAS_API_DESCONHECIDAS_IMPORT_2` na execução do instalador remoto. O guard antigo exigia exatamente um `import bi_knowledge_memory as knowledge_memory`, embora o arquivo personalizado contenha duas ocorrências. Nenhuma modificação local foi efetuada.
- Recriado o script a partir de uma versão anterior CI SUCCESS, evitando editar as demais rotinas; alteração localizada no contador de imports e escolha do import global, preservando duplicatas. Caso não exista import global, bloqueio `ANCORAS_API_DESCONHECIDAS_IMPORT_GLOBAL_N`. Sem alteração das rotas de outros módulos, armazenamento, editor, PDFs ou dados.
- Testes reais com texto da API versionada, duplicação de import e import interno, além de patch idempotente. CI [#46781292814](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46781292814) SUCCESS após corrigir escapes sintéticos dos testes.
- Pendente executar instalador revisado no checkout personalizado e homologar operação ponta a ponta PDF → IA Ollama → chat; branch local não está disponível via GitHub remoto. Backup/rollback preservados.


### 2026-12-02 — Inserção por AST do roteador de Conhecimento (sem dependência da rota antiga)
- Terceira evidência local: `BLOCKED: ANCORAS_API_DESCONHECIDAS_ASK_KNOWLEDGE_0`; instalador anterior exigia `knowledge_memory.ask_question` dentro de uma rota textual específica. Checkout local `teste/cadastro-filtros-20261113` personalizado não publicado no GitHub, portanto não assumir como está seu código.
- Novo `patch_api` usa `ast.parse` sobre código local e valida Handler/dispatcher/GET/POST, sem match textual de `ask-knowledge`. Injeta apenas um import global `bi_knowledge_async` e dois comandos no início de `_projects_dispatch`, protegidos pelo marcador `BI_KNOWLEDGE_ASYNC_DISPATCH_V3`; preserva todos os imports e rotas anteriores, idempotente. Sem rota/assinatura consistente, bloqueia antes de escrever. Roteamento exclusivo implementado em `bi_knowledge_async.dispatch_request` com POST e GET curtos.
- CI [#46784212428](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46784212428) SUCCESS, incluindo testes da fila/HTTP/AST, snapshot de UI e npm/Vite build. Não foi implantado no Codespaces durante esta alteração remota. Nenhum PDF, banco, layout, produto ou serviço local manipulado pelo GitHub.
- A instalar por `refs/bi-factory-bridge-v2/knowledge-async` no Codespaces. Após `CONHECIMENTO_ASYNC_APLICADO`, testar consulta CAPAG real e conferir resposta `ai_local` e páginas citadas. A hipótese inicial de timeout de gateway ainda não está comprovada por log HTTP local.


### 2026-12-02 — Evidência de fallback RAG: PDF funciona, resposta por Ollama ausente
- Usuário enviou captura da conversa CAPAG exibindo cinco fontes e um trecho literal. O fluxo `query_concepts` funciona e a interface exibe o contrato `excerpt`; a captura não revela se `BI_KNOWLEDGE_OLLAMA_MODEL` estava presente no processo API, se o servidor Ollama respondia, se extrapolou o timeout HTTP ou se retornou JSON sem `explicacao`.
- Inspeção remota de `scripts/bi_knowledge_memory.py` e `scripts/bi_knowledge_library.py`: biblioteca retornaria `status` com falha, mas `ask_question` não inclui esse campo em `answer_type=excerpt`. Não modificar os dois módulos personalizados sem verificar conteúdo local.
- Novo diagnóstico read-only `scripts/bi_factory_ollama_readonly_diagnostic.py`: identifica processo único da API do Codespaces, lê **somente** duas variáveis permitidas desse processo, valida endpoint local e a geração documental real com evidências CAPAG, sem imprimir conteúdos nem alterar armazenamento. Detecta especificamente JSON sem `explicacao`. Teste unitário e execução CI a acompanhar. Próximo passo: executar uma vez no Codespaces via `git show` de ref isolada, recuperar código de causa e corrigir problema real.


### 2026-12-02 — Resultado do diagnóstico real de Ollama e refinamento da classificação
- Resultado recebido no terminal local do usuário: API e Ollama ativos; `qwen3:1.7b` configurado e instalado; 5 evidências CAPAG; `SINTESE_IA=NAO`; erro agregado `RESPOSTA_OLLAMA_INVALIDA_OU_FALHA_HTTP`. Não há prova de falha específica de rede nem JSON; a versão anterior ocultava o tipo.
- Atualizado diagnóstico read-only para códigos HTTP 400/404/500/503, JSON vazio e malformado/truncado, referências inválidas, conexão recusada/interrompida; nenhuma impressão de conteúdo dos documentos nem resposta literal do modelo. Testes de classificação estendidos. Nenhuma mudança na API executada nem nos arquivos locais.
- Objetivo do próximo ensaio: obter classificação segura do erro, corrigir biblioteca RAG somente se o motivo for identificado, sem reinstalação desnecessária ou sobrescrita do checkout com personalizações.


### 2026-12-02 — HTTP500 real do Ollama e sonda única sem alteração do projeto
- Usuário executou diagnóstico V2, confirmou modelo Qwen3 presente, Ollama `/api/tags` OK, RAG CAPAG com 5 fontes, mas `RESULTADO=OLLAMA_HTTP_500` na geração. HTTP500 não é resposta malformada: ocorreu erro efetivo do serviço de IA. A causa interna (memória/runner/parâmetro/bugs) continua desconhecida, pois `interpret_for_model` captura `HTTPError` e descarta o corpo do erro.
- Nova sonda local `scripts/bi_factory_ollama_http500_probe.py` consulta índices de memória do cgroup, classifica log do Ollama sem imprimi-lo, envia uma única requisição JSON **sintética** com contexto pequeno e interpreta HTTPError sem expor conteúdo. Retorna códigos de estado e categoria; leitura de /proc/cgroup e localhost apenas. Testes offline sintéticos e workflow CI. Nada foi instalado/reiniciado no Codespaces durante esta etapa do GitHub.
- Próximo passo: usar diagnóstico para discriminar `MEMORIA_INSUFICIENTE` de `PROCESSO_DO_MODELO_ENCERROU` e verificar se a mesma configuração em menor contexto gera JSON corretamente. Só depois ajustar recursos/parâmetros com validação end-to-end, sem sobrescrever as personalizações da branch local.


### 2026-12-02 — Reparo RAG limitado por teste real e rollback para HTTP500 de Ollama
- Sonda do usuário confirmou modelo `qwen3:1.7b` funcional em geração artificial pequena `num_ctx=1024`, mesmo após consulta documental maior falhar com HTTP500. Sem OOM kills ou causa identificada no log consultado; memória declarada ILIMITADA no cgroup (não concluir RAM física ilimitada).
- Implementado reparador `scripts/bi_factory_ollama_rag_repair.py` em branch Git. Executa testes reais da biblioteca personalizada via função candidata carregada em memória com PDFs do próprio projeto, dois perfis de contexto menor, valida explicação e referências, seleciona apenas perfil que gerou síntese. Se falha, não escreve; se sucesso, altera apenas a função `interpret_for_model`, com backup, hash, compilação Python, reinício de API 8505 e rollback. Segredos e conteúdos das respostas não são impressos. Código fora da função permanece preservado.
- `scripts/test_bi_factory_ollama_rag_repair.py` (simulação sem dados reais) e workflow CI [46926644297](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46926644297) SUCCESS. Nenhuma alteração implantada nesta sessão no checkout personalizado. Necessária homologação ponta a ponta na UI 8506 após aplicação Codespaces.

### 2026-12-02 — Confirmação de implantação local do reparo Ollama com síntese CAPAG
- Usuário executou a instalação protegida por `git fetch`/`git show` no Codespaces; terminal confirmou `TESTE_PERFIL=REDUZIDO_2`, `TESTE_RESULTADO=SINTESE_REAL_VALIDADA`, `RAG_OLLAMA_CORRIGIDO`, API 8505 OK, React 8506 OK, modelo local OK.
- Alteração restrita da interpretação em `scripts/bi_knowledge_library.py` local para usar 2 trechos, menor contexto e limite de geração; sem modificação dos PDFs, índices, produtos, layouts ou editor. Backup local `.git/bi-factory-bridge-v2/backups/ollama-rag-adapt-20261202T163657-971a8b4e` preservado.
- Próxima validação: interface `Conhecimento` no navegador 8506 deve mostrar `Resposta elaborada pela IA local` com fontes e páginas. O teste do instalador prova síntese real na biblioteca; não prova ainda o percurso completo navegador → API → modelo no uso normal.


### 2026-12-02 — Primeira resposta real da IA na tela; correção de perda da pergunta integral
- Evidência da captura de Conhecimento no navegador: 2 PDFs/90 páginas, status `Resposta elaborada pela IA local`, cinco referências, pergunta sobre CAPAG e indicadores; resposta parcialmente adequada mas contraditória quanto à definição de CAPAG. O sucesso técnico do caminho de dados está homologado, a interpretação semântica ainda não.
- Código verificado: `bi_knowledge_memory.ask_question` repassa apenas `concept` (ex.: `capag`) para `bi_knowledge_library.interpret_for_model`, descartando `o que é...` e `quais indicadores`. Criado reparo restrito `scripts/bi_factory_rag_full_question_install.py`: separação `question` (texto integral ao modelo) / `search_query` (termo focal ao recuperador), preservando o perfil anterior de 2 trechos/1024 contexto. Simula candidato com IA local real antes de qualquer escrita, exige resultado com explicação e referências, backup/rollback, sem afetar PDF, índice, catálogo ou editor. Se estrutura local divergente, interrompe sem escrever.
- Testes do instalador e salvaguardas na CI [46928192718](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46928192718) SUCCESS. Código remoto pronto, instalação no Codespaces e nova homologação da qualidade **pendentes**.


### 2026-12-02 — Candidato RAG de pergunta integral bloqueado; perfis compactos e diagnóstico sanitizado
- Retorno real no Codespaces: `TESTE_OLLAMA_PERGUNTA_INTEGRAL=EXECUTANDO` seguido de `BLOCKED: TESTE_NAO_PRODUZIU_EXPLICACAO_REFERENCIADA; SEM_ALTERACOES`. O instalador não gravou arquivos nem reiniciou API; perfil REDUZIDO_2 confirmado anteriormente continua intacto.
- Ajustado o reparo no GitHub para testar até três variações compactas de instruções e trechos no modelo local, sem imprimir textos, cada uma distinguindo erro HTTP/timeout/JSON/explicação/referência. O código só será gravado quando um candidato emitir resposta com referências válidas. A biblioteca personalizada e os PDFs permanecem intactos enquanto os testes falharem.
- Regressões unitárias atualizadas e execução de GitHub Actions solicitada pela alteração. A aprovação CI não prova execução do Ollama real; pendência de homologação no navegador.


### 2026-12-02 — Aplicação real do perfil COMPACTO_2 com pergunta integral
- Terminal enviado pelo usuário: perfil COMPACTO_2 testado com Ollama real `SINTESE_VALIDA` e instalado `RAG_PERGUNTA_INTEGRAL_APLICADO`; API 8505 e React 8506 confirmados operacionais. Candidato anterior bloqueado com segurança, sem alterações, e o novo instalador só gravou código após teste com sucesso.
- O código local de `bi_knowledge_memory.py` agora repassa a pergunta integral ao modelo, separando o termo focal da busca documental. `bi_knowledge_library.py` usa contexto e prompt compactos (2 trechos de 260 caracteres, 1024 tokens). Backup em `.git/bi-factory-bridge-v2/backups/rag-full-question-20261202T165219-893c3035`.
- Pendente: homologação da qualidade factual na interface do Conhecimento com fontes verificáveis. Não presumir que a resposta técnica correta já foi obtida apenas a partir do teste do instalador.


### 2026-12-02 — UX de perguntas consecutivas e medição de latência do RAG
- Captura real do usuário mostra perguntas encadeadas (CAPAG, indicador endividamento) e formulário da conversa localizado no topo, o que obriga rolagem para nova pergunta; também relatou geração lenta do Ollama/Qwen3 em Codespaces.
- Branch canônica atualizada: moved single `KnowledgeChat` composer below history, smooth bottom scroll and input focus after latest answer; added ephemeral in-memory repeat-question cache (20 entries, project/revision reset) and per-answer wall-time display. CSS module restricted to Conhecimento. A API local de `ask-knowledge-jobs` continua igual; o modelo local com perfil COMPACTO_2 mantém `num_ctx=1024` e `num_predict=220`, com apenas `keep_alive=10m` na requisição para reduzir recargas em períodos de uso contínuo.
- Instalador isolado `bi_factory_knowledge_followup_install.py` usa Git 3-way merge in memory contra blobs base originais, checa parsing JSX/CSS, preserva personalizações e PDFs, faz backup/rollback e reinicia apenas API 8505. Testes `test_bi_factory_knowledge_followup_install.py` e workflow CI [46932881643](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46932881643) SUCCESS. A implementação no Codespaces real está pendente; não declarar ganho de latência antes de obter medições da UI.


### 2026-12-03 — Consulta CAPAG com 102,8s e sem síntese; contenção de latência e cache inválido
- Captura do usuário: pergunta CAPAG retornou `Trechos dos PDFs — IA não produziu síntese` após 102,8 s; cinco fontes disponíveis. Código ativo no perfil COMPACTO_2 tem timeout de 100 s. Coincidência forte de timeout, não confirmada por log. Falha impede homologação de desempenho e qualidade da IA local.
- Revisão do React mostrou `answerCache.current.set(key,result)` sem restrição de `answer_type`; isso armazenava resultados `excerpt` e poderia apresentar uma falha antiga instantaneamente após correção. Corrigido no código versionado para cache apenas de resultados de síntese ou conceitos aprovados e zerar cache no botão `Nova conversa`.
- Novo instalador `scripts/bi_factory_knowledge_fast_timeout_install.py` protege arquivos locais com validações de branch, perfil, âncoras, JS/Python e hashes, cria backup e rollback. Ajuste proposto: `num_predict=96`, prompt JSON curto fundamentado em fontes, `timeout=42` no Ollama, status controlado sem erros brutos, texto claro de fallback na interface. Modelos, PDFs, documentos, índices, produtos e layout de outros módulos não são alterados. CI unitária e Vite [47125234916](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/47125234916) SUCCESS; execução real do Codespaces ainda pendente.
- Não afirmar melhoria real até que a consulta seja repetida após a instalação; se ainda exceder o limite, propor investigação do throughput de geração local e alternativa arquitetural (modelo local mais leve/hardware mais rápido), não apenas sucessivos aumentos do timeout.


### 2026-12-03 — Compilador de conhecimento dimensional V1 (piloto isolado)
- Decisão do usuário: Docling + LlamaIndex + Ollama local para adquirir conhecimento reutilizável na modelagem. Escopo completo: conceitos, entidades, relações, fatos, dimensões, medidas, regras e indicadores; separar aquisição documental de perguntas interativas.
- Branch isolada `feat/compilador-conhecimento-dimensional-20261203`, derivada de 1df2cf8e0b6cebbf58fd5eb7824f351d64c1a2fb. Código do piloto em `scripts/bi_knowledge_compiler.py`, último SHA de código 28a5260287c27d934ea1057dba622c3e8a13bc26; testes `scripts/test_bi_knowledge_compiler.py`, dependências em `scripts/requirements-knowledge-compiler.txt`; workflow offline d6f686bff9cb94ae5aae36b3d670831568fdaac5. Não houve merge, alteração no checkout local, reinício ou execução com PDFs reais.
- Piloto CLI consulta PDFs ativos do projeto, reaproveita índice existente ou usa Docling com pesos locais fornecidos; LlamaIndex faz extração estruturada Pydantic pelo Ollama loopback. Valida citação textual no trecho, mantém documento/SHA/página, status candidato, aprovação explícita, invalidando fontes removidas/alteradas; associa nomes/aliases aprovados a cabeçalhos CSV sem inferir agregação. Nenhuma execução de SQL/DDL ou fórmula gerada. SQLite separado por projeto é decisão transitória para validar sem migração ou dependência de servidor; PostgreSQL/pgvector, busca semântica vetorial, grafo consolidado, análise de cardinalidade/grão com dados reais, API e integração da UI 8506 são pendências, não entregas.
- Testes sintéticos cobrem retomada sem inferência repetida, persistência, revisão, evidência inválida, relações, fonte desatualizada e mapeamento. Resultado CI deve ser consultado antes de declarar aprovado; nenhuma inferência Ollama/Docling real foi verificada. As versões das dependências precisam ser travadas após ensaio, e rede externa bloqueada para garantir implantação offline; o Qwen3 1.7B já apresentou falhas de latência no ambiente local, portanto não declarar desempenho nem precisão.
- Próximo gate: instalar dependências em venv independente e validar um trecho de cada PDF CAPAG, medir tempo, verificar páginas e candidatos; depois ampliar processamento com fila persistente, dicionário e grafo revisável, perfil de dados, modelo dimensional candidato, API/UI. Não modificar ECharts, PDFs, produtos ou storage legado. Não utilizar GitHub Actions com documentos reais.

### 2026-12-03 — Instalador local do compilador
- Criado `scripts/install_knowledge_compiler_local.sh` no commit b8fd49efa3258939c6a8d8dd12d7719850bfd564. Execução explícita pelo operador, checkout local conhecido; usa revisão fixa 28a5260287c27d934ea1057dba622c3e8a13bc26 e venv privada em `.git/knowledge-compiler-v1`, sem trocar branch, reiniciar serviços ou modificar arquivos rastreados. Exige 8 GiB livres como estimativa conservadora, instala LlamaIndex/Ollama, PyTorch CPU e Docling, baixa pesos antes da consulta e registra versões instaladas.
- Valida imports, pip check, sete testes sintéticos e extração local do modelo já instalado `qwen3:1.7b` em um trecho de até dois PDFs ativos indexados do projeto `pmcg-financas-publicas`. Grava somente candidatos no SQLite novo; não exibe trechos, não aprova automaticamente, não utiliza CI com documentos reais. Conversão real Docling e integração 8506 permanecem pendentes; operação totalmente isolada de rede requer configuração adicional. O instalador ainda não foi executado no Codespaces, nem dependências/modelos verificados nessa máquina. CI de sintaxe bash acrescentada no commit ec0d9369b56eaf9b27fb90f1592102ee14c31e42.

### 2026-12-03 — Instalação comprovada; extração inicial falhou após 150,5 s
- Saída real do operador: modelos Docling baixados para `.git/knowledge-compiler-v1/models`, `No broken requirements found`, 7/7 testes OK, `DEPENDENCIAS_IMPORTADAS=OK`, `COMPILADOR_DEPENDENCIAS_INSTALADAS`, seguida de `{"status":"falha","categoria":"ValueError","segundos":150.5}`. Instalação/importação comprovadas; não há prova da causa específica da falha nem do resultado do segundo PDF. Não reinstalar dependências.
- Adaptador piloto `scripts/bi_knowledge_compiler_compact.py`, commit 3da0f9780b22fb866ab121248728c71a3a539905: geração direta Ollama loopback, esquema JSON nativo, think=false, num_ctx=1024, num_predict=128, timeout 65 s, até 2 candidatos por trecho de 300 caracteres. Referência numérica seleciona fragmento literal; validação de categoria, nome, relacionamentos e evidência pelo núcleo V1. Mantém candidatos e revisão humana; não prova correção semântica. Usa engine distinto para retomar sem colisão com V1. Categorias de falha sanitizadas e métricas de geração sem conteúdo do PDF. Mantém LlamaIndex e Docling instalados, sem usar LlamaIndex na inferência deste piloto; extração aprofundada e conversão Docling real continuam pendentes. Não modifica checkout, API, ECharts ou PDFs. Executar somente após término do instalador anterior, sob flock compartilhado. CI expandida no commit 2fb269ff6475eff342f60cea6ce74cc93bee0633; resultado e piloto real devem ser confirmados antes de promoção.

### 2026-12-03 — Extração compacta real confirmada e compilação incremental
- Evidência direta do terminal: cinco testes compactos OK; Ollama `done_reason=stop`, 66 tokens, 21,0 s (página 6, 2 candidatos, 21,1 s total) e 68 tokens, 10,2 s (página 1, 2 candidatos, 10,3 s total); `PILOTO_COMPACTO_OK | CANDIDATOS_REQUEREM_REVISAO`. Quatro candidatos reportados em dois PDFs ativos. Isso confirma extração e persistência com o perfil compacto, não validade semântica, completude do acervo, funcionamento offline com rede bloqueada, conversão Docling real, integração LlamaIndex ou UI.
- Criado `scripts/bi_knowledge_compiler_batch.py` (c254598fc96a319c91ca2a38ddb3403224bd4ab6): agenda janelas de até 300 caracteres com sobreposição, alterna documentos e páginas, reaproveita o ID exato dos dois trechos piloto, grava conclusão por trecho e tentativas malsucedidas em tabela nova do SQLite existente. Falhas seguem pendentes; prioriza trechos não tentados e interrompe lote em timeout/erro HTTP Ollama. Status informa cobertura do índice existente (não do PDF integral), categorias e estados; `--show` lista nomes/fontes/páginas apenas no terminal local. `--limit` de 0 a 100, padrão 0 para consulta imediata, lote inicial sugerido 12. Não aprova automaticamente, não modifica índice legado, PDFs, checkout nem serviços. CI expandida e01da4eb0975b23f5bef6e406e81b42f3de6f8cb, verificar resultado. Execução local do lote ainda pendente. Próximo gate: verificar candidatos, medir cobertura/latência e integrar catálogo revisável e modelagem, sem confundir candidato com fato validado.

### 2026-12-03 — Lote real confirmado; necessidade de classificação dimensional V3
- Terminal do operador confirma 851 trechos planejados, 13 concluídos (2 piloto + 11 de 12 novos), 838 pendentes, 1 falha LIMITE_TOKENS, 26 candidatos (19 concept, 3 entity, 4 fact). Repetições de cabeçalho e STN; Liquidez Relativa classificada como concept; requisitos e condições de elegibilidade como fact. Nenhum candidato aprovado, sem medidas/dimensões/relações extraídas neste lote. Não confundir registros com conceitos únicos.
- Novo `scripts/bi_knowledge_compiler_semantic.py` (b53247024a4ce04061a04fb874122fde0d3d27ce) preserva V2 e evidências; agrupa candidatos não rejeitados por nome canônico/categoria sugerida, com todas as páginas/fontes; regras de triagem para títulos, órgãos, indicadores fiscais e enunciados normativos, fatos sem grão marcado como revisão. São sugestões, não validação normativa. Novo engine V3 mantém IDs separados, reavalia trechos priorizando sinais de BI, sem descartar páginas; prompt diferencia evento, regra, dimensão, medida, indicador e relação; até 2 itens e 160 tokens, nova tentativa com 1 item se JSON truncado/inválido. Não altera PDFs, índice legado, arquivos rastreados locais, servidores nem status de aprovação. Lote inicial 8, catálogo local consolidado, sem envio externo. CI com sete testes adicionais no commit d691f7069b796fb76cfc0d7bdb0841fdca406952; verificar resultado. A classificação e geração V3 ainda não homologadas no ambiente real; grafo persistente, perfil de dados, Docling real e UI permanecem pendentes.

### 2026-12-03 — V3 real bem-sucedida; extração focal orientada a modelagem
- Terminal confirma V3 8/8 trechos compilados, duas recuperações de limite de tokens, 40 registros ativos, 26 grupos candidatos (5 concept, 3 document_reference, 2 entity, 1 fact_to_review, 12 indicator, 3 rule), 843 trechos V3 pendentes. Consolidação STN reúne seis registros. Ainda há nomes incompletos e genéricos (V, índice, média ponderada, fragmentos de incisos), nenhum grupo measure/dimension/relationship. A classificação semântica não foi homologada, nem o corpus completo processado.
- Criado `scripts/bi_knowledge_modeling_focus.py` (0f38f80e3102c3b7f949e2ba1734629bc263403e): visão consolidada preserva registros, citações, página, SHA, classificação original, motor e status, separa termos genéricos/fragmentos em `incomplete_review`; normalização adicional Endividamento (DC) como hipótese de agrupamento. Filas independentes por classe measure/dimension/relationship/fact, priorizadas por sinais textuais, apenas um item por chamada Ollama local, nome literal na evidência ou ambas extremidades da relação presentes no fragmento; sem validação de predicado, cardinalidade, grão, fórmula ou vigência. Reaproveita SQLite e checkpoints separados; não reprocessa obrigatoriamente todo o acervo, não aprova nem altera registros V1–V3. Lote sugerido 2 por classe, até 8 chamadas; catálogo exibido localmente. Testes adicionais no commit 891672775a3e42c599e2e92fe446d130112ad4bd; verificar resultado. Piloto focal ainda não executado no Codespaces. Grafo persistente, análise de dados reais, Docling real, interface e modelagem permanecem pendentes. Sem modificações em checkout, portas ou PDFs.

### 2026-12-03 — Integração do compilador à aplicação 8506 (primeira entrega integrada)
- Decisão explícita do usuário: interromper a multiplicação de testes CLI e incorporar aquisição/extração/interpretação, dicionário e geração relacional/multidimensional à ferramenta, independente do ChatGPT. O perfil tabular e motores `core/*` existentes permanecem preservados.
- `scripts/bi_knowledge_integrated.py` (3336e6e4bd1f494213d75a8b2a1ea93c854b91c2, correções até 4d262da461ee7b31640266eeb6625865f86a01cb) integra API por projeto: status, catálogo, início/pausa, revisão explícita, configuração automática, proposta e recuperação do último rascunho. Worker local serial com lock compartilhado, indexação existente, checkpoints SQLite, filas geral/especializada intercaladas, limite de três falhas por trecho em execuções sucessivas. Configuração automática opt-in persiste; eventos de upload/download/indexação na API agendam processamento enquanto servidor ativo. Fila em execução não sobrevive ao desligamento; checkpoints sobrevivem e usuário retoma pela interface. Não há autorização de execução SQL/DDL/ETL nem homologação automática de conceitos.
- `web/bi_factory/src/KnowledgeCompilerPanel.jsx` (72514babd5e311b54dc02d9dc7049073acf9ae92, atualização 877824541ebe8b7b145f01bd2f2ae7f7ba4fb416) integra nova aba em KnowledgeWorkspace e seção de proposta em DataWorkspace/Modelagem, mantendo chat/biblioteca/fluxo analítico. Catálogo com busca, categoria, evidência/página, aprovação ou rejeição de registro original. Proposta relacional por abas e vínculos candidatos por nome/tipo/chave amostral, dimensional por medidas/eixos identificados; usa perfil recebido da interface, correspondência exata de nome/alias, conceitos aprovados para ajuste de papel, sem validar chaves, cardinalidades, grão, aditividade ou fórmula. Último rascunho por projeto persistido em JSON, exportável; não é modelo físico nem diagrama ER editável. Não confundir com execução dos motores legados. Ainda não há vinculação forte de ID da análise a projeto no adaptador legado, nem persistência de múltiplos rascunhos, nem revalidação de evidências em rascunhos antigos após remoção de PDF.
- Instalador `scripts/install_knowledge_integrated.py` (0ad73bf0716aaae641dc2faffa96a65f25192e27) fixa SHA 877824541ebe8b7b145f01bd2f2ae7f7ba4fb416; adiciona módulos novos e aplica somente âncoras em API/KnowledgeWorkspace/DataWorkspace, recusa divergências, valida sintaxe e testes sintéticos, backup e rollback, reinicia API 8505 via starter conhecido e verifica 8505/8506/editor 8507. Nenhum merge/reset, dados/PDFs/produtos/editor preservados. CI anterior 47138255858 SUCCESS; CI final 465ebc64a00864dd6261703184706508c26b461f inclui build React, 35 testes sintéticos e verificação de idempotência; consultar resultado. Instalação no Codespaces real ainda NÃO executada pelo chat; exige uma execução autorizada pelo operador. Depois disso, fluxo operacional pela interface.
- Limites desta entrega: usa índice textual legado e Ollama direto comprovado nos pilotos, Docling e LlamaIndex instalados mas conversão real e uso integrado desses dois pendentes; pgvector/grafo persistente, extração aprofundada de fórmulas e dependências, editor gráfico editável, perfil integral de chaves e cardinalidades, pipeline relacional/dimensional físico e execução de DDL/ETL não entregues. Não divulgar dados de PDFs ou bases reais em CI/Issues. Próximo gate: instalar, abrir aba Aquisição, executar lote real, revisar evidências e gerar proposta a partir de fonte tabular existente; só depois promover integração completa.

### 2026-12-03 — Instalação integrada confirmada no Codespaces
- Evidência do terminal do operador: instalador 0ad73bf0716aaae641dc2faffa96a65f25192e27 executado na branch local `teste/cadastro-filtros-20261113`, 5/5 testes locais OK e `COMPILADOR_INTEGRADO_OK | API 8505 | REACT 8506 | EDITOR 8507 PRESERVADO`. Backup `.git/bi-factory-bridge-v2/backups/compiler-integrated-20261203T153027-87782454`. CI 47138724787 concluído com sucesso. Instalação e verificações HTTP confirmadas; ainda não é homologação funcional no navegador.
- Próximo gate pela própria interface 8506: abrir projeto PMCG — Finanças Públicas > Conhecimento > Aquisição de conhecimento, conferir acervo existente, iniciar lote de 20 (Geral + modelagem), acompanhar progresso, verificar evidências e revisar classificação de candidatos. Em Entrada de dados, usar análise existente ou importar CSV/Excel; Modelagem > Gerar modelo com conhecimento do projeto, testar proposta relacional e multidimensional separadamente, exportação JSON e consistência com perfil. Não declarar chaves/cardinalidades/grão ou fórmulas validadas. Docling e LlamaIndex ainda não conectados ao fluxo integrado; persistência, revisão, processamento e geração preliminar precisam de homologação pelo navegador. Sem novos comandos operacionais para os testes da interface.

### 2026-12-03 — Desempenho da aquisição integrada: varredura rápida separada da IA
- Captura de tela real do operador confirma nova área funcionando: 2 PDFs ativos/indexados, 60 registros, 42 grupos, 0 aprovados, 20 tentativas no lote, 4 falhas, 12/851 trechos gerais concluídos. Usuário relata muita demora. A fila anterior intercalava até cinco perfis por trecho, com chamadas generativas repetidas. Não há medição de latência do lote na captura nem causa individual comprovada das quatro falhas.
- `scripts/bi_knowledge_fast_scan.py` (a9584ab7aea96b7e73390be9645a72cb25639a23) implementa varredura lexical local e incremental, usando vocabulário fiscal inicial e citação literal, até cinco candidatos por janela, sem Ollama. Preserva evidências e checkpoints com engine separado. Não é compreensão por IA; não descobre termos fora do vocabulário nem valida fórmulas/relações/vigência. Varredura concluída não significa interpretação completa.
- API integrada (0bbce76964167c1c8bbed2e8bb6b78b8a3578e69) executa varredura completa em modo quick, inclusive quando opção automática estiver ativada; modos de aprofundamento fazem uma única fila V3 por trecho em vez de quatro filas adicionais. Mantém checkpoints e registros anteriores. React (7762cc4509f7add6cda2b2023ffe5d88d2540a6d) torna quick padrão, separa progresso lexical/IA, sugere cinco trechos para aprofundar, identifica origem lexical vs IA, reduz recargas de catálogo. Não altera modelo, documentos, produtos ou editor. Modelo local continua lento quando acionado; melhoria de tempo real precisa de homologação.
- Instalador de atualização `scripts/install_knowledge_fast_scan.py` (97930dbd4b5fcf9b06ceabc2133ab79f1b92beff), aceita apenas arquivos novos, idênticos ou versão previamente instalada 877824541ebe8b7b145f01bd2f2ae7f7ba4fb416 para os dois módulos substituídos; backup, validação, reinício API e rollback. CI expandida 82bd2d196a674e88d773127fb4a16352ec236f9b; verificar resultado. Execução local ainda não realizada; usuário precisa atualizar uma vez e operar pela interface. Integração Docling/LlamaIndex e modelagem completa seguem pendentes.

### 2026-12-03 — Varredura rápida instalada e concluída pela interface
- Terminal do operador confirma instalador 97930dbd4b5fcf9b06ceabc2133ab79f1b92beff, 10/10 testes locais OK, `COMPILADOR_RAPIDO_OK | API 8505 | REACT 8506 | EDITOR 8507 PRESERVADO`, backup `.git/bi-factory-bridge-v2/backups/compiler-integrated-20261203T154715-7762cc45`. CI 47141920126 SUCCESS.
- Captura da interface confirma 2 PDFs ativos/indexados, 851/851 trechos na varredura lexical, 12/851 na interpretação geral por IA, 1118 registros e 80 grupos (antes 60 registros e 42 grupos), zero aprovados. A varredura aumentou em 1058 registros e 38 grupos; não há tempo de execução medido na captura. Não confundir ocorrência lexical com compreensão semântica, fórmula, relacionamento ou classificação validada. Nenhum novo processamento generativo é necessário para a varredura rápida. Próximo gate: testar modelagem pela própria interface com fonte tabular importada; aprofundar interpretação por conceito e contexto relevante em vez de exigir 851 chamadas antes de modelar. Docling/LlamaIndex efetivamente integrados, revisão e modelo completo seguem pendentes.

### 2026-12-03 — Domínios de negócio, fontes vinculadas e modelagem documental/tabular
- Diretriz aprovada pelo usuário: conhecimento e dados devem compartilhar o domínio de negócio; CAPAG não deve ser aplicada indiscriminadamente a folha de pagamento; recuperar motores e testes existentes; modelos conceituais sem planilha, e modelos a partir de dados com contexto. Relatório `docs/RELATORIO_VALIDACAO_MOTORES_20261117.md` confirma 429 testes aprovados na CI histórica 44187616806 (418 base + 1 slow + 9 PostgreSQL + 1 navegador), 5 skips; não confundir com nova execução.
- `scripts/bi_knowledge_domains.py` (7efdafb5d8d44eef73c77e1046d7f2d35c1dd861, atualizado f8b31875faf945ed3ee653757b613abc67cba925) mantém registro JSON por projeto, criação de domínios, associação explícita de PDFs existentes a múltiplos domínios, vínculo de análise ao domínio, upload pelo adaptador analítico legado, recuperação de fontes sem UUID e isolamento dos registros documentais consultados. Análises legadas só são sugeridas por correspondência exata do nome textual de projeto, metadados mínimos e confirmação do operador; não adotar automaticamente. Não lista arquivos operacionais que nunca foram analisados. Não altera PDFs nem move arquivos. Proposta documental é inventário conceitual classificado com evidências, não um modelo lógico completo. Proposta tabular recupera perfil do servidor e usa apenas registros dos documentos do domínio, não confia em campos informados pelo navegador; rascunhos persistidos individualmente e exportáveis. Sem chave, grão, cardinalidade, DDL ou fórmula homologada. A identificação automática de domínio, aprendizagem semântica da planilha por IA, reaproveitamento semântico legado condicionado ao domínio, descoberta/validação de relações e integração integral dos motores avançados continuam pendentes. Rotas analíticas antigas preservadas para compatibilidade; não declarar isolamento global de toda aplicação.
- `web/bi_factory/src/DomainWorkspace.jsx` e DataWorkspace (SHA 159c1a06cecc0e5585506cfc28157e918c47b4d5) incluem cadastro e vinculação documental na Aquisição de conhecimento, seletor de domínio na Entrada de dados, fontes cadastradas e opção de vincular análises anteriores, e Modelagem acessível sem análise tabular, com origem documental ou tabular. Domínios não são preenchidos automaticamente: operador cria CAPAG e vincula PDFs existentes; cria Folha sem PDFs se desejar. Os 1118 registros e 80 grupos observados permanecem no catálogo original; sem reprocessar para cadastrar domínios. Instalação `scripts/install_knowledge_domains.py` (e9d1336b4babcf4cdf6a7133bf69b7ab20ab06fc) fixa SHA acima, valida bytes do DataWorkspace anterior, recusa divergência, backup/rollback e verifica API 8505, React 8506, editor 8507; ainda não executada no Codespaces.
- CI curta 47149773444 SUCCESS (46 testes sintéticos incluindo 6 novos de domínio, build React e idempotência do instalador). Testes adicionais `tests/test_domain_integration.py` (2d1346a08432483d3ddb46feec9996a074e24fb5) usam CSV sintético, SQLite temporário, recuperação de análise antiga e isolamento; E2E atualizado f68ce08b1e651bfe5e87dab008e01db7048788f3. Bateria legada reativada no commit 896fe7b38978b02a4b9b6742476d80353716534a, run 47149940230 em andamento no momento do registro; não declarar aprovação antes de resultado. Gate: homologação real no navegador após atualização, criar domínios e vincular os dois PDFs existentes, verificar inventário conceitual, importar/reutilizar fonte real e gerar proposta com conhecimento restrito. Próximas etapas: inferência semântica focal da planilha e conceitos, memória de decisões por domínio, vinculação de indicadores/dados necessários e execução dos motores legados completos; Docling/LlamaIndex e editor gráfico ainda pendentes.

### 2026-12-03 — Integração semântica dos campos tabulares e memória por domínio
- Nova camada `scripts/bi_domain_field_semantics.py` (216cbc8a6621ddef6b62245ecbc5bbdf44799489, ajuste d0c5d365b9e8d0bc7c54981a8af35bda2bd53dd2) cruza perfil técnico existente e registros documentais do domínio; normaliza nomes/abreviações como NR, VL, CD, DT, EMP e LIQ, fornece candidatos com evidência, classificação original e pontuação lexical (não probabilidade). Interpretação Ollama local somente do campo selecionado, metadados e até 3 trechos; sem envio de linhas da planilha ou documentos a APIs externas. Lock compartilhado com aquisição. A memória registra decisão explicitamente confirmada pelo operador, por projeto e domínio e assinatura conservadora da aba/nome/tipo/papel/chave amostral. Reuso condicionado à assinatura e à permanência da evidência; associação aprovada pelo usuário não valida grão, chave, cardinalidade, aditividade nem fórmula. Sem descoberta automática irrestrita de domínio ou interpretação IA de todos os campos. Regras lexicais iniciais não garantem significado.
- `DomainFieldReview.jsx` (602bcc597a95c8fa9b529130387d8e37f3714099) incorporado a Entrada de dados, permite conferir perfil, evidências, interpretar campo, corrigir papel/significado e confirmar associação. `bi_knowledge_domains.py` (90fa27da1b4e3fc0c8a5b7379aa7c9dea5b2ea33) expõe inspeção/interpretação/decisão e passa enriquecimento exclusivamente do servidor às propostas. `bi_knowledge_integrated.py` (13c71ff5cb57827eaf5d714218006f8d352ad98a) evita aceitar semântica de domínio arbitrária fornecida pelo cliente legado e impede substituir perfil de identificador por medida incompatível na rota de domínio. Não altera core/profiling ou banco de análise legado.
- Regressão anterior 47149940230: três jobs aprovados (Python/build, volume, PostgreSQL); Chromium falhou ao localizar seletor exato Origem. Seletor recebeu aria-label explícito e E2E atualizado (c2b6fd5fdc41bfd4434ea77df26706665b237cc6) para testar também a memória de campo. Adicionados seis testes unitários sem Ollama e teste de integração de memória/isolamento em tests/test_domain_integration.py (b8a92c632bde34592fe6a86965ef7c546596cafd). Nova bateria foi disparada; não declarar aprovação até conferir conclusão.
- Instalador cumulativo `scripts/install_domain_field_semantics.py` (c209edc8e205d88d283ad8f6d5f1a4472fa8f283) fixa revisão 13c71ff5cb57827eaf5d714218006f8d352ad98a, aceita versão rápida 7762cc45 ou versão domínios 159c1a06 com bytes conhecidos, preserva dados, backups e rollback; não foi executado no Codespaces. Próximo gate: CI curta e bateria completa verdes antes da homologação, sem exigir atualização intermediária de domínios. Permanecem pendentes a interpretação semântica mais ampla, geração de modelo conceitual estruturado com dependências de indicadores, motor avançado legado de grão/dimensional/estrela via React, Docling/LlamaIndex e diagramas editáveis.

### 2026-12-03 — Mapa conceitual e levantamento de dados por indicador
- Regressão da entrega semântica anterior confirmada: 47151145144 e 47151145151 SUCCESS, inclusive Chromium; 47151268430 e 47151268462 também SUCCESS. Não equivale à instalação real no Codespaces.
- Novo `scripts/bi_domain_conceptual_model.py` (188c12806a4c19a100ac0a1823a1d069ac1837df, revisão 999fa0189409a56f961f28297f631cdc7328053a) agrupa elementos do domínio com evidências, representa vínculos candidatos somente quando extremidades existem e constam literalmente no trecho, separa relações não resolvidas, procura medidas relacionadas ou mencionadas no mesmo trecho de indicadores, preserva fórmula apenas se literal (incluindo operadores), compara requisitos candidatos com campos da fonte classificados como medidas. Coocorrência não é dependência nem fórmula comprovada, não infere cardinalidade nem executa cálculos. Inventário conceitual permanece disponível; sem nova chamada generativa ou releitura integral dos PDFs.
- `bi_knowledge_domains.py` (8043fec5b8dd6477efe78195bc61479edacbc558) integra grafo à proposta documental e requisitos à tabular, com estado do pipeline legado recuperado. `DomainConceptualGraph.jsx` (275fc70630272c61a52b3609d7779c745d7bc94f) e `DomainWorkspace.jsx` (56e1c3156b9e283835f385aa6ca68484ab44af0e) mostram mapa navegável por elemento, vínculos, fontes, requisitos candidatos e lacunas de campos. Diagrama é visualização, não editor gráfico; fórmulas e lista completa de requisitos continuam pendentes de validação. Persistência do rascunho por domínio preservada.
- Instalador cumulativo `scripts/install_domain_modeling.py` (9ee606fcbb7c5120931de0352824c2e444c6e789) fixa SHA 56e1c3156b9e283835f385aa6ca68484ab44af0e, aceita versões rápida, domínios e semântica com bytes conhecidos; backup/rollback e testes locais. CI expandida f24c7485efaffdd5b929bc1d7c9855cbfb73312b; seis testes unitários novos e integração de grafo persistido em 65a52d95881b807d23c386efd06b9ca38553d4bd. CI nova deve ser conferida; não houve instalação real nesta sessão. Próximas etapas: homologação única pela porta 8506, aprofundamento de dependências e fórmulas por IA, executar motores avançados legados através da interface, Docling/LlamaIndex e editor de modelos. Não alterar dados, PDFs, produtos, ECharts ou código local divergente.

### 2026-12-07 — Reconexão dos motores originais ao domínio (piloto)
- Retomada: CI de 03/12 47152270902 e 47152270819 SUCCESS. Última instalação operacional comprovada é a varredura rápida 7762cc45, não as entregas posteriores; nenhuma execução direta do terminal local nesta sessão.
- Novo `scripts/bi_domain_pipeline.py` (67003dc837081dfb22567bfe0614b60754637c19, ajuste 0f6ad303dadd814f6d1b8cec9316e52cbb3d61d7) utiliza motores existentes `generate_prepared_dataset_artifact`, `discover_grain_from_artifact`, `validate_grain`, `discover_dimensions`, `validate_dimensional_discovery`, `build_star_schema_contract`, SQLiteAnalysisRepository. Cópia do relatório semântico recebe decisões confirmadas do domínio, sem sobrescrever catálogo legado; papéis reutilizados do legado sem confirmação no domínio não têm precedência. Original recuperado do armazenamento local, SHA confrontado com source_document_id; artefato CSV integral versionado com fingerprint e verificação física. Qualidade recalculada sobre amostra (não prova qualidade integral), bloqueios preservados. Grão exige candidato com todas as linhas completas e distintas, descrição de negócio e confirmação explícita; fonte multi-grão não é aprovada no piloto. Descoberta dimensional exige grão confirmado; contrato lógico estrela somente após revisão e ausência de campos não resolvidos; não cria DDL nem tabelas, não aprova contrato físico. Grain artifact v2.2 não cobre integralmente dependências e riscos de agregação. Limite deliberado: uma aba, cabeçalhos únicos não reservados, 50 mil linhas, 100 campos, 1 milhão de células, arquivo até 8 MB. Não é validação de múltiplas fontes, cardinalidade de negócio, aditividade ou fórmulas. Estado persistido por projeto/domínio/análise com assinatura semântica; alteração de decisão invalida ponteiro atual, versões anteriores preservadas. Processamento síncrono, exclusão mútua local; não há job persistente assíncrono.
- API `bi_knowledge_domains.py` d590384ce0b0b5c398e8312667243509b1acc465 expõe pipeline-status/prepare/grain/confirm-grain/dimensional/star. `DomainPipeline.jsx` b7b29f27b7f423e4497d11649157bfb687e2f26f e DataWorkspace 77f9d34ec6a40c97382cb7d15dfe22d165484135: painel integrado à Modelagem após seleção da fonte; revisão de unicidade/cobertura, confirmação de grão e proposta dimensional, exportação JSON do contrato candidato, recuperação do estado. Não substitui mapa conceitual, dicionário ou propostas anteriores. DDL, ETL, transformação, Dry Run e editor gráfico ainda pendentes. Docling e LlamaIndex seguem não incorporados de fato.
- Testes `tests/test_domain_integration.py` 3dab988f21216b2465b8f7281703908383abf09f: cadeia com 20 linhas sintéticas, confirmação humana, contrato candidato, reabertura, isolamento, alteração de semântica, rejeição de arquivo modificado. CI 47840794499 SUCCESS; job base 428 passed, 5 skipped, 10 deselected; CI curta intermediária falhou por hash do instalador anterior, corrigido no instalador cumulativo. CI curta 47840932837 SUCCESS, inclusive build React e idempotência. E2E específico de todas as etapas acrescentado f180a2f42509ff018aaff34ab6dac400aea87331; sua conclusão deve ser conferida separadamente. Nenhum teste com dados reais do operador realizado nesta sessão.
- Instalador cumulativo `scripts/install_domain_pipeline.py` b6be6a1b47ea8511b4685abed103ae39b2da5881 fixa revisão b7b29f27b7f423e4497d11649157bfb687e2f26f, aceita versões rápida/domínios/semântica/mapa conceitual com bytes conhecidos, preserva backup e rollback; recusa divergência local. Próximo gate: bateria nova verde, instalação única no Codespaces e teste pelo navegador 8506, sem reimportar os PDFs. Usar planilha de uma aba com original preservado, identificar/confirmar campo identificador e medida, verificar Quality Gate, confirmar grão, gerar descoberta dimensional e contrato. Não declarar produção pronta; continuar com revisão de modelos, riscos de agregação, modelos multiaba e cadeia DDL/ETL/Dry Run após homologação.

### 2026-12-07 — Instalação local bloqueada e conciliação protegida
- Operador executou b6be6a1b47ea8511b4685abed103ae39b2da5881; fetch OK, `BLOCKED: DATA_WORKSPACE_LOCAL_DIVERGENTE`. O bloqueio acontece na preparação de target, antes da escrita de arquivos ou reinício da API. A instalação do pipeline ainda não está confirmada. Regressão anterior 47841118233 SUCCESS (inclusive E2E específico).
- Novo instalador `scripts/install_domain_pipeline_reconcile.py` (29f8cff19ca9ad0ea191174712781fdfb8fcc4a5), mesma revisão funcional b7b29f27b7f423e4497d11649157bfb687e2f26f. Para DataWorkspace divergente, exige marcadores da versão integrada antiga e concilia exclusivamente em arquivos temporários usando git merge-file -p (sem merge de branch ou checkout). Exige resultado sem conflitos e reconciliação reversa recuperando os bytes locais; verifica presença dos novos componentes e rotas e ausência das rotas antigas; conserva backup, validação JSX e rollback anteriores. Verifica também HTTP de DataWorkspace e DomainPipeline. Não há acesso ao conteúdo do arquivo local nesta sessão; se houver sobreposição de alterações ou base não reconhecida, aborta e exige diagnóstico pontual, sem sobrescrita. CI de conciliação sintética e conflito e3b522e5f9c2d8e151fcbaa1af1c13fdecf4404f; verificar conclusão. Não altera PDFs, storage, produtos ou editor.

### 2026-12-07 — Resolução específica do conflito DataWorkspace
- Segunda tentativa 29f8cff19ca9ad0ea191174712781fdfb8fcc4a5 bloqueada com DATA_WORKSPACE_CONFLITO_REAL, antes da escrita. Diff fornecido pelo operador mostra somente texto antigo sobre pesquisa jurídica não implementada e comentário JSX BI_KNOWLEDGE_MODEL_CONTEXT antes do componente legado.
- Instalador `scripts/install_domain_pipeline_diagnosed.py` b05bdda61d8d5be55d4aa3ac8de7331b4a821479 mantém revisão funcional b7b29f27b7f423e4497d11649157bfb687e2f26f, compara exatamente a variante local reconstruída da referência 7762cc45 e recusa mudanças adicionais. Preserva comentário na nova montagem DomainPipeline, atualiza aviso sobre pesquisa documental e explicita revisão de interpretação e vigência normativa. Backup, rollback, testes de sintaxe e health checks preservados. Não modifica storage, PDFs ou produtos. CI 2a444abc122c0f1c533c793bd8c6f8b9b7a1b716 reproduz o diff, verifica idempotência e recusa de alteração desconhecida. Instalação local ainda pendente; não confundir teste sintético com execução real.

### 2026-12-07 — Instalação cumulativa confirmada no Codespaces
- Operador executou `install_domain_pipeline_diagnosed.py` b05bdda61d8d5be55d4aa3ac8de7331b4a821479 na branch local teste/cadastro-filtros-20261113. Log real: DATA_WORKSPACE_CONCILIADO (duas diferenças diagnosticadas, marcador preservado e aviso atualizado); 28 testes locais aprovados (5 integrado + 5 varredura + 6 domínios + 6 semântica + 6 conceitual); MOTORES_MODELAGEM_INTEGRADOS_OK | API 8505 | REACT 8506 | EDITOR 8507 PRESERVADO. Backup `.git/bi-factory-bridge-v2/backups/compiler-integrated-20261207T160542-b7b29f27`. Revisão funcional instalada b7b29f27b7f423e4497d11649157bfb687e2f26f com conciliação pontual de DataWorkspace. CI da correção 47859744762 e 47859744702 SUCCESS, confirmadas após instalação.
- Instalação e verificações de saúde confirmadas, não ainda homologação funcional de ponta a ponta com o acervo real. Próximo teste pela interface 8506: abrir projeto PMCG, Conhecimento > Aquisição de conhecimento > Domínios de conhecimento, criar CAPAG se ainda inexistente, selecionar os dois PDFs já armazenados, Salvar vínculos; Modelagem > Modelagem por domínio > Conhecimento documental > CAPAG > Multidimensional > Gerar modelo conceitual. Não reimportar ou reprocessar documentos para vínculo. Após verificar mapa e requisitos candidatos, reutilizar fonte tabular ou importar uma nova do mesmo domínio e testar semântica e pipeline original. Nenhuma nova alteração funcional realizada neste registro.

### 2026-12-07 — Homologação documental real: vínculo aprovado, semântica a corrigir
- Resultado enviado pelo operador: modelo conceitual no domínio capag gerado sem fonte tabular, 69 elementos, zero vínculos, zero relações a revisar. O acervo foi reutilizado com página e fonte. Qualidade semântica NÃO homologada: ruídos como ref e fragmento cal de Estados e Municípios, flexões duplicadas, títulos classificados como dimensões/entidades, evidências incompatíveis, associações por coocorrência cruzando indicadores, fórmulas ausentes embora o texto da página 75 descreva operações. Não prosseguir para planilha antes de validar correção. Não gravar texto integral do operador em GitHub.
- `scripts/bi_domain_conceptual_model.py` a0efe1e6366fd20a147a12e760fe26792441a452: saneamento de apresentação (não elimina registros originais), flexões controladas, exclusão de evidências sem menção literal, exclusão de coocorrências como requisitos, leitura de páginas indexadas com SHA vigente e restritas ao domínio, extração conservadora de cláusulas explícitas 'indicador (nome) resulta/deriva da divisão entre A e B' e 'decorre da diferença entre A e B, dividida por C' com expressões interpretadas candidatas, novos nós de medidas qualificadas e arestas de dependência de cálculo (não FK). Sem fórmula fiscal fixa no código, não executa cálculo, não resolve ponderações, ajustes, vigência, tabelas/imagens, expressões atravessando páginas ou gramática não contemplada. Pode omitir cláusulas quando extração PDF fragmenta palavras. Correspondência de campo a requisito não aceita mera inclusão de palavras. Não equivale a interpretação semântica geral por IA.
- `bi_knowledge_domains.py` cc872fb5d736049c6694a36e16861e5260a560f2 usa páginas indexadas; React `DomainConceptualGraph.jsx` bd399f5a8525e9e4c02892ba2cda139b5b1e39ad prioriza indicador com vínculos, diferencia cláusula de cálculo e cardinalidade; DomainWorkspace 1224cdb310920c3a002ef960c7997018ca9925e2 recolhe inventário. Testes unitários sintéticos com operações distintas e ausência de falso vínculo; integração atualizada e764cf813b88cfad2a62a616019b6bd2c533134f. CI curta 47864024292 SUCCESS, regressão completa e CI da atualização ainda pendentes na hora do registro. Instalador incremental `scripts/install_conceptual_refinement.py` 3f09d67e7de6d132f3d447209a6e768903df0c27 fixa 1224cdb3, aceita variante DataWorkspace conciliada já instalada e módulos prévios conhecidos, mantém backup/rollback, sem reimportar/reindexar PDFs; CI teste de compatibilidade 9fa471c3422d446ce873f20e1d846f65c6215e1e. Próximo teste: após instalação, Ctrl+F5, Modelagem > capag > Multidimensional > Gerar modelo conceitual; conferir vínculos e cláusulas reais de Endividamento, Poupança Corrente, Liquidez Relativa. Sem afirmar resultado antes do teste real.

### 2026-12-07 — Instalação do refinamento conceitual confirmada
- Operador executou install_conceptual_refinement.py (3f09d67e7de6d132f3d447209a6e768903df0c27), com 30 testes locais aprovados e confirmação MODELO_CONCEITUAL_REFINADO_OK | API 8505 | REACT 8506 | EDITOR 8507 PRESERVADO. Backup `.git/bi-factory-bridge-v2/backups/compiler-integrated-20261207T162020-1224cdb3`. Revisão funcional instalada 1224cdb310920c3a002ef960c7997018ca9925e2. Mensagens git fatal path na consulta de versões anteriores sem os módulos eram esperadas pelo fallback e não bloquearam a instalação; reduzir ruído em futura atualização. CI 47864124905 e 47864125102 SUCCESS. Próximo gate: nova geração do modelo conceitual de capag com acervo real, verificar contagem de vínculos, componentes e expressões com evidências; sem reprocessamento dos PDFs, sem nova instalação. Semântica real ainda não homologada. Não houve mudança funcional neste registro.

### 2026-12-07 — Homologação real do refinamento conceitual: resultado parcial aprovado
- Evidência da interface enviada pelo operador, revisão funcional 1224cdb310920c3a002ef960c7997018ca9925e2: domínio capag no Projeto piloto, sem fonte tabular; mapa 49 elementos, 7 vínculos candidatos, 0 relações não resolvidas; inventário dimensional 43 elementos. Anteriormente 69 elementos, 0 vínculos, nenhuma expressão. Três expressões interpretadas com cláusulas da p. 75 do Manual de Análise Fiscal 2026; Endividamento 2 componentes, Poupança Corrente 2, Liquidez Relativa 3. Medidas qualificadas Receitas Correntes Ajustadas e Disponibilidade de Caixa Bruta encontradas; associações por coocorrência excluídas dos requisitos, inclusive dívida indevidamente associada à poupança. Aceite parcial da extração documental e relacionamento de cálculo; não é validação normativa nem de fórmula executável, nem de chave estrangeira. Não confundir as 7 arestas com 7 medidas distintas (6 medidas distintas). Ainda faltam composição da nota CAPAG, ponderação de períodos, filtros/ajustes das fontes de recursos, escopo, vigência, revisão persistente de fórmulas, demais regras e classificação dos termos remanescentes; Docling/LlamaIndex não integrados efetivamente. A expressão simples de PC não representa sozinha o indicador final de três exercícios. Não gravar acervo ou saída integral do operador no repositório.
- Próximo gate: homologação de Entrada de dados no domínio capag com fonte de uma aba e cabeçalhos inequívocos, preferencialmente dados fiscais reais que contenham medidas qualificadas (ou amostra sintética explicitamente identificada); conferir perfil e dicionário, gerar proposta Dados + conhecimento do domínio e verificar campos correspondentes e lacunas sem forçar associação. Só após revisão semântica testar preparação integral, grão e estrela; não calcular nota CAPAG. Nenhuma atualização de software necessária para este teste; não solicitar reimportação dos PDFs. Nenhuma mudança funcional nesta sessão, apenas registro da evidência.

### 2026-12-07 — Redirecionamento aprovado: aquisição de conhecimento orientada pelos dados
- Operador decidiu priorizar Contabilidade Pública e Prestação de Contas PMCG: arquivos de empenhos, liquidações, pagamentos, contratos, folha e receitas 2025/2026, com granularidades diárias/mensais e comparação futura com demonstrativos STN bimestrais/quadrimestrais. CAPAG preservada, sem novo reprocessamento. Indicadores gerenciais e projeções serão etapas futuras; não confundir participação da folha na despesa com DTP/RCL legal. Não presumir presença dos arquivos STN no storage sem verificação.
- `scripts/bi_data_intake.py` 2c181fe0880d86288cfb91f7ba98603e4c761193, ajuste/testes f398c8ad4204d60191f61c3338a7f11240e9e5c4: mantém registry v1 compatível; domínio recebe metadados theme/subject, nome composto (até 100 caracteres), reuso por identidade normalizada. Modos new/existing/auto. Auto cria domínio provisório exclusivo por fonte, sugere assuntos por Jaccard de nomes normalizados e tipos de campos das fontes novas (mínimo dois campos e 60%), exige classificação explícita; não decide assunto por IA, não une dados. Original e análises persistidos pelo adapter existente, sem alterar PDFs. Registro de fonte mantém nome original, label opcional, período INFORMADO (não verificado), campos temporais detectados, abas e estrutura, não valores de linha. Lacunas documentais via fs.inspect, sem disparar pesquisa externa; memória semântica continua isolada por domínio. Não há herança automática de conhecimento entre assuntos, classificação por IA, deduplicação de registros/arquivos, dimensão tempo compartilhada, vínculos de chaves, consolidação temporal, fórmulas derivadas, ETL/projeção ou reconciliação STN nesta entrega. Arquivo individual continua até 8 MiB, lote de até 20 via React sequencial e resultados por arquivo. Limites de modelagem integral anteriores mantidos. A classificação preserva domínio provisório e não transfere decisões semânticas; possíveis análises antigas sem metadata continuam acessíveis.
- API `bi_knowledge_domains.py` dd90aa22d00e77950d8482482549510b744b7cac/d33f5e6d265c0a431a5b4066de9d5eb204634033 expõe intake/classify-source/intake-review. Bloqueio de modelagem da fonte provisória também em bi_domain_pipeline.py 7cfb600739e8afdd26666e6c928dc4e731535f23. UI DataIntake.jsx 755a6521463bbc9e048b2779405403656eeb1cc4, DataWorkspace bbce2c308b9722afcd7ae29b42c13c0b13aa783c, DomainWorkspace f2bb48f70ded47661ac2337d0d05ef03426aa306: importação, acervo filtrável, lacunas e sugestões estruturais, reclassificação confirmada, manutenção do dicionário e pipeline. Interface nova sem obrigação de cadastrar domínio/documento antes da importação. Não enviar dados de folha a serviços externos.
- Testes integração da92dcbb7b358f1cf1f88b1b2fcec9e476f936ac (novo tema, reuso, classificação, isolamento, arquivo inválido); Chromium 24cef17165370be5fc59a5185f4856351519ea07/e9ed69b34e55c43bea3710dc146a4dbf08e35071 (fluxos anteriores adaptados e lote/classificação). CI 47870332539 job base 430 passed, 5 skipped, 10 deselected, PostgreSQL SUCCESS; execução curta intermediária falhou em teste de instalador histórico por checkout novo, corrigido 606236868285efedc2da69c90fbfbc954c0beddb. Nova CI 47870457133/47870457246 pendente de conclusão no momento do registro. Instalador `scripts/install_data_intake.py` 69a311c531bae408b09a952e93ccd3c9de22a050 fixa revisão f398c8ad4204d60191f61c3338a7f11240e9e5c4, aceita DataWorkspace canônico anterior ou variante local conciliada exata (1224cdb3), conserva marcador/aviso, backup/rollback e verifica módulos novos; silencia consulta git de histórico inexistente. Sem instalação real desta entrega. Próximo gate: CI aprovada e atualização única, depois teste real Entrada de dados com tema Contabilidade Pública, assunto Execução da despesa, fonte Empenhos, período 2025, arquivo original que caiba no limite atual; verificar perfil, catálogo e lacunas. Não alterar/reimportar acervo CAPAG.

### 2026-12-07 — Nova Entrada de dados instalada no Codespaces
- Operador executou `scripts/install_data_intake.py` 69a311c531bae408b09a952e93ccd3c9de22a050; log real: 34 testes locais aprovados (5 integrado + 5 varredura + 6 domínios + 6 semântica + 8 conceitual + 4 entrada), ENTRADA_DADOS_REORGANIZADA_OK | API 8505 | REACT 8506 | EDITOR 8507 PRESERVADO. Backup `.git/bi-factory-bridge-v2/backups/compiler-integrated-20261207T165956-f398c8ad`; revisão funcional instalada f398c8ad4204d60191f61c3338a7f11240e9e5c4 com variante local preservada. Correção apenas do seletor do teste Chromium dcef9f62ef2889bbb97739ebb262c313720e05ee; CI 47870844637 e 47870844443 SUCCESS, sem necessidade de atualizar código instalado. Instalação e saúde confirmadas, homologação com planilha real ainda pendente.
- Próximo passo: porta 8506, Ctrl+F5, Entrada de dados, Iniciar um novo assunto, Tema Contabilidade Pública, Assunto Execução da despesa, conjunto Empenhos, período informado 2025, selecionar um arquivo original CSV/XLSX/XLSM até 8 MiB e Analisar arquivos. Conferir catálogo, perfil, campos temporais, lacunas e dicionário semântico, sem expor valores pessoais; não forçar vínculo ou confirmar grão antes de revisão. Se arquivos reais excederem limite, priorizar ampliação segura do importador, não exigir recorte manual. Pesquisa automática externa, vínculos entre fontes e indicadores derivados continuam pendentes. Não reimportar CAPAG. Nenhuma alteração funcional realizada neste registro.
