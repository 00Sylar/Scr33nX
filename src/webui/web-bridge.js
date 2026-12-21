/* web-bridge.js — browser mode only (served by webserver.py, never loaded
   in the desktop window). Stands in for window.pywebview.api: every
   API.method(...args) becomes POST /bridge/method with the args as JSON, so
   app.js runs unchanged in Chrome/Safari on this PC or a phone. */
(function () {
  let down = false;
  function setDown(v) {
    if (v === down) return;
    down = v;
    document.documentElement.classList.toggle("sx-offline", v);
  }
  const call = (name) => async (...args) => {
    let r;
    try {
      r = await fetch("/bridge/" + name, {
        method: "POST",
        headers: { "X-Scr33nX": "1", "Content-Type": "application/json" },
        body: JSON.stringify(args),
      });
    } catch (e) {
      setDown(true);                     // app closed or Wi-Fi dropped
      throw e;
    }
    setDown(false);
    if (r.status === 403) {              // access key changed / revoked
      location.reload();
      throw new Error("not authorized");
    }
    const txt = await r.text();
    if (!r.ok) {
      let msg = txt;
      try { msg = JSON.parse(txt).error || txt; } catch (_) {}
      throw new Error(`${name}: ${msg}`);
    }
    return txt ? JSON.parse(txt) : null;
  };
  const cache = {};
  const api = new Proxy({}, {
    get(_, k) {
      if (typeof k !== "string" || k === "then") return undefined;
      return cache[k] || (cache[k] = call(k));
    },
  });
  window.pywebview = { api };
  document.addEventListener("DOMContentLoaded", () =>
    window.dispatchEvent(new Event("pywebviewready")));
})();
