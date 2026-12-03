"""Exercise the board on a desktop and a touch viewport against the actual DOM."""
from playwright.sync_api import sync_playwright
from threading import Thread
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory="web"))
Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    for width in (1280,390):
        page=browser.new_page(viewport={"width":width,"height":840})
        errors=[]
        page.on("pageerror",lambda exc: errors.append(str(exc)))
        page.route("**/europepmc/webservices/**",lambda route:route.fulfill(json={"resultList":{"result":[]}}))
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.get_by_role("button",name="Use format template").click()
        assert page.locator(".node").count()>5
        page.get_by_role("button",name="Plate map",exact=True).click()
        assert page.locator(".well").count()==96
        page.get_by_role("button",name="History",exact=True).click()
        page.get_by_role("button",name="Audit log",exact=True).click()
        assert page.get_by_text("Inserted missing fields",exact=False).count()>0
        page.get_by_role("button",name="Close",exact=True).click()
        page.reload()
        page.locator(".node").first.wait_for()
        assert not errors,errors
        page.close()
    browser.close()
server.shutdown()
