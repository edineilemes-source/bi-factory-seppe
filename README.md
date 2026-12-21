# BI Factory SEPPE

Aplicação integrada para construir produtos de informação, desde o conhecimento do domínio até a análise de dados, modelagem e editor visual. A branch `main` é a referência canônica da versão distribuível após a consolidação.

## Aplicação

| Área | Implementação |
|---|---|
| Projetos e conhecimento | `web/bi_factory`, `scripts/bi_factory_projects.py`, repositório interno de documentos e imagens, biblioteca, memória e compiladores `bi_knowledge_*` |
| Inteligência local | Ollama Qwen3 4B, diálogo e memória persistente, V6/V7 para propostas de entidades, atributos, medidas e vínculos |
| Entrada de dados | `core/ingestion`, `core/profiling`, `bi_data_intake`, `bi_structural_intake` |
| Modelagem | `core/semantic`, `core/grain`, `core/dimensional`, `core/star`, `core/ddl`, `core/etl`, `bi_structural_model`, `bi_domain_*`, executor tabular determinístico |
| Produtos e gráficos | Catálogo, fichas, layouts, ECharts e Editor Visual oficial integrado em `prototypes/editor-visual/official-8507` |
| Cubo genérico | `core/cube` + `scripts/bi_cube_api.py`: qualquer tabela vira cubo aprovado (dimensões, hierarquias, medidas) usado pelo Editor Visual; ver `docs/CUBO_GENERICO.md` |
| Persistência | SQLite e arquivos locais; PostgreSQL para as integrações explicitamente configuradas |

A IA apresenta **candidatos para revisão**, não aprova fórmulas ou modelos automaticamente. A extração V6/V7 tem limitações de qualidade; o executor tabular é um motor separado cuja ligação automática com a IA não está homologada. A primeira inferência real do Qwen3 4B no Codespaces de 2 CPUs levou 156,89 s. Não confundir recuperação documental rápida com interpretação.

## Instalação em Linux ou Codespaces

Requisitos: Python 3.12, Node.js 22, npm, curl e Ollama local (para IA). Recomenda-se hardware com memória e CPU adequadas para o modelo. Não são necessários outros branches nem a cópia de instaladores antigos.

```bash
git clone https://github.com/edineilemes-source/bi-factory-seppe.git
cd bi-factory-seppe
git switch main
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-knowledge.txt -r requirements-backup.txt
npm ci --prefix web/bi_factory
```

Instale o Ollama pela distribuição oficial do seu sistema e, com o serviço local ativo, obtenha o modelo: `ollama pull qwen3:4b`. A API da IA utiliza exclusivamente loopback na porta 11434. Sem o modelo, a consulta documental continua disponível.

```bash
bash scripts/start_bi_factory.sh
```

Abra a interface na porta **8506** (API 8505). Para uma segunda instalação em uma pasta separada, utilize `BI_FACTORY_API_PORT=8509 BI_FACTORY_UI_PORT=8510 bash scripts/start_bi_factory.sh`. A segunda instalação não deve compartilhar o diretório de dados com a primeira. As portas 8512–8516 pertencem a outro projeto neste Codespaces. O atualizador de homologação `scripts/update_preview_8516.py` mantém o nome histórico por compatibilidade, mas usa exclusivamente 8509/8510.

## Conhecimento interno

A área Conhecimento começa com seleção de arquivos próprios: PDF, DOCX, TXT, CSV, JSON, XML, XLSX, PNG, JPEG e WEBP (10 arquivos por lote, 100 MiB por arquivo via envio binário; validações específicas de formato e limites de leitura continuam aplicáveis). Guarde legislação, regras, documentação e diagramas. As planilhas extensas seguem pela Entrada de dados. A aquisição rápida usa o índice textual; selecione interpretação local para aprofundar com IA. Vincule as fontes ao domínio antes da modelagem.

OCR local e interpretação visual são opcionais e distintos. Em Debian bookworm ou Ubuntu, prepare os recursos com:

```bash
bash scripts/prepare_local_vision.sh --vision
```

O Tesseract usa português/inglês; o Poppler renderiza até seis páginas de PDF sem texto por leitura. O modelo visual `qwen2.5vl:3b` (Apache-2.0, cerca de 3,2 GB) é baixado explicitamente e usado via Ollama local. Na Biblioteca, selecione a imagem, interprete e revise a proposta. As interpretações visuais revisadas aparecem separadamente na modelagem do domínio vinculado. Não são relações ou cardinalidades comprovadas automaticamente. A validação da inferência real depende de hardware e do modelo local instalado.

## Dados, segurança e transporte

O Git contém código, dependências declaradas, documentação e regressões sintéticas, não PDFs, credenciais, bases ou produtos de produção. Transfira os dados separadamente, usando backup consistente e autorizado; não envie bases ao repositório público. As pastas de armazenamento de uma instalação nova são independentes. Restrinja o acesso às portas (uso interno; não exponha o servidor de desenvolvimento diretamente à internet sem controles de autenticação e acesso).

## Validação e manutenção

O manifesto `docs/CONSOLIDACAO_MANIFESTO.json` é produzido quando o código operacional do Codespaces é capturado, testado e promovido à main. O histórico técnico está em `docs/ESTADO_ATUAL.md` e `docs/DIARIO_TECNICO.md`. Os ensaios de comparação e versões descartadas permanecem no histórico Git, não como requisitos de execução. Preserve testes de regressão para evitar perder funcionalidades já aprovadas.

```bash
python -m pytest -q tests --ignore=tests/e2e -m "not slow and not postgres_integration"
python scripts/test_knowledge_memory.py
python scripts/test_intelligence_application.py
npm run build --prefix web/bi_factory
```

Os testes offline, a verificação HTTP, a homologação de navegador e a inferência real são evidências distintas. A aprovação de testes sintéticos não equivale à aprovação semântica da IA ou à validação completa de produtos reais.
