# BI Factory SEPPE — instruções da versão canônica

- Fonte definitiva: `main`, somente após confirmação do SHA consolidado. Consultar `docs/CONSOLIDACAO_MANIFESTO.json`, `docs/ESTADO_ATUAL.md` e `docs/DIARIO_TECNICO.md` antes de mudar código. O histórico anterior permanece em Git e na documentação; não seguir receitas de instalação fragmentadas.
- Desenvolver mudanças futuras em branches temporárias e integrar à main após regressão e homologação. Não criar dependência de outras branches para instalar a aplicação.
- Código de execução: `web/bi_factory`, `scripts`, `core`, `app`, `prototypes/editor-visual`. O nome histórico de diretório não implica que o editor oficial seja descartável.
- Inicializador portátil: `scripts/start_bi_factory.sh`, API 8505/UI 8506 por padrão. Homologação em checkout independente: API 8509/UI 8510, dados isolados. BI Factory reservado à faixa 8505–8510; não consultar, iniciar ou encerrar serviços de outros projetos nas portas 8512–8516. O nome legado update_preview_8516.py é mantido apenas para compatibilidade.
- Nunca presumir acesso ao terminal do Codespaces. Se só houver conector GitHub, pedir exclusivamente a execução indispensável. Não declarar porta aberta, instalação ou merge sem evidência.
- Preservar dados, documentos, produtos e layouts; nunca publicar storage, credenciais, bancos ou dados pessoais no repositório público. Não usar force push, reset destrutivo ou apagar branches históricas sem autorização específica. Antes de commit/push/merge, informar riscos.
- Somente dependências Open Source com licença identificada; preservar ECharts e a interface funcional. Não substituir motor validado sem regressão.
- IA local Qwen3 4B, V6/V7 e propostas de modelagem sujeitas a revisão. Não publicar automaticamente medidas, vínculos, cardinalidade ou fórmulas. Não confundir testes sintéticos, resposta real, validação de citações e homologação de navegador. Não transmitir documentos a serviços externos sem autorização.
- Manter regressões permanentes e CI único. Ensaios de benchmark, instaladores pontuais e versões superadas não são requisitos para executar main; guardar no histórico.
- Atualizar `docs/ESTADO_ATUAL.md` e `docs/DIARIO_TECNICO.md` com SHA, resultado real, limitações e próxima ação de cada entrega.
