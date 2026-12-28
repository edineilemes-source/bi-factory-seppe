"""Atualizar os dados de um assunto pela tela: recusa, prévia, atualização, histórico. Planilhas sintéticas."""
import json
import os

from playwright.sync_api import expect, sync_playwright

SHOTS = os.environ.get("BI_BROWSER_SHOTS")
CAB = "Ano;Mês;Nº Empenho;Total Pago\n"
BASE = CAB + "".join(f"2026;{m};{i};{i * 10},50\n" for m in ("out", "nov", "dez") for i in range(1, 21))


def _arq(nome, csv):
    return {"name": nome, "mimeType": "text/csv", "buffer": csv.encode()}


def test_atualizar_dados_do_assunto():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, executable_path=os.environ.get("BI_BROWSER_EXECUTABLE") or None)
        try:
            pg = b.new_page(viewport={"width": 1300, "height": 950})
            erros = []
            pg.on("pageerror", lambda e: erros.append(str(e)))
            pg.on("dialog", lambda d: d.accept())

            def foto(n):
                if SHOTS:
                    pg.wait_for_timeout(400)
                    pg.screenshot(path=f"{SHOTS}/{n}.png")
            pg.goto(os.environ.get("BI_BROWSER_TEST_URL", "http://127.0.0.1:8506/"), wait_until="domcontentloaded")
            pg.get_by_role("button", name="Abrir projeto").first.click()
            pg.get_by_role("button", name="＋ Novo assunto").click()
            pg.get_by_label("Nome do assunto").fill("Carga mensal")
            pg.get_by_label("Tema", exact=True).fill("Contas")
            pg.get_by_label("Planilhas e documentos").set_input_files(_arq("pago.csv", BASE))
            pg.get_by_role("button", name="Enviar e começar").click()
            pg.get_by_role("button", name="Salvar tradução e seguir").click(timeout=60000)
            pg.get_by_role("button", name="Salvar decisões e seguir").click()
            pg.get_by_role("button", name="Salvar contexto e seguir").click()
            pg.get_by_label("Resposta do Claude").fill(json.dumps({"assunto": "Carga", "campos": [
                {"coluna": "Ano", "nome_claro": "Ano", "tipo": "data"}, {"coluna": "Mês", "nome_claro": "Mês", "tipo": "data"},
                {"coluna": "Nº Empenho", "nome_claro": "Número", "tipo": "codigo", "dimensao": "Empenho"}, {"coluna": "Total Pago", "nome_claro": "Valor pago", "tipo": "valor"}]}))
            pg.get_by_role("button", name="Validar resposta").click()
            pg.get_by_role("button", name="Aprovar catálogo e gerar o cubo").click()
            pg.get_by_role("button", name="Aprovar o cubo").click(timeout=60000)
            expect(pg.get_by_role("button", name="Enviar para produto")).to_be_visible(timeout=30000)

            # da página inicial do projeto direto para a atualização
            pg.get_by_role("button", name="Página inicial").click()
            pg.get_by_role("button", name="Atualizar os dados de Carga mensal").click()
            painel = pg.get_by_label("Dados do assunto")
            campo = pg.get_by_label("Planilha nova")
            campo.set_input_files(_arq("errada.csv", "Ano;Mês;Nº Empenho;Valor Pago\n2026;dez;1;5\n"))
            expect(painel.get_by_role("alert")).to_contain_text("não tem a mesma estrutura", timeout=30000)
            expect(painel.get_by_role("alert")).to_contain_text("Total Pago")
            foto("u1-recusada")
            nova = CAB + "".join(f"2026;dez;{i};{i * 10},50\n" for i in range(1, 26)) + "2027;jan;1;99,00\n"
            campo.set_input_files(_arq("janeiro.csv", nova))
            expect(painel.get_by_text("✓ Mesma estrutura")).to_be_visible(timeout=30000)
            expect(painel.locator("tr", has_text="dez/2026")).to_contain_text("25")
            foto("u2-previa")
            pg.get_by_role("button", name="Atualizar os dados", exact=True).click()
            expect(painel.get_by_text("continua aprovado")).to_be_visible(timeout=60000)
            foto("u3-feito")
            # menos linhas num mês: precisa marcar que conferiu
            campo.set_input_files(_arq("pouco.csv", CAB + "2027;jan;1;99,00\n2026;dez;1;1,00\n"))
            botao = pg.get_by_role("button", name="Atualizar os dados", exact=True)
            expect(painel.get_by_text("Confira antes de atualizar")).to_be_visible(timeout=30000)
            expect(botao).to_be_disabled()
            foto("u4-conferir")
            painel.get_by_label("Conferi e quero atualizar assim").check()
            botao.click()
            expect(painel.get_by_text("Dados atualizados com pouco.csv")).to_be_visible(timeout=60000)
            painel.get_by_text("Histórico de cargas (3)").click()
            painel.locator("tr", has_text="janeiro.csv").get_by_role("button", name="Voltar para esta").click()
            expect(painel.get_by_text("Os dados voltaram")).to_be_visible(timeout=60000)
            expect(painel.locator("header")).to_contain_text("66 linhas")
            foto("u5-historico")
            assert not erros, erros
        finally:
            b.close()
