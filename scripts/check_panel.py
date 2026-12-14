"""用 Chromium 验证日程面板在宽屏、窄屏和嵌入式侧栏里的阅读与切换。"""

import os
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check_panel(page: Page) -> None:
    """只替换日历服务的快照，挂载和操作仓库中的真实面板。"""
    page.set_default_timeout(3000)
    # 1. 固定日期与长地点，让视口和面板宽度可以独立变化。
    page.route("http://panel.test/", lambda route: route.fulfill(
        content_type="text/html",
        body="<style>*{box-sizing:border-box}body{margin:0}main{height:100vh}</style><main></main>",
    ))
    for name in ("plugin_ui.js", "plugin_ui.css"):
        page.route(f"http://panel.test/{name}", lambda route: route.fulfill(path=ROOT / route.request.url.split("/")[-1]))
    page.goto("http://panel.test/")
    page.add_style_tag(url="/plugin_ui.css")
    page.evaluate("""async () => {
      const panel = (await import('/plugin_ui.js')).default.slots['sidebar.panels'];
      const event = { id:'1', calendar_id:'work', summary:'设计评审', starts_in_minutes:540,
        start:'2026-12-15T10:30:00', end:'2026-12-15T11:45:00', location:'一楼东门' + 'Office'.repeat(18) };
      panel.mount(document.querySelector('main'), {
        panel:{size:()=>'expanded'}, onInvalidate:()=>()=>{}, onShown:()=>()=>{},
        query:async()=>({ready:true, today_date:'2026-12-14', calendars:[{id:'work',name:'工作'}],
          events:[event], next:event, window:{start:'2026-12-01',end:'2027-01-01'}}),
      });
    }""")
    page.get_by_role("button", name="今天", exact=True).click()

    # 2. 复现三种视图中的横幅重叠，宽度由面板而非浏览器决定。
    for width in (1365, 390, 320):
        page.locator("main").evaluate("(el,w) => el.style.width = w+'px'", width)
        for mode in ("本月", "清单", "本周"):
            page.get_by_role("button", name=mode, exact=True).click()
            assert page.locator(".cal-banner").evaluate("""el => {
              const meta = el.querySelector('.cal-banner__meta').getBoundingClientRect();
              return el.scrollWidth <= el.clientWidth &&
                [...el.querySelector('.cal-banner__left').children].every(node => {
                  const r = node.getBoundingClientRect();
                  return r.right <= meta.left || r.bottom <= meta.top;
                });
            }""")
        if width == 1365:
            expect(page.locator(".cal-grid")).to_be_visible()

    # 3. 选日、查完整地点、来回切周，再选择传统网格。
    page.get_by_role("button", name="2026-12-15 周二，1 项").click()
    card = page.locator(".cal-week-days .cal-agenda-card")
    expect(card).to_contain_text("10:30 – 11:45")
    assert card.evaluate("el => el.scrollWidth <= el.clientWidth")
    card.click()
    expect(page.locator(".cal-popover")).to_contain_text("一楼东门" + "Office" * 18)
    page.keyboard.press("Escape")
    page.get_by_label("下一周期").click()
    expect(page.locator(".cal-week-days")).to_contain_text("当天没有日程")
    page.get_by_label("上一周期").click()
    expect(card).to_be_visible()
    page.get_by_text("看周网格").click()
    expect(page.locator(".cal-grid")).to_be_visible()


if __name__ == "__main__":
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=os.environ.get("CHROME_BIN"))
        check_panel(browser.new_page(viewport={"width": 1365, "height": 844}))
        browser.close()
