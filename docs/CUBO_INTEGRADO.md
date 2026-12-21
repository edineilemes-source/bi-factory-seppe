# Cubo integrado (juntar assuntos) — genérico, N cubos

Modelagem → **Juntar cubos**. Cada assunto ensinado vira um cubo (datamart). O cubo integrado junta um
**principal** e até 9 **ligados**, de qualquer assunto, por uma **chave comum** e, opcionalmente,
**pelo tempo** (mesmo dia, mês ou ano). Código: `core/cube/integrar.py`; rotas
`POST /api/projects/<pid>/cubes/integrar/{sugerir,diagnostico,construir}`; tela `CubeMerge.jsx`.

Exemplos:
- Finanças: Empenho (principal) + Liquidação + Pagamento, chave = número do empenho + UG, sem tempo
  (a liquidação pode ser de um empenho de outro ano).
- RH: Cadastro (principal) + Vantagens + Descontos, chave = matrícula, tempo = mês da competência.

## Configuração
```
{"principal": cubo, "chave": [dims do principal], "tipo_a": "Servidor",
 "tempo": {"dim": data do principal, "nivel": "dia|mes|ano"} | null,
 "ligados": [{"cubo", "chave": {dim_principal: dim_ligado}, "tempo": data do ligado, "tipo": "Vantagem", "comparar": bool}],
 "grao": "chave|lancamento", "name"}
```
O formato antigo de dois cubos (`ligado`, `chave: [{a, b}]`, `tipo_b`) continua aceito.

## Regras (para os totais não se perderem)
1. **Item = chave do principal** (+ período, se juntar pelo tempo).
2. **grão chave (padrão):** uma linha por item, com a soma de cada cubo daquela mesma chave/período,
   lado a lado; "Nº de <lançamentos>" por cubo; "Tem <x>?" (ou "Situação" quando há um só ligado e
   "comparar": não/parcial/total/acima, com Saldo); dimensões do ligado: valor único no item,
   "(vários)" ou "(sem <x>)". Sem tempo, também primeira e última data de cada ligado.
3. **grão lançamento:** uma linha por lançamento de origem com "Tipo de lançamento"; o ligado herda as
   dimensões do principal; dimensões de outro cubo aparecem como "(não se aplica)".
4. **Ligado sem principal fica fora** (ex.: liquidação sem empenho; vantagem de quem não está no cadastro
   do mês) e é conciliado. Principal sem ligado é permitido.
5. **Sem tempo e número que recomeça a cada ano:** liga ao item do ano mais recente que não seja
   posterior à data do ligado ("por aproximação", contado).
6. **Dimensões em comum:** as de mesmo nome ficam do principal ("Unidade gestora (código)" = "Unidade gestora").
7. **Medidas com o mesmo nome** em cubos diferentes ganham o assunto ("Valor — Vantagem", "Valor — Desconto").
8. **Conciliação por cubo e medida** no manifesto: origem = no cubo + fora da ligação; e, no grão chave,
   os totais só dos itens que têm cada ligado (`integracao.em_comum`).

## Tempo
Com junção pelo tempo, o cubo ganha "Data de referência" (início do período) com "Ano/Mês de referência";
a data do principal continua como "Ano/Mês (<principal>)". Sem tempo, cada data mantém o seu Ano/Mês.

## Avisos da conferência
Chave fraca, ligação abaixo de 90% (por cubo) e maioria "pelo ano mais recente".
