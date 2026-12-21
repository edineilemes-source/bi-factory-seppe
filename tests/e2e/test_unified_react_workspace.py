"""Browser smoke for the single React BI Factory interface.

Runs only in isolated CI using synthetic CSV. No operational product mutation.
"""
import os
import re
from playwright.sync_api import sync_playwright, expect


def test_react_workspaces_share_a_persisted_analysis():
    base = os.environ.get("BI_BROWSER_TEST_URL", "http://127.0.0.1:8506/")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(base, wait_until="domcontentloaded")
            page.get_by_role("button", name="Abrir projeto").first.click()
            page.get_by_role("button", name="Entrada de dados").click()
            expect(page.get_by_role("heading", name="Importar e analisar fonte tabular")).to_be_visible()
            page.get_by_label("Tema",exact=True).fill("Contabilidade Pública")
            page.get_by_label("Assunto",exact=True).fill("Domínio sintético")
            page.locator('input[type="file"]').set_input_files({
                "name": "fonte-sintetica.csv",
                "mimeType": "text/csv",
                "buffer": b"Codigo,Valor,Unidade\n001,100,Saude\n002,250,Educacao\n",
            })
            page.get_by_role("button", name="Analisar arquivos").click()
            expect(page.get_by_text("Análise persistida. O arquivo original não foi alterado.")).to_be_visible(timeout=30000)
            expect(page.get_by_role("heading", name="Campos detectados")).to_be_visible()
            expect(page.get_by_role("heading", name="Dicionário semântico da fonte")).to_be_visible()
            page.get_by_label("Significado do campo").fill("Identificador da unidade no arquivo de teste")
            page.get_by_role("button", name="Confirmar e memorizar associação").click()
            expect(page.get_by_text("Decisão armazenada na memória do domínio.")).to_be_visible()

            page.get_by_role("button", name="Conhecimento").click()
            expect(page.get_by_role("heading", name="Conhecimento do projeto")).to_be_visible()
            page.get_by_role("tab", name="Aquisição de conhecimento", exact=False).click()
            expect(page.get_by_role("heading", name="Domínios de conhecimento")).to_be_visible()

            page.get_by_role("button", name="Modelagem").click()
            page.get_by_text("Ferramentas do fluxo anterior").click()  # ferramentas antigas ficam recolhidas
            expect(page.get_by_role("heading", name="Pipeline de modelagem recuperado")).to_be_visible()
            expect(page.get_by_text("Esquema estrela", exact=True).first).to_be_visible()
            page.get_by_label("Origem da modelagem", exact=True).select_option("data")
            page.get_by_role("button", name="Gerar proposta de modelo", exact=True).click()
            expect(page.get_by_text("Proposta de modelo — revisão obrigatória")).to_be_visible(timeout=30000)

            page.reload(wait_until="domcontentloaded")
            expect(page.get_by_role("heading", name="Pipeline de modelagem recuperado")).not_to_be_visible()
            page.get_by_role("button", name="Entrada de dados").click()
            expect(page.get_by_role("heading", name="fonte-sintetica.csv")).to_be_visible(timeout=30000)

            page.get_by_role("button", name="Produtos").click()
            expect(page.get_by_role("button", name="Novo produto")).to_be_visible()
        finally:
            browser.close()

def test_domain_pipeline_executes_original_engines_in_browser():
    base = os.environ.get("BI_BROWSER_TEST_URL", "http://127.0.0.1:8506/")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(base, wait_until="domcontentloaded")
            page.get_by_role("button", name="Abrir projeto").first.click()
            page.get_by_role("button", name="Entrada de dados").click()
            page.get_by_label("Tema",exact=True).fill("Contabilidade Pública")
            page.get_by_label("Assunto",exact=True).fill("Folha sintética — motores")
            content=("Matricula,Valor\n"+"".join(f"M{i:03d},{100+i}.50\n" for i in range(1,21))).encode()
            page.locator('input[type="file"]').set_input_files({
                "name":"modelo-motores.csv","mimeType":"text/csv","buffer":content})
            page.get_by_role("button", name="Analisar arquivos").click()
            expect(page.get_by_text("Análise persistida. O arquivo original não foi alterado.")).to_be_visible(timeout=30000)
            for index,role,meaning in [(0,"identifier","Identificador da matrícula"),(1,"measure","Valor da ocorrência")]:
                page.get_by_label("Campo para revisão").select_option(index=index)
                page.get_by_label("Papel confirmado").select_option(role)
                page.get_by_label("Significado do campo").fill(meaning)
                page.get_by_role("button", name="Confirmar e memorizar associação").click()
                expect(page.get_by_text("Decisão armazenada na memória do domínio.")).to_be_visible()
            page.get_by_role("button", name="Modelagem").click()
            page.get_by_text("Ferramentas do fluxo anterior").click()  # ferramentas antigas ficam recolhidas
            expect(page.get_by_role("heading", name="Modelagem analítica — motores originais")).to_be_visible()
            page.get_by_role("button", name="Preparar dados completos").click()
            expect(page.get_by_text("20 linhas · 2 campos",exact=False)).to_be_visible(timeout=60000)
            page.get_by_role("button", name="Descobrir grão analítico").click()
            page.get_by_label("Chave candidata", exact=True).select_option(index=1)
            page.get_by_label("O que uma linha representa?").fill("Uma ocorrência por matrícula")
            page.get_by_label("Confirmo a granularidade de negócio, não apenas a unicidade.").check()
            page.get_by_role("button", name="Confirmar grão", exact=True).click()
            page.get_by_role("button", name="Descobrir fatos e dimensões").click()
            expect(page.get_by_role("heading", name="Proposta dimensional dos motores originais")).to_be_visible(timeout=60000)
            page.get_by_label("Revisei fatos, dimensões, medidas e riscos da proposta dimensional.").check()
            page.get_by_role("button", name="Gerar contrato lógico estrela").click()
            expect(page.get_by_role("heading", name="Contrato lógico estrela — candidato")).to_be_visible(timeout=60000)
            page.get_by_role("button", name="Entrada de dados").click()
            page.get_by_role("button", name="Modelagem").click()
            page.get_by_text("Ferramentas do fluxo anterior").click()  # ferramentas antigas ficam recolhidas
            expect(page.get_by_role("heading", name="Contrato lógico estrela — candidato")).to_be_visible(timeout=30000)
        finally:
            browser.close()

def test_data_first_multiple_files_and_catalog():
    base = os.environ.get("BI_BROWSER_TEST_URL","http://127.0.0.1:8506/")
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            page=browser.new_page()
            page.goto(base,wait_until="domcontentloaded")
            page.get_by_role("button",name="Abrir projeto").first.click()
            page.get_by_role("button",name="Entrada de dados").click()
            page.get_by_label("Tema",exact=True).fill("Contabilidade Pública")
            page.get_by_label("Assunto",exact=True).fill("Execução da despesa")
            page.get_by_label("Nome do conjunto de dados (opcional)").fill("Empenhos")
            page.get_by_label("Período informado (opcional)").fill("2025")
            page.locator('input[type="file"]').set_input_files([
                {"name":"empenhos-a.csv","mimeType":"text/csv","buffer":b"Codigo,Valor\nA1,100\nA2,200\n"},
                {"name":"empenhos-b.csv","mimeType":"text/csv","buffer":b"Codigo,Valor\nB1,300\nB2,400\n"}])
            page.get_by_role("button",name="Analisar arquivos").click()
            expect(page.get_by_text("empenhos-b.csv: Importado",exact=False)).to_be_visible(timeout=60000)
            expect(page.get_by_role("heading",name="Acervo de fontes do projeto")).to_be_visible()
            expect(page.get_by_role("heading",name="Conhecimento a adquirir")).to_be_visible(timeout=30000)
            expect(page.get_by_role("cell",name="empenhos-a.csv",exact=False)).to_be_visible()
            expect(page.get_by_role("cell",name="empenhos-b.csv",exact=False)).to_be_visible()
            page.get_by_label("Organização da fonte").select_option("auto")
            page.locator('input[type="file"]').set_input_files({"name":"classificar.csv","mimeType":"text/csv","buffer":b"Codigo,Valor\nC1,100\nC2,200\n"})
            page.get_by_role("button",name="Analisar arquivos").click()
            expect(page.get_by_role("heading",name="Confirmar classificação da fonte")).to_be_visible(timeout=30000)
            page.get_by_label("Organização da fonte").last.select_option("existing")
            page.get_by_label(re.compile("^Assunto existente")).select_option(label="Contabilidade Pública / Execução da despesa")
            page.once("dialog",lambda dialog: dialog.accept())
            page.get_by_role("button",name="Confirmar assunto").click()
            expect(page.get_by_role("heading",name="Dicionário semântico da fonte")).to_be_visible(timeout=30000)
        finally:
            browser.close()
