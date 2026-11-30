// Injected into every page of the demo recording: a visible cursor, captions, title cards and a
// fast-forward badge. Headless Chrome draws no cursor of its own.
(() => {
  const css = `
  #demo-cursor{position:fixed;left:0;top:0;width:22px;height:22px;z-index:2147483647;pointer-events:none;
    transform:translate(-3px,-2px);filter:drop-shadow(0 2px 4px rgba(0,0,0,.5));transition:opacity .3s}
  .demo-ripple{position:fixed;width:36px;height:36px;margin:-18px 0 0 -18px;border-radius:50%;z-index:2147483646;
    pointer-events:none;border:2px solid #4c8dff;animation:demo-ripple .55s ease-out forwards}
  @keyframes demo-ripple{from{transform:scale(.3);opacity:1}to{transform:scale(1.4);opacity:0}}
  #demo-caption{position:fixed;left:50%;bottom:34px;z-index:2147483640;pointer-events:none;max-width:1000px;
    transform:translate(-50%,16px);opacity:0;transition:opacity .45s ease,transform .45s ease;
    background:rgba(12,14,18,.86);backdrop-filter:blur(8px);border:1px solid rgba(255,255,255,.12);
    border-radius:14px;padding:14px 22px;box-shadow:0 12px 40px rgba(0,0,0,.45);
    font:500 21px/1.35 Inter,-apple-system,"Segoe UI",sans-serif;color:#f2f4f7;text-align:center}
  #demo-caption.on{opacity:1;transform:translate(-50%,0)}
  #demo-caption small{display:block;margin-top:4px;font-size:15px;font-weight:400;color:#a9b1bd}
  #demo-caption b{color:#6ea2ff;font-weight:600}
  #demo-ff{position:fixed;top:14px;left:50%;transform:translateX(-50%);z-index:2147483641;pointer-events:none;
    opacity:0;transition:opacity .3s;background:#1d4ed8;color:#fff;border-radius:999px;padding:7px 16px;
    font:600 14px/1 Inter,-apple-system,sans-serif;box-shadow:0 6px 20px rgba(0,0,0,.4);display:flex;gap:10px;align-items:center}
  #demo-ff.on{opacity:1}
  #demo-ff span{font-weight:400;opacity:.85;font-variant-numeric:tabular-nums}
  #demo-card{position:fixed;inset:0;z-index:2147483645;display:flex;flex-direction:column;align-items:center;
    justify-content:center;gap:18px;opacity:0;pointer-events:none;transition:opacity .7s ease;
    background:radial-gradient(1200px 600px at 50% 40%,#16233d 0%,#0b0d12 60%);color:#f2f4f7;
    font-family:Inter,-apple-system,"Segoe UI",sans-serif;text-align:center}
  #demo-card.on{opacity:1}
  #demo-card .eyebrow{font-size:16px;letter-spacing:.18em;text-transform:uppercase;color:#6ea2ff;font-weight:600}
  #demo-card h1{margin:0;font-size:64px;font-weight:700;letter-spacing:-.02em}
  #demo-card p{margin:0;font-size:24px;color:#c3cad5;max-width:900px;line-height:1.4}
  #demo-card .tags{display:flex;gap:10px;flex-wrap:wrap;justify-content:center;margin-top:10px}
  #demo-card .tags span{border:1px solid rgba(255,255,255,.16);border-radius:999px;padding:7px 14px;font-size:15px;color:#c3cad5}
  #demo-card .url{margin-top:16px;font:500 18px ui-monospace,Menlo,monospace;color:#6ea2ff}
  #demo-card > *{opacity:0;transform:translateY(10px);transition:opacity .6s ease,transform .6s ease}
  #demo-card.on > *{opacity:1;transform:none}
  #demo-card.on > :nth-child(2){transition-delay:.15s} #demo-card.on > :nth-child(3){transition-delay:.3s}
  #demo-card.on > :nth-child(4){transition-delay:.45s} #demo-card.on > :nth-child(5){transition-delay:.6s}
  #demo-spot{position:fixed;z-index:2147483639;pointer-events:none;border-radius:12px;opacity:0;
    box-shadow:0 0 0 3px #4c8dff,0 0 0 9999px rgba(0,0,0,.45);transition:opacity .4s,left .4s,top .4s,width .4s,height .4s}
  #demo-spot.on{opacity:1}`;

  const mount = () => {
    if (document.getElementById("demo-cursor")) return;
    const style = document.createElement("style");
    style.textContent = css;
    document.head.appendChild(style);
    document.body.insertAdjacentHTML(
      "beforeend",
      `<svg id="demo-cursor" viewBox="0 0 24 24"><path d="M3 2l7.5 19 2.6-7.9L21 10.5z" fill="#fff" stroke="#111" stroke-width="1.4" stroke-linejoin="round"/></svg>
       <div id="demo-caption"></div><div id="demo-ff"></div><div id="demo-card"></div><div id="demo-spot"></div>`,
    );
    const cur = document.getElementById("demo-cursor");
    const pos = window.__demoPos || { x: 720, y: 420 };
    cur.style.left = pos.x + "px";
    cur.style.top = pos.y + "px";
    document.addEventListener("mousemove", (e) => {
      window.__demoPos = { x: e.clientX, y: e.clientY };
      cur.style.left = e.clientX + "px";
      cur.style.top = e.clientY + "px";
    }, true);
    document.addEventListener("mousedown", (e) => {
      const r = document.createElement("div");
      r.className = "demo-ripple";
      r.style.left = e.clientX + "px";
      r.style.top = e.clientY + "px";
      document.body.appendChild(r);
      setTimeout(() => r.remove(), 600);
    }, true);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();

  window.__cap = (title, sub) => {
    const el = document.getElementById("demo-caption");
    if (!title) return el.classList.remove("on");
    const show = () => {
      el.innerHTML = title + (sub ? `<small>${sub}</small>` : "");
      el.classList.add("on");
    };
    if (el.classList.contains("on")) {
      el.classList.remove("on");
      setTimeout(show, 350);
    } else show();
  };

  let ffTimer;
  window.__ff = (label) => {
    const el = document.getElementById("demo-ff");
    clearInterval(ffTimer);
    if (!label) return el.classList.remove("on");
    const start = Date.now();
    const tick = () => {
      const s = Math.floor((Date.now() - start) / 1000);
      el.innerHTML = `⏩ ${label} <span>real time ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}</span>`;
    };
    tick();
    ffTimer = setInterval(tick, 250);
    el.classList.add("on");
  };

  window.__card = (html) => {
    const el = document.getElementById("demo-card");
    document.getElementById("demo-cursor").style.opacity = html ? "0" : "1";
    if (!html) return el.classList.remove("on");
    el.innerHTML = html;
    requestAnimationFrame(() => requestAnimationFrame(() => el.classList.add("on")));
  };

  window.__spot = (selector, pad = 8) => {
    const el = document.getElementById("demo-spot");
    const target = selector && document.querySelector(selector);
    if (!target) return el.classList.remove("on");
    const r = target.getBoundingClientRect();
    Object.assign(el.style, { left: r.left - pad + "px", top: r.top - pad + "px", width: r.width + 2 * pad + "px", height: r.height + 2 * pad + "px" });
    el.classList.add("on");
  };
})();
