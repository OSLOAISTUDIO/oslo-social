"""O site no navegador, da instalação à publicação. Antes: npm run build em web/ e python -m tests.dev_server recém-aberto.
python -m tests.test_site [pasta das imagens]"""
import sys
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL = "http://localhost:5195"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
FIX = Path(__file__).parent / "fixtures" / "diagram.png"
errors: list[str] = []
expect.set_options(timeout=12_000)

with sync_playwright() as pw:
    b = pw.chromium.launch()
    ctx = b.new_context(viewport={"width": 1280, "height": 860}, locale="pt-BR")
    ctx.set_default_timeout(12_000)
    p = ctx.new_page()
    p.on("console", lambda m: errors.append(f"{m.text[:300]} {m.location.get('url', '')[:120]}") if m.type == "error" else None)
    p.on("pageerror", lambda e: errors.append(str(e)[:300]))

    def shot(name: str):
        if OUT:
            time.sleep(.4)
            p.screenshot(path=OUT / f"{name}.png", full_page=True)
            p.set_viewport_size({"width": 390, "height": 844})
            time.sleep(.4)
            wide = p.evaluate("document.documentElement.scrollWidth")
            if wide > 390:
                print(f"  {name}: página mais larga que o celular ({wide}px)")
            p.screenshot(path=OUT / f"{name}-celular.png", full_page=True)
            p.set_viewport_size({"width": 1280, "height": 860})

    def click(name, exact=True, **k):
        p.get_by_role("button", name=name, exact=exact, **k).first.click()

    def fill(label, text):
        p.get_by_label(label, exact=False).first.fill(text)

    p.goto(URL)
    expect(p.get_by_role("heading", name="Qual é a sua empresa?")).to_be_visible()
    shot("01-empresa")
    fill("Nome da empresa", "Clínica Exemplo")
    click("Começar")

    # onboarding
    expect(p.get_by_role("heading", name="Empresa", exact=True)).to_be_visible()
    fill("Segmento", "Clínica de fisioterapia"), fill("Site", "https://exemplo.com.br")
    fill("Sobre a empresa", "Atendemos pessoas com dor nas costas em São Paulo.")
    shot("03-setup-empresa")
    click("Continuar")
    expect(p.get_by_role("heading", name="Chaves", exact=True)).to_be_visible()
    for name, key in (("OpenAI", "chave-errada-0001"), ("OpenAI", "chave-boa-openai"), ("Buffer", "buffer-"), ("Supabase", "supabase-chave"), ("Runway", "chave-runway-1"), ("Apify", "chave-apify-1"), ("Higgsfield", "id:segredo-1")):
        if name == "Buffer":  # o Buffer simulado confere a dona da chave
            key += p.request.get(URL + "/api/rows/companies").json()[0]["id"]
        p.get_by_role("button", name=f"{'Alterar' if key == 'chave-boa-openai' else 'Conectar'} {name}").click()
        if name == "Supabase":
            fill("Endereço do projeto", "https://abc.supabase.co/")
        p.locator("input[type=password]").fill(key)
        click("Salvar chave")
        if "errada" in key:
            expect(p.get_by_text("A chave foi recusada.")).to_be_visible()
    expect(p.get_by_text("Conectada", exact=True)).to_have_count(6)
    p.get_by_role("radio", name="DeepSeek").check()
    expect(p.get_by_role("button", name="Conectar DeepSeek")).to_be_visible()
    p.get_by_role("radio", name="Outra IA").check()
    p.get_by_role("button", name="Conectar Outra IA").click()
    expect(p.get_by_label("Nome do modelo")).to_be_visible()
    shot("04-setup-outra-ia")
    p.get_by_role("radio", name="OpenAI", exact=False).first.check()
    expect(p.get_by_role("button", name="Conectar Outra IA")).to_have_count(0)
    shot("04-setup-chaves")
    click("Continuar")
    click("Sugerir a partir do site")
    click("Preencher")
    expect(p.get_by_text("#112233")).to_be_visible()
    p.locator("input[type=file]").first.set_input_files(FIX)
    expect(p.get_by_text("diagram.png")).to_be_visible()
    # modelos de post: até 5, com cores próprias
    fill("Nome do modelo 1", "Dado do mês")
    p.get_by_role("switch", name="Cores próprias").first.check()
    expect(p.locator("input[type=color]")).to_have_count(8)
    for n in (4, 5):
        click("Adicionar modelo")
        expect(p.get_by_label(f"Nome do modelo {n}")).to_have_value(f"Modelo {n}")
    expect(p.get_by_role("button", name="Adicionar modelo")).to_have_count(0)
    fill("Nome do modelo 5", "Modelo 4")
    expect(p.get_by_role("button", name="Continuar")).to_be_disabled()
    click("Remover Modelo 4")
    fill("Nome do modelo 4", "Passo a passo")
    shot("05-setup-marca")
    click("Continuar")
    expect(p.get_by_label("Tom de voz", exact=False).first).to_have_value("t")
    fill("Tom de voz", "Calmo e direto, sem termos médicos.")
    click("Continuar")
    expect(p.get_by_role("heading", name="Referências", exact=True)).to_be_visible()
    fill("Termos de pesquisa", "dor nas costas")
    shot("06-setup-referencias")
    click("Continuar")
    fill("Tema principal", "Saúde da coluna"), fill("Pilar 1", "Prevenção")
    shot("07-setup-conteudo")
    click("Continuar")
    expect(p.get_by_role("heading", name="Redes", exact=True)).to_be_visible()
    p.get_by_role("checkbox", name="LinkedIn").check()
    shot("08-setup-redes")
    click("Continuar")
    expect(p.get_by_role("heading", name="Resumo", exact=True)).to_be_visible()
    click("Ver prévia")
    expect(p.get_by_role("img", name="Exemplo 1 de", exact=False)).to_be_visible(timeout=40_000)
    shot("09-setup-resumo")
    click("Começar a usar")
    expect(p.get_by_role("heading", name="Nada esperando por você")).to_be_visible()
    shot("10-inicio-vazio")
    print("cadastro e onboarding ok")

    # criar → tema → post → ajustes → publicar
    p.get_by_role("link", name="Criar", exact=True).first.click()
    fill("Tema, link ou texto", "Como cuidar da postura no trabalho")
    shot("11-criar")
    click("Buscar o tema")
    expect(p.get_by_text("Temas para decidir")).to_be_visible()
    shot("12-inicio-tema")
    expect(p.get_by_role("button", name="Criar com Higgsfield")).to_be_visible()
    # parar no meio: rascunho guardado e retomado
    flags = max(Path("/tmp").glob("smp-dev-*/flags"), key=lambda f: f.stat().st_mtime)
    (flags / "devagar").touch()
    p.get_by_role("combobox", name="Modelo do post").click()
    p.get_by_role("option", name="Passo a passo").click()
    click("Criar post:", exact=False)
    expect(p.get_by_text("Revisando o texto")).to_be_visible(timeout=30_000)
    click("Parar")
    expect(p.get_by_text("Você parou a criação")).to_be_visible(timeout=20_000)
    (flags / "devagar").unlink()
    shot("12-parado")
    click("Manter por 30 minutos")
    expect(p.get_by_text("Rascunho guardado até")).to_be_visible()
    shot("12-rascunho")
    click("Continuar")
    expect(p.get_by_text("Posts para aprovar")).to_be_visible(timeout=60_000)
    shot("13-inicio-post")
    p.locator(".post-link").first.click()
    expect(p.get_by_role("button", name="Aprovar")).to_be_visible()
    expect(p.locator(".reel img").first).to_be_visible()
    first = p.url
    click("Trocar layout")
    p.wait_for_url(lambda u: u != first, timeout=60_000)
    expect(p.get_by_role("button", name="Aprovar")).to_be_enabled()
    shot("14-post-revisar")
    click("Pedir ajustes")
    shot("15-post-ajustes")
    click("Pedir ajustes")
    click("Aprovar")
    expect(p.get_by_role("heading", name="Publicar")).to_be_visible()
    shot("16-post-publicar")
    p.get_by_role("radio", name="Agora").check()
    click("Publicar agora")
    p.get_by_role("alertdialog").get_by_role("button", name="Publicar").click()
    expect(p.get_by_role("heading", name="Publicação")).to_be_visible(timeout=60_000)
    expect(p.get_by_role("button", name="Conferir agora")).to_be_enabled()
    click("Conferir agora")
    expect(p.get_by_role("link", name="Abrir").first).to_be_visible(timeout=30_000)
    shot("17-post-publicado")
    print("criar, aprovar e publicar ok")

    # por referência: outro post da empresa; para na hora e exclui
    p.get_by_role("link", name="Criar", exact=True).first.click()
    p.get_by_role("radio", name="De uma referência").check()
    expect(p.get_by_label("Endereço")).to_be_visible()
    shot("18-criar-referencia")
    p.get_by_role("radio", name="Post meu").click()
    p.get_by_role("combobox", name="Post").click()
    p.get_by_role("option").first.click()
    click("Buscar o tema")
    expect(p.get_by_text("Temas para decidir")).to_be_visible(timeout=30_000)
    print("referência ok")

    for name, text in (("Posts", "Enviados 1"), ("Marca e referências", "Fontes da pesquisa"), ("Publicação", "Onde publicar"), ("Conexões", "Conectada"), ("Créditos", "1.250 créditos")):
        p.get_by_role("link", name=name, exact=True).first.click()
        expect(p.get_by_role("heading", level=1, name=name)).to_be_visible()
        expect(p.locator("[role=main]").get_by_text(text, exact=False).first).to_be_visible()
        shot(f"20-{name.lower().replace(' ', '-')}")
    # nada da pessoa sai do computador: a chave não volta para a tela, e o vídeo e as fotos vêm do servidor local
    assert "chave-boa-openai" not in p.request.get(URL + "/api/rows/connections").text()
    p.get_by_role("link", name="Usar no Claude", exact=True).first.click()
    expect(p.get_by_text("/plugin marketplace add OSLOAISTUDIO/oslo-social")).to_be_visible()
    shot("26-claude")
    print("páginas ok")
    b.close()

assert not errors, "\n".join(dict.fromkeys(errors))
print("TUDO OK: site")
