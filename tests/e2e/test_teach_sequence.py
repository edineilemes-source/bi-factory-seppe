"""Ensinar em sequência: um assunto por vez, sem mostrar os outros, até o produto; junção de cubos à parte.

Roda só em ambiente isolado, com planilhas sintéticas.
"""
import json
import os
import re

from playwright.sync_api import expect, sync_playwright

SHOTS = os.environ.get("BI_BROWSER_SHOTS")


def _shot(page, nome):
    if SHOTS:
        page.wait_for_timeout(700)
        page.screenshot(path=f"{SHOTS}/{nome}.png")


def _abaixo(page, de, para):
    """`para` está desenhado depois (mais abaixo) de `de`."""
    a, b = page.locator(de).bounding_box(), page.locator(para).bounding_box()
    assert b["y"] > a["y"], (de, a, para, b)


def _ensinar(page, nome, csv, campos, outros=()):
    page.get_by_role("button", name="＋ Novo assunto").click()
    expect(page.get_by_role("heading", name="Novo assunto")).to_be_visible()
    for o in outros:  # nada dos assuntos anteriores
        expect(page.locator(".teach").get_by_text(o, exact=False).locator("visible=true")).to_have_count(0)
    page.get_by_label("Nome do assunto").fill(nome)
    page.get_by_label("Tema", exact=True).fill("Contabilidade")
    page.locator('input[type="file"]').set_input_files({"name": nome.lower() + ".csv", "mimeType": "text/csv", "buffer": csv.encode()})
    _shot(page, f"{nome}-1-novo")
    page.get_by_role("button", name="Enviar e começar").click()
    page.get_by_role("button", name="Salvar tradução e seguir").click(timeout=60000)
    _abaixo(page, "#etapa-traducao", "#etapa-limpeza")
    page.get_by_role("button", name="Salvar decisões e seguir").click()
    page.get_by_label("Narração livre").fill("Tabela sintética de " + nome)
    _abaixo(page, "#etapa-limpeza", "#etapa-contexto")
    page.get_by_role("button", name="Salvar contexto e seguir").click()
    page.get_by_role("button", name="Gerar pacote para o Claude").click()
    expect(page.get_by_label("Prompt para o Claude")).to_be_visible(timeout=30000)
    resposta = {"assunto": nome, "resumo": "Resumo de " + nome, "grao": "um lançamento", "campos": [
        {"coluna": c, "nome_claro": n, "conceito": n, "definicao": "", "tipo": t, "dimensao": d, "evidencia": "exemplos", "confianca": 90}
        for c, n, t, d in campos]}
    page.get_by_label("Resposta do Claude", exact=True).fill(json.dumps(resposta))
    page.get_by_role("button", name="Validar resposta").click()
    page.get_by_role("button", name="Aprovar catálogo e gerar o cubo").click()
    expect(page.get_by_text("Cubo gerado.")).to_be_visible(timeout=60000)
    _abaixo(page, "#etapa-catalogo", "#etapa-cubo")
    # campos → desenho → aprovar, sem voltar para cima
    cubo = page.locator("#etapa-cubo")
    ys = [cubo.get_by_role("heading", name="Campos deste cubo").bounding_box()["y"],
          cubo.locator(".cubeDiagram").bounding_box()["y"], cubo.get_by_role("button", name="Aprovar o cubo").bounding_box()["y"]]
    assert ys == sorted(ys), ys
    for o in outros:
        expect(page.locator(".teach").get_by_text(o, exact=False).locator("visible=true")).to_have_count(0)
    _shot(page, f"{nome}-2-cubo")


def test_um_assunto_por_vez_ate_o_produto_e_juncao():
    base = os.environ.get("BI_BROWSER_TEST_URL", "http://127.0.0.1:8506/")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=os.environ.get("BI_BROWSER_EXECUTABLE") or None)
        try:
            page = browser.new_page(viewport={"width": 1366, "height": 850})
            erros = []
            page.on("pageerror", lambda e: erros.append(str(e)))
            page.goto(base, wait_until="domcontentloaded")
            page.get_by_role("button", name="Abrir projeto").first.click()
            expect(page.get_by_role("heading", name="Assuntos do projeto")).to_be_visible()

            _ensinar(page, "Compromisso", "Data;Numero;Valor\n01/02/2022;1;100\n02/03/2022;2;200\n",
                     [("Data", "Data do compromisso", "data", ""), ("Numero", "Número", "codigo", "Compromisso"), ("Valor", "Valor comprometido", "valor", "")])
            # correção: o desenho muda abaixo e o mesmo cubo é refeito
            page.get_by_label("Nome de Valor").fill("Valor empenhado")
            page.get_by_role("button", name="Salvar correções e refazer o cubo").click()
            expect(page.get_by_text("Correções salvas")).to_be_visible(timeout=60000)
            page.get_by_role("button", name="Aprovar o cubo").click()
            expect(page.get_by_role("button", name="Enviar para produto")).to_be_visible(timeout=30000)
            _abaixo(page, "#etapa-cubo", "#etapa-produto")
            page.get_by_role("button", name="← Assuntos do projeto").click()

            _ensinar(page, "Pagamento", "Ano;Mês;Dia;Numero;Pago\n2022;fev;8;1;60\n2022;mar;4;1;40\n2022;abr;5;2;50\n",
                     [("Ano", "Ano do pagamento", "data", ""), ("Mês", "Mês do pagamento", "data", ""), ("Dia", "Dia do pagamento", "data", ""),
                      ("Numero", "Número", "codigo", "Compromisso"), ("Pago", "Valor pago", "valor", "")], outros=["compromisso.csv"])
            page.get_by_role("button", name="Aprovar o cubo").click()
            page.get_by_role("button", name="Enviar para produto").click(timeout=30000)
            expect(page.get_by_role("heading", name="Novo produto")).to_be_visible()
            expect(page.get_by_text("Fonte de dados: cubo Pagamento")).to_be_visible()
            _shot(page, "3-produto")

            # de qualquer módulo se volta à página inicial do projeto pelo menu
            for modulo in ("Modelagem", "Produtos", "Publicações", "Ensinar o assunto", "Conhecimento", "Entrada de dados"):
                page.get_by_label("Jornada do projeto").get_by_role("button", name=modulo).click()
                page.get_by_role("button", name="Página inicial").click()
                expect(page.get_by_role("heading", name="Assuntos do projeto")).to_be_visible()

            # lista de assuntos; clicar num deles reabre só ele, no cubo
            page.get_by_role("button", name="Página inicial").click()
            cartao = page.locator(".subjectCard", has_text="Compromisso")
            expect(cartao).to_contain_text("Cubo aprovado")
            _shot(page, "4-assuntos")
            cartao.click()
            expect(page.locator("#etapa-cubo")).to_contain_text("Campos deste cubo", timeout=30000)
            expect(page.locator(".teach").get_by_text("pagamento.csv")).to_have_count(0)
            page.locator("#etapa-traducao").get_by_role("button", name="Rever ou alterar").click()
            expect(page.get_by_role("button", name="Salvar tradução e seguir")).to_be_visible()
            expect(page.locator("#etapa-cubo")).to_be_visible()

            # cubos anteriores: todos aparecem aqui, e só os marcados são juntados
            page.get_by_role("button", name="← Assuntos do projeto").click()
            page.get_by_role("button", name="Usar cubos anteriores / juntar cubos").click()
            expect(page.get_by_role("heading", name="Cubos do projeto")).to_be_visible()
            expect(page.get_by_role("heading", name=re.compile("Juntar cubos"))).to_have_count(0)
            page.get_by_label("Juntar Compromisso").first.check()
            page.get_by_label("Juntar Pagamento").first.check()
            _shot(page, "5-marcar")
            page.get_by_role("button", name="Juntar os 2 cubos marcados").click()
            page.get_by_role("button", name="Conferir a ligação").click(timeout=30000)
            page.once("dialog", lambda d: d.accept())
            expect(page.get_by_role("img", name=re.compile("na tabela fato geral"))).to_be_visible(timeout=30000)
            # a conexão cai no meio da construção: a tela acompanha e mostra o cubo quando fica pronto
            page.route("**/integrar/construir", lambda r: (r.fetch(), r.abort()))
            page.get_by_role("button", name="Construir cubo integrado").click(timeout=30000)
            page.get_by_role("button", name="Aprovar o cubo integrado").click(timeout=60000)
            expect(page.locator(".mergeDiag.ok").get_by_role("button", name="Enviar para produto")).to_be_visible(timeout=30000)
            expect(page.get_by_role("img", name=re.compile("Ligação dos cubos"))).to_be_visible()
            expect(page.get_by_role("img", name=re.compile("Desenho do cubo: tabela fato"))).to_be_visible()
            page.get_by_role("button", name=re.compile("Ver o desenho de Compromisso ×")).click()
            expect(page.get_by_role("img", name=re.compile("Desenho do cubo: tabela fato"))).to_have_count(2)
            page.get_by_role("button", name=re.compile("Ver o desenho de Compromisso ×")).click()
            _shot(page, "6-integrado")

            # excluir a planilha errada leva o assunto, o cubo e o cubo integrado; a lixeira devolve tudo
            page.get_by_role("button", name="Página inicial").click()
            page.locator(".subjectCard", has_text="Pagamento").click()
            page.locator("#etapa-fontes").get_by_role("button", name="Rever ou alterar").click(timeout=30000)
            page.get_by_role("button", name="Excluir a planilha pagamento.csv").click()
            dlg = page.get_by_role("dialog")
            expect(dlg).to_contain_text("pagamento.csv")
            expect(dlg).to_contain_text("cubo integrado que depende dele")
            expect(dlg).to_contain_text("dicionário de dados aprendido")
            _shot(page, "7-excluir")
            dlg.get_by_role("button", name="Excluir tudo o que está marcado").click()
            expect(page.locator(".subjectCard")).to_have_count(1, timeout=30000)
            expect(page.locator(".subjectCard")).to_contain_text("Compromisso")
            page.get_by_text("Lixeira (1)").click()
            _shot(page, "8-lixeira")
            page.get_by_role("button", name="Restaurar").click()
            expect(page.locator(".subjectCard")).to_have_count(2, timeout=30000)
            page.get_by_role("button", name="Usar cubos anteriores / juntar cubos").click()
            page.get_by_role("button", name=re.compile("Excluir o cubo Compromisso × Pagamento")).click()
            page.get_by_role("dialog").get_by_role("button", name="Excluir tudo o que está marcado").click()
            expect(page.get_by_text("foi para a lixeira")).to_be_visible(timeout=30000)
            expect(page.get_by_label("Juntar Pagamento")).to_have_count(1)
            assert not erros, erros
        finally:
            browser.close()
