# BI Factory SEPPE — Protocolo de Fonte Única GitHub ↔ Codespaces (V2)

**Data:** 30/11/2026  
**Repositório:** edineilemes-source/bi-factory-seppe  
**Branch da ponte:** feat/ponte-fonte-unica-codespaces-bi-20261130  
**Estado:** IMPLEMENTADO NO GITHUB, NÃO INSTALADO/ATIVADO NO CODESPACES nesta entrega.

## Objetivo
Eliminar o ciclo repetido "ChatGPT gera comando → usuário copia/cola → terminal executa → usuário copia saída → ChatGPT interpreta". O ChatGPT usa o conector GitHub para ler código, publicar alterações em branch aprovada e registrar Issue de operação; o agente do Codespaces lê Issues assinadas pelo dono, executa somente ações fechadas e devolve resultado na Issue.

## Fontes de verdade e prioridades
1. GitHub remoto: código e testes versionados, SHA dos commits, relatórios, especificações.
2. Codespaces: ambiente real, arquivos locais e dados de projetos; **não** presumir que corresponde ao GitHub. Preservar branch local `teste/cadastro-filtros-20261113`, alterações não enviadas, telas personalizadas e storage.
3. As bases `storage/information_products`, `storage/reports`, PDFs, gráficos, metadados, projetos e banco não são configuradas para serem copiadas automaticamente para snapshots.
4. Scripts antigos `bi_factory_github_agent.py` e `bi_factory_patch_agent.py` continuam inalterados. V2 não utiliza o aplicador restrito ao arquivo `main.jsx`.

## Operações permitidas pelo agente V2
- Issue **[BI-BRIDGE] DIAGNOSTICO**: sem body obrigatório; lê branch local, existência de alterações e HTTP das portas 8505 e 8506. Não lista segredos, não grava.
- Issue **[BI-BRIDGE] VALIDAR**: body JSON restrito, exemplo:
  ```json
  {"branch":"feat/conhecimento-busca-multifontes-simples-20261125","commit":"<SHA COMPLETO DE 40 CARACTERES>","profile":"knowledge"}
  ```
  Consulta a branch remota; verifica que o commit pertence a ela; cria um `git archive` em diretório temporário isolado e roda perfil fixo:
  - `basic`: verificação de sintaxe dos dois módulos Python básicos;
  - `knowledge`: basic + testes offline de pesquisas federadas e memória;
  - `ui`: basic + npm ci (sem lifecycle scripts) + build Vite;
  - `full`: todos.
- Issue **[BI-BRIDGE] ABRIR**: usa inicializador atual da aplicação 8505/8506, sem matar serviços saudáveis. Não instala automaticamente código da branch testada no checkout.

Autorização: autor da Issue deve ser `edineilemes-source`; somente títulos e perfis fixos; nenhum comando shell fornecido via Issue; somente branches de trabalho `feat/*`, `fix/*`, `homolog/*`, `test/*` ou `codespace-working`. `main` é excluída. Não executar migrações, imports, alterações de storage, instalação de IA, chamada paga, push ou deploy pela ponte.

## Bootstrap único, quando o usuário desejar ativar
O conector GitHub não tem terminal interativo no Codespaces. O agente V1 atual não possui ação autorizada para instalar a V2. **Assim, a ativação inicial exige uma única execução no terminal do Codespaces**:

```bash
cd /workspaces/bi-factory-seppe && \
git fetch origin feat/ponte-fonte-unica-codespaces-bi-20261130 && \
git show FETCH_HEAD:scripts/bi_factory_bridge_bootstrap.py | python3 -
```

O bootstrap:
- exige `gh` instalado/autenticado e confirma que `FETCH_HEAD` corresponde à branch aprovada;
- instala `agent.py` na pasta `.git/bi-factory-bridge-v2/` (não altera arquivos rastreados);
- registra um hook delimitado em `~/.bashrc` para recuperar o agente ao abrir terminal;
- solicita inicialização independente via `setsid`; apenas uma instância continua ativa devido ao `flock` de `.git`;
- não altera `main.jsx`, `serve_bi_factory_api.py`, componentes personalizados, dados ou devcontainer.

**Limitação:** inicialização no bootstrap não demonstra saúde do agente; comprovar por Issue de diagnóstico e comentário correspondente. A recuperação via `~/.bashrc` ocorre ao abrir terminal, não acorda Codespace desligado; reinício autônomo após rebuild completo de devcontainer ainda não está homologado.

## Ciclo de trabalho futuro
1. Usuário descreve a alteração no chat.
2. ChatGPT verifica código/relatórios GitHub e cria alteração em branch segura, preservando arquivos locais desconhecidos.
3. GitHub Actions executa testes independentes (quando configurados).
4. ChatGPT cria Issue [BI-BRIDGE] VALIDAR com SHA completo; agente executa snapshot e registra SUCCESS/BLOCKED.
5. ChatGPT lê a Issue e corrige novo SHA se necessário, sem pedir Ctrl+C/Ctrl+V de logs.
6. A abertura da aplicação no checkout local é independente da validação do SHA remoto. **Não chamar de homologado visualmente** até que a versão efetiva do BI seja conferida no navegador com dados e layouts reais.
7. Alterações conflitantes com o checkout local precisam de integração revisada e backup; nunca fazer `git reset`, `checkout`, `merge` ou aplicar patch automaticamente.

## Gate ainda pendente para paridade completa com UpPulse
- Confirmar conexão real por Issue após bootstrap.
- Implantar `PREVIEW` de SHA remoto em porta isolada com armazenamento sintético, sem apontar proxies ou escritas para API 8505 real. Somente depois homologar o editor e a biblioteca com navegador.
- Resolver as customizações locais com processo de reconciliação que não apague trabalho anterior.
- Validar reativação após pausa e reconstrução de devcontainer; não presumir que hook do terminal seja autostart completo.
- Tornar o perfil de validação configurável por **tipos fixos de missão**, não por comandos arbitrários.

## Evidências e status
Testes offline de allowlist: `scripts/test_bi_factory_snapshot_agent.py`. Workflow: `.github/workflows/bi-bridge-v2.yml`. Registros de operação: comentários das Issues [BI-BRIDGE]. Erros/saídas extensas permanecem locais em `/tmp/bi-factory-bridge-v2` e **não são publicados em Issue pública**. Não interpretar `SUCCESS` de basic como homologação do sistema.

**Status de entrega:** código de infraestrutura versionado; não houve alteração no Codespaces nem no banco, nem deploy. Ativação e testes reais pendentes.


## Atualização: PREVIEW isolado (30/11/2026)
- A Ponte V2 foi comprovada em Issues #28–#31 (diagnóstico, validação básica, Knowledge e UI).
- Nova ação [BI-BRIDGE] PREVIEW aceita somente JSON com branch, commit SHA completo e profile ui. Não recebe shell arbitrário, patch, migração ou deploy.
- A ação verifica o SHA na branch remota, cria snapshot Git Archive separado na pasta .git/bi-factory-bridge-v2/previews, instala dependências com npm ci --ignore-scripts, compila Vite e abre servidor temporário em 8520.
- O servidor atende HTML e arquivos estáticos do build com faixa visível PREVIEW ISOLADO. Toda API GET de exemplo devolve SOMENTE dados sintéticos; operações de POST, PUT, PATCH e DELETE são bloqueadas com HTTP 403. Rotas inexistentes devolvem 404. Nenhum proxy consulta o backend real 8505 nem o storage.
- A porta 8520 deve ficar Private em Codespaces. A instância expira em 30 minutos e elimina seu snapshot isolado. Se a porta estiver ocupada, bloqueia sem derrubar processos de outros serviços.
- A ação PREVIEW exige atualizar a cópia instalada do agente na pasta .git. O bootstrap novo instala também preview_server.py e reinicia exclusivamente o processo identificado da Ponte V2, preservando checkout, dados, API 8505 e React 8506.
- Comando único de atualização do bootstrap após baixar a branch: cd /workspaces/bi-factory-seppe && git fetch origin feat/ponte-fonte-unica-codespaces-bi-20261130 && git show FETCH_HEAD:scripts/bi_factory_bridge_bootstrap.py | python3 -
- Após atualizar, a Issue PREVIEW pendente será atendida pelo agente. A confirmação PREVIEW_READY no comentário é necessária antes de declarar o preview operacional. O URL externo da porta deve ser obtido pelo painel Ports, não inventado.
- Limite do recurso: o preview mostra o frontend com dados artificiais; não valida regras de negócio dos PDFs reais nem persistência operacional.

## Conciliação de código antes de promover à porta 8506
- Issue [BI-BRIDGE] CONCILIAR aceita JSON exato com branch remota, commit SHA 40 e profile full, autor autorizado.
- Verifica o SHA e branch local teste/cadastro-filtros-20261113; obtém ancestral comum via git merge-base HEAD SHA e faz snapshots temporários de ancestral e código remoto.
- Compara SHA-256 somente dos arquivos de código selecionados: web/bi_factory/src, public, Vite/npm e scripts essenciais da API/Conhecimento. Não acessa dados, PDFs ou segredos.
- Categorias: IGUAL, REMOTO_NOVO, REMOTO_APENAS, LOCAL_APENAS, LOCAL_NOVO, CONFLITO_DUAS_PONTAS, CONFLITO_NOVOS, CONFLITO_REMOCAO, REMOTO_REMOVEU, BLOCK_SYMLINK.
- Publica resumo de contagens e nomes curtos de arquivos de código na Issue, nunca textos/diffs. Diretórios simbólicos fora da raiz são bloqueados.
- É somente auditoria: não executa promoção, merge, patch nem alterações no checkout real. Conflitos/remoções não são tratados automaticamente.
- Cópia residente instalada antes deste recurso precisa ser atualizada uma vez com o bootstrap de Ponte V2 já conhecido; então a Issue CONCILIAR pendente será processada.
- Somente após evidência de conflitos e mudanças seguras pode ser preparada integração pontual em 8506, com backup e rollback, sem equiparar preview sintético à produção.

## Segunda passagem de CONCILIAR: simulação de merge textual
- Issue #35 comprovou 10 arquivos divergentes de 24, 2 novos no remoto e 12 iguais. Nenhum arquivo original foi alterado.
- Uma nova versão de reconcile.py classifica se git merge-file -p --diff3 conseguiria mesclar cada conflito de código sem sobreposição ou se precisaria de integração manual. Usa três cópias temporárias, não escreve no checkout, não envia o texto mesclado à Issue e não analisa storage ou segredos.
- A mensagem apresenta SIMULACAO_MERGE_3VIAS, MESCLA_TEXTUAL_LIMPA_REQUER_TESTES, MESCLA_MANUAL_NECESSARIA e MESCLA_BLOQUEADA. Mesmo resultado limpo não significa que a aplicação está homologada: faltam testes e tratamento de execução.
- Repetir bootstrap da Ponte V2 apenas para substituir a cópia de código do agente e do reconciler dentro de .git/bi-factory-bridge-v2; então emitir nova Issue CONCILIAR (profile=full). Não reiniciar API 8505/React 8506.

## Próximo gate: candidato sobre o código local de verdade
- `CANDIDATO`: action allowlist de Issues `[BI-BRIDGE] CANDIDATO`, JSON estrito branch/commit/profile=ui. Verifica SHA e branch local conhecida.
- Diferentemente do PREVIEW remoto, lê apenas arquivos de código permitidos sob scripts e web/bi_factory, inclusive arquivos personalizados não rastreados, sem arquivos ocultos, variáveis `.env`, dependências node_modules, storage, PDFs ou dumps. Todos os arquivos permanecem no checkout; cópias vão ao espaço temporário `.git/bi-factory-bridge-v2/previews/issue-*/snapshot`.
- Adiciona na cópia apenas `scripts/bi_business_semantics.py` e `web/bi_factory/src/FiscalSourcePicker.jsx` vindos do SHA remoto. Se um deles já existir localmente, preserva o original. Não mescla nem aplica mudanças nos dez arquivos divergentes.
- Valida sintaxe das entradas Python, instala módulos JS na cópia via npm ci --ignore-scripts e compila com Vite. Limita o tamanho de arquivos; limpa variáveis de ambiente durante npm/build. Guarda logs somente no diretório local temporário da ponte, sem publicar código das personalizações nas Issues.
- Se compilar, abre preview privado em porta 8521, com dados artificiais, HTTP 403 para todas as escritas, CSP `connect-src 'self'`, sem acesso à API real 8505; dura até 30 minutos e remove snapshot ao encerrar.
- Publica relatório resumido: CANDIDATO_READY, testes, números de módulos e indicadores se os novos módulos já estão importados na tela principal/memória, sem trechos do código. Não representa aplicação funcional de um conflito, nem homologação com dados reais.
- A cópia residente do agente precisa receber a extensão pelo bootstrap V2 já utilizado anteriormente para reconhecer CANDIDATO. A Issue pode ser criada antes e será executada após o upgrade.
- Se o candidato local não compilar, a Issue será BLOCKED; preservar o log local para tratar sem sobrescrever a aplicação.

## Bootstrap resistente a fetch concorrente — atualização 01/12/2026
**Evitar `git show FETCH_HEAD:...` na inicialização da Ponte**: `FETCH_HEAD` é estado global mutável do repositório e outro processo Git pode sobrescrevê-lo entre operações, produzindo `BLOCKED` sem representar corrupção do checkout.
O instalador agora busca a branch canônica usando ref Git independente `refs/bi-factory-bridge-v2/bootstrap`, valida a origem oficial e o SHA. Usar também referência independente para obter o script instalado, sem alterar branch de trabalho:
```bash
cd /workspaces/bi-factory-seppe && \
git fetch --no-tags origin \
  +refs/heads/feat/ponte-fonte-unica-codespaces-bi-20261130:refs/bi-factory-bridge-v2/installer && \
git show refs/bi-factory-bridge-v2/installer:scripts/bi_factory_bridge_bootstrap.py | python3 -
```
A operação atualiza somente refs auxiliares em `.git` e arquivos do agente em `.git/bi-factory-bridge-v2`; nenhuma operação `checkout`, `merge`, `reset`, patch de componentes ou alteração de storage/portas principais. `BI_BRIDGE_V2_BOOTSTRAP_OK` confirma instalação, não garante que Issue #40 já tenha processado ou que preview 8521 esteja visível.

## INTEGRAR: consolidação protegida na versão local
- Ação fixa `[BI-BRIDGE] INTEGRAR`, profile `full`, SHA remoto em branch `feat/ponte-fonte-unica-codespaces-bi-20261130`, proprietário único. É a única operação nova com escrita controlada no checkout; não admite comandos arbitrários.
- Operação de integração em `scripts/bi_factory_integrate_unified.py`: copia até 85 MB de arquivos selecionados para candidato isolado, sem storage, `.env`, PDFs ou node_modules. Copia três adições novas: `bi_business_semantics.py`, `FiscalSourcePicker.jsx`, `bi_factory_fiscal_catalog.py`. Ajusta apenas `serve_bi_factory_api.py`, `bi_knowledge_memory.py`, `main.jsx`, `style.css` a partir de âncoras verificadas; preserva resto dos arquivos sem merge.
- Testa AST Python, npm ci/Vite build no candidato. Verifica processo API 8505 por PID/cwd/args, endpoints existentes 8505/8506/editor8507. Em caso de conflito de âncora, erro de teste, PID ambíguo ou porta sem saúde, bloqueia sem aplicar nada.
- Backups de bytes originais/sha256 em `.git/bi-factory-bridge-v2/backups/issue-N` com manifest JSON; verifica hashes antes da troca atômica, altera somente sete caminhos permitidos. Reinicia APENAS a API 8505 identificada e checa `/api/fiscal-catalog` e serviços antigos. React Vite 8506 acompanha alterações no checkout, sem reiniciar processo à força.
- Em falha após promoção restaura arquivos originais e tenta restaurar API anterior. Issue registra resultado sem código-fonte local, segredo ou dados. Backup retido para inspeção; não exclui arquivos não rastreados, PDFs ou produtos.
- **Escopo:** conecta as funções pontuais novas (seletor fiscal, catálogo, memória semântica), mas não impõe o conteúdo remoto de todos os dez arquivos divergentes. O conjunto de personalizações locais segue sendo a única aplicação em execução. Verificações HTTP e build não substituem conferência visual pelo usuário.
- Instalar versão de agente via bootstrap restrito (ref Git dedicada, não FETCH_HEAD) antes de permitir execução real da Issue. Não criar Issue se CI estiver com testes falhando.

## Aplicação integrada real confirmada — Issue #48 (01/12/2026)
- O agente residente aplicou de verdade o integrador na branch personalizada local, com retorno `INTEGRACAO_APLICADA | arquivos=7` e backup `.git/bi-factory-bridge-v2/backups/issue-48`.
- Existe UMA aplicação operacional alvo: React na porta 8506, API na porta 8505 e Editor Visual 8507 integrado na visualização. As portas 8520/8521 foram ferramentas temporárias de preview sintético e não devem ser promovidas.
- Evitar qualquer merge amplo da branch remota sobre o checkout com alterações locais (10 conflitos). Os recursos integrados são apenas as ligações aprovadas e testadas, e os módulos locais não conflitantes seguem preservados.
- Próxima ação de sustentabilidade é construir mecanismo seguro para versionar a versão operacional única do checkout local no GitHub sem incluir PDFs, storage, secrets nem ignorados; planejar isoladamente para evitar expor conteúdos privados. Não afirmar que isso já ocorreu.
- Homologação visual: verificar criar, visualizar, editar e apagar produtos; pastas; editor visual 8507 e ECharts, filtros; Conhecimento/memória; catálogo fiscal em cadastro. Em caso de falha, não executar `git reset` e preservar backup issue-48.

## Atualização pontual da UI Conhecimento V2 — 01/12/2026
Uso do instalador específico (não fazer merge da branch remota sobre o checkout com 10 divergências):
```bash
cd /workspaces/bi-factory-seppe && \
git fetch --no-tags origin \
  +refs/heads/feat/ponte-fonte-unica-codespaces-bi-20261130:refs/bi-factory-bridge-v2/knowledge-ui && \
git show refs/bi-factory-bridge-v2/knowledge-ui:scripts/bi_factory_knowledge_ui_install.py | python3 -
```
Resultado `CONHECIMENTO_V2_APLICADO` significa 5 novos componentes + mudança mínima em `main.jsx` com compilação do snapshot e rotas HTTP testadas, com backup em `.git/bi-factory-bridge-v2/backups/knowledge-ui-*`. `BLOCKED` significa sem promoção ou rollback no checkout original. Não manipular arquivos de storage, PDFs, pastas, produtos e layouts. Não substitui Conhecimento antigo; ele continua disponível no checkout como cópia de segurança funcional.
A interpretação da IA local depende de modelo Ollama já configurado. A interface é pronta para perguntas, mas sem modelo só recupera trechos; fonte, página e validação humana continuam obrigatórias.
