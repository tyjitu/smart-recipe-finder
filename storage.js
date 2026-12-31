// The key is scoped by the browser to this app's origin and browser profile.
export default function ({ data, setStateValue }) {
  const key = "smart-recipe-finder.profile.v1";
  const send = (value) => setStateValue("snapshot", {
    id: crypto.randomUUID?.() ?? String(Date.now() + Math.random()), ...value
  });
  function read() {
    let raw;
    try { raw = localStorage.getItem(key); }
    catch { send({failed: true}); return; }
    let profile = {};
    try { profile = JSON.parse(raw || "{}"); }
    catch { /* An unreadable save must not prevent browsing. */ }
    send({profile});
  }
  if (data.write) {
    try { localStorage.setItem(key, JSON.stringify(data.profile)); }
    catch { send({failed: true}); }
  } else if (data.load) {
    read();
  }
  function changed(event) {
    if (event.key === key || event.key === null) read();
  }
  window.addEventListener("storage", changed);
  return () => window.removeEventListener("storage", changed);
}
