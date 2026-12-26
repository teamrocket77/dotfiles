/* Per-card collapsible widgets + global Compact/Expanded toggle (persisted in localStorage).
 * Clicking the icon/title still opens each service URL normally.
 */
(function () {
  const GLOBAL_KEY = "hp_widgets_mode"; // "collapsed" | "expanded"
  const OVERRIDES_KEY = "hp_card_overrides"; // { [cardName]: "collapsed" | "expanded" }

  function getGlobalMode() {
    try {
      return localStorage.getItem(GLOBAL_KEY) || "collapsed";
    } catch {
      return "collapsed";
    }
  }

  function setGlobalMode(mode) {
    try {
      localStorage.setItem(GLOBAL_KEY, mode);
    } catch {}
  }

  function getOverrides() {
    try {
      return JSON.parse(localStorage.getItem(OVERRIDES_KEY) || "{}");
    } catch {
      return {};
    }
  }

  function setOverrides(map) {
    try {
      localStorage.setItem(OVERRIDES_KEY, JSON.stringify(map));
    } catch {}
  }

  function getCardId(card) {
    const nameEl = card.querySelector(".service-name");
    if (!nameEl) return "";
    // First text node is the service name (before <p class="service-description">)
    const first = nameEl.childNodes[0];
    return (first ? first.textContent : nameEl.textContent || "").trim();
  }

  function cardHasExtraContent(card) {
    for (const child of card.children) {
      if (
        !child.classList.contains("service-title") &&
        !child.classList.contains("card-toggle-btn")
      ) {
        return true;
      }
    }
    return false;
  }

  function applyCardState(card) {
    if (!cardHasExtraContent(card)) return;
    const id = getCardId(card);
    const overrides = getOverrides();
    const state = overrides[id] || getGlobalMode();
    const collapsed = state === "collapsed";
    card.classList.toggle("widget-collapsed", collapsed);
    const btn = card.querySelector(".card-toggle-btn");
    if (btn) {
      btn.setAttribute("aria-expanded", String(!collapsed));
      btn.title = collapsed ? "Expand live stats" : "Collapse live stats";
      btn.textContent = collapsed ? "▾" : "▴";
    }
  }

  function enhanceCard(card) {
    if (!cardHasExtraContent(card)) return;
    const titleRow = card.querySelector(".service-title");
    if (!titleRow) return;

    if (!card.querySelector(".card-toggle-btn")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "card-toggle-btn";
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        const id = getCardId(card);
        const nowCollapsed = !card.classList.contains("widget-collapsed");
        const overrides = getOverrides();
        if (id) {
          overrides[id] = nowCollapsed ? "collapsed" : "expanded";
          setOverrides(overrides);
        }
        applyCardState(card);
      });
      titleRow.appendChild(btn);
    }
    applyCardState(card);
  }

  function updateGlobalButton(btn) {
    const mode = getGlobalMode();
    const isCollapsed = mode === "collapsed";
    btn.textContent = isCollapsed ? "▾ Expand All Stats" : "▴ Compact View";
    btn.title = isCollapsed
      ? "Show live stats on every card"
      : "Collapse cards into compact launcher view";
  }

  function ensureGlobalToggle() {
    let btn = document.getElementById("widgets-global-toggle");
    if (!btn) {
      btn = document.createElement("button");
      btn.id = "widgets-global-toggle";
      btn.type = "button";
      btn.addEventListener("click", () => {
        const next = getGlobalMode() === "collapsed" ? "expanded" : "collapsed";
        setGlobalMode(next);
        setOverrides({});
        updateGlobalButton(btn);
        document.querySelectorAll(".service-card").forEach(applyCardState);
      });
      document.body.appendChild(btn);
    }
    updateGlobalButton(btn);
  }

  function scan() {
    ensureGlobalToggle();
    document.querySelectorAll(".service-card").forEach(enhanceCard);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", scan);
  } else {
    scan();
  }

  const observer = new MutationObserver(() => scan());
  observer.observe(document.documentElement, { childList: true, subtree: true });
})();
