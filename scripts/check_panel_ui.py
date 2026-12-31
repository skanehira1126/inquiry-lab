"""Exercise the packaged MCP views in a sandboxed iframe with draft delivery intercepted."""

import asyncio
from contextlib import AsyncExitStack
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

import inquiry_lab as il
from inquiry_lab.state import start_state
from inquiry_lab.tree_map import HypothesisNode
from inquiry_lab.tree_map import ResearchNode
from inquiry_lab.workspace import initialize_workspace


# Only tool calls reach the local server. No message ever reaches a real conversation.
HOST = """
({html, initial, drafts}) => {
  const frame = document.querySelector("iframe");
  const send = msg => frame.contentWindow.postMessage({jsonrpc: "2.0", ...msg}, "*");
  window.messages = [];
  window.onmessage = async event => {
    if (event.source !== frame.contentWindow) return;
    const {method, id, params} = event.data;
    if (method === "ui/initialize") {
      send({id, result: {
        protocolVersion: "2026-01-26", hostInfo: {name: "test", version: "1.0.0"},
        hostContext: {displayMode: "fullscreen"},
        hostCapabilities: {serverTools: {}, message: {text: {}},
                           experimental: drafts ? {"openai/message": {}} : {}}
      }});
    } else if (method === "ui/notifications/initialized") {
      send({method: "ui/notifications/tool-input", params: {arguments: {}}});
      send({method: "ui/notifications/tool-result", params: initial});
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


async def check_views(page: Page, client: ClientSession, home: Path) -> None:
    """Check the shared registry, live tree and draft targets. Returns None.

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

    async def open_view(name: str, drafts: bool = True) -> None:
        """Open an entrypoint without granting native form submission. Returns None.

        Args:
            name: Entrypoint tool.
            drafts: Whether to advertise the draft capability.
        """
        uri = tools[name].meta["ui"]["resourceUri"]
        html = (await client.read_resource(uri)).contents[0].text
        await page.set_content(
            '<iframe sandbox="allow-scripts" width="360" height="800"></iframe>'
        )
        await page.evaluate(
            HOST, {"html": html, "initial": await call(name, {}), "drafts": drafts}
        )

    await page.expose_function("callTool", call)
    page.set_default_timeout(6000)
    frame = page.frame_locator("iframe")
    await open_view("show_library")
    await frame.locator("#add").click()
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
    print("分析一覧、仮説ツリー、自動更新、下書きの確認が完了しました。")


if __name__ == "__main__":
    asyncio.run(main())
