// A small Markdown reader for the agent's replies. Everything is escaped first, so a reply can never add markup to the panel.

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function inline(text) {
  return escapeHtml(text)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[\s(])_([^_]+)_(?=$|[\s).,])/g, "$1<em>$2</em>");
}

function cells(line) {
  return line.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
}

function table(rows) {
  const aligns = cells(rows[1]).map((c) => (c.endsWith(":") ? ' class="num"' : ""));
  const row = (line, tag) => `<tr>${cells(line).map((c, i) => `<${tag}${aligns[i] || ""}>${inline(c)}</${tag}>`).join("")}</tr>`;
  return `<div class="wide"><table><thead>${row(rows[0], "th")}</thead><tbody>${rows.slice(2).map((r) => row(r, "td")).join("")}</tbody></table></div>`;
}

function toHtml(text) {
  const lines = String(text).split("\n");
  const out = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i += 1;
    } else if (line.startsWith("```")) {
      const body = [];
      i += 1;
      while (i < lines.length && !lines[i].startsWith("```")) body.push(lines[i++]);
      i += 1;
      out.push(`<pre>${escapeHtml(body.join("\n"))}</pre>`);
    } else if (/^\s*\|/.test(line) && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1] || "")) {
      const rows = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(lines[i++]);
      out.push(table(rows));
    } else if (/^\s*([-*]|\d+\.)\s+/.test(line)) {
      const tag = /^\s*\d/.test(line) ? "ol" : "ul";
      const items = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*([-*]|\d+\.)\s+/, ""));
      out.push(`<${tag}>${items.map((item) => `<li>${inline(item)}</li>`).join("")}</${tag}>`);
    } else if (/^#{1,6}\s/.test(line)) {
      out.push(`<p><strong>${inline(line.replace(/^#+\s*/, ""))}</strong></p>`);
      i += 1;
    } else {
      const body = [];
      while (i < lines.length && lines[i].trim() && !/^(```|\s*\||\s*[-*]\s|\s*\d+\.\s|#{1,6}\s)/.test(lines[i])) body.push(lines[i++]);
      if (!body.length) body.push(lines[i++]);
      out.push(`<p>${body.map(inline).join("<br>")}</p>`);
    }
  }
  return out.join("");
}

module.exports = { escapeHtml, toHtml };
