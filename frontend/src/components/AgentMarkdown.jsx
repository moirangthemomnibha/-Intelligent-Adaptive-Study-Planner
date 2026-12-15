import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeSanitize from "rehype-sanitize";
import rehypeKatex from "rehype-katex";
import rehypeHighlight from "rehype-highlight";
import "katex/dist/katex.min.css";

const remarkPlugins = [remarkGfm, remarkMath];
const rehypePlugins = [
  // Sanitize source Markdown before the trusted plugins generate math and code markup.
  rehypeSanitize,
  [rehypeKatex, { trust: false, maxExpand: 200, maxSize: 10 }],
  rehypeHighlight,
];
const blockedElements = ["img"];

function safeLink(url) {
  try {
    const parsed = new URL(url);
    if (parsed.protocol === "https:" || parsed.protocol === "http:") {
      return parsed.href;
    }
  } catch {
    // URLs without an explicit, supported protocol are displayed as text.
  }
  return "";
}

const components = {
  a({ href, children }) {
    return href
      ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
      : <span>{children}</span>;
  },
  table({ children }) {
    return (
      <div className="agent-table-scroll">
        <table>{children}</table>
      </div>
    );
  },
};

export default function AgentMarkdown({ content }) {
  return (
    <div className="agent-markdown">
      <Markdown
        skipHtml
        disallowedElements={blockedElements}
        urlTransform={safeLink}
        remarkPlugins={remarkPlugins}
        rehypePlugins={rehypePlugins}
        components={components}
      >
        {content}
      </Markdown>
    </div>
  );
}
