"""Perguntas do Claude respondidas no próprio catálogo, em rodadas, até gerar o cubo (planilha sintética)."""
import json
import os

from playwright.sync_api import sync_playwright

CSV = "Ano;Mês;Nº Empenho;UG Sigla;Liquidado;Total Pago\n" + "".join(
    f"{2022 + i % 5};{['jan', 'fev', 'mar'][i % 3]};{i % 90 + 1};{['Secretaria A - SA', 'Instituto B - IB'][i % 2]};{100 + i},50;{90 + i},25\n" for i in range(300))
Q=["Ano e Mês se referem à data do pagamento, à data da liquidação ou ao exercício do empenho?","O valor de Estornado já está incluído em Total Pago?","Total Pago é o valor de cada pagamento ou o acumulado pago da liquidação até aquele mês?"]


def resp(q,res):
    return json.dumps({"assunto":"Pagamentos","resumo":res,"grao":"um pagamento","campos":[
     {"coluna":"Ano","nome_claro":"Ano","tipo":"data","confianca":85},{"coluna":"Mês","nome_claro":"Mês","tipo":"data","confianca":88},
     {"coluna":"Nº Empenho","nome_claro":"Número do empenho","tipo":"codigo","dimensao":"Empenho","confianca":95},
     {"coluna":"UG Sigla","nome_claro":"Unidade gestora","tipo":"descricao","dimensao":"Unidade gestora","confianca":93},
     {"coluna":"Liquidado","nome_claro":"Valor liquidado","tipo":"valor","confianca":85},{"coluna":"Total Pago","nome_claro":"Valor pago","tipo":"valor","confianca":92}],"perguntas":q})


def test_rodadas_de_perguntas_ate_o_cubo():
    base = os.environ.get("BI_BROWSER_TEST_URL", "http://127.0.0.1:8506/")
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, executable_path=os.environ.get("BI_BROWSER_EXECUTABLE") or None)
        try:
            pg = b.new_page(viewport={"width": 1300, "height": 950})
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base); pg.wait_for_timeout(1500)
            pg.get_by_role('button',name='Abrir projeto').first.click()
            pg.get_by_role('button',name='Novo assunto').first.click()
            pg.get_by_label('Nome do assunto').fill('Rodadas de teste'); pg.get_by_label('Tema',exact=True).fill('Contas')
            pg.get_by_label('Planilhas e documentos').set_input_files({"name":"pago.csv","mimeType":"text/csv","buffer":CSV.encode()})
            pg.get_by_role('button',name='Enviar e começar').click()
            pg.get_by_role('button',name='Salvar tradução e seguir').click(timeout=30000)
            pg.get_by_role('button',name='Salvar decisões e seguir').click()
            pg.get_by_role('button',name='Salvar contexto e seguir').click()
            pg.get_by_role('button',name='Gerar pacote para o Claude').click()
            pg.get_by_label('Resposta do Claude').fill(resp(Q,'primeira')); pg.get_by_role('button',name='Validar resposta').click()
            pg.get_by_text('Perguntas do Claude').wait_for()
            pg.get_by_label(Q[0]).fill('Data do pagamento.'); pg.get_by_label(Q[1]).fill('Sim, já está incluído.')
            pg.get_by_label('Complementar').fill('Separar restos a pagar.')
            pg.locator('.teachPerguntas').scroll_into_view_if_needed()
            # recolhe e volta: rascunho mantido
            pg.get_by_role('button',name='Rever ou alterar').nth(3).click(); pg.wait_for_timeout(500)
            pg.locator('#etapa-catalogo').get_by_role('button',name='Rever ou alterar').click()
            assert pg.get_by_label(Q[0]).input_value()=='Data do pagamento.','rascunho perdido'
            pg.get_by_role('button',name='Gerar novo pacote com as respostas').click()
            pg.get_by_label('Prompt para o Claude').wait_for(); pr=pg.get_by_label('Prompt para o Claude').input_value()
            assert 'Data do pagamento.' in pr and 'Separar restos' in pr and '## Catálogo atual' in pr
            pg.get_by_label('Resposta do Claude').scroll_into_view_if_needed()
            # recarrega no meio da rodada
            pg.reload(); pg.wait_for_timeout(2000)
            if pg.get_by_role('button',name='Abrir projeto').count(): pg.get_by_role('button',name='Abrir projeto').first.click()
            pg.wait_for_timeout(800)
            pg.locator('.subjectCard',has_text='Rodadas de teste').last.click()
            pg.get_by_label('Prompt para o Claude').wait_for(timeout=8000)
            assert pg.get_by_label(Q[1]).input_value().startswith('Sim')
            pg.get_by_label('Resposta do Claude').fill(resp([],'segunda')); pg.get_by_role('button',name='Validar resposta').click()
            pg.get_by_text('O Claude não tem mais perguntas').wait_for(); pg.locator('.teachPerguntas').scroll_into_view_if_needed()
            pg.get_by_role('button',name='Aprovar catálogo e gerar o cubo').click()
            pg.get_by_text('Campos deste cubo').wait_for(timeout=60000)
            # depois do cubo: nova rodada
            pg.locator('#etapa-catalogo').get_by_role('button',name='Rever ou alterar').click()
            pg.get_by_label('Complementar').fill('Mais uma regra.'); pg.get_by_role('button',name='Gerar novo pacote com as respostas').click()
            pg.get_by_label('Resposta do Claude').fill(resp([],'terceira')); pg.get_by_role('button',name='Validar resposta').click()
            pg.get_by_role('button',name='Aprovar catálogo e gerar o cubo').click()
            pg.get_by_text('corrigido 1 vez').wait_for(timeout=60000)
            assert not errs, errs
        finally:
            b.close()
