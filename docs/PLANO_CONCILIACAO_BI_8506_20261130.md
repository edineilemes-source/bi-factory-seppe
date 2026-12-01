# BI Factory SEPPE — Plano de conciliação protegida da aplicação 8506

**Data:** 30/11/2026  
**Fonte:** Issue [#38](https://github.com/edineilemes-source/bi-factory-seppe/issues/38), executada pelo agente V2 no Codespaces  
**Local:** branch `teste/cadastro-filtros-20261113` (alterações locais não substituídas)  
**Remoto auditado:** `19b1d53be00e741e155c6aa6b075185922ef95ab`, branch `feat/ponte-fonte-unica-codespaces-bi-20261130`  
**Ancestral comum:** `751e292d4b06f41d79a3e7a1fc18b82e34c0ebcc`

## Resultado observado

- 24 arquivos de código auditados: 12 iguais, 2 novos remotos e 10 divergências bilaterais.
- `git merge-file --diff3 -p` em cópias temporárias: **0 mesclas textualmente limpas, 10 conflitos manuais, 0 bloqueios**.
- Nenhuma alteração foi aplicada a API 8505, React 8506, produtos, pastas, gráficos, layouts, PDFs ou storage.
- **Não usar** merge automático com estratégia `ours`/`theirs`, substituição integral de arquivo, `git reset`, `git checkout` nem scripts que reescrevam o checkout antes de reconciliação.

## Dependências dos arquivos novos

| Arquivo remoto novo | Dependência para funcionar | Estado |
|---|---|---|
| `scripts/bi_business_semantics.py` | Importado por `scripts/bi_knowledge_memory.py` | Novo sem colisão, mas ainda não integrado funcionalmente |
| `web/bi_factory/src/FiscalSourcePicker.jsx` | Importado por `web/bi_factory/src/main.jsx` | Novo sem colisão, mas ainda não integrado funcionalmente |

Arquivos novos, por si só, **não comprovam** que o recurso está ativo na aplicação real. O seletor fiscal também depende do endpoint `/api/fiscal-catalog` efetivamente exposto no backend local.

## Etapas para reconciliação

### 1. Backend Conhecimento, modelagem e memória

Arquivos conflitantes: `scripts/bi_knowledge_library.py`, `scripts/bi_knowledge_memory.py`, `scripts/serve_bi_factory_api.py`. Preservar customizações existentes no servidor, contratos de API, a lixeira de PDFs, indexação, dados e projetos. Trazer apenas funções que acrescentam semântica fiscal com fontes; não presumir que Ollama já esteja instalado. Incluir `bi_business_semantics.py` somente quando sua integração com a memória e API for testada.

**Gate técnico:** testes unitários e de contratos existentes; checar `GET /api/overview`, rotas da biblioteca/Knowledge Memory; prova de que PDFs e registros anteriores não foram alterados; não emitir definição IA sem modelo configurado; não aprovar automaticamente conceitos ou fórmulas.

### 2. Interface Conhecimento e Modelagem

Arquivos conflitantes: `KnowledgeLibrary.jsx`, `KnowledgeQuestions.jsx`, `KnowledgeStart.jsx`, `ModelKnowledgeContext.jsx`, `DataWorkspace.jsx`. Preservar interface/filtros existentes, componentes carregados e vínculos da Modelagem. Incorporar memória semântica como capacidade adicional, com tratamento de falhas e rascunhos com referências documentais.

**Gate técnico:** build React, testes de fluxos de consulta e evidência documental, garantias de que não há alteração nas telas personalizadas, e comportamento correto quando o modelo não responde.

### 3. Página principal e seletor de fonte fiscal

Arquivos conflitantes: `main.jsx` e `style.css`. Novo componente: `FiscalSourcePicker.jsx`. É o grupo mais sensível para catálogo de produtos, pastas e Editor Visual 8507/ECharts. Não substituir a tela principal pelo commit remoto. Adicionar o seletor fiscal em ponto de integração compatível com os componentes existentes e verificar endpoint `/api/fiscal-catalog`.

**Gate técnico:** criar/visualizar/editar/excluir produto, abrir editor visual 8507, preservar pastas, salvar layout e filtros, não introduzir 404 nas rotas existentes, preservar responsividade.

### 4. Homologação isolada antes da porta 8506

- Montar **candidato de integração em cópia isolada** com dados artificiais (não apenas o preview da árvore remota).
- Executar Python tests e React build no candidato, checks de endpoints sintéticos e testes de regressão do editor/produtos.
- Conferir mudanças de API e componentes com os arquivos locais através de inspeção autorizada, sem publicar código local ou dados privados em Issues públicas.
- Só depois de candidata aprovada, criar backup dos arquivos a modificar e plano de rollback; substituir de modo pontual e verificado, sem merge de branch inteiro.
- Após promoção controlada, comprovar HTTP 8505/8506 e fluxos funcionais na aplicação real; observar que HTTP 200 sozinho não valida features.

## Pendência fundamental

A Ponte V2 atual tem permissão apenas para diagnóstico, validação remota, preview sintético e auditoria de divergências. **Não possui uma operação autorizada de reconciliação com escrita.** Para concluir os 10 conflitos será preciso implementar e revisar uma ação restrita de integração, com autorização explícita e testes/rollback, ou acessar os arquivos locais por um fluxo seguro. Não tratar a simples atualização do bootstrap como implantação de recursos do Conhecimento.

## Evidências

- [Issue #35 — comparação de três vias inicial](https://github.com/edineilemes-source/bi-factory-seppe/issues/35)
- [Issue #38 — simulação real: 0 automáticas, 10 manuais](https://github.com/edineilemes-source/bi-factory-seppe/issues/38)
- [Issue #37 — validação full anterior](https://github.com/edineilemes-source/bi-factory-seppe/issues/37)
