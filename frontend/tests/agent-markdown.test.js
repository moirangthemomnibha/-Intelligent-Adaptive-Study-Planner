import { after, before, test } from "node:test";
import assert from "node:assert/strict";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let vite;
let AgentMarkdown;

before(async () => {
  vite = await createServer({
    configFile: false,
    esbuild: { jsx: "automatic" },
    optimizeDeps: { noDiscovery: true, include: [] },
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  });
  ({ default: AgentMarkdown } = await vite.ssrLoadModule("/src/components/AgentMarkdown.jsx"));
});

after(async () => {
  await vite?.close();
});

function render(content) {
  return renderToStaticMarkup(createElement(AgentMarkdown, { content }));
}

test("formats headings, emphasis, lists, tables, code, links, and math", () => {
  const html = render([
    "# Study guide",
    "",
    "**Bold** and *italic* with `inline()`.",
    "",
    "1. First",
    "2. Second",
    "",
    "- A bullet",
    "",
    "| Term | Value |",
    "| --- | --- |",
    "| Mass | 2 kg |",
    "",
    "```python",
    "def answer():",
    "    return 42",
    "```",
    "",
    "Inline $x^2$ and [reference](https://example.test/notes).",
    "",
    "$$",
    "\\frac{1}{2}",
    "$$",
  ].join("\n"));

  assert.match(html, /<h1>Study guide<\/h1>/);
  assert.match(html, /<strong>Bold<\/strong> and <em>italic<\/em>/);
  assert.match(html, /<code>inline\(\)<\/code>/);
  assert.match(html, /<ol>/);
  assert.match(html, /<ul>/);
  assert.match(html, /<table>/);
  assert.match(html, /<td>2 kg<\/td>/);
  assert.match(html, /<pre><code class="hljs language-python"/);
  assert.match(html, /class="hljs-keyword">def/);
  assert.match(html, /<math[ >]/);
  assert.match(html, /class="katex-display"/);
  assert.match(html, /href="https:\/\/example\.test\/notes" target="_blank" rel="noopener noreferrer"/);
});

test("blocks raw HTML, unsafe URLs, external images, and untrusted LaTeX commands", () => {
  const html = render([
    "<script>alert(1)</script>",
    "",
    '<img src="https://example.test/raw-image" onerror="alert(1)">',
    "",
    "[unsafe](javascript:alert%281%29)",
    "[data](data:text/html,unsafe)",
    "[encoded](jav&#x61;script:alert%281%29)",
    "[relative](/private)",
    "![tracking image](https://example.test/tracker.png)",
    "",
    "$\\includegraphics{https://example.test/math-tracker.png}$",
    "$\\href{javascript:alert(1)}{math link}$",
    "",
    "```html",
    "<script>escaped example</script>",
    "```",
  ].join("\n"));

  assert.doesNotMatch(html, /<(?:img|script|a)(?:\s|>)/i);
  assert.doesNotMatch(html, /\s(?:href|src|onerror)=/i);
  assert.match(html, /<span>unsafe<\/span>/);
  assert.match(html, /&lt;<span class="hljs-name">script<\/span>&gt;/);
});
