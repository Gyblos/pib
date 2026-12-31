// The list of sections at the right, the menu of small screens, and the diagrams.
const aside = document.querySelector("aside"), heads = [...document.querySelectorAll("main h2[id]")];
if (heads.length > 2) {
  const list = document.createElement("ul"), links = new Map();
  for (const h of heads) {
    const a = document.createElement("a"), li = document.createElement("li");
    a.href = "#" + h.id; a.textContent = h.textContent; li.append(a); list.append(li); links.set(h, a);
  }
  const title = document.createElement("p"); title.textContent = "On this page"; aside.append(title, list);
  const mark = () => {
    let now = heads[0];
    for (const h of heads) if (h.getBoundingClientRect().top < 120) now = h;
    for (const [h, a] of links) a.toggleAttribute("data-now", h === now);
  };
  addEventListener("scroll", mark, { passive: true }); mark();
}
if (matchMedia("(max-width: 860px)").matches) document.querySelector("nav details").open = false;
for (const table of document.querySelectorAll("main table")) {
  const box = document.createElement("div"); box.className = "wide"; box.tabIndex = 0; table.replaceWith(box); box.append(table);
}
const drawings = document.querySelectorAll("code.language-mermaid, div.language-mermaid");
if (drawings.length) import("https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs").then(({ default: mermaid }) => {
  mermaid.initialize({ startOnLoad: false, theme: "base", fontFamily: "system-ui, sans-serif", themeVariables: {
    darkMode: true, background: "#1d0b13", primaryColor: "#34121d", primaryTextColor: "#f3e4e2", primaryBorderColor: "#ff4258", lineColor: "#bfa1a6",
    clusterBkg: "#12070c", clusterBorder: "#3a1822", titleColor: "#f3e4e2", edgeLabelBackground: "#1d0b13" } });
  for (const d of drawings) {
    const pre = document.createElement("pre"); pre.className = "mermaid"; pre.textContent = d.textContent; (d.closest("pre") || d).replaceWith(pre);
  }
  return mermaid.run();
}).catch(() => {}); // Without it, the text of the diagram stays.
