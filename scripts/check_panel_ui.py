"""Exercise the packaged MCP views in a sandboxed iframe with draft delivery intercepted."""

import asyncio
from contextlib import AsyncExitStack
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters
from mcp.client.stdio import stdio_client
from playwright.async_api import Page
from playwright.async_api import async_playwright
from playwright.async_api import expect
import polars as pl

import inquiry_lab as il
from inquiry_lab.state import start_state
from inquiry_lab.tree_map import HypothesisNode
from inquiry_lab.tree_map import ResearchNode
from inquiry_lab.workspace import initialize_workspace


# Only tool calls reach the local server. No message ever reaches a real conversation.
HOST = """
({html, initial, drafts, mode}) => {
  const frame = document.querySelector("iframe");
  const send = msg => frame.contentWindow.postMessage({jsonrpc: "2.0", ...msg}, "*");
  window.messages = [];
  window.modes = [];
  window.inlineHeight = 0;
  window.onmessage = async event => {
    if (event.source !== frame.contentWindow) return;
    const {method, id, params} = event.data;
    if (method === "ui/initialize") {
      window.modes = params.appCapabilities.availableDisplayModes;
      send({id, result: {
        protocolVersion: "2026-01-26", hostInfo: {name: "test", version: "1.0.0"},
        hostContext: {displayMode: mode},
        hostCapabilities: {serverTools: {}, message: {text: {}},
                           experimental: drafts ? {"openai/message": {}} : {}}
      }});
    } else if (method === "ui/notifications/initialized") {
      send({method: "ui/notifications/tool-input", params: {arguments: {}}});
      send({method: "ui/notifications/tool-result", params: initial});
    } else if (method === "ui/notifications/size-changed") {
      window.inlineHeight = params.height;
      frame.height = params.height;
    } else if (method === "tools/call") {
      send({id, result: await window.callTool(params.name, params.arguments)});
    } else if (method === "ui/message") {
      window.messages.push(params);
      send({id, result: {}});
    }
  };
  frame.srcdoc = html;
}
"""


async def check_table(page: Page) -> None:
    """Exercise the café result in the current inline frame. Returns None.

    Args:
        page: Test host with a table and draft delivery enabled.
    """
    frame = page.frame_locator("iframe")
    await expect(frame.get_by_role("heading")).to_have_text("時間帯別の来店客数")
    await page.wait_for_function("window.inlineHeight > 200")
    assert await page.evaluate("window.modes") == ["inline"]
    rows = frame.locator("tbody tr")
    await expect(rows).to_have_count(5)
    first = rows.first.locator("td button")
    # Both count columns use the same maximum of 40, even after filtering.
    for width in (720, 320):
        await page.locator("iframe").evaluate("(el, width) => {el.width = width}", width)
        assert await frame.locator("main").evaluate("el => el.scrollWidth <= el.clientWidth")
        widths = await first.evaluate_all(
            "cells => cells.slice(1, 3).map(cell => cell.getBoundingClientRect().width)"
        )
        assert abs(widths[0] - widths[1]) < 1
    await expect(first.nth(2)).to_have_css("--width", "25%")
    await expect(rows.nth(1).locator("td button").last).to_have_css("--start", "0%")
    await expect(rows.last.locator("td button").last).to_have_css("--start", "50%")
    await frame.get_by_role("button", name="雨（人）").click()
    await expect(rows.nth(2)).to_contain_text("16〜18時")
    await frame.get_by_role("button", name="雨（人）").click()
    await expect(rows.first).to_contain_text("12〜14時")
    await frame.get_by_role("searchbox").fill("16〜18時")
    await expect(rows).to_have_count(1)
    await expect(first.nth(2)).to_have_css("--width", "45%")
    await frame.get_by_role("button", name="表示", exact=True).click()
    await frame.get_by_role("combobox").select_option("晴れ（人）")
    await frame.get_by_text("濃淡", exact=True).click()
    assert await first.nth(1).evaluate(
        """cell => getComputedStyle(cell, '::before').width === getComputedStyle(cell).width"""
    )
    await expect(first.nth(2)).to_have_css("--width", "45%")
    await frame.get_by_text("値のみ", exact=True).click()
    await expect(first.nth(1)).to_have_text("12")
    await expect(first.nth(1)).not_to_have_class("mark")
    await first.last.click()
    assert not await page.evaluate("window.messages")
    await frame.get_by_text("この行を調べる").click()
    await page.wait_for_function("window.messages.length === 1")
    draft = await page.evaluate("window.messages[0]")
    assert draft["_meta"]["openai/message"] == {"target": "active", "send": False}
    context = json.loads(draft["content"][0]["text"].splitlines()[-1])
    assert context["focus"] == "差（人）" and context["row"] == 5
    assert context["values"] == ["16〜18時", 12, 18, 6]


async def check_views(page: Page, client: ClientSession, home: Path) -> None:
    """Check the inline table, shared registry, live tree and draft targets. Returns None.

    Args:
        page: Empty page from an isolated browser.
        client: MCP session running the local CLI.
        home: Temporary registry and sample project root.
    """
    work = initialize_workspace(home / "analysis/sales", "売上")
    tree = il.tree("C", "季節差")
    tree.add(HypothesisNode(id="H1", parent="C", hypothesis="冬に増える"))
    tree.add(ResearchNode(id="R1", parent="H1", question="差はどれだけか"))
    tree.dump(work / "tree.json")
    tools = {t.name: t for t in (await client.list_tools()).tools}

    async def call(name: str, args: dict) -> dict:
        """Send a tool request on behalf of the test thread.

        Args:
            name: MCP tool name.
            args: Tool arguments from the iframe.

        Returns:
            Serialized MCP response.
        """
        result = await client.call_tool(name, args, meta={"threadId": "test-thread"})
        return result.model_dump(mode="json", by_alias=True, exclude_none=True)

    async def open_view(name: str, drafts: bool = True, args: dict | None = None) -> None:
        """Open the tool's declared resource in the test host. Returns None.

        Args:
            name: Entrypoint tool.
            drafts: Whether to advertise the draft capability.
            args: Rendering arguments, empty for desktop entrypoints.
        """
        uri = tools[name].meta["ui"]["resourceUri"]
        html = (await client.read_resource(uri)).contents[0].text
        await page.set_content(
            '<iframe sandbox="allow-scripts" width="360" height="800"></iframe>'
        )
        mode = "inline" if name == "show_table" else "fullscreen"
        initial = await call(name, args or {})
        assert not initial["isError"], initial
        if args and "table_id" in args:
            assert "rows" not in initial["structuredContent"] and not initial["content"]
            assert initial["structuredContent"]["row_count"] == len(
                initial["_meta"]["inquiry-lab/rows"]
            )
        await page.evaluate(
            HOST, {"html": html, "initial": initial, "drafts": drafts, "mode": mode}
        )

    await page.expose_function("callTool", call)
    page.set_default_timeout(6000)
    frame = page.frame_locator("iframe")
    await open_view("show_library")
    await frame.locator("#add").click()
    assert await page.evaluate("window.modes") == ["fullscreen"]
    await frame.locator("input[name=name]").fill("店舗")
    await frame.locator("input[name=directory]").fill(str(work.parent))
    await frame.locator("#save").click()
    await frame.locator(".card").click()
    await expect(frame.locator("#summary h1")).to_have_text("季節差")
    assert not await page.evaluate("window.messages")
    await frame.get_by_text("新しい会話で続ける").click()
    await page.wait_for_function("window.messages.length === 1")
    draft = await page.evaluate("window.messages[0]")
    assert draft["_meta"]["openai/message"] == {"target": "new", "send": False}

    start_state(home / ".inquiry-lab/test-thread.json", work / "tree.json", "H1", "R1")
    await open_view("show_panel")
    await expect(frame.locator(".selected")).to_contain_text("R1")
    tree.update(research={"id": "R1", "result": "12月に増加"})
    tree.dump(work / "tree.json")
    await expect(frame.locator(".node-details")).to_contain_text("12月に増加", timeout=7000)
    await frame.get_by_text("根拠を説明").click()
    await page.wait_for_function("window.messages.length === 1")
    draft = await page.evaluate("window.messages[0]")
    assert draft["_meta"]["openai/message"] == {"target": "active", "send": False}
    assert "R1" in draft["content"][0]["text"] and str(work) in draft["content"][0]["text"]

    await open_view("show_panel", drafts=False)
    await frame.get_by_text("さらに調べる").click()
    await expect(frame.locator("#fallback")).to_be_visible()
    assert not await page.evaluate("window.messages")

    visits = pl.DataFrame(
        {
            "時間帯": ["8〜10時", "10〜12時", "12〜14時", "14〜16時", "16〜18時"],
            "晴れ（人）": [18, 24, 40, 26, 12],
            "雨（人）": [10, 12, 30, 20, 18],
            "差（人）": [-8, -12, -10, -6, 6],
        }
    )
    await open_view(
        "show_table",
        args={
            "title": "時間帯別の来店客数",
            "source": "雨の日の喫茶店 · 晴れと雨の平日各20日間の平均",
            "table_id": il.prepare_table(visits),
            "display": {"差（人）": "delta"},
            "shared_scale": ["晴れ（人）", "雨（人）"],
        },
    )
    await check_table(page)
    await open_view(
        "show_table",
        drafts=False,
        args={
            "columns": ["ID", "点数"],
            "rows": [["<img src=x>", None], *[[str(i), i] for i in range(10)]],
        },
    )
    await frame.get_by_role("button", name="点数").click()
    await expect(frame.locator("tbody tr").first.locator("td").last).to_have_text("0")
    await frame.get_by_role("button", name="次のページ").click()
    await expect(frame.locator("tbody tr").last).to_contain_text("<img src=x>")
    await expect(frame.locator("img")).to_have_count(0)
    await frame.get_by_role("button", name="欠損").click()
    await frame.get_by_text("この行を調べる").click()
    await expect(frame.locator("#fallback")).to_be_visible()
    assert not await page.evaluate("window.messages")
    await frame.get_by_role("searchbox").fill("該当なし")
    await expect(frame.get_by_text("一致する行はありません。")).to_be_visible()
    await expect(frame.locator("#selection")).to_be_hidden()


async def main() -> None:
    """Run against an isolated home without touching a Codex installation. Returns None."""
    async with AsyncExitStack() as stack:
        home = Path(stack.enter_context(TemporaryDirectory())).resolve()
        params = StdioServerParameters(
            command=sys.executable,
            args=["-c", "from inquiry_lab.cli import main; raise SystemExit(main())", "mcp"],
            cwd=home,
            env={"HOME": str(home), "USERPROFILE": str(home)},
        )
        streams = await stack.enter_async_context(stdio_client(params))
        client = await stack.enter_async_context(ClientSession(*streams))
        await client.initialize()
        playwright = await stack.enter_async_context(async_playwright())
        browser = await playwright.chromium.launch(
            executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
        )
        stack.push_async_callback(browser.close)
        await check_views(await browser.new_page(), client, home)
    print("分析一覧、仮説ツリー、会話内の表、自動更新、下書きの確認が完了しました。")


if __name__ == "__main__":
    asyncio.run(main())
