# ESTADO ATUAL — BI Factory SEPPE

> Documento canônico de continuidade. Atualizado em 2026-11-10. **Não confundir observações do Codespaces com estado confirmado do GitHub.**
> Repositório: `edineilemes-source/bi-factory-seppe`. Branch de desenvolvimento informada: `feat/unificar-8504-8510`.

## Regra de retomada (obrigatória)
1. Ler **este arquivo**, `AGENTS.md`, o último registro em `docs/DIARIO_TECNICO.md` e o código dos arquivos afetados **antes** de propor mudanças.
2. Verificar `git status -sb`, `git log -5 --oneline`, branch e divergência local/remoto **no Codespaces** antes de editar ou sincronizar. O conector GitHub **não acessa** terminal, arquivos não commitados, processos ou bancos locais.
3. Registrar cada entrega: objetivo, arquivos alterados, decisão, testes executados e resultados, pendências, SHA local e remoto, eventual migração de dados. Atualizar este arquivo na mesma entrega.
4. Nunca afirmar que teste passou sem resultado observável. Separar: **confirmado**, **relatado**, **pendente**.
5. Nunca sobrescrever dados, apagar arquivos, fazer reset, merge, rebase, commit ou push silenciosamente. Para mudanças destrutivas ou sincronização com risco de conflito, apresentar diagnóstico e obter aprovação.
6. O código e os dados reais prevalecem sobre esta documentação quando houver divergência; **corrigir a documentação**, não inventar estado.

## Mapa do sistema (confirmado por inspeção do GitHub)
| Área | Local | Papel |
|---|---|---|
| UI principal React/Vite | `web/bi_factory/src/main.jsx` | Produtos, ficha, edição e iframe do editor |
| Configuração Vite | `web/bi_factory/vite.config.js` | Proxy de `/api`, `/visual-editor`, `/echarts-studio.html` para 8505 |
| UI do editor | `prototypes/editor-visual/index.html` | GridStack 10.3.1, ECharts 5, figuras livres, filtros, edição e salvamento |
| API unificada | `scripts/serve_bi_factory_api.py` | API Python, catálogo, relatórios e ponte com editor |
| API/serviço do editor | `prototypes/editor-visual/server.py` | Rotas de produtos e layouts, servidor standalone opcional 8510 |
| Catálogo | `scripts/bi_factory_catalog.py` | Operações JSON com gravação atômica |
| Cadastro de produtos | `storage/information_products/registry.json` | Dados de catálogo **se o arquivo existir no ambiente** |
| Pastas | `storage/information_products/folders.json` | Hierarquia |
| Metadados adicionais | `storage/information_products/metadata/` | JSON por produto |
| Layouts | `storage/information_products/layouts/` | JSON por produto |
| Componentes compartilhados | `storage/information_products/shared_components.json` | Biblioteca |
| Painéis/projetos | `storage/dashboard_projects/products/` | JSON por produto |
| Dados fiscais | `storage/reports/official_fiscal/` | Relatórios e CSV usados em gráficos |
| Testes do editor em CI | `.github/workflows/bi-editor-tests.yml` | **Somente na branch isolada de testes**, não nesta branch |

**Atenção:** caminhos de armazenamento indicam destinos no código, **não** provam que dados estejam presentes no GitHub. Não há inventário verificado de conteúdo, tamanho, backups ou sincronização desses diretórios.

## Ambiente conhecido
- Codespaces: `/workspaces/bi-factory-seppe`.
- Em testes manuais recentes: UI Vite na **8506**, API Python na **8505**; a configuração versionada de Vite declara **8504** por padrão. Confirmar comandos/portas reais em execução a cada retomada, sem presumir que serviços estejam ativos.
- Editor usado nos testes: `http://127.0.0.1:8506/visual-editor/index.html`.
- Dependências de testes instaladas **localmente e fora do repositório** em `/tmp/bi-browser-test`, sujeitas a perda ao recriar ambiente.
- Portas do Codespaces devem permanecer **privadas**. Para acessar, verificar a aba **PORTS**, encaminhamento e serviço em execução.
- Não há ferramenta conectada nesta conversa que execute comandos no terminal do Codespaces. GitHub permite ler e alterar arquivos **versionados**, não inspecionar estado local não enviado.

## Validações manuais reportadas (sessão 2026-11-10)
| Verificação | Resultado reportado |
|---|---|
| UI principal e `/api/overview` | HTTP 200 |
| Editor e bibliotecas GridStack/ECharts | HTTP 200, carregadas |
| Inserção de texto e título | PASS |
| Inserção de retângulo, quadrado, losango, elipse, seta e linha | PASS; figuras em `[data-shape-id]`, fora de `.grid-stack-item` |
| Arrastar objeto GridStack | PASS; coordenadas alteradas |
| Arrastar retângulo | PASS; posição (265,115) → (395,195) |
| Controle de redimensionamento | **Detectado**, não testado funcionalmente |
| Camadas | Figura `z-index:1001`, GridStack `z-index:1`; **não** prova funcionamento de enviar atrás |
| Erros JavaScript durante os testes acima | Nenhum reportado |
| Redimensionamento, z-order interativo, gráficos reais, filtros dinâmicos, persistência na API | **PENDENTE** |

## Divergência local/remoto conhecida
- Usuário confirmou commit **local** `607951a` (`fix: corrigir sintaxe JavaScript do editor visual`) na branch de desenvolvimento, sem push.
- No GitHub, a versão consultada de `prototypes/editor-visual/index.html` **ainda tinha** a concatenação inválida `'Produto +product.code+' ...`; a correção local é `'Produto ' + product.code + ...`.
- **Não fazer pull/rebase/merge automaticamente**: primeiro conferir `git status` e histórico do Codespaces. Este documento versionado pode criar divergência entre histórico local e remoto.
- Uma branch separada `test/editor-playwright-ci` foi criada com a correção de sintaxe aplicada nela e uma suíte Playwright no GitHub Actions; commits `805b758` e `5140bca`. **Execução do workflow e aprovação dos testes não verificadas.** A suíte testa uma página estática isolada, não substitui integração real com API e dados.

## Pendências prioritárias (ordem)
1. **Reconciliação segura** do estado Codespaces versus GitHub: branch, commits locais, arquivos alterados/não rastreados, presença de dados e backups, portas e processos. Não excluir nada.
2. Estabilizar inicialização do ambiente e documentação dos comandos de subida, com smoke test único e relatório consolidado.
3. Testar/ajustar editor embutido na ficha, figuras (resize e z-order), KPI sem moldura e integração de retorno ao mesmo gráfico ECharts.
4. Validar filtros por dimensão separados e atualização real de gráficos.
5. Testar salvamento e recuperação **na API**, com produto de teste isolado, sem tocar produtos reais.
6. Consolidar suíte E2E no fluxo de desenvolvimento **após** validação do CI e da configuração de servidor.

## Regras do produto
- Somente dependências Open Source com licença identificável.
- Não recriar ECharts: integrar estúdio existente; dimensões e medidas são definidas no Charts.
- Preservar produtos, pastas, metadados, gráficos e layouts existentes.
- Editor visual integrado à ficha de produto; não perder componente ao alternar Editor ↔ Charts.
- Evitar testes fragmentados: executar bateria consolidada e entregar relatório PASS/FAIL/BLOCKED.

## Atualização obrigatória
A cada entrega, atualizar: data, branch/SHA, resumo, caminhos, testes reais, dados afetados, pendências e próxima ação. Registrar detalhes cronológicos em `docs/DIARIO_TECNICO.md`. Se não houver acesso ao Codespaces, registrar explicitamente **não verificado localmente**.

## 2026-11-10 — Backup seguro e recuperação isolada (confirmado localmente)

- Nesta missão houve acesso real ao terminal de `/workspaces/bi-factory-seppe`;
  a nota anterior sobre ausência de terminal descreve a sessão anterior.
- Branch confirmada `feat/unificar-8504-8510`, SHA
  `60e34d8f7e23b58b5142eb59ad18ba1ab6df9e3c`; HEAD e upstream **localmente
  armazenado** coincidem (0/0). Sem fetch/consulta remota; não prova sincronização
  atual com o servidor GitHub. Alterações desta entrega não commitadas.
- Entregue `scripts/secure_backup.py` com dependência opcional em
  `requirements-backup.txt`, captura de toda `storage`, SQLite via backup API em
  cópia privada, AES-256-GCM, manifesto SHA-256 e restauração em destino novo externo.
- Consistência global exige pausa explícita de todos os gravadores; inventário
  antes/depois detecta mudanças. Sem mudança nos módulos operacionais existentes.
- Preparação local cifrada para `edineilemes-source/bi-factory-seppe-backup`,
  com envio desabilitado e sem qualquer operação de rede/Git.
- PASS: 17 testes sintéticos direcionados, ciclo CLI, integridade, corrupção,
  chave errada, WAL, isolamento, preservação, limites e falha de I/O; pip check
  e git diff --check. Nenhum backup/restauração de dados operacionais executado.
- Arquivos não rastreados existentes foram preservados. Limite de 256 MiB e
  10.000 entradas; chaves ficam fora do checkout, separadas dos backups.
- Pendentes: ensaio operacional com pausa planejada, inventário de caminhos
  externos, custódia de chaves, RPO/RTO, retenção e confirmação de privacidade do
  repositório de backup. Sem commit/push nem migração de dados.
- Relatório e procedimento: `docs/missoes/RELATORIO_BACKUP_SEGURO.md`.

## 2026-11-10 — Missão 2: auditoria do backup (confirmado localmente)

- Branch `feat/unificar-8504-8510`, HEAD `e2ddc98e1d189d2c10b930c04c8eb5d2668b1ca8`; upstream
  armazenado igual, 0/0. Estado vivo do GitHub não consultado; sem fetch.
- Auditoria APROVADA exclusivamente para os oito arquivos listados em
  `docs/missoes/RELATORIO_AUDITORIA_BACKUP.md`, sem publicação nesta execução.
- Corrigidos requisito com patch de segurança (cryptography 46.0.7) e captura
  de nomes recusados pelo verificador; alias de raiz também rejeitado.
- PASS: 17 testes originais antes, 20 após correções; pip check e diff --check.
  Triagem dos candidatos sem indícios detectados de segredos/dados pessoais.
- Arquivos operacionais não rastreados excluídos da seleção e preservados.
  Nenhum módulo do BI alterado, backup real, parada, commit ou push.
- Pendentes: ensaio operacional, custódia, retenção/RPO/RTO, origens externas,
  revisão abrangente de advisories e confirmação do remoto privado.

## 2026-11-10 — Missão 3: pré-validação operacional do backup

- Branch confirmada `feat/unificar-8504-8510`; HEAD/upstream armazenado
  `df31b6adb699cdbd7e56efeac579517540ae5290`, 0/0; sem fetch/consulta viva remota.
- Decisão **BLOQUEADO para ensaio integral real**. Storage tem 2.646.921.208 bytes
  (2.524,30 MiB), 37 arquivos/18 diretórios; excede 256 MiB em 9,86 vezes.
  Dois SQLite identificados por assinatura, sem abrir conexão operacional.
- Gravadores identificados no código: API/editor, Streamlit/repositório SQLite,
  prepared/transformação, MVP e ETL fiscal. Nenhum entrypoint BI ou escuta nas
  portas esperadas observado no namespace local; não prova estado externo.
- `artifacts/staged` é origem fora de storage configurada e ausente localmente;
  substituições de caminhos e referências persistidas externas seguem pendentes.
- Captura exige suspensão global de escritas; não há barreira validada que
  preserve disponibilidade. Procedimento com captura, verificação, restauração
  isolada e rollback proposto em `docs/missoes/RELATORIO_PREVALIDACAO_BACKUP.md`.
- PASS: 20 testes sintéticos (0,97 s), pip check e diff --check. Sem teste real.
- Somente documentação alterada; dados e não rastreados preservados. Sem backup
  real, chaves operacionais, envio, alteração/parada de serviços, commit ou push.
- Próximo passo: resolver capacidade/formato, barreira de escritas, inventário
  externo e custódia/destino/RPO/RTO antes de autorizar captura operacional.

## 2026-11-10 — Missão 4: arquitetura de backup e recuperação

- Branch `feat/unificar-8504-8510`, HEAD/upstream armazenado
  `b61f7fde3b63bb58e43c9eb3c3914cf117f76e1a`, 0/0; sem fetch/consulta viva remota.
- Preparação offline: política A/B/C/D em `config/backup/policy.json`, planejador
  `scripts/backup_architecture.py`, template comentado de agendamento em
  `ops/backup/schedule.cron.disabled`, testes e relatório obrigatório
  `docs/missoes/RELATORIO_ARQUITETURA_BACKUP.md`.
- Git mirror/bundle para código e Restic BSD-2-Clause candidato para B+C;
  execução, remoto e agenda desativados. Restic não instalado nem executado.
  Produtor de staging/barreira/runner continuam pendentes, não entregues como
  executor operacional. Ferramenta anterior e seu limite preservados.
- Propostos: 14 diários/8 semanais/12 mensais; RPO 24 h, RTO código 2 h e
  completo 8 h, sujeitos a aceite e medição. Retenção só dry-run; sem limpeza.
- PASS: 47 testes sintéticos (20 anteriores + 27 novos), 4,35 s; pip check,
  CLI offline e diff --check. Simulação streaming >4 GiB não é ensaio Restic.
- Decisão **BLOQUEADO para produção**: consistência global, origens externas,
  revisão de segredos/histórico, custódia/destinos e recuperação real pendentes.
- Alterações anteriores destes documentos e não rastreados preservados. Nenhum
  backup real, conexão a banco operacional, transferência, serviço persistente,
  interrupção, exclusão, staging Git, commit ou push. Próxima ação: homologar
  executor/barreira em fixtures antes de qualquer ativação operacional.

## 2026-11-11 — Correção inicial de navegação no editor (GitHub, não homologada)
- Branch isolada `fix/editor-visual-navegacao-pastas-20261111`, commit inicial `2a451da584e5b3b5e83f1512d637d1260fa9a39d`.
- `web/bi_factory/src/main.jsx`: seletor de pasta de novo produto mostra caminho hierárquico (`Finanças Públicas / Receitas`); removidos controles externos de alternância Visualizar/Voltar e Fechar que recriavam iframe e podiam perder edição não salva.
- Nenhum arquivo de dados, produto, layout ou banco alterado. Sem merge e sem sincronização automática com Codespaces.
- Testes locais e E2E: NÃO EXECUTADOS; requer CI e homologação no ambiente Codespaces. Tela branca de produtos concluídos, bordas, undo e restante do editor ainda pendentes; não declarar resolvidos.

## 2026-11-11 — Ampliação da correção do editor visual (GitHub, ainda não homologada)
- Branch `fix/editor-visual-navegacao-pastas-20261111`; commits de código `9a165a60`, `4cb8ea59`, `ba77e864`, workflow `55b07a34`.
- Editor GridStack: controles de fonte/negrito/itálico; sincronização do texto editado com painel; borda transparente/colorida/espessura; remover título do objeto texto; desfazer básico com histórico limitado; limpar página com confirmação; fechar editor com evento ao React.
- React: fechamento contextual do editor e preservação do iframe ao salvar para evitar remontagem/perda de edição. Cadastro mostra caminho hierárquico das pastas.
- CI de build React e sintaxe JavaScript adicionado; resultado ainda não confirmado. Nenhum dado persistido alterado no GitHub. **Não houve atualização do Codespaces nem validação da porta 8504.**
- Pendente: homologar todos os fluxos, tela em branco de produtos fechados, desfazer para todas as mutações, estilos no modo de visualização, retorno de navegação e persistência real; não declarar produção pronta.

## 2026-11-10 — Missão 5: homologação sintética incremental

- Branch confirmada `feat/unificar-8504-8510`; HEAD/upstream armazenado
  `b09fffaf2b341b71b3c2f10f7840f79448080312`, 0/0. Sem fetch ou consulta viva
  do remoto do projeto. Terminal local disponível; sem commit/push.
- **APROVADO exclusivamente no laboratório sintético; produção BLOQUEADA.**
  Restic **0.19.1**, BSD-2-Clause (LICENSE da tag), realmente executado após
  SHA-256 do download conferido com SHA256SUMS oficial. Sem verificação GPG
  independente ou instalação persistente; binário privado em /tmp.
- Criado `scripts/homologate_backup_synthetic.py`, sem origens operacionais
  configuráveis: mkdtemp privado, ambiente de subprocessos limitado, sem rede,
  limpeza ou integração com serviços. Relatório:
  `docs/missoes/RELATORIO_HOMOLOGACAO_BACKUP.md`.
- PASS: 18 verificações em 33,819 s / 36 subprocessos: arquivo esparso real de
  2.164.260.864 bytes, incremental, terceira captura sem novos blocos, duas versões
  restauradas/hash conferido, check completo, senha incorreta, destino existente,
  snapshot parcial, mudança concorrente, corrupção e backend local ausente.
- Protótipo flock multiprocesso SQLite+JSON: 40 gerações, 31 capturas coerentes,
  recuperação Restic conjunta e liberação após exceção. Sem barreira, intervalo
  inconsistente observado; sem integração operacional. Git bundle sintético
  recuperou duas branches, duas tags e versões com refs/OIDs iguais e fsck válido.
- PASS: 47 testes anteriores em 5,47 s, pip check e diff --check. Primeira
  tentativa parou na permissão somente leitura de pack copiado; corrigida apenas
  a cópia sintética de corrupção e repetida a bateria inteira.
- Nenhuma captura/leitura de conteúdo operacional, alteração em bancos existentes,
  módulos BI, serviços ou não rastreados anteriores. Nenhum envio, exclusão,
  agendamento, staging ou commit do projeto. Laboratórios preservados em /tmp,
  não duráveis. Flags execution_enabled/remote_enabled/schedule_enabled: false.
- Produção exige adesão de todos os gravadores, crash recovery/timeout, staging
  selado/runner e catálogo de gerações aceitas, inventário externo/segredos,
  custódia/destinos/capacidade, reconstrução completa e RPO/RTO representativos.
  Restic retornar zero e inventário antes/depois não provam consistência global.

## 2026-11-12 — Consolidação do Editor Visual e inicializador

- Corrigido incremento do campo version para produtos legados sem versão.
- Salvamento do layout retornou HTTP 200.
- Persistência confirmada após fechar e reabrir o produto teste 5.
- Inicializador scripts/start_bi_factory_codespaces.sh criado.
- Portas 8505 e 8506 verificadas.
- Rotas /, /api/overview, /visual-editor/index.html e
  /echarts-studio.html responderam com sucesso.
- Inicializador validado com serviços já ativos.
- Inicialização com serviços desligados ainda não homologada.
- Integração dos commits remotos concluída sem conflitos.
- Dados operacionais preservados.
- Implantação na Hostinger permanece adiada.

## 2026-11-13 — Alterações aguardando homologação
- PR draft #4, branch `homolog/cadastro-filtros-echarts-20261113`: cadastro, pastas inline, projeto/responsável técnico, prévia após layout salvo, aviso ECharts e isolamento de filtros por objeto.
- Código enviado ao GitHub em branch isolada; **não** publicado no Codespaces, não integrado na branch principal e sem testes funcionais confirmados.
- Antes de liberar: conferir divergências do Codespaces, build do frontend, sintaxe JS do editor, teste de persistência dos metadados, hierarquia de pastas e teste de Despesa/Receita.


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


## 2026-11-17 — Recuperação do pipeline legado na interface React (branch isolada)
- Branch feat/integracao-react-pipeline-legado-20261117 deriva do marco visual congelado 751e292d. Integrados via API Python: ingestão XLSX/XLSM/CSV, profiling, questões semânticas, respostas persistidas e qualidade preliminar. React exibe Entrada de Dados, Conhecimento e status da Modelagem; os motores avançados (Prepared/Grain/Star/ETL) ainda não estão operacionais na interface.
- Job GitHub Actions #44186453294: 417 pytest aprovados, cinco ignorados; job de volume um aprovado; PostgreSQL descartável nove aprovados; build React e testes novos aprovados. Browser E2E em execução separada, não presumir resultado.
- Relatório detalhado docs/RELATORIO_VALIDACAO_MOTORES_20261117.md. Nenhum arquivo do Codespaces foi alterado nesta etapa, aplicação 8506 ainda não recebeu esta branch. Marco anterior intacto; não realizar merge automático.

- 2026-11-17 (validação final do código): CI #44187616806 aprovada nos quatro jobs: 418 pytest base, 1 slow, 9 PostgreSQL e 1 E2E Chromium; 5 skips de ambiente, 0 falhas. Em total, 429 testes aprovados contando E2E. Fix da API iniciada diretamente por scripts/ verificado; teste regressivo adicionado. Preparado instalador restrito scripts/implantar_react_motores_codespaces_20261117.py, com commit remoto de código alvo 10c68b71, verificação de worktree, backup e rollback. Ainda NÃO implantado no Codespaces: aguarda operação local. Relatório atualizado em docs/RELATORIO_VALIDACAO_MOTORES_20261117.md.


## 2026-11-24 — Pesquisa oficial na seção Conhecimento (branch isolada)

- **Código confirmado no GitHub**: `feat/conhecimento-pesquisa-oficial-20261124`. Frontend `KnowledgeStart.jsx`, API `serve_bi_factory_api.py`, motor `bi_knowledge_official.py`, testes offline, CI e instalador `scripts/instalar_conhecimento_oficial.py`.
- **Fluxo implementado**: tema e tipos documentais → pesquisa real em páginas selecionadas STN, Siconfi, MCASP, MDF, PCASP, Planalto → lista de URLs e possíveis PDFs → seleção e aprovação explícitas → armazenamento do original e SHA-256 por projeto. Pesquisa antiga que só enfileirava pedidos não foi removida; o botão principal passou a usar o novo endpoint.
- **Persistência planejada**: `storage/working/projects/<id>/discoveries/`, `originals/` e `knowledge.json`; nunca `git push` automático de PDF. Não altera cadastro, produtos, layout, bancos ou dados RREO.
- **Fontes e vigência**: MCASP 11ª (desde 2025), MDF 15ª (vigente 2026) e 16ª (aplicável 2027); confirmar sempre na origem, não inferir vigência apenas pelo nome.
- **IA**: busca oficial funciona sem API paga. Sugestões de termos são opcionais via Ollama local MIT, modelo escolhido precisa ter licença declarada (recomendado Qwen2.5 1.5B Apache 2.0). Sem instalação/credencial automática nem geração inventada de normas.
- **Testes**: workflow `.github/workflows/bi-knowledge-official.yml`, bateria offline (redirecionamento/domínio oficial, integridade PDF, deduplicação, isolamento) e build React. Resultado CI final deve ser verificado após último commit.
- **Pendente**: instalação e abertura real no Codespaces (8505 e frontend ativo), teste online dos sites, confirmar download de PDF grande e homologação visual. Não existe comprovação de implantação local.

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


## Atualização 2026-11-25 — Pesquisa de Conhecimento
Branch isolada feat/conhecimento-busca-multifontes-simples-20261125, PR #27 (rascunho). Pesquisa por tema com fontes selecionáveis (Tesouro/Siconfi, DOU/Planalto, LexML, MS/TCE e DIOGRANDE), normas priorizadas e incorporação por seleção. Inclui Portaria MF 1.583/2023 no DOU. Tela antiga recolhida. Instalador seguro em scripts/instalar_pesquisa_multifontes.py. Ações de CI verdes; Codespaces NÃO implantado nem testado ao vivo. Fonte oficial indisponível pode limitar os resultados. Nenhuma migração de dados.


### Correção da instalação em tela Conhecimento personalizada — 25/11/2026
Codespaces informou erro 'Tela local personalizada desconhecida; preservada integralmente.' sem gravar arquivos. O instalador na branch feat/conhecimento-busca-multifontes-simples-20261125 passou a integrar por inserção mínima na função KnowledgeStart, sem depender dos três títulos/contêineres antigos. Testes adicionados ao GitHub Actions. Código remoto corrigido; implantação e teste ao vivo no Codespaces pendentes. Não sobrescrever KnowledgeStart local com a versão do GitHub.


### 2026-11-25 — Visibilidade dos PDFs da CAPAG
Evidência da interface local: PDF da Portaria Normativa MF nº 1.583/2023 (2,75 MB) e Manual de Análise Fiscal 2026 (2,42 MB) constam como arquivos originais preservados, com URLs /view e /download. Problema de UX: PDFs da biblioteca apareciam abaixo de referências de sites e dos resultados da pesquisa; segunda tela antiga gerava ruído. Nova revisão ordena PDFs do acervo no topo com links diretos, separa candidatos PDF de páginas de referência e deixa clara a diferença entre armazenar e indexar. Instalador atualiza o arquivo KnowledgeLibrary sem substituir dados. Alterações somente no GitHub até confirmação do instalador no Codespaces.


### 2026-11-25 — Correção de nova pesquisa depois da Lixeira
Usuário informou 0 PDFs ativos e 10 itens na Lixeira após apagar os documentos, com resultados antigos ainda visíveis. Código de aprovação usava deduplicação incluindo deleted_at, causando falsa indicação 'já consta no acervo'. Na branch feat/conhecimento-busca-multifontes-simples-20261125 corrigiu-se: aprovar novamente recupera PDF de SHA idêntico do trash sem duplicar; nova versão de PDF na mesma URL cria novo documento e preserva histórico; auto-download só recupera excluídos com solicitação explícita. UI agora invalida resultados ao mudar tema/fonte ou excluir item e oferece Refazer pesquisa em acervo vazio. Teste de regressão scripts/test_knowledge_research_again.py integrado ao CI e ao instalador. Nenhuma migração destrutiva; instalação local pendente.


### 2026-11-26 — Conhecimento: somente uma tela na navegação
Motivo: navegação React montava KnowledgeStart (cadastro antigo), e este montava OfficialKnowledgeSearch (pesquisa nova) seguido do histórico legado. Usuário relatou duplicação da página e pesquisas CAPAG repetidas. Código remoto corrigido em feat/conhecimento-busca-multifontes-simples-20261125: main.jsx monta diretamente OfficialKnowledgeSearch. Instalador atualiza apenas import e tag JSX da rota em main.jsx local, sem substituir KnowledgeStart ou alterar dados; rotina conservada como legado não montado. Histórico visível da busca nova agrupa por assunto e fica recolhido, preservando registros. Upload manual mantido em seção opcional; ferramentas de indexação da biblioteca recolhidas. Testes em scripts/test_conhecimento_pagina_unica.py integrados ao CI. Confirmação de implantação no Codespaces pendente.


### 2026-11-26 — Ajuste do instalador após conflito em KnowledgeLibrary.jsx
Erro Codespaces relatado: durante execução de scripts/instalar_pesquisa_multifontes.py, falhou a preparação de KnowledgeLibrary.jsx por conflito no merge, sem instalar arquivo algum. A biblioteca local aparenta ser revisão anterior do próprio projeto. Foi incluída revisão histórica f7a8e40112a81ed1fde7b7a7e0e63b9eb11a8e3b entre as bases reconhecidas e criada atualização cirúrgica adapt_library como alternativa à mesclagem quando o JSX local diverge; se marcadores não são seguros, aborta sem alterar arquivos. Testes de compatibilidade ampliados e integração no GitHub Actions. O instalador permanece sem checkout, reset, merge destrutivo ou alteração de dados de projetos. Instalação no Codespaces não confirmada.


### 2026-11-26 — Falha de regressão do instalador autocongelado
Instalação mais recente no Codespaces avançou após conflito da biblioteca, mas parou no teste scripts/test_instalar_pesquisa_multifontes.py (4 AttributeError: adapt_library e KNOWN_PREVIOUS_REFS ausentes). Causa: no instalador via stdin o passo ADDS preservava o script antigo local, e os novos testes importaram o arquivo antigo do disco. Correção na branch feat/conhecimento-busca-multifontes-simples-20261125: atualizar sempre a cópia local scripts/instalar_pesquisa_multifontes.py com backup/rollback, mantendo proteção para demais arquivos. Testes de regressão adicionados. Não declarar ambiente atualizado até receber OK final de instalação e teste visual da 8506.


### 2026-11-30 — Memória do Conhecimento do Negócio para reutilização na Modelagem
Código remoto integrado à branch feat/conhecimento-busca-multifontes-simples-20261125: scripts/bi_knowledge_memory.py cria fluxo de indexação persistente e resolução automática de contexto para campos/medidas; o índice local por projeto document_index.json já existente é reaproveitado, com filtros de PDFs ativos, SHA, página e URL. API acrescenta GET knowledge-memory, POST index-knowledge e POST knowledge-context; a KnowledgeLibrary inclui ação única 'Ler PDFs e incorporar conhecimento' (até 30 por rodada), e ModelKnowledgeContext passa a buscar até 30 campos automaticamente em vez de buscar apenas oito, podendo apresentar fontes ao abrir Modelagem. Os modelos não são retreinados; RAG e interpretação Ollama continuam condicionais, revisão humana exigida. Testes offline em scripts/test_knowledge_memory.py e scripts/test_instalar_memoria_conhecimento.py. Instalação local disponível via scripts/instalar_memoria_conhecimento.py (merge com backup e rollback, não toca em storage, produtos ou editor 8507). Codespaces e PDFs reais ainda não testados nesta atualização; não declarar implantado até receber saída OK do instalador.


### 2026-11-30 — Perguntas livres sobre a memória documental
Na branch feat/conhecimento-busca-multifontes-simples-20261125 foi integrado "Pergunte aos PDFs do projeto" na única página Conhecimento. KnowledgeQuestions.jsx permite consulta natural, com exemplos e links de documentos/página; backend scripts/bi_knowledge_memory.py passa a expor ask_question, por POST /api/projects/{id}/ask-knowledge em scripts/serve_bi_factory_api.py. O motor reconhece CAPAG, despesa, empenho, liquidação, termos fora da lista quando localizáveis, e alerta para PAPAG possivelmente igual a CAPAG. Sempre retorna evidência com referência; síntese por IA somente quando Ollama local estiver configurado; caso contrário marca claramente trecho literal do PDF. PDFs excluídos ou de outro projeto não participam. scripts/test_knowledge_memory.py e scripts/test_instalar_memoria_conhecimento.py ampliados; CI verifica regressões. Instalador scripts/instalar_memoria_conhecimento.py atualizado como instalação única, com suporte ao estado de memória já instalado e segurança para personalizações. Aplicação local da nova versão ainda pendente de confirmação.


### 2026-11-30 — Corrigido conflito em serve_bi_factory_api.py personalizada
Usuário executou instalador de Memória no Codespaces, mas ele abortou antes da escrita: Conflito de personalização preservado: scripts/serve_bi_factory_api.py. Agora scripts/instalar_memoria_conhecimento.py prepara integração mínima por AST somente em _projects_dispatch da API local: GET knowledge-memory e POST index-knowledge, knowledge-context, ask-knowledge; nenhuma substituição das rotas de produtos, modelagem, editor ou relatórios. Validadores de método, projeto e tamanho do corpo. Exige handler único, idempotente, com backup, rollback e testes (scripts/test_instalar_memoria_conhecimento.py). Atualização da branch remota não significa implantação; aguardar OK e teste real no Codespaces. Outros conflitos futuros permanecem bloqueantes, não ignorados.


### 2026-11-30 — Modelagem semântica: separar hipótese técnica de conhecimento normativo
Usuário observou corretamente que a recuperação existente era lexical (palavras/trechos), sem conceitos estruturados e sem compreensão automática de grão, chaves, medidas ou relações. Novo scripts/bi_business_semantics.py fornece classificação conservadora para nomes de campos por papel (identificador transacional, medida monetária, data, atributo, indicador composto), incluindo número do empenho como NÃO SOMÁVEL e valor empenhado como medida apenas candidata. scripts/bi_knowledge_memory.py incorpora semantic_suggestion nas respostas de resolve_context junto, mas SEPARADA de, evidências dos PDFs. ModelKnowledgeContext exibe hipóteses de modelagem rotuladas como não homologadas. Testes scripts/test_business_semantics.py e test_knowledge_memory.py. Esta camada não realiza aprendizagem semântica de definições a partir de PDFs e não grava um glossário validado: para atingir o objetivo completo, exige extração por modelo de linguagem, persistência versionada de conceitos/regras/vínculos/fontes, revisão e aplicação segura às etapas dimensional/fato/medidas. Não afirmar que nome de campo foi interpretado a partir da norma quando veio de regra técnica.


### 2026-11-30 — Dicionário conceitual persistente (rascunho por IA + aprovação)
Adicionada etapa de memória semântica real em scripts/bi_business_semantics.py: aprende conceitos candidatos (empenho, liquidação, pagamento, despesa, CAPAG, receita, RREO, RGF) via interpret_for_model com modelo Ollama local, usando somente evidências indexadas e referências numéricas válidas. Grava rascunhos por projeto em storage/working/projects/<id>/business_concepts.json, com definição, fonte, página, hash SHA-256, lacunas e situação. Sem modelo local configurado: status model_not_configured e **nenhum conceito inventado**. A aprovação exige ação explícita de conferência do usuário; conceito aprovado só é disponibilizado enquanto todas as fontes originais permanecerem ativas e com SHA correspondente. Indexação e aprovação utilizam POST index-knowledge com learn_semantics ou approve_concept (reaproveita API existente, sem criar novos endpoints). GET knowledge-memory incorpora semantic_catalog. ModelKnowledgeContext exibe conceito aprovado separado de hipóteses de papel derivadas do nome dos campos, e ask_question consulta definição aprovada antes de snippets. KnowledgeLibrary contém ações de extrair conceitos com IA local e aprovar rascunhos. Scripts/test_business_semantics.py e test_knowledge_memory.py cobrem validação e persistência. Não há prova de execução local nem de Ollama instalado; teste do GitHub utiliza respostas simuladas do modelo e não valida interpretação normativa dos PDFs reais. A implementação não altera automaticamente fatos, dimensões nem medidas.


### 2026-11-30 — Diagnóstico não destrutivo da IA Ollama no Codespaces
Arquivo remoto scripts/diagnosticar_ia_codespaces.py verifica sem alteração de dados: API do BI Factory 8505 (GET knowledge-memory), presença do processo da API e configuração BI_KNOWLEDGE_OLLAMA_MODEL/URL efetivamente herdada pelo processo, servidor Ollama localhost:11434, nomes de modelos via GET /api/tags, pequena geração real com JSON via POST /api/generate e consulta ponta a ponta em POST /api/projects/pmcg-financas-publicas/interpret (somente leitura) quando houver PDFs indexados. A conclusão distingue CONFIRMADO, PARCIAL, NÃO CONFIGURADO e INCONCLUSIVO; se o processo/env não for legível, não afirma integração. Não instala Ollama, baixa modelos, inicia/para processos, altera PDFs, índices, produtos ou configuração. Testes mocks em scripts/test_diagnosticar_ia_codespaces.py e CI Python syntax. A execução real continua dependendo do terminal do Codespaces: GitHub não é terminal de Codespaces. Comando: buscar a branch e executar git show FETCH_HEAD:scripts/diagnosticar_ia_codespaces.py | python3 -. Se não houver Ollama/modelo, falta instalar, iniciar e configurar o modelo na inicialização da API; capacidade de CPU/RAM do Codespaces pode limitar o desempenho.


### 2026-11-30 — Preparação da implantação de IA local após diagnóstico real do Codespaces
Saída comprovada do terminal em teste/cadastro-filtros-20261113: API 8505 RESPONDE; 2 PDFs com texto indexado, 0 pendentes; um processo real API identificado com ambiente acessível; Ollama não está no PATH; nenhuma variável BI_KNOWLEDGE_OLLAMA_MODEL no processo; localhost:11434 Connection refused; nenhum modelo instalado; /interpret devolveu 5 evidências documentais, sem IA. Diagnóstico: busca textual operacional, modelo IA **ausente**.
Criado scripts/instalar_ia_ollama_codespaces.sh para implantação controlada pelo usuário no Codespaces, sem checkout, merge ou alteração de PDFs: preflight de RAM/armazenamento, download do instalador oficial https://ollama.com/install.sh, modelo leve qwen3:1.7b (~1,4 GB), serviço local restrito a 127.0.0.1:11434, verificação de geração JSON real, backup de inicializador, gravação do nome do modelo apenas em .git/bi-factory-ollama.env, inserção idempotente no scripts/start_bi_factory_codespaces.sh (ligado ao monitor autostart existente), ajuste local e pontual do tempo da chamada Ollama para CPU com backup, reinício *somente* do processo da API 8505 identificado por caminho, conferência de variável no processo de servidor. Usa o instalador oficial que pode exigir sudo e instalar componentes do sistema; em máquina limitada, script interrompe antes de baixar. Modelos podem consumir recursos e cota de Codespaces; não afirmar instalado até observar execução local. scripts/test_instalar_ia_ollama_codespaces.py + CI garantem sintaxe Bash e salvaguardas estáticas, não testam download ou inferência real.
A rota scripts/bi_knowledge_library.py teve alteração remota para não usar think no Qwen3 e aumentar timeout de 20 para 100 segundos em CPU, com instalador aplicando apenas os trechos correspondentes à versão antiga do Codespaces quando encontrados.


### 2026-11-30 — Correção automática do pré-requisito zstd na instalação da IA
Tentativa real da instalação Ollama não completou: inicializador oficial informou "This version requires zstd for extraction"; a checagem indicou 7942 MiB de RAM e 24414 MiB de disco. Nova versão de scripts/instalar_ia_ollama_codespaces.sh verifica zstd antes de acionar https://ollama.com/install.sh e, quando ausente, usa apt-get para instalar automaticamente no Debian/Ubuntu do Codespaces, com sudo não interativo se necessário. Erros de autorização/apt terminam sem afetar produtos, PDFs ou o serviço API. Não declarar Ollama/LLM disponível até nova execução e resposta real da API 8505 e da consulta com PDFs. Reutilizar mesmo comando git fetch origin feat/conhecimento-busca-multifontes-simples-20261125 && git show FETCH_HEAD:scripts/instalar_ia_ollama_codespaces.sh | bash.

## 2026-11-30 — Ponte remota fonte única V2 (código GitHub, ativação pendente)
- Análise GitHub confirmou scripts históricos `bi_factory_github_agent.py` (ABRIR) e `bi_factory_patch_agent.py` (APLICAR, restrito a `main.jsx` e branch/commit), monitor e devcontainer com hooks. Essa restrição explica parte da dependência de instaladores locais.
- Criada branch isolada `feat/ponte-fonte-unica-codespaces-bi-20261130` a partir de `feat/conhecimento-busca-multifontes-simples-20261125`, sem merge com `main`, `codespace-working` nem checkout local.
- Implementados novo agente de Issues com comandos fixos DIAGNOSTICO/VALIDAR/ABRIR, verificação SHA na branch remota, `git archive` em snapshot temporário, perfis de testes e publicação de resultado na Issue, instalador único fora do checkout, testes offline e workflow CI.
- O CI de segurança do agente foi concluído com SUCCESS na execução https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46525936195 (SHA `424ed6cad32af045eaf0f6be8dad4e20c7aa72c7`). Isso comprova sintaxe/testes de segurança, **não ativação no Codespaces**.
- **Não executado:** bootstrap em Codespaces, Issue real processada, preview isolado de SHA, integração com customizações locais, testes de banco/PDFs e rebuild do devcontainer. Nenhum produto, layout, pasta, PDF ou dado operacional foi modificado por esta entrega GitHub.
- Próximo gate: ativação única por operador, DIAGNOSTICO com retorno real e posterior expansão para PREVIEW isolado sem apontar ao storage/API reais.
- Protocolo detalhado: `docs/PROTOCOLO_GITHUB_CODESPACES_FONTE_UNICA.md`. O estado local `teste/cadastro-filtros-20261113` continua divergente/desconhecido até diagnóstico efetivo.

## 2026-11-30 — Ponte V2 ativada no Codespaces (evidência por Issues)
- Issue #28 `[BI-BRIDGE] DIAGNOSTICO`: agente recebeu, respondeu e encerrou; `branch_local=teste/cadastro-filtros-20261113`; `checkout_modificado=sim`; portas 8505 e 8506 retornaram HTTP 200. Fonte: https://github.com/edineilemes-source/bi-factory-seppe/issues/28
- Issue #29 `[BI-BRIDGE] VALIDAR`: resultado `SUCCESS` para SHA `96cb8687086ec24b2d0a5745cdcf916e1b96fc08` e perfil `basic`, teste `PYTHON_SYNTAX` em snapshot; checkout/dados preservados. Fonte: https://github.com/edineilemes-source/bi-factory-seppe/issues/29
- Status revisado: **PONTE V2 ATIVA PARA DIAGNOSTICO E VALIDAR BASIC**. Ainda sem comprovação de perfil `knowledge/ui`, preview isolado do SHA remoto ou integração visual de novo código com dados reais. Não afirmar homologação completa do BI Factory.


## 2026-11-30 — Ponte V2 validada por agente e preview sintético preparado
GitHub Issues #28, #29 e #30 executadas e fechadas: diagnóstico local HTTP 200 em 8505/8506, validação Python em SHA e testes Knowledge; Issue #31 foi criada diretamente neste chat para profile ui no commit 115ca1f45bf51724cbf3cb74ead9d7096650c441 e retornou SUCCESS com PYTHON_SYNTAX, NPM_CI, VITE_BUILD em snapshot e preservação dos dados.
A extensão PREVIEW foi implementada em scripts/bi_factory_snapshot_agent.py, scripts/bi_factory_preview_server.py, scripts/bi_factory_bridge_bootstrap.py. O preview é somente sintético, somente leitura (403 em todas as escritas), sem proxy 8505, na porta 8520 Private com TTL 30 min e limpeza do snapshot; não é homologação com dados reais. CI de segurança do preview passou no GitHub. Ainda NÃO houve execução real de PREVIEW no Codespaces, pois a cópia do agente instalado antes do recurso precisa receber atualização única por bootstrap. Nenhuma alteração no checkout local ou dados reais foi realizada durante esta etapa GitHub.

## 2026-11-30 — Auditoria para futura integração da porta 8506
Após PREVIEW_READY da Issue #32 e full SUCCESS da Issue #33, o usuário autorizou continuar. A branch local teste/cadastro-filtros-20261113 permanece personalizada. Implementada ação [BI-BRIDGE] CONCILIAR para comparar o ancestral comum com o commit remoto e os arquivos locais em modo leitura, classificando alterações, arquivos novos, mudanças locais e conflitos. Módulo scripts/bi_factory_reconcile.py e testes offline; bootstrap ampliado para instalar reconciler em .git/bi-factory-bridge-v2. Sem alterações no checkout real, dados, produtos, API 8505 ou porta 8506. Pendente atualizar agente residente e receber relatório da Issue CONCILIAR. Instalador Ollama ainda não foi comprovado executado com sucesso.

### 2026-11-30 — Nova validação real da Ponte e Issue de conciliação
Issue #34 [BI-BRIDGE] VALIDAR retornou SUCCESS no Codespaces em SHA 1553f1070fb0298e188e4174a4466b26756609df com perfil full: PYTHON_SYNTAX, TEST_KNOWLEDGE_FEDERATED, TEST_KNOWLEDGE_MEMORY, NPM_CI, VITE_BUILD. Issue #35 [BI-BRIDGE] CONCILIAR criada no mesmo SHA, aguardando atualização do agente residente para reconhecer o novo comando. Código e dados reais da porta 8506 não foram modificados. Fonte Issues https://github.com/edineilemes-source/bi-factory-seppe/issues/34 e https://github.com/edineilemes-source/bi-factory-seppe/issues/35.

### 2026-11-30 — Resultado CONCILIAR #35 e simulação não destrutiva de mescla
Issue #35 executada e fechada com CONCILIACAO_REQUER_REVISAO: 24 arquivos de código, 12 iguais, 2 novos remotos (scripts/bi_business_semantics.py e web/bi_factory/src/FiscalSourcePicker.jsx), 10 conflitos, 0 remoções, checkout/API/storage preservados. Arquivos conflitantes: scripts/bi_knowledge_library.py, scripts/bi_knowledge_memory.py, scripts/serve_bi_factory_api.py, web/bi_factory/src/{DataWorkspace,KnowledgeLibrary,KnowledgeQuestions,KnowledgeStart,ModelKnowledgeContext,main}.jsx e style.css. Não houve integração de código remoto no Codespaces.
Para evitar substituir personalizações, scripts/bi_factory_reconcile.py agora simula git merge-file --diff3 -p em cópias temporárias apenas para arquivos de código textuais com hashes divergentes, sem escrever no checkout e descartando todo conteúdo da mescla. Relatório separa mesclas textualmente limpas, conflitos manuais e bloqueios; mesmo mescla limpa ainda exige testes. Segurança coberta em test_bi_factory_reconcile.py e CI de ponte com resultado SUCCESS após correção dos casos. Agente e bootstrap preparados para atualizar reconcile.py na pasta .git/bi-factory-bridge-v2, mas a versão residente não possui simulação até o bootstrap ser executado. Próximo gate: nova Issue CONCILIAR após atualização do agente, depois preparar merge pontual com backup e validação. API 8505, frontend 8506, PDFs e produtos seguem não modificados.

### 2026-11-30 — Validação #37 aprovada; Issue #36 executada por versão anterior do agente
- Issue #37 profile full na branch da Ponte e SHA 75c4d8fb4150d912b6d57adf671cb93d4b43198d retornou SUCCESS para sintaxe Python, Conhecimento e Vite React, sem alterações locais.
- Issue #36 CONCILIAR foi recebida pelo agente residente antes do upgrade para o simulador textual: repetiu resultado de 24 arquivos / 12 iguais / 2 novos remotos / 10 divergências, sem campo SIMULACAO_MERGE_3VIAS. A Issue #36 não comprova que a nova simulação foi executada; já foi encerrada e não será reprocessada.
- Após o usuário atualizar a Ponte com bootstrap, deve ser emitida uma NOVA Issue CONCILIAR para obter a divisão de conflitos mescláveis versus manuais. Não afirmar que a versão remota já foi aplicada à porta 8506. O script de simulação e os testes já passaram no workflow GitHub Actions, mas não foram exercitados no Codespaces.

### 2026-11-30 — Issue #38 confirma 10 conflitos manuais; plano registrado
Após atualização do agente com simulador, Issue #38 retornou CONCILIACAO_REQUER_REVISAO em SHA 19b1d53be00e741e155c6aa6b075185922ef95ab: 24 arquivos de código analisados, 12 iguais, 2 novos remotos, 10 conflitos de três vias, zero mesclas textuais limpas e zero bloqueios. Checkout local teste/cadastro-filtros-20261113, API 8505 e React 8506 preservados. Os dois novos arquivos (`bi_business_semantics.py`, `FiscalSourcePicker.jsx`) dependem de módulos conflitantes e não habilitam funcionalidade sozinhos. Criado `docs/PLANO_CONCILIACAO_BI_8506_20261130.md` e Issue #39 de acompanhamento, separando backend Conhecimento/Modelagem, frontend, tela principal/editor 8507 e homologação isolada. A Ponte V2 **ainda não autoriza aplicar correções no checkout**; sem implantação funcional/visual da versão remota. Evidências: https://github.com/edineilemes-source/bi-factory-seppe/issues/38 e https://github.com/edineilemes-source/bi-factory-seppe/issues/39.

### 2026-12-01 — Candidato isolado a partir do código personalizado do Codespaces
Foi implementada na branch de ponte a operação `[BI-BRIDGE] CANDIDATO` (profile ui). Utiliza cópia de código real do checkout local e sobrepõe somente os dois arquivos novos remotos, nunca os dez conflitantes. Compila Python/Vite em cópia privada sem credenciais de ambiente, e, quando pronto, apresenta preview sintético somente-leitura na porta 8521 com CSP sem conexão ao backend 8505. A API 8505, UI 8506, editor 8507 e dados/arquivos permanecem intactos. Testes offline de segurança do candidato, bloqueios de escrita, caminhos perigosos, symlinks e preview aprovado no workflow da Ponte V2. **Não existe comprovação de CANDIDATO_READY em Codespaces ainda**: é necessário atualizar a cópia residente do agente e processar uma Issue CANDIDATO. Os dez conflitos manuais da Issue #38 não foram resolvidos por esse overlay. A etapa permite verificar compatibilidade básica com a árvore local antes de preparar patches específicos.

### 2026-12-01 — CANDIDATO #40 preparado e validação real da Ponte #41
Issue #40 [BI-BRIDGE] CANDIDATO foi criada para SHA 042811632bfa648adabb4440182395f2688e69e6 e continua pendente: o agente residente ainda não tem a ação e não abriu porta 8521. Issue #41 [BI-BRIDGE] VALIDAR profile full para o mesmo SHA foi processada pelo agente no Codespaces com SUCCESS, incluindo PYTHON_SYNTAX, TEST_KNOWLEDGE_FEDERATED, TEST_KNOWLEDGE_MEMORY, NPM_CI e VITE_BUILD. Snapshot temporário removido, checkout e dados preservados. Execução real do candidato local depende de atualizar o agente via bootstrap a partir da branch da Ponte. Após atualizar, a Issue #40 deverá processar; verificar CANDIDATO_READY e flags de importações antes de homologar a integração. Nenhum arquivo dos dez conflitos foi aplicado na 8506.

### 2026-12-01 — Correção do bootstrap: `FETCH_HEAD` sobrescrito entre comandos
Usuário executou `git fetch origin feat/ponte-fonte-unica-codespaces-bi-20261130 && git show FETCH_HEAD:scripts/bi_factory_bridge_bootstrap.py | python3 -`, recebendo `BLOCKED: RuntimeError FETCH_HEAD nao corresponde a branch autorizada`. O código antigo verificava igualdade exata entre o `FETCH_HEAD` global e `git ls-remote` da branch, comparação vulnerável a `git fetch` concorrente do agente residente ou avanço remoto. A causa específica da divergência não foi comprovada sem logs adicionais, mas a implementação era propensa a corrida. O bloqueio ocorreu antes de instalar/reiniciar agentes e antes de qualquer alteração de produtos, PDFs ou API/UI.
Correção remota: `scripts/bi_factory_bridge_bootstrap.py` agora valida a URL de origin como repositório canônico, faz `git fetch --no-tags origin +refs/heads/feat/ponte-fonte-unica-codespaces-bi-20261130:refs/bi-factory-bridge-v2/bootstrap` e lê o SHA por ref exclusiva; elimina dependência de `FETCH_HEAD` e preserva check estrito do SHA de 40 caracteres. Testes de origem permitida, ref exclusiva, SHA inválido e ausência de git checkout/reset/merge adicionados em `scripts/test_bi_factory_bridge_bootstrap.py`; workflow GitHub Actions executou SUCCESS https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46689752078. Refspec exclusivo também comprovado com repositório Git temporário local; não é execução no Codespaces.
Para atualização única no Codespaces, buscar também o instalador pela ref própria `refs/bi-factory-bridge-v2/installer` em vez de `FETCH_HEAD`. Comando:
```bash
cd /workspaces/bi-factory-seppe && \
git fetch --no-tags origin \
  +refs/heads/feat/ponte-fonte-unica-codespaces-bi-20261130:refs/bi-factory-bridge-v2/installer && \
git show refs/bi-factory-bridge-v2/installer:scripts/bi_factory_bridge_bootstrap.py | python3 -
```
Após `BI_BRIDGE_V2_BOOTSTRAP_OK`, Issue #40 CANDIDATO deve ser recebida pelo agente. Até comentário CANDIDATO_READY real, porta 8521 não foi confirmada em execução. Porta 8506 permanece não modificada.

### 2026-12-01 — Candidato local homologado para build; conexões funcionais ainda pendentes
Bootstrap do usuário confirmado: `BI_BRIDGE_V2_BOOTSTRAP_OK; PREVIEW, CONCILIAR e CANDIDATO isolado ativados`. O agente executou Issue #40 `[BI-BRIDGE] CANDIDATO` e respondeu `CANDIDATO_READY` em SHA `042811632bfa648adabb4440182395f2688e69e6`: branch local `teste/cadastro-filtros-20261113`, 78 arquivos locais copiados ao snapshot isolado, 2 módulos novos, PYTHON_SYNTAX/NPM_CI/VITE_BUILD aprovados, preview sintético só leitura na 8521 por 30 minutos; sem acesso API 8505 e sem arquivos locais modificados. **Contrato real ainda faltante**: `fiscal_picker_imported=nao`, `semantic_module_imported=nao`, `fiscal_catalog_route_present=nao`; `knowledge_memory_route_present=sim`. É necessário integrar importações e endpoint com cuidado nos módulos personalizados. Issue #39 atualizada com resultado e dependências técnicas; não chamar o candidato de deploy de funcionalidades. Verificadas as portas originais via Issue #42 `DIAGNOSTICO`: `branch_local=teste/cadastro-filtros-20261113`, `checkout_modificado=sim`, `8505=200`, `8506=200`; não houve alteração de código/storage e saúde HTTP não garante todos os fluxos funcionais.

### 2026-12-01 — Preparada integração unificada com backup e rollback para checkout personalizado
O usuário solicitou expressamente substituir o fluxo de múltiplos previews por uma única aplicação operacional, integrada. Na branch isolada da Ponte V2, foram criados `scripts/bi_factory_fiscal_catalog.py` (leitura real de CSV fiscal, sem inventar períodos) e `scripts/bi_factory_integrate_unified.py` (integração protegida, sem merge dos 10 arquivos divergentes). A ação fixa `[BI-BRIDGE] INTEGRAR`, profile full e branch/commit verificados, copia código local em snapshot, acrescenta dois módulos novos do remoto e novo catálogo fiscal, injeta ligações pontuais na API 8505, memória semântica, ficha React de produtos e estilos. Roda compilação Python/Vite, controla a identidade do processo API e checks HTTP em 8505/8506/editor 8507. Backup atômico em `.git/bi-factory-bridge-v2/backups/issue-N`, com rollback e tentativa de restaurar processo API anterior se falhar. Testes locais simulados no GitHub Actions verificam idempotência, proteção de dados, backend, frontend, catálogo fiscal e rollback; são testes isolados, NÃO comprovam aplicação no Codespaces. **Não executar nem declarar integração de todos os conflitos existentes antes de receber resultado real da Issue INTEGRAR.** A cópia residente do agente precisa de upgrade único de bootstrap para reconhecer INTEGRAR. A alteração não edita os outros sete módulos conflitantes, de modo que a futura integração total de funcionalidades será avaliada posteriormente.

### 2026-12-01 — Preparada promoção controlada da versão local (Issue #44)
GitHub Issue #43 `[BI-BRIDGE] VALIDAR` retornou SUCCESS na execução real do agente para SHA `e09f884f9d7dd856053a966478c704acd90251b2` com PYTHON_SYNTAX, TEST_KNOWLEDGE_FEDERATED, TEST_KNOWLEDGE_MEMORY, NPM_CI e VITE_BUILD; checkout e dados preservados. CI de segurança e backup/rollback no workflow 46694904447 SUCCESS. Criada Issue #44 `[BI-BRIDGE] INTEGRAR` profile full, mesmo SHA, solicitando integração pontual após bootstrap atualizar agente residente, pois o agente anterior não aceita essa ação. **Ainda não aplicado no Codespaces**. Operação aplica no máximo sete caminhos autorizados, backup permanente e rollback em erro; deve verificar e informar resultado real, sem supor que o conjunto completo de 10 conflitos esteja resolvido. Fonte: https://github.com/edineilemes-source/bi-factory-seppe/issues/43 e https://github.com/edineilemes-source/bi-factory-seppe/issues/44.

### 2026-12-01 — Integração #44 bloqueada antes de gravar; correção do reconhecimento do formulário
O agente V2 recebeu e encerrou Issue #44 INTEGRAR com `BLOCKED | FORMULARIO_PRODUTO_NAO_RECONHECIDO | sem alterações nos dados ou checkout.` Evidência https://github.com/edineilemes-source/bi-factory-seppe/issues/44. O integrador exigia a marcação literal `<label>Responsável técnico`, ausente ou não única na versão personalizada do usuário. Nenhuma escrita, restart ou alteração ao checkout real ocorreu nessa tentativa.
Atualizado `scripts/bi_factory_integrate_unified.py`: busca formulário de produto por estrutura e estado (`draft`, `setDraft`, condição `creation===product`) e por rótulos Responsável técnico, Nome do produto, Descrição ou Nome; exige correspondência não ambígua para preservar personalizações. Em estruturas não reconhecidas, bloqueia e informa apenas contagens de sinais estruturais sem publicar conteúdo de código. Testes unitários novos cobrem rótulos alternativos, idempotência e ausência de exposição de texto do usuário. CI de segurança/build da Ponte foi aprovado em https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46696748288 para commit 7138c535ba62107fe8619e25dacf82d9a01e9d8a.
**Não há promoção confirmada na porta 8506**: a nova cópia do integrador ainda precisa ser instalada pelo bootstrap a partir da branch canônica e uma nova Issue INTEGRAR deve ser criada *depois* da atualização para que o agente não processe a tarefa com código anterior. Se a estrutura local continuar incompatível, a ação bloqueará com diagnóstico resumido; não substituir arquivos indiscriminadamente. O escopo continua limitado aos 7 arquivos autorizados e não aos dez conflitos remotos completos.

### 2026-12-01 — Nova validação full #45 aprovada; execução de integração ainda pendente
Após a Issue #44 ter bloqueado sem modificar checkout, atualização de `change_main` e testes foi compilada com GitHub Actions sucesso (run 46696748288). A Issue #45 VALIDAR profile full executada pelo agente residente para SHA ac9d79179d1370229ebf96e7d4a65734651ab664 retornou SUCCESS (PYTHON_SYNTAX, TEST_KNOWLEDGE_FEDERATED, TEST_KNOWLEDGE_MEMORY, NPM_CI, VITE_BUILD); snapshot removido e checkout/dados originais preservados. Próximo passo: executar em Codespaces um comando único que atualiza o bootstrap pelo ref dedicado e cria uma nova Issue INTEGRAR usando SHA consultado em refs/bi-factory-bridge-v2/bootstrap após o upgrade. Não criar Issue INTEGRAR antes do bootstrap, porque agente antigo a processará com o integrador anterior. Não há resultado INTEGRACAO_APLICADA nesta data.

### 2026-12-01 — Issue #46 bloqueada sem modificar checkout; integração JSX por container
O usuário atualizou o agente e criou a Issue #46 [BI-BRIDGE] INTEGRAR. O agente executou e encerrou com `BLOCKED | FORMULARIO_PRODUTO_NAO_RECONHECIDO___SINAIS_DRAFT_22_SETDRAFT_14_CREATION_PRODUCT_5_PRODUCT_NAME_3_LABEL_NAME_4_LABEL_TE | sem alterações nos dados ou checkout`. O formulário local possui múltiplos campos Nome e verificações de creation, tornando arriscado selecionar uma âncora por rótulo. Nenhuma gravação ocorreu na 8505/8506 nem nos dados.
Foi alterada `scripts/bi_factory_integrate_unified.py`: localizar primeiro um container JSX explicitamente condicionado a `creation===product` (Fragment <> ou div/section/form com campo `draft.*`), ou um único container compartilhado `creation&&<div className=catalogForm/productForm/...>` verificando que também contém a opção produto, adicionando guarda no seletor fiscal. Se houver 0 ou múltiplos candidatos, bloqueia; não faz suposições por rótulos repetidos. Testes adicionais cobrem campos nome repetidos, variantes com Fragment/section, guard compartilhado, ambiguidade e estrutura real da branch remota removendo seletor, além de backup/rollback. GitHub Actions #46752106475 concluiu SUCCESS no commit fc2c52e4def4bb4f3113f03e9fad9625bf39982e.
A correção foi testada no CI, **ainda não foi instalada no Codespaces**. O usuário precisará atualizar o agente pela ref dedicada ANTES de criar nova Issue INTEGRAR. A versão operacional continua sendo a única instância local 8506, mas o novo seletor fiscal e a catalogação semântica ainda não estão aplicados; preservar produto/editor/Conhecimento.

### 2026-12-01 — Validação de reparo estrutural #47 no Codespaces
Issue #47 `[BI-BRIDGE] VALIDAR` foi recebida e encerrada com `SUCCESS` pelo agente residente para commit `df630737a19e256f67e55f232b4ed5141060d454`, profile full: PYTHON_SYNTAX, TEST_KNOWLEDGE_FEDERATED, TEST_KNOWLEDGE_MEMORY, NPM_CI, VITE_BUILD. GitHub Actions da ponte para correção estrutural no formulário foi aprovado em https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46752106475. Nenhuma integração ocorreu nessa validação, e a Issue #46 anterior continua bloqueada. A próxima execução de `INTEGRAR` exige upgrade do agente (`refs/bi-factory-bridge-v2/installer`) para copiar o integrador corrigido à pasta `.git/bi-factory-bridge-v2`; só depois criar nova Issue com SHA da ref exclusiva `refs/bi-factory-bridge-v2/bootstrap`. O objetivo é unir recursos no único checkout personalizado sem perda dos outros 10 módulos divergentes.

### 2026-12-01 — Integração real aplicada à versão operacional única — Issue #48
Usuário executou bootstrap V2 atualizado e criou Issue #48 `[BI-BRIDGE] INTEGRAR`. O agente residente do Codespaces processou e encerrou a Issue com `INTEGRACAO_APLICADA | issue=48 | arquivos=7 | Python,Vite,8505,8506,fiscal-catalog,editor8507=OK | backups=.git/bi-factory-bridge-v2/backups/issue-48 | checkout preservado fora de destinos permitidos | NÃO houve merge dos outros módulos conflitantes`.
**Estado efetivo:** a aplicação PERSONALIZADA local `teste/cadastro-filtros-20261113` recebeu integração pontual de sete caminhos autorizados: API 8505, memória de Conhecimento, React main.jsx, CSS, e novos módulos de negócio `bi_business_semantics.py`, `FiscalSourcePicker.jsx`, `bi_factory_fiscal_catalog.py`. O agente confirmou Python/Vite e HTTP 8505/8506, endpoint fiscal e URL do Editor Visual 8507. Backups físicos e manifesto ficam na pasta `.git/bi-factory-bridge-v2/backups/issue-48`. Não alterou storage/produtos/PDFs/layouts ou outros módulos divergentes.
**Ressalvas:** esta integração NÃO reconcilia integralmente os dez conflitos remotos da Issue #38; os outros módulos personalizados foram preservados. HTTP200 e build não comprovam todas as interações de criar/editar/excluir produto, filtros, ECharts e PDF: precisa homologação visual/funcional no navegador. Alterações do checkout local NÃO se convertem automaticamente em commit no GitHub; somente scripts, protocolo e documentos de ponte continuam versionados na branch remota. A versão operacional única é a local 8506; não promover previews 8520/8521 como produto final. Evidência real https://github.com/edineilemes-source/bi-factory-seppe/issues/48.

### 2026-12-01 — Porta 8506 local HTTP 200, navegador externo não abre; reparo de host Vite restrito
Usuário informou que Codespaces marca porta 8506 ativa, mas a aplicação não abre no navegador. O agente na Issue #50 `[BI-BRIDGE] ABRIR` retornou SUCCESS com serviços locais 8505/8506 verificados. A Issue #51 `DIAGNOSTICO` leu HTTP 200 em `127.0.0.1:8505/api/overview` e `127.0.0.1:8506/` sobre branch personalizada `teste/cadastro-filtros-20261113` (checkout modificado), sem escrita no checkout. As verificações locais não provam conectividade via URL externa nem autenticação do Codespaces.
Possível causa investigada: Vite 6 aceita localhost por padrão, mas pode rejeitar `CODESPACE_NAME-8506.app.github.dev` se ausente em `server.allowedHosts`. Criado `scripts/bi_factory_repair_browser_8506.py`, operação manual supervisionada via `git show` da branch canônica, que testa resposta localhost E host do Codespaces e módulo JSX. Só em caso de `403` com mensagem reconhecida de bloqueio do Vite insere allowedHosts EXATO via `process.env.CODESPACE_NAME`, nunca `true` nem `.app.github.dev`; faz backup `.git/bi-factory-bridge-v2/backups/vite-host-8506-*`, alteração atômica, revalidação de index+JS e rollback automático se falhar. Se host já responder 200, não altera arquivo e orienta abrir a URL na aba Ports (autenticação Private); se não for bloqueio Vite, bloqueia sem alteração.
Testes `scripts/test_bi_factory_repair_browser_8506.py` e workflow de ponte aprovados no [GitHub Actions #46768617980](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46768617980). **A execução real do reparador no Codespaces ainda depende de o usuário rodar o comando único no terminal.** Isso não corrige automaticamente problemas de sessão/auth/forwarding da plataforma GitHub, mas evita modificar código desnecessariamente.

### 2026-12-01 — Redesenho do Conhecimento: três áreas e chat com evidências
O usuário apresentou a página real de Conhecimento da porta 8506 com 2 PDFs já baixados (Manual de Análise Fiscal 2026 e Portaria MF 1.583/2023), 90 páginas indexadas e oito documentos na lixeira. Relatou mistura/confusão entre pesquisa de fontes, acervo e perguntas e solicitou claramente uma interface em 3 áreas, com prompt de linguagem natural e interpretação por IA sobre os textos.
Implementado na branch `feat/ponte-fonte-unica-codespaces-bi-20261130`: `KnowledgeWorkspace.jsx` com navegação por abas de Pesquisa, Biblioteca e Conversa (a última aberta por padrão), `KnowledgeSourceSearch.jsx` preservando fontes/documentos/auto-download/upload e histórico, `KnowledgeLibraryOverview.jsx` com PDF e indicadores em vista resumida e gerenciamento avançado recolhido (a `KnowledgeLibrary.jsx` original continua intacta), `KnowledgeChat.jsx` com composer multilinha, sugestões, histórico visível apenas durante a sessão, fontes e páginas, e estado explícito da resposta (`ai_local`, `excerpt`, `approved_concept`). CSS novo `knowledge-workspace.css` isolado das outras telas. `main.jsx` remoto monta novo componente apenas na rota Conhecimento.
**IA e dados:** backend preexistente `POST /api/projects/{id}/ask-knowledge` e índices locais foram reutilizados sem alteração de rotas ou dados. A indexação de PDF é recuperação documental, não treino de um modelo. Sem `BI_KNOWLEDGE_OLLAMA_MODEL` e Ollama executando, o backend produz apenas trechos com fontes, portanto a interface não anuncia sínteses inexistentes; com IA local conectada, exibe resultado gerado e alerta de conferência. Proibido enviar PDFs a serviço externo automaticamente.
Instalador incremental `scripts/bi_factory_knowledge_ui_install.py` foi criado para uso no Codespaces: lê os cinco novos arquivos da ref Git `refs/bi-factory-bridge-v2/knowledge-ui`, altera exclusivamente import e montagem do Conhecimento em `web/bi_factory/src/main.jsx` local, valida branch personalizada e origin, compila cópia do checkout local com npm ci/Vite, checa portas 8505/8506/editor8507, salva backups SHA256 em `.git/bi-factory-bridge-v2/backups/knowledge-ui-*`, aplica novos componentes antes do import, verifica HTTP e reverte em falha. Não substitui os arquivos locais antigos nem PDFs/produtos/layouts. **Código na branch Git não significa que a porta 8506 já esteja atualizada; a instalação real requer o comando único no Codespaces.**
GitHub Actions de segurança da Ponte #46770867054 concluiu SUCCESS incluindo 8 testes do instalador e compilação Vite. Pesquisa de Conhecimento Oficial #46770416166 SUCCESS para o roteamento único anterior; a verificação final do agente residente pode confirmar snapshot atualizado, mas não implantação local.

### 2026-12-01 — Dupla validação da nova UI Conhecimento V2 (sem promoção local)
- GitHub Actions segurança da Ponte [#46770867054](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46770867054) SUCCESS incluindo testes do instalador específico, proteção de checkout e compilação Vite de toda UI React.
- Agente residente da Ponte executou [Issue #52](https://github.com/edineilemes-source/bi-factory-seppe/issues/52) `[BI-BRIDGE] VALIDAR`, profile full, SHA `9fe849328bfc89101a077893a31491b4c603cf74`: `PYTHON_SYNTAX, TEST_KNOWLEDGE_FEDERATED, TEST_KNOWLEDGE_MEMORY, NPM_CI, VITE_BUILD`, SUCCESS; sem tocar checkout ou dados.
- Próximo gate: usuário executar uma única vez no terminal Codespaces o comando de instalação por ref dedicada `refs/bi-factory-bridge-v2/knowledge-ui`. O instalador testa cópia do código local e salva backup; só declarar deploy de Conhecimento em 8506 se a saída real for `CONHECIMENTO_V2_APLICADO`. Sem IA local configurada o chatbot seguirá retornando trechos documentais.

### 2026-12-01 — Prompt visível no topo e CI final aprovado
A pedido do usuário, o campo para perguntar aos PDFs foi movido para antes da lista de mensagens, garantindo que o prompt apareça imediatamente ao abrir a aba padrão Conversar com o conhecimento, inclusive em telas menores. CSS adaptado com separação por borda. A última execução do GitHub Actions da ponte, https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46771279285, concluiu SUCCESS incluindo os testes de segurança e build Vite da UI final. O instalador do Codespaces ainda deve ser executado para promover o código local real; nenhuma alteração de documentos/PDFs foi feita por esta mudança remota.


### 2026-12-01 — Bloqueio APT/Yarn durante a instalação local do Ollama
- Evidência do terminal fornecida pelo usuário na branch local `teste/cadastro-filtros-20261113`: `RAM estimada: 7942 MiB`, espaço livre `24405 MiB`, dependência `zstd` ausente. `apt-get update` falhou com `NO_PUBKEY 62D54FD4003F6525` no repositório `https://dl.yarnpkg.com/debian stable`; portanto o instalador saiu antes de instalar Ollama/modelo.
- Corrigido na branch Git `feat/ponte-fonte-unica-codespaces-bi-20261130` o script `scripts/instalar_ia_ollama_codespaces.sh` (commit de correção `f97d793846306cc50e95eac93f8d32a9bcc21062`): caso o update geral falhe, filtra apenas entradas Yarn de arquivos APT .list/.sources para diretório temporário e repete `apt-get update/install zstd` com `Dir::Etc::sourceparts` isolado. NÃO edita `/etc/apt`, não aceita repositórios não assinados, não executa `apt-key add`, e remove fontes temporárias ao sair. Repositórios restantes mantêm suas verificações de assinatura; se falharem, instalação é bloqueada.
- Adicionada regressão estática em `scripts/test_instalar_ia_ollama_codespaces.py` (commit `a9391e22b8b0ffb4b0e12fd058f7ea4c157e12ff`), além de `bash -n` já testado pelo CI. Testes no GitHub Actions: commit do script run `46777233692` SUCCESS e regressão run `46777295509` SUCCESS, incluindo a etapa `Instalador Ollama — sintaxe, segurança e inicialização` (sem instalação real no CI).
- Estado da implantação real: correção somente no GitHub; precisa repetir no Codespaces o fetch para `refs/bi-factory-bridge-v2/ollama` e executar novo instalador. NÃO alegar Ollama instalado, configuração da API 8505 ativa ou geração por IA confirmada sem saída real. PDFs/índice de conhecimento e UI 8506 permanecem existentes segundo as evidências anteriores. Nenhuma operação de storage executada por esta correção remota.


### 2026-12-01 — Consulta RAG com Qwen3 instalado, gateway devolvendo falha genérica
- Evidência fornecida pelo usuário: o instalador do Ollama concluiu com `zstd`, Ollama, `qwen3:1.7b`, geração isolada OK e API 8505 iniciada com `BI_KNOWLEDGE_OLLAMA_MODEL=qwen3:1.7b`. A aplicação 8506/Editor 8507 responderam; 2 PDFs indexados, 90 páginas. A screenshot seguinte mostrou a tela Conhecimento V2 com pergunta CAPAG e a falha `Não foi possível consultar: Falha ao consultar os documentos`.
- Pela inspeção da UI, esta mensagem genérica ocorre quando `/ask-knowledge` devolve HTTP não OK sem campo JSON `error`, como um erro HTML de proxy. **Não foi capturado código HTTP nem log da execução real**; não afirmar causa exata. Possível timeout do túnel/proxy durante inferência longa do Ollama em CPU. O serviço Ollama responder sozinho não prova RAG ponta a ponta.
- Implementado no GitHub (branch `feat/ponte-fonte-unica-codespaces-bi-20261130`): `scripts/bi_knowledge_async.py` executa `memory.ask_question` em fila limitada de 1 trabalhador, 5 pendentes, resultados efêmeros apenas em RAM e separados por projeto; `web/bi_factory/src/KnowledgeChat.jsx` agenda `POST /api/projects/{id}/ask-knowledge-jobs` e acompanha com `GET /api/projects/{id}/ask-knowledge-jobs/{job_id}` por chamadas curtas, com status e erros HTTP explícitos. Continua retornando `answer_type` e evidências com página/fonte. Sem novo LLM, serviços externos ou alteração dos PDFs.
- Instalador incremental `scripts/bi_factory_knowledge_async_install.py` aplica com âncoras estritas apenas as duas rotas GET/POST + import em `scripts/serve_bi_factory_api.py` **local personalizado**, instala `scripts/bi_knowledge_async.py` e atualiza a UI somente se `KnowledgeChat.jsx` ainda corresponde ao original instalado. Testa candidato com código local, cria backup/rollback e reinicia somente API 8505 identificada. Preserva antigos componentes, storage, editor, produtos. Requer execução manual por ref dedicada `refs/bi-factory-bridge-v2/knowledge-async`.
- Testes automatizados Python syntax, fila/segurança/isolamento/expiração/erros, integrador e Vite concluíram GitHub Actions SUCCESS [#46779623973](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46779623973). **Implantação no Codespaces e resposta final CAPAG ainda não verificadas**. Se a inferência local falhar, a API atual pode cair para `excerpt`, sem alegar resposta IA. Requer validação real no navegador após instalar.


### 2026-12-02 — Instalador RAG assíncrono bloqueado por âncoras textuais da API local
- Evidência real do usuário: ao rodar o instalador `scripts/bi_factory_knowledge_async_install.py` pelo ref `refs/bi-factory-bridge-v2/knowledge-async`, o Codespaces retornou `BLOCKED: ANCORAS_API_DESCONHECIDAS`. A detecção ocorre em `patch_api` **antes** de gravações, backup/aplicação e reinício; nenhum dos caminhos permitidos foi alterado por essa tentativa.
- Causa imediata confirmada: instalador exigia três trechos textuais literais específicos (import, `discovery`, `ask-knowledge`) do `serve_bi_factory_api.py` remoto; a API **local personalizada não corresponde a pelo menos um**, sem identificar qual, pois o instalador antigo não emitia detalhe. A branch local personalizada `teste/cadastro-filtros-20261113` não está publicada no GitHub; não presumir seu conteúdo. 
- Correção em `scripts/bi_factory_knowledge_async_install.py`: localizar por padrões validados a rota GET `knowledge-memory` com `knowledge_memory.memory_status` e a rota POST `ask-knowledge` com `knowledge_memory.ask_question`, tolerando formatação de espaços/aspas e dispensando âncora `discovery`; verificar o escopo `_projects_dispatch` e exigir exatamente um resultado por rota. Inserir apenas um import e as duas novas rotas, compilar sintaxe, criar snapshot/backup/rollback como antes; se a API local for estruturalmente diferente, bloquear com **identificador de âncora específica** sem escrever.
- Regressão `scripts/test_bi_factory_knowledge_async_install.py` agora usa a API remota real + variantes de formatação, valida idempotência e bloqueio de ambiguidades. CI [#46780324818](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46780324818) concluiu SUCCESS (sintaxe Python, testes, build Vite). A execução real no Codespaces ainda está pendente, assim como a resposta RAG interpretada com fontes; não declarar resolução funcional antes do teste local.


### 2026-12-02 — Novo bloqueio local `ANCORAS_API_DESCONHECIDAS_IMPORT_2` corrigido sem sobrescrever API
- Usuário executou novamente instalador de Conhecimento assíncrono no checkout `teste/cadastro-filtros-20261113`; saída `BLOCKED: ANCORAS_API_DESCONHECIDAS_IMPORT_2`. Isso comprova **duas ocorrências** do import literal `bi_knowledge_memory as knowledge_memory` na API local e falha da validação antiga, não comprova duas APIs ativas ou defeito do Python. Verificação ocorreu antes de qualquer escrita ou reinício.
- Alterado `scripts/bi_factory_knowledge_async_install.py` a partir da última versão com CI aprovada, para tolerar 1+ imports idênticos **desde que um esteja no nível global**, preservar todas as linhas preexistentes, escolher import global como âncora e inserir **um único** `import bi_knowledge_async as knowledge_async`. A verificação de escopo das rotas GET `knowledge-memory` e POST `ask-knowledge`, build de candidato isolado, backups privados e rollback foram mantidos. Ausência de import global continua a bloquear o script sem tocar o checkout. Nenhum código personalizado da API local foi sobrescrito no GitHub.
- Acrescentados casos de regressão `test_duplicate_memory_imports_preserved_without_double_injection`, `test_nested_duplicate_does_not_change_global_injection`, `test_without_global_memory_import_blocks_safely` em `scripts/test_bi_factory_knowledge_async_install.py`. **GitHub Actions [#46781292814](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46781292814) SUCCESS**, incluindo Python syntax, testes do instalador, jobs e build React/Vite.
- Instalação real ainda depende do Codespaces buscar novamente `refs/bi-factory-bridge-v2/knowledge-async` e rodar script atualizado. O código não foi implantado por esta alteração remota; sem resultado `CONHECIMENTO_ASYNC_APLICADO` e consulta interpretada CAPAG com fontes não declarar sucesso funcional.


### 2026-12-02 — RAG assíncrono: abandono das âncoras legadas após terceiro bloqueio no Codespaces
- Evidência de terminal do usuário: execução da versão anterior do instalador retornou `BLOCKED: ANCORAS_API_DESCONHECIDAS_ASK_KNOWLEDGE_0`, após as tentativas anteriores `ANCORAS_API_DESCONHECIDAS` e `IMPORT_2`. A rota POST antiga não foi reconhecida pelo patch textual, sem prova de que esteja realmente ausente. O erro ocorreu antes da escrita de qualquer código, dados ou reinicialização.
- Estratégia substituída: `scripts/bi_factory_knowledge_async_install.py` usa AST da **API local real** para localizar uma classe `Handler` e seus métodos `_projects_dispatch`, `_analytics_send`, `do_GET`, `do_POST`, verificando assinatura e conexão GET/POST ao dispatcher. Insere chamada isolada `knowledge_async.dispatch_request(self, method)` no início do dispatcher e **um único import**, tolerando imports antigos duplicados. Não pesquisa nem reescreve rotas `ask-knowledge` ou `knowledge-memory`; todas as rotas originais permanecem inalteradas.
- `scripts/bi_knowledge_async.py` identifica exclusivamente GET/POST `/api/projects/{id}/ask-knowledge-jobs`, valida projeto/pergunta, devolve JSON via `_analytics_send` e conserva fila CPU local que executa `memory.ask_question`. Outros endereços retornam `False`, seguindo o dispatcher original. `KnowledgeChat.jsx` já usa esse protocolo; PDFs/indexação/modelo Ollama não são substituídos.
- O instalador continua restrito a `scripts/serve_bi_factory_api.py`, `scripts/bi_knowledge_async.py` e `web/bi_factory/src/KnowledgeChat.jsx`, faz build de snapshot local antes da escrita, backups SHA e rollback, preserva storage/produtos/layouts/editor. Se assinatura/estrutura da API ou import global de memória forem desconhecidos, bloqueia antes de modificar e relata qual estrutura falta.
- Testes para ausência da rota antiga, imports duplicados, validação AST, isolamento de projetos e despacho HTTP foram adicionados. GitHub Actions [#46784212428](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46784212428) **SUCCESS**: Python syntax, testes e compilação React/Vite. Estado: **código remoto pronto**, mas **não instalado** no Codespaces; nenhuma resposta CAPAG interpretada comprovada. Próximo gate é o comando único `git fetch` + `git show` do instalador e resultado `CONHECIMENTO_ASYNC_APLICADO`.


### 2026-12-02 — Consulta CAPAG encontra fontes, mas retorna apenas trecho (IA sem síntese)
- Evidência visual do usuário: tela `Conhecimento → Conversar com o conhecimento`, pergunta "O que é CAPAG, como é calculada e quais são seus principais indicadores?". A resposta mostra `Trechos dos PDFs — IA não produziu síntese`, primeira passagem da portaria e `Ver fontes e páginas (5)`. Confirma recuperação documental e renderização do histórico, **não** confirma interpretação por IA nem explica o motivo.
- Código da branch remota: `bi_knowledge_memory.ask_question` chama `bi_knowledge_library.interpret_for_model`; se `ai_enabled` for falso **ou** a propriedade `interpretation.explicacao` vier vazia, a UI recebe `answer_type=excerpt`. `interpret_for_model` armazena em `status` os motivos (sem variável `BI_KNOWLEDGE_OLLAMA_MODEL`, porta local inacessível, modelo HTTP/JSON inválido, timeout de 100s, falta de trechos), mas `ask_question` não propaga a razão. Assim, a imagem não identifica qual ramo aconteceu.
- Criado `scripts/bi_factory_ollama_readonly_diagnostic.py`, que valida API 8505, processo e ambiente do backend, endpoint Ollama `127.0.0.1:11434/api/tags`, presença do modelo configurado e chama `bi_knowledge_library.interpret_for_model` com `CAPAG` usando somente o modelo **local** e os PDFs indexados já existentes; imprime somente códigos e contagens, jamais conteúdo dos PDFs, cookies, tokens ou outras variáveis. Não grava nem reinicia. Testes sem acesso aos PDFs: `scripts/test_bi_factory_ollama_readonly_diagnostic.py`; workflow CI incluído.
- Ainda **não foi executado no Codespaces real** e nenhuma mudança foi implantada na API de execução. Não reinstalar modelos ou sobrescrever código até obter causa observada; as portas 8505/8506 já haviam retornado HTTP 200, o que não prova o estado do Ollama.


### 2026-12-02 — Diagnóstico real da geração CAPAG: Ollama instalado, resposta não aproveitável
- Usuário executou `scripts/bi_factory_ollama_readonly_diagnostic.py` no Codespaces e informou: `API_8505=OK`, `PROCESSOS_API=1`, `MODELO_NA_API=qwen3:1.7b`, `URL_LOCAL_NA_API=OK`, `OLLAMA_11434=OK`, `MODELO_INSTALADO=SIM`, `TRECHOS_RAG=5`, `SINTESE_IA=NAO`, `RESULTADO=RESPOSTA_OLLAMA_INVALIDA_OU_FALHA_HTTP`. Esta é evidência de modelo instalado e servidor respondendo à consulta de tags, **não** de geração concluída. Os 5 trechos recuperados são reais, mas não há síntese.
- O código do diagnóstico V1 agrupava vários casos em `RESPOSTA_OLLAMA_INVALIDA_OU_FALHA_HTTP`; não é possível inferir se a falha foi status HTTP 400/404/500, resposta JSON vazia, JSON truncado, referência inválida ou conexão interrompida a partir do código agregado. Não reinstalar Ollama nem alterar a API por palpite.
- Diagnóstico V2 apenas leitura publicado em `scripts/bi_factory_ollama_readonly_diagnostic.py`, classificando códigos HTTP, JSON vazio/truncado, referências inválidas e erro de conexão sem imprimir payload/model response/PDFs/segredos. `scripts/test_bi_factory_ollama_readonly_diagnostic.py` inclui regressões por categoria, com execução CI. Continua sem escrita, sem instalação, sem reinício e com chamadas somente locais. Próximo passo: nova execução por ref dedicada `ollama-diag` e uso da categoria para propor correção pontual com testes e proteção às personalizações locais.


### 2026-12-02 — Evidência real Ollama HTTP 500 na geração CAPAG; sonda segura de recursos
- Execução do diagnóstico V2 no Codespaces pelo usuário: `API_8505=OK`, `PROCESSOS_API=1`, `MODELO_NA_API=qwen3:1.7b`, `URL_LOCAL_NA_API=OK`, `OLLAMA_11434=OK`, `MODELO_INSTALADO=SIM`, `TRECHOS_RAG=5`, `SINTESE_IA=NAO`, **`RESULTADO=OLLAMA_HTTP_500`**. O servidor Ollama respondeu erro 500 à requisição de geração; endpoint de tags e recuperação de trechos seguem operacionais. Não atribuir automaticamente a memória sem corpo do erro ou logs; Ollama pode responder 500 por falta de memória, falha de runner ou erro interno.
- Criado `scripts/bi_factory_ollama_http500_probe.py`, diagnóstico em somente leitura, sem reexecutar o RAG pesado. Consulta uso/limite da memória do cgroup e contagem de OOM kill, classifica somente padrões genéricos dos últimos bytes do log fixo `/tmp/bi-factory-seppe-logs/ollama-11434.log` sem divulgar seu conteúdo, testa uma **única pergunta sintética** com `num_ctx=1024` e `num_predict=64` via loopback Ollama, classifica resposta HTTP 500 com erro sanitizado. Não escreve em disco, não chama provedor externo, não toca nos PDFs, servidores ou configurações. Distingue contexto grande (falha no RAG, sonda curta funciona) versus falha mesmo com contexto curto.
- Testes offline `scripts/test_bi_factory_ollama_http500_probe.py` incluídos na CI. Sem acesso ao estado local completo da API nem garantia de que menor contexto funcione. **Ainda não aplicada correção da biblioteca** nem há interpretação CAPAG concluída. Próximo gate: usuário executar uma vez a sonda via `git show` e enviar resultado; correção específica dependerá de causa do HTTP 500, com backup, validação e rollback.


### 2026-12-02 — Qwen3 funciona com contexto curto; reparo conservador do RAG pronto para validação real
- Evidência do usuário: sonda `scripts/bi_factory_ollama_http500_probe.py` em Codespaces: `MEMORIA_LIMITE_MIB=ILIMITADA`, `MEMORIA_EM_USO_MIB=4035`, `OOM_KILL_DESDE_INICIO=0`, `INDICIO_LOG_OLLAMA=SEM_CAUSA_IDENTIFICADA_NO_LOG`, `SONDA_CURTA=SUCESSO`, `CAUSA_CURTA=OK`, `OOM_KILL_NOVOS=0`, `CONCLUSAO=MODELO_FUNCIONA_EM_CONTEXTO_CURTO`. Isso comprova geração local do Qwen `qwen3:1.7b` com `num_ctx=1024`/prompt artificial, mas não prova especificamente que o 500 anterior decorreu de memória insuficiente ou de `num_ctx=4096`.
- Implementado `scripts/bi_factory_ollama_rag_repair.py` em branch isolada. Com o backend local ativo, usa exclusivamente as variáveis do processo da API, importa a biblioteca personalizada e testa **em memória**, sem escrever, duas versões restritas de `interpret_for_model` preservando o prompt de segurança e a pesquisa por PDFs: `REDUZIDO_2` envia 2 trechos de até 320 caracteres, `num_ctx=1024`, `num_predict=220`; se falhar, `MINIMO_1` envia 1 trecho de até 250, `num_ctx=1024`, `num_predict=180`. Exige retorno real do Ollama com `ai_enabled`, `explicacao` não vazia e referências válidas. Se nenhum passar, bloqueia **sem alterar a biblioteca**.
- Caso passe, grava **somente** essas três trocas e um marcador dentro de `scripts/bi_knowledge_library.py`, mantém integralmente código fora de `interpret_for_model`, cria backup privado com hash em `.git/bi-factory-bridge-v2/backups/`, reinicia apenas API 8505 pelo inicializador local e exige saúde 8505/8506. Faz rollback se falhar; jamais mexe nos PDFs, índices, produtos, layouts ou editor. Ajuste de contexto por requisição está documentado na API Ollama.
- Testes offline `scripts/test_bi_factory_ollama_rag_repair.py` exercitam salvaguardas, preservação de personalizações, rejeição de âncoras desconhecidas, validação de síntese textual e referências. CI **[46926644297](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46926644297) SUCCESS** (Python, testes e Vite). O CI não usou PDFs reais nem o Ollama do usuário; o reparo **ainda não foi instalado no Codespaces**. Próximo gate é executar uma vez o instalador seguro do commit remoto e confirmar `RAG_OLLAMA_CORRIGIDO`; então perguntar novamente sobre CAPAG na porta 8506. Se o instalador bloquear, registrar saída e não presumir êxito.

### 2026-12-02 — Reparo RAG Ollama instalado e validado no Codespaces (perfil REDUZIDO_2)
- Evidência direta do usuário no terminal de `/workspaces/bi-factory-seppe`, branch local `teste/cadastro-filtros-20261113`: `REPARO_RAG_OLLAMA_SEGURO`, `TESTE_PERFIL=REDUZIDO_2`, `TESTE_RESULTADO=SINTESE_REAL_VALIDADA`, `RAG_OLLAMA_CORRIGIDO | PERFIL=REDUZIDO_2`, `API_8505=OK | REACT_8506=OK | MODELO_LOCAL=OK`.
- A correção foi realmente aplicada à biblioteca local `scripts/bi_knowledge_library.py`, com redução do contexto para 2 trechos de até 320 caracteres e `num_ctx=1024`, `num_predict=220`; o reparador selecionou o perfil somente após gerar explicação local com referências, e reiniciou/verificou a API 8505 sem perda de serviço. Nenhum PDF, produto, layout ou editor foi alterado pelo reparador.
- Backup local informado pelo instalador: `.git/bi-factory-bridge-v2/backups/ollama-rag-adapt-20261202T163657-971a8b4e`; **não remover**. Não contém documentos, apenas código/manifesto. O código instalado no Codespaces permanece personalizado e pode diferir do arquivo no GitHub.
- Estado confirmado: inferência RAG local funcional no teste do instalador; **pendente homologação do fluxo pelo navegador** `8506 > Conhecimento > Conversar com o conhecimento`, repetindo pergunta sobre CAPAG e verificando tipo `Resposta elaborada pela IA local` com fontes/páginas. Não afirmar que a UI já respondeu se não houver evidência da consulta final.


### 2026-12-02 — Homologação real da IA na interface 8506; lacuna de qualidade por pergunta resumida
- Captura enviada pelo usuário confirma 2 PDFs indexados, 90 páginas pesquisáveis, mensagem `Resposta elaborada pela IA local` e `Ver fontes e páginas (5)`. Pergunta: `o que é capag e seus indicadores?`. Texto gerado identifica Portaria MF 1.583/2023 e indicadores (endividamento, poupança corrente, liquidez relativa), mas contradiz o contexto dizendo que `capag` não está explicitamente definido. **Integração ponta a ponta navegador → API → Ollama → PDF está comprovada; qualidade factual e completude da resposta não estão homologadas.**
- Causa funcional específica identificada no GitHub `scripts/bi_knowledge_memory.py`: `ask_question` envia a `interpret_for_model` apenas `question=concept` (termo reduzido, normalmente `capag`) em lugar da pergunta original. O modo `REDUZIDO_2` instalado (dois trechos de 320 caracteres e `num_ctx=1024`) também restringe a cobertura, mas foi necessário para evitar HTTP500. Esses fatores podem explicar resposta incompleta; **não afirmamos causalidade exclusiva nem qualidade garantida após ajuste**.
- Preparado `scripts/bi_factory_rag_full_question_install.py`: patch AST pontual em `ask_question` passa `question=question` e `search_query=concept`; em `interpret_for_model`, a recuperação dos PDFs utiliza somente `search_query` e a IA recebe a pergunta completa. O instalador exige previamente o marcador `BI_FACTORY_OLLAMA_RAG_CTX_ADAPT_V1` para preservar perfil de contexto funcional, valida um candidato em memória com Ollama e CAPAG, modifica exclusivamente `scripts/bi_knowledge_memory.py` e `scripts/bi_knowledge_library.py`, faz backup com hashes, reinicia API 8505, confere 8505 e React 8506, rollback em falha e bloqueia sem escrita em divergência local. Não toca nos PDFs, indexação, ECharts, produtos ou layouts.
- Testes offline `scripts/test_bi_factory_rag_full_question_install.py` validam preservação de personalizações, não regressão de `REDUZIDO_2`, pergunta completa no prompt e busca focada, âncoras locais restritas e compilação. CI [46928192718](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46928192718) **SUCCESS**. Ajuste novo está **somente na branch do GitHub**; não foi instalado no Codespaces personalizado e não confirma qualidade da resposta revisada. Próximo gate: execução controlada do instalador no Codespaces e repetição da pergunta em UI.


### 2026-12-02 — Bloqueio seguro do reparo de pergunta integral; refinamento de prompt por perfis
- Execução informada pelo usuário: `RAG_PERGUNTA_INTEGRAL_INSTALADOR_SEGURO`, `TESTE_OLLAMA_PERGUNTA_INTEGRAL=EXECUTANDO`, `BLOCKED: TESTE_NAO_PRODUZIU_EXPLICACAO_REFERENCIADA; SEM_ALTERACOES`. Isto **não** significa que a IA previamente funcional quebrou; o instalador anterior falhou antes de escrever. A razão exata não pôde ser deduzida da mensagem genérica: pode ter sido falha HTTP do Ollama, JSON inválido, `explicacao` curta ou referências inadequadas.
- A hipótese técnica a investigar é saturação do orçamento do prompt do Qwen3 1.7B: perfil instalado `REDUZIDO_2` usa `num_ctx=1024` e `num_predict=220`, mas o prompt original ainda contém cabeçalhos documentais, hash e instruções longas. O teste com a pergunta completa falhou, sem discriminar o motivo.
- Atualizado `scripts/bi_factory_rag_full_question_install.py` para **testar perfis compactos** em memória antes de tocar no checkout local: `COMPACTO_2` (2 trechos, 260 caracteres, contexto 1024), `COMPACTO_2_1280` (2 trechos, 260 caracteres, contexto 1280), `MINIMO_1` (1 trecho, 300 caracteres, contexto 1024), todos com instrução curta para resposta fundamentada em JSON, preservando integralmente a pergunta do usuário, separando `search_query` e mantendo validações de evidências. Cada tentativa imprime apenas categoria sanitizada (`OLLAMA_HTTP500`, `OLLAMA_TIMEOUT`, `JSON_INVALIDO`, `REFERENCIAS_INVALIDAS`, `EXPLICACAO_VAZIA_OU_CURTA` etc.), sem texto ou conteúdo dos PDFs. Só instala após `SINTESE_VALIDA` e mantém backup, rollback, saúde API 8505/8506 e proteção a customizações locais. Se nenhum perfil passar, bloqueia sem gravação. Nenhum perfil foi executado nesta sessão no Codespaces real.
- Testes unitários `scripts/test_bi_factory_rag_full_question_install.py` incluem perfis novos, código gerado com título/página, prompt integral, busca focada, proteção a edições locais e síntese simulada. A validação CI deve estar concluída antes da execução do usuário. Não declarar qualidade semântica homologada: o sistema pode retornar respostas incompletas com apenas 1–2 passagens documentais.


### 2026-12-02 — Correção da pergunta integral implantada no Codespaces; perfil COMPACTO_2
- Evidência de execução real fornecida pelo usuário no checkout local `teste/cadastro-filtros-20261113`: `RAG_PERGUNTA_INTEGRAL_INSTALADOR_SEGURO`, `TESTE_OLLAMA_PERFIL=COMPACTO_2`, `TESTE_OLLAMA_RESULTADO=SINTESE_VALIDA`, `TESTE_OLLAMA_PERGUNTA_INTEGRAL=SINTESE_VALIDADA | PERFIL=COMPACTO_2`, `RAG_PERGUNTA_INTEGRAL_APLICADO | PERFIL=COMPACTO_2 | API_8505=OK | REACT_8506=OK`.
- Correção confirmada no Codespaces: manter a pergunta integral no prompt e o termo focal na recuperação; perfil COMPACTO_2 (até 2 trechos de 260 caracteres e num_ctx=1024), sem mudança dos PDFs, produtos, índices ou layouts pelo instalador. A validação do candidato obteve uma síntese com referências antes de gravar o código. Isso comprova geração com o perfil e inicialização da API, **não ainda a qualidade semântica da resposta final na interface**.
- Backup local informado: `.git/bi-factory-bridge-v2/backups/rag-full-question-20261202T165219-893c3035`; manter íntegro para recuperação. O perfil anterior REDUZIDO_2 permanece recuperável por seu backup anterior.
- Próximo gate: testar em `8506 > Conhecimento > Conversar com o conhecimento` a pergunta sobre CAPAG, indicadores e cálculo, verificar correção semântica e fontes/páginas; eventualmente ampliar recuperação se dois trechos se mostrarem insuficientes, sempre testando os recursos de Ollama e sem alterar dados.


### 2026-12-02 — UX de conversa com prompt após resposta e otimizações conservadoras de latência
- Usuário enviou captura da tela Conhecimento com pergunta sobre CAPAG seguida de pergunta sobre indicador de endividamento; ambas retornam síntese com cinco fontes, mas há necessidade de voltar ao topo para editar prompt. Relatou demora significativa a cada nova resposta. A biblioteca indexada tem 2 PDFs / 90 páginas; consultas são alimentadas pelo índice local, não buscam na internet durante o chat.
- Código atual de `KnowledgeChat.jsx` renderizava o formulário **antes** do histórico e usa jobs com polling a cada dois segundos. `bi_knowledge_async.py` tem executor `max_workers=1` e uma geração Ollama completa por pergunta nova. Tempo percebido depende sobretudo da CPU/LLM; indexação de PDFs não é refeita a cada consulta.
- Atualizado na branch remota `web/bi_factory/src/KnowledgeChat.jsx`: um único campo de pergunta **após o histórico**, permanece visível na parte inferior da conversa, rolagem para última resposta e foco no campo após término; cache em memória de até 20 respostas para **perguntas textualmente iguais na mesma conversa/projeto/revisão** (não é índice persistente nem treinamento); duração da consulta exibida junto a resposta. Ao trocar projeto/revisão os dados em cache/histórico são descartados.
- CSS isolado `web/bi_factory/src/knowledge-workspace.css` atualizado para nova ordem e indicação discreta de duração. Na biblioteca remota `bi_knowledge_library.py` configurado `keep_alive:10m` para o Ollama, conforme documentação oficial; deve reduzir tempo de recarga do modelo após intervalos, mas pode manter uso de RAM por mais tempo. **Não acelera necessariamente perguntas novas já com modelo aquecido; não alterar `num_predict` nem `num_ctx` do perfil COMPACTO_2 sem novos testes.**
- Criado `scripts/bi_factory_knowledge_followup_install.py`: aceita somente branch local `teste/cadastro-filtros-20261113`, recupera versões base pelos blobs Git originais e traz as novas da ref `refs/bi-factory-bridge-v2/knowledge-ux`, faz merge 3-vias **em memória** da UI e bloqueia conflitos. Valida sintaxe JSX via esbuild e CSS via postcss **antes** de gravar. Edita apenas `interpret_for_model` para incluir `keep_alive`, exigindo marcador COMPACTO_2 existente; preserva fontes, PDFs, layouts, produtos e o restante da biblioteca, backups SHA privados, reinício somente da API 8505 e rollback em falhas. Não promove branch nem executa reset/merge de checkout.
- Testes `scripts/test_bi_factory_knowledge_followup_install.py` conferem 3-way merge, conflito, idempotência e perfil; CI [46932881643](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/46932881643) **SUCCESS**, incluindo build React/Vite. Estado: **código remoto/testes prontos, mas NÃO aplicado ainda ao Codespaces local**. Próximo gate é execução única do instalador e homologação em navegador; usar tempos exibidos para medir melhoria.


### 2026-12-03 — Falha real após 102,8 s: pergunta CAPAG voltou como trecho sem síntese
- Evidência visual enviada pelo usuário em 2026-12-03: tela Conhecimento da porta 8506 exibiu pergunta `O que é CAPAG e como ela é calculada?`, resultado `Trechos dos PDFs — IA não produziu síntese`, cinco fontes, `Tempo de processamento: 102.8 s`, primeira passagem da Portaria Normativa MF 1.583/2023. Os 2 PDFs e 90 páginas continuaram indexados. **A geração da resposta não funcionou nessa pergunta.**
- O perfil COMPACTO_2 anteriormente instalado usa `num_predict=220`, `num_ctx=1024` e `urlopen(...,timeout=100)`. Aproximadamente 102,8 s na interface coincide com a espera de 100 s mais o polling da API de 2 s, indicando *provável* timeout de geração. Não há leitura do log Ollama nem prova definitiva de que esse foi o único motivo.
- Outra falha verificada no React de Conhecimento: `KnowledgeChat.jsx` adicionava TODAS as respostas ao cache da conversa, inclusive `answer_type=excerpt`. Isso podia servir novamente um trecho antigo sem tentar a IA. Corrigido no GitHub para cache **somente** de respostas `ai_local` e `approved_concept`; `Nova conversa` também limpa o cache.
- Preparado `scripts/bi_factory_knowledge_fast_timeout_install.py` para checkout local `teste/cadastro-filtros-20261113`: aplica patch exclusivamente dentro de `interpret_for_model` (prompt mais curto, até 35 palavras JSON + fontes, `num_predict=96`, timeout HTTP 42 s, preserva `num_ctx=1024`, `think=False` e `keep_alive=10m`), mensagem de falha controlada dentro de `ask_question`, UI avisa a categoria sem revelar logs ou conteúdo sensível e impede cache de trechos. **Não reindexa PDFs, não troca modelo, não altera as fontes, índices, produtos, editor, ECharts, nem o restante do checkout.**
- Resguardos: marcadores do perfil COMPACTO_2 obrigatórios, âncoras AST estritas, sintaxe Python + JSX previamente verificada, backup com hashes em `.git/bi-factory-bridge-v2/backups/`, API 8505/React 8506 verificadas após reinício e rollback em falha. Testes sintéticos de evolução desde REDUZIDO_2 até COMPACTO_2/keep-alive e novos patches, mais build Vite: CI [47125234916](https://github.com/edineilemes-source/bi-factory-seppe/actions/runs/47125234916) **SUCCESS**.
- **O reparo de 2026-12-03 está somente no GitHub e não foi aplicado ao Codespaces real.** A redução para 42 s evita aguardar ~100 s na chamada normal, mas não comprova que o Qwen3 1.7B conseguirá gerar uma resposta suficientemente rápida/correta nesse hardware. O timeout aplica-se à chamada do Ollama, não ao tempo total se houver fila. Próximo passo: execução única protegida, medir tempo e verificar qualidade. Se continuar falhando, não subir novamente o timeout; avaliar hardware/modelo mais rápido ou separar modo documental imediato e modo interpretativo.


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
