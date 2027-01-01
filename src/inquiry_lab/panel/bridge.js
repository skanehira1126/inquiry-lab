"use strict";

// MCP Apps transport for the packaged views. Accept messages only from our host.
const host = (() => {
  let sequence = 0;
  let capabilities;
  let stopped = false;
  const pending = new Map();

  function post(message) {
    window.parent.postMessage({ jsonrpc: "2.0", ...message }, "*");
  }

  function request(method, params) {
    return new Promise((resolve, reject) => {
      if (stopped) return reject(new Error("接続が終了しました。"));
      const id = ++sequence;
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error("応答がありません。接続を確認してください。"));
      }, 15000);
      pending.set(id, { resolve, reject, timer });
      post({ id, method, params });
    });
  }

  function applyContext(context) {
    if (["light", "dark"].includes(context.theme)) {
      document.documentElement.style.colorScheme = context.theme;
    }
    if (context.safeAreaInsets) {
      for (const [side, px] of Object.entries(context.safeAreaInsets)) {
        if (Number.isFinite(px)) document.documentElement.style.setProperty("--safe-" + side, px + "px");
      }
    }
  }

  function unpack(result) {
    if (!result?.structuredContent || result.isError) {
      const text = result?.content?.find(block => block.type === "text")?.text;
      throw new Error(text?.replace(/^Error executing tool [^:]+:\s*/, "") || "応答を読み取れません。");
    }
    return result.structuredContent;
  }

  async function connect({ ready, failed, teardown }) {
    const inline = document.body.dataset.surface === "inline";
    let observer;
    window.addEventListener("message", event => {
      const msg = event.data;
      if (event.source !== window.parent || stopped || msg?.jsonrpc !== "2.0") return;
      if (msg.method === "ui/resource-teardown") {
        stopped = true;
        observer?.disconnect();
        teardown?.();
        for (const { timer, reject } of pending.values()) {
          clearTimeout(timer);
          reject(new Error("接続が終了しました。"));
        }
        pending.clear();
        post({ id: msg.id, result: {} });
      } else if (msg.method === "ui/notifications/host-context-changed") {
        applyContext(msg.params);
      } else if (msg.method === "ui/notifications/tool-result") {
        try {
          const data = unpack(msg.params);
          Promise.resolve(ready(data, msg.params._meta)).catch(failed);
        } catch (error) { failed(error); }
      } else if (msg.method === "ping") {
        post({ id: msg.id, result: {} });
      } else if (msg.method && msg.id != null) {
        post({ id: msg.id, error: { code: -32601, message: "Method not found" } });
      } else if (!msg.method && pending.has(msg.id)) {
        const { timer, resolve, reject } = pending.get(msg.id);
        pending.delete(msg.id);
        clearTimeout(timer);
        if (msg.error) reject(new Error(msg.error.message));
        else resolve(msg.result);
      }
    });

    const init = await request("ui/initialize", {
      appInfo: { name: "inquiry-lab", version: document.body.dataset.version },
      appCapabilities: { availableDisplayModes: [inline ? "inline" : "fullscreen"] },
      protocolVersion: "2026-01-26"
    });
    capabilities = init.hostCapabilities;
    applyContext(init.hostContext || {});
    post({ method: "ui/notifications/initialized", params: {} });
    if (inline) {
      let lastHeight;
      observer = new ResizeObserver(() => {
        const height = Math.ceil(document.body.getBoundingClientRect().height);
        if (stopped || height === lastHeight) return;
        lastHeight = height;
        post({ method: "ui/notifications/size-changed", params: { height } });
      });
      observer.observe(document.body);
    }
  }

  async function tool(name, args = {}) {
    if (!capabilities?.serverTools) throw new Error("この環境では MCP ツールを使用できません。");
    return unpack(await request("tools/call", { name, arguments: args }));
  }

  async function draft(text, target) {
    // A plain ui/message would send immediately on hosts without the extension.
    if (!capabilities?.experimental?.["openai/message"] || !capabilities?.message?.text) {
      return false;
    }
    const result = await request("ui/message", {
      role: "user", content: [{ type: "text", text }],
      _meta: { "openai/message": { target, send: false } }
    });
    return !result?.isError;
  }

  return { connect, tool, draft };
})();
