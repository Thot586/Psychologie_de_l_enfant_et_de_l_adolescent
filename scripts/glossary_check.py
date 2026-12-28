"""Contrôle du glossaire dans Chromium.

Usage : CHROMIUM=/chemin/vers/chromium python scripts/glossary_check.py
Dépendance de test : Playwright Python. Sans CHROMIUM, utilise le navigateur de Playwright.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request

from playwright.async_api import async_playwright, expect


expect.set_options(timeout=15000)


ROOT = Path(__file__).resolve().parents[1]
PORT = 8784
PREFIX = json.loads((ROOT / 'src/site.json').read_text(encoding='utf-8'))['site']['base_path']
BASE = f'http://127.0.0.1:{PORT}{PREFIX.rstrip("/")}/'
COURS = BASE + 'comprendre/grandir.html'
MOBILE = {'viewport': {'width': 390, 'height': 780}, 'is_mobile': True, 'has_touch': True}
TEST = {'service_workers': 'block', 'reduced_motion': 'reduce'}


async def disponible():
    for _ in range(50):
        try:
            with urllib.request.urlopen(BASE, timeout=1) as reponse:
                if reponse.status == 200:
                    return
        except OSError:
            await asyncio.sleep(.1)
    raise RuntimeError('Le serveur de test ne répond pas')


async def a_froid(browser):
    context = await browser.new_context(**MOBILE, **TEST)
    page = await context.new_page()
    app = asyncio.Event()
    fonts = asyncio.Event()
    glossaire = asyncio.Event()
    laisser_glossaire = asyncio.Event()
    laisser_autres = asyncio.Event()
    navigations = []
    imports = []
    page.on('framenavigated', lambda cadre: navigations.append(cadre.url) if cadre == page.main_frame else None)

    async def retarder(route):
        url = route.request.url
        if '/glossary.js' in url:
            imports.append(url)
            glossaire.set()
            await laisser_glossaire.wait()
        elif '/app.js?' in url:
            app.set()
            await laisser_autres.wait()
        elif url.endswith('.woff2'):
            fonts.set()
            await laisser_autres.wait()
        await route.continue_()

    try:
        await page.route('**/*', retarder)
        await page.goto(COURS, wait_until='commit')
        mot = page.locator('a.term').first
        await expect(mot).to_be_visible()
        await asyncio.wait_for(asyncio.gather(app.wait(), fonts.wait()), timeout=15)
        assert await page.evaluate('document.fonts.status') == 'loading'
        await mot.tap()
        await asyncio.wait_for(glossaire.wait(), timeout=15)
        assert navigations and all(url == COURS for url in navigations), navigations
        laisser_glossaire.set()
        await expect(page.get_by_role('dialog')).to_be_visible()
        await expect(page.locator('#sheetTitle')).to_have_text('Adolescence')
        await expect(page.locator('#sheetTitle')).to_be_focused()
        assert await page.evaluate('document.fonts.status') == 'loading'
        assert navigations and all(url == COURS for url in navigations), navigations
        laisser_autres.set()
        await page.wait_for_load_state('load')
        await page.evaluate("document.fonts.ready.then(() => null)")
        assert len(imports) == 1 and '?v=' in imports[0], imports
        print('OK  Premier toucher avant les polices et le script principal, module versionné chargé une fois')
    finally:
        laisser_glossaire.set()
        laisser_autres.set()
        await context.close()


async def lecture(browser):
    context = await browser.new_context(**TEST)
    page = await context.new_page()
    await page.goto(BASE, wait_until='load')
    await page.goto(COURS, wait_until='load')
    await page.evaluate('document.fonts.ready.then(() => null)')
    mot = page.locator('aside.deep a.term').first
    await mot.evaluate("mot => mot.scrollIntoView({block:'center', behavior:'instant'})")
    await mot.hover()
    await expect(page.get_by_role('tooltip')).to_be_visible()
    await page.mouse.move(0, 0)
    await expect(page.get_by_role('tooltip')).to_be_hidden()
    await mot.focus()
    await expect(page.get_by_role('tooltip')).to_be_visible()
    etiquette = await mot.get_attribute('data-def')
    await expect(page.get_by_role('tooltip')).to_contain_text(etiquette)
    y = await page.evaluate('scrollY')
    dialogue = page.get_by_role('dialog')
    await page.keyboard.press('Enter')
    await expect(dialogue).to_be_visible()
    await expect(page.locator('#sheetTitle')).to_be_focused()
    for _ in range(12):
        await page.keyboard.press('Tab')
        assert await page.evaluate('!!document.activeElement?.closest("#sheet")'), 'focus sorti du panneau'
    await page.keyboard.press('Escape')
    await expect(dialogue).to_be_hidden()
    await expect(mot).to_be_focused()
    assert await page.evaluate('scrollY') == y

    await page.keyboard.press('Enter')
    await expect(dialogue).to_be_visible()
    await page.go_back()
    await expect(dialogue).to_be_hidden()
    await expect(mot).to_be_focused()
    assert page.url == COURS and await page.evaluate('scrollY') == y
    await page.go_forward()
    await expect(dialogue).to_be_visible()
    await page.reload(wait_until='load')
    await expect(dialogue).to_be_visible()
    await dialogue.get_by_role('button', name='Fermer').click()
    await expect(dialogue).to_be_hidden()
    await expect(mot).to_be_focused()

    await page.keyboard.press('Enter')
    await expect(dialogue).to_be_visible()
    await dialogue.get_by_role('link', name='Ouvrir la page glossaire').click()
    await page.wait_for_url('**/glossaire.html#*')
    await page.go_back()
    await expect(mot).to_be_focused()
    assert page.url == COURS and await page.evaluate('scrollY') == y
    await expect(dialogue).to_be_hidden()
    print('OK  Survol/focus, clavier, précédent/suivant, retour exact depuis le glossaire complet')
    await context.close()


async def petit_ecran(browser):
    context = await browser.new_context(**(MOBILE | {'viewport': {'width': 320, 'height': 180}}), **TEST)
    page = await context.new_page()
    await page.goto(COURS, wait_until='load')
    await page.evaluate("document.documentElement.style.fontSize = '200%'")
    mot = page.locator('a.term').first
    await mot.tap()
    dialogue = page.get_by_role('dialog')
    await expect(dialogue).to_be_visible()
    mesures = await dialogue.evaluate("""d => {
        const c = d.querySelector('.sheet-content');
        return [c.clientHeight, c.scrollHeight, c.clientWidth, c.scrollWidth];
    }""")
    hauteur, contenu, largeur, contenu_horizontal = mesures
    assert 20 < hauteur < contenu and contenu_horizontal <= largeur + 1, mesures
    await dialogue.get_by_role('link', name='Ouvrir la page glossaire').scroll_into_view_if_needed()
    await expect(dialogue.get_by_role('button', name='Fermer')).to_be_in_viewport()
    await dialogue.get_by_role('button', name='Fermer').tap()
    await expect(dialogue).to_be_hidden()
    await expect(mot).to_be_focused()
    print('OK  Vue 320 × 180 et texte à 200 %, définition défilante et bouton Fermer accessible')
    await context.close()


async def replis(browser):
    for js in (False, True):
        context = await browser.new_context(java_script_enabled=js, **TEST)
        page = await context.new_page()
        if js:
            await page.route('**/glossary.js?*', lambda route: route.abort())
        await page.goto(COURS)
        await page.locator('a.term').first.click()
        await page.wait_for_url('**/glossaire.html#adolescence')
        await expect(page.locator('#adolescence')).to_be_visible()
        await context.close()
    print('OK  Lien de secours sans JavaScript et si le module échoue')


async def hors_ligne(browser, server):
    context = await browser.new_context(**MOBILE, reduced_motion='reduce')
    page = await context.new_page()
    await page.goto(COURS)
    await page.wait_for_function("!!navigator.serviceWorker.controller")
    for _ in range(100):
        if await page.evaluate("caches.match(location.href).then(Boolean)"):
            break
        await asyncio.sleep(.1)
    else:
        raise AssertionError("Le cours n’a pas été mis en cache")
    server.terminate()
    server.wait(timeout=5)
    await page.reload(wait_until='load')
    mot = page.locator('a.term').first
    await mot.tap()
    dialogue = page.get_by_role('dialog')
    await expect(dialogue).to_be_visible()
    await dialogue.get_by_role('link', name='Ouvrir la page glossaire').tap()
    await page.wait_for_url('**/glossaire.html#adolescence')
    await expect(page.locator('#adolescence')).to_be_visible()
    await page.go_back()
    await expect(mot).to_be_focused()
    assert page.url == COURS
    print('OK  Cours, définition et glossaire complet sans serveur')
    await context.close()


async def main(server):
    await disponible()
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=os.environ.get('CHROMIUM'))
        await a_froid(browser)
        await lecture(browser)
        await petit_ecran(browser)
        await replis(browser)
        await hors_ligne(browser, server)
        await browser.close()


if __name__ == '__main__':
    with subprocess.Popen([sys.executable, str(ROOT / 'scripts/serve.py'), str(PORT)],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as serveur:
        try:
            asyncio.run(main(serveur))
        finally:
            serveur.terminate()
