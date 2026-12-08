import os
from threading import Thread

import pytest
from conftest import names_for
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

pytestmark = pytest.mark.browser


@pytest.fixture
def host(app):
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    thread.join(timeout=4)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as driver:
        browser = getattr(driver, os.getenv("TMD_TEST_BROWSER", "chromium")).launch()
        yield browser
        browser.close()


def open_drive(page, host, label="Play Now"):
    with page.expect_response("**/api/game/start") as result:
        page.goto(host)
        page.get_by_role("button", name=label, exact=True).click()
    game = result.value.json()
    expect(page.get_by_role("textbox", name="Player name")).to_be_visible()
    return game


def answer(page, value):
    with page.expect_response("**/api/game/answer") as result:
        page.get_by_role("textbox", name="Player name").fill(value)
        page.get_by_role("button", name="Submit").click()
    return result.value.json()


def screenshot(page, filename):
    target = os.getenv("TMD_SCREENSHOTS")
    if target:
        page.screenshot(path=f"{target}/{filename}.png", full_page=True, animations="disabled")


def test_daily_win_refresh_retry_share_and_replay(host, app, browser, corpus):
    ctx = browser.new_context(
        viewport={"width": 1440, "height": 960},
        reduced_motion="reduce",
        permissions=["clipboard-read", "clipboard-write"],
    )
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(host)
    page.evaluate("document.fonts.ready")
    screenshot(page, "desktop-landing")
    first = open_drive(page, host)
    screenshot(page, "desktop-drive")
    page.reload()
    expect(page.get_by_role("heading", name=first["question"]["text"])).to_be_visible()

    typo = None
    for name, _ in names_for(corpus, first):
        tokens = name.split()
        if len(tokens) == 2 and len(tokens[-1]) > 4:
            changed = name[:-2] + name[-1] + name[-2]
            if changed != name and corpus.resolver.resolve(changed).ids == corpus.resolver.resolve(name).ids:
                typo = changed
                break
    assert typo

    # Make the request reach Flask, then discard its successful response to exercise server deduplication.
    def lose_response(route):
        route.fetch()
        route.abort()

    page.route("**/api/game/answer", lose_response, times=1)
    page.get_by_role("textbox", name="Player name").fill(typo)
    page.get_by_role("button", name="Submit").click()
    retry = page.get_by_role("button", name="Retry connection")
    expect(retry).to_be_visible()
    with page.expect_response("**/api/game/answer") as recovered:
        retry.click()
    game = recovered.value.json()
    assert game["correct"] == game["revision"] == 1
    accepted = {game["feedback"]["name"]}
    expect(page.locator("#feedback")).to_contain_text("yards")
    while game["status"] == "active":
        canonical, _ = next(names_for(corpus, game, accepted))
        accepted.add(canonical)
        game = answer(page, canonical)
    expect(page.get_by_role("heading", name="Touchdown!")).to_be_visible()
    screenshot(page, "desktop-touchdown")
    with page.expect_response("**/api/game/share") as shared:
        page.get_by_role("button", name="Share result").click()
    expect(page.get_by_role("status").filter(has_text="Result copied.")).to_be_visible()
    text = page.evaluate("navigator.clipboard.readText()")
    assert "TOUCHDOWN" in text
    assert not any(name in text for name in accepted)
    public = ctx.new_page()
    share_id = shared.value.json()["shareId"]
    response = public.goto(host + "/r/" + share_id)
    assert response.status == 200
    expect(public.get_by_role("heading", name="Touchdown!")).to_be_visible()
    image = public.request.get(host + "/r/" + share_id + "/card.png")
    assert image.ok and image.body().startswith(b"\x89PNG")
    page.get_by_role("button", name="Replay unranked").click()
    expect(page.get_by_role("heading", name=first["question"]["text"])).to_be_visible()
    assert not errors
    ctx.close()


@pytest.mark.parametrize(("width", "height"), [(320, 568), (390, 844), (430, 932), (360, 800), (768, 1024)])
def test_mobile_play_and_expiration(host, browser, clock, width, height):
    ctx = browser.new_context(
        viewport={"width": width, "height": height},
        is_mobile=True,
        has_touch=True,
        device_scale_factor=2,
        reduced_motion="reduce",
    )
    page = ctx.new_page()
    page.goto(host)
    page.evaluate("document.fonts.ready")
    if width == 390:
        screenshot(page, "mobile-landing")
    game = open_drive(page, host, "Take the field")
    assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
    assert page.locator("#clock").bounding_box()["y"] < 210
    if width == 390:
        screenshot(page, "mobile-drive")
    page.set_viewport_size({"width": width, "height": max(310, height - 300)})
    page.get_by_role("textbox", name="Player name").tap()
    assert page.get_by_role("button", name="Submit").is_visible()
    wrong = answer(page, "Bobby Barbecue")
    assert wrong["wrong"] == 1 and wrong["ball"] == game["ball"]
    expect(page.locator("#feedback")).to_contain_text("doesn’t qualify")
    clock.advance(180)
    # Visibility restoration forces an authoritative clock sync.
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.get_by_role("heading", name="Time expired")).to_be_visible()
    page.get_by_role("button", name="Play again").click()
    expect(page.get_by_role("textbox", name="Player name")).to_be_visible()
    ctx.close()


def test_keyboard_play_dialog_and_review(host, browser):
    page = browser.new_page(reduced_motion="reduce")
    page.goto(host)
    page.keyboard.press("Tab")
    expect(page.get_by_role("link", name="Skip to content")).to_be_focused()
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    expect(page.get_by_role("navigation").get_by_role("button", name="How to play")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_role("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("navigation").get_by_role("button", name="How to play")).to_be_focused()
    for _ in range(8):
        if page.get_by_role("button", name="Start practice").evaluate(
            "(button) => button === document.activeElement"
        ):
            break
        page.keyboard.press("Tab")
    expect(page.get_by_role("button", name="Start practice")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_role("textbox", name="Player name")).to_be_focused()
    page.keyboard.type("Steve Smith")
    page.keyboard.press("Enter")
    choice = page.get_by_role("button", name="Steve Smith", exact=False).first
    expect(choice).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_text("See eligible players")).to_be_visible()
    page.close()


def test_mobile_native_share_payload(host, browser, clock):
    ctx = browser.new_context(
        viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, reduced_motion="reduce"
    )
    page = ctx.new_page()
    page.add_init_script("""
        window.sharePayload = null;
        Object.defineProperty(navigator, 'share', {value: async data => { window.sharePayload = data; }});
    """)
    open_drive(page, host)
    skipped = page.get_by_role("button", name="Skip question")
    with page.expect_response("**/api/game/skip"):
        skipped.tap()
    clock.advance(130)
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.get_by_role("heading", name="Time expired")).to_be_visible()
    page.get_by_role("button", name="Share result").tap()
    expect(page.get_by_role("status").filter(has_text="Result shared.")).to_be_visible()
    sent = page.evaluate("window.sharePayload")
    assert sent["title"] == "Two Minute Drill"
    assert "FINAL DRIVE" in sent["text"] and "/r/" in sent["url"]
    ctx.close()
