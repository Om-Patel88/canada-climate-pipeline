let tip = null;
let touchOwner = null;

function el() {
  if (!tip) {
    tip = document.createElement("div");
    tip.className = "tooltip";
    tip.setAttribute("role", "status");
    tip.hidden = true;
    document.body.appendChild(tip);
    // on touch screens the tooltip stays until you tap somewhere else
    document.addEventListener("pointerdown", (e) => {
      if (touchOwner && !touchOwner.contains(e.target)) hide();
    });
    window.addEventListener("scroll", () => { if (!touchOwner) hide(); }, { passive: true });
  }
  return tip;
}

export function show(html, x, y) {
  const t = el();
  t.innerHTML = html;
  t.hidden = false;
  const pad = 12;
  const w = t.offsetWidth;
  const h = t.offsetHeight;
  let left = x + pad;
  if (left + w > window.innerWidth - 8) left = x - w - pad;
  left = Math.max(8, left);
  let top = y - h - pad;
  if (top < 8) top = y + pad;
  t.style.left = `${left}px`;
  t.style.top = `${top}px`;
}

export function hide() {
  if (tip) tip.hidden = true;
  touchOwner = null;
}

// Wires pointer events on an SVG overlay. onMove gets [x, y] in the overlay's
// coordinate space plus the event, and returns tooltip html (or null to hide).
export function hover(overlay, d3, onMove, onLeave) {
  const node = overlay.node();
  overlay
    .on("pointermove pointerdown", (event) => {
      const [px, py] = d3.pointer(event, node);
      const html = onMove(px, py, event);
      if (html) {
        if (event.pointerType === "touch") touchOwner = node.closest("svg");
        show(html, event.clientX, event.clientY);
      } else {
        hide();
        if (onLeave) onLeave();
      }
    })
    .on("pointerleave", (event) => {
      if (event.pointerType === "touch") return;
      hide();
      if (onLeave) onLeave();
    });
}
