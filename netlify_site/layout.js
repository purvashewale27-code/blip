/* Shared by every page: menu, footer, "next page" button, tabs and movement. */
const PAGES = [
  ["how.html", "How it works"], ["bigdata.html", "Big Data"], ["dashboard.html", "Dashboard"], ["statistics.html", "Statistics"],
  ["models.html", "AI/ML"], ["ism.html", "ISM"], ["faq.html", "FAQ"],
];
const here = (location.pathname.split("/").pop() || "index").replace(/\.html$/, "") + ".html";   // some hosts hide ".html"

/* Menu */
const links = el("div", { class: "nav-links", id: "nav-links" }, ...PAGES.map(([file, name]) => {
  const a = el("a", { href: file }, name);
  if (file === here) a.setAttribute("aria-current", "page");
  return a;
}));
const menu = el("button", { class: "menu", type: "button", "aria-expanded": "false", "aria-controls": "nav-links" }, "Menu");
$("topbar").append(el("a", { class: "skip", href: "#main" }, "Skip to content"), el("nav", { class: "nav", "aria-label": "Main" },
  el("a", { class: "logo", href: "index.html", "aria-label": "BLIP, home page" }, el("img", { src: "logo.svg", alt: "", width: 28, height: 28 })), links, menu));
const setMenu = (open) => { links.classList.toggle("open", open); menu.setAttribute("aria-expanded", open); menu.textContent = open ? "Close" : "Menu"; };
menu.onclick = () => setMenu(!links.classList.contains("open"));
addEventListener("keydown", (e) => { if (e.key === "Escape") setMenu(false); });

/* Button to the next page, so the project can be read in order */
const next = PAGES[PAGES.findIndex(([file]) => file === here) + 1];
if (here !== "index.html" && next) $("main").append(el("div", { class: "next" }, el("a", { class: "pill", href: next[0] }, `Next: ${next[1]}`)));

$("footer").append(el("p", {}, "BLIP: Security Log Analytics using Big Data (SIEM-lite). College mini project."),
  el("p", {}, "Data: Loghub OpenSSH (CC BY 4.0), UCI Internet Firewall Data (id 542), AIT Log Data Set V2.0 (CC BY-NC-SA 4.0, simulated)."));

/* Tabs: one view at a time. The address keeps the open tab, e.g. dashboard.html#incidents-view */
const redraws = [];
const redrawWhenShown = (draw) => redraws.push(draw);
const views = [...document.querySelectorAll(".view")];
if (views.length) {
  const open = (id) => {
    const target = views.some((v) => v.id === id) ? id : views[0].id;
    views.forEach((v) => { v.hidden = v.id !== target; });
    pills($("tabs"), views.map((v) => [v.id, v.dataset.tab]), target, (key) => { history.replaceState(null, "", `#${key}`); views.forEach((v) => { v.hidden = v.id !== key; }); redraws.forEach((draw) => draw()); });
    redraws.forEach((draw) => draw());
  };
  $("tabs").setAttribute("role", "group");
  $("tabs").setAttribute("aria-label", "Parts of this page");
  open(location.hash.slice(1));
  addEventListener("hashchange", () => open(location.hash.slice(1)));
}
let lastWidth = innerWidth;
addEventListener("resize", () => { if (innerWidth !== lastWidth) { lastWidth = innerWidth; redraws.forEach((draw) => draw()); } });

/* Curved section labels */
document.querySelectorAll("[data-arc]").forEach((box, i) => {
  const s = svg("svg", { viewBox: "0 0 340 46", role: "img", "aria-label": box.dataset.arc });
  const text = svg("text", { "text-anchor": "middle" });
  text.append(svg("textPath", { href: `#arc${i}`, startOffset: "50%" }, box.dataset.arc));
  s.append(svg("path", { id: `arc${i}`, d: "M0 44 Q170 4 340 44", fill: "none" }), text);
  box.append(s);
});

/* On phones the main button stays visible on the home page once the big one has scrolled away */
const cta = document.querySelector(".sticky-cta"), bigButton = document.querySelector(".hero .pill.huge");
if (cta && bigButton) addEventListener("scroll", () => cta.classList.toggle("show", bigButton.getBoundingClientRect().bottom < 0), { passive: true });

if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
  document.documentElement.classList.add("motion");
  const rise = new IntersectionObserver((entries) => entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); rise.unobserve(e.target); } }), { rootMargin: "0px 0px -8%" });
  document.querySelectorAll(".rise").forEach((n) => rise.observe(n));
}
