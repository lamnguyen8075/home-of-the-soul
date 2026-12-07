/* Ghi mỗi lượt xem vào Supabase (cùng dự án với daddy-gallery): trang, thời gian đọc, IP, nơi ở. */
(function () {
  fetch("config.json").then(function (r) { return r.ok ? r.json() : null; }).then(function (cfg) {
    if (!cfg || !cfg.url || !cfg.key) return;
    start(cfg);
  }).catch(function () {});

  function start(cfg) {
  try {
    if (navigator.doNotTrack === "1" || window.doNotTrack === "1") return;
    if (localStorage.getItem("nt_owner")) return;
    if (/^(localhost|127\.|\[::1\])/.test(location.hostname) && !/[?&]track=1/.test(location.search)) return;

    var rnd = function () { return Math.random().toString(36).slice(2, 10) + Date.now().toString(36); };
    var vid = localStorage.getItem("nt_vid");
    if (!vid) { vid = rnd(); localStorage.setItem("nt_vid", vid); }
    var ref = "";
    try { ref = document.referrer ? new URL(document.referrer).hostname : ""; } catch (e) {}
    if (ref === location.hostname) ref = "";

    var base = cfg.url.replace(/\/$/, "") + "/rest/v1/tin_luot_xem";
    var headers = {
      apikey: cfg.key,
      Authorization: "Bearer " + cfg.key,
      "Content-Type": "application/json"
    };
    var rowId = null;
    var started = Date.now();
    var sent = false;

    function seconds() { return Math.max(0, Math.min(7200, Math.round((Date.now() - started) / 1000))); }

    function saveTime() {
      if (!rowId || sent) return;
      sent = true;
      fetch(base + "?id=eq." + rowId, {
        method: "PATCH",
        headers: headers,
        body: JSON.stringify({ seconds: seconds() }),
        keepalive: true,
        mode: "cors"
      }).catch(function () {});
    }

    function record(place) {
      fetch(base, {
        method: "POST",
        headers: Object.assign({ Prefer: "return=representation" }, headers),
        body: JSON.stringify({
          path: (function () {
            var p = location.pathname || "/";
            var name = p.split("/").filter(Boolean).pop() || "";
            if (!name || name === "index.html") return "/";
            return "/" + name;
          })(),
          ref: ref || null,
          vid: vid,
          seconds: 0,
          ip: place.ip,
          location: place.location,
          country: place.country,
          city: place.city
        }),
        mode: "cors"
      }).then(function (r) { return r.ok ? r.json() : null; }).then(function (rows) {
        if (rows && rows[0]) rowId = rows[0].id;
      }).catch(function () {});
    }

    fetch("https://ipwho.is/").then(function (r) { return r.json(); }).then(function (body) {
      if (!body || body.success === false) return record({ ip: null, location: null, country: null, city: null });
      var bits = [body.city, body.region, body.country].filter(Boolean);
      var lat = typeof body.latitude === "number" ? body.latitude.toFixed(4) : "";
      var lon = typeof body.longitude === "number" ? body.longitude.toFixed(4) : "";
      if (lat && lon) bits.push(lat + ", " + lon);
      record({
        ip: typeof body.ip === "string" ? body.ip : null,
        location: bits.join(", ") || null,
        country: body.country_code || null,
        city: body.city || null
      });
    }).catch(function () { record({ ip: null, location: null, country: null, city: null }); });

    document.addEventListener("visibilitychange", function () { if (document.visibilityState === "hidden") saveTime(); });
    window.addEventListener("pagehide", saveTime);
  } catch (e) {}
  }
})();
