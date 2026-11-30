/* Fonix front-end behaviour (Alpine.js components + small vanilla helpers). */
(function () {
  "use strict";

  // ------------------------------------------------------------------ utils
  const CYR = {
    а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ё: "yo", ж: "j", з: "z", и: "i", й: "y", к: "k",
    л: "l", м: "m", н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "x", ц: "ts",
    ч: "ch", ш: "sh", щ: "sh", ъ: "", ы: "i", ь: "", э: "e", ю: "yu", я: "ya", ў: "o", қ: "q", ғ: "g", ҳ: "h",
  };
  const FOLD = { maks: "max", plyus: "plus", layt: "lite", nout: "note", galaksi: "galaxy", gb: "" };

  function norm(text) {
    let t = String(text || "").toLowerCase().replace(/['`ʻʼ‘’]/g, "");
    t = Array.from(t).map((c) => (CYR[c] !== undefined ? CYR[c] : c)).join("");
    t = t.replace(/\+/g, " plus ").replace(/(\d)([a-z]{2,})/g, "$1 $2").replace(/[^a-z0-9 ]+/g, " ");
    return t.split(/\s+/).map((w) => (FOLD[w] !== undefined ? FOLD[w] : w)).filter(Boolean).join(" ");
  }

  function csrf() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : document.querySelector("meta[name=csrf-token]")?.content || "";
  }

  function formatThousands(value) {
    const digits = String(value || "").replace(/\D/g, "").replace(/^0+(?=\d)/, "");
    return digits.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  }

  function formatUzPhone(value) {
    let d = String(value || "").replace(/\D/g, "");
    if (d.startsWith("998")) d = d.slice(3);
    d = d.slice(0, 9);
    let out = "+998";
    if (d.length) out += " " + d.slice(0, 2);
    if (d.length > 2) out += " " + d.slice(2, 5);
    if (d.length > 5) out += "-" + d.slice(5, 7);
    if (d.length > 7) out += "-" + d.slice(7, 9);
    return out;
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  // Minimal, safe markdown: escape first, then add bold/italic/links/lists.
  function miniMarkdown(src) {
    const lines = escapeHtml(src || "").split(/\r?\n/);
    let html = "", list = null;
    const inline = (s) =>
      s
        .replace(/\[([^\]]+)\]\(((?:https?:\/\/|\/)[^\s)]+)\)/g, (m, text, url) => {
          const external = /^https?:/.test(url) && !url.startsWith(location.origin);
          return `<a href="${url}"${external ? ' target="_blank" rel="noopener nofollow"' : ""}>${text}</a>`;
        })
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/(^|[\s(])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
        .replace(/`([^`]+)`/g, "<code>$1</code>");
    const close = () => { if (list) { html += `</${list}>`; list = null; } };
    for (const raw of lines) {
      const line = raw.trimEnd();
      let m;
      if ((m = line.match(/^\s*[-*•]\s+(.*)$/))) {
        if (list !== "ul") { close(); html += "<ul>"; list = "ul"; }
        html += `<li>${inline(m[1])}</li>`;
      } else if ((m = line.match(/^\s*\d+[.)]\s+(.*)$/))) {
        if (list !== "ol") { close(); html += "<ol>"; list = "ol"; }
        html += `<li>${inline(m[1])}</li>`;
      } else if ((m = line.match(/^#{1,4}\s+(.*)$/))) {
        close(); html += `<h4>${inline(m[1])}</h4>`;
      } else if (line.trim() === "") {
        close();
      } else {
        close(); html += `<p>${inline(line)}</p>`;
      }
    }
    close();
    return html;
  }

  async function copyText(text) {
    try { await navigator.clipboard.writeText(text); return true; } catch (e) {
      const ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select();
      try { document.execCommand("copy"); } catch (_) {} ta.remove(); return true;
    }
  }

  window.Fonix = { norm, csrf, formatThousands, formatUzPhone, miniMarkdown, copyText, escapeHtml };

  // ----------------------------------------------------------- Leaflet maps
  const TILE_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
  const TILE_ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';

  function pinIcon() {
    return L.divIcon({ className: "", html: '<div class="fonix-pin"></div>', iconSize: [34, 34], iconAnchor: [17, 34] });
  }

  function makeMap(el, lat, lng, zoom) {
    const map = L.map(el, { scrollWheelZoom: false, zoomControl: true, attributionControl: true }).setView([lat, lng], zoom);
    L.tileLayer(TILE_URL, { maxZoom: 19, attribution: TILE_ATTR }).addTo(map);
    map.on("focus", () => map.scrollWheelZoom.enable());
    map.on("blur", () => map.scrollWheelZoom.disable());
    return map;
  }

  // Read-only map on listing / store pages
  window.fonixAreaMap = function (el) {
    if (!window.L || !el) return;
    const lat = parseFloat(el.dataset.lat), lng = parseFloat(el.dataset.lng);
    if (isNaN(lat) || isNaN(lng)) return;
    const exact = el.dataset.exact === "1";
    const map = makeMap(el, lat, lng, exact ? 16 : 14);
    if (exact) {
      L.marker([lat, lng], { icon: pinIcon() }).addTo(map).bindPopup(escapeHtml(el.dataset.label || ""));
    } else {
      L.circle([lat, lng], { radius: 500, color: "#ff5a1f", weight: 2, fillColor: "#ff5a1f", fillOpacity: 0.15 }).addTo(map);
    }
  };

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-area-map]").forEach((el) => window.fonixAreaMap(el));
    document.querySelectorAll("[data-phone-input]").forEach((input) => {
      const handler = () => { if (input.value.trim()) input.value = formatUzPhone(input.value); };
      input.addEventListener("input", handler);
      input.addEventListener("focus", () => { if (!input.value) input.value = "+998 "; });
      if (input.value) handler();
    });
    document.querySelectorAll("[data-price-input]").forEach((input) => {
      const handler = () => { input.value = formatThousands(input.value); };
      input.addEventListener("input", handler);
      handler();
    });
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
      form.addEventListener("submit", (e) => { if (!confirm(form.dataset.confirm)) e.preventDefault(); });
    });
  });

  // ------------------------------------------------------- Alpine components
  document.addEventListener("alpine:init", () => {
    const Alpine = window.Alpine;

    Alpine.store("toast", {
      items: [],
      show(text, kind = "success") {
        const id = Date.now() + Math.random();
        this.items.push({ id, text, kind });
        setTimeout(() => (this.items = this.items.filter((t) => t.id !== id)), 3200);
      },
    });

    // Header search with alias-aware suggestions
    Alpine.data("searchBox", (initial = "") => ({
      q: initial, results: [], open: false, active: -1, timer: null,
      fetch() {
        clearTimeout(this.timer);
        if (this.q.trim().length < 2) { this.results = []; this.open = false; return; }
        this.timer = setTimeout(async () => {
          try {
            const r = await fetch(`${this.$el.dataset.url}?q=${encodeURIComponent(this.q)}`);
            const data = await r.json();
            this.results = data.results || []; this.active = -1; this.open = this.results.length > 0;
          } catch (_) { this.results = []; }
        }, 160);
      },
      move(d) { if (!this.open) return; this.active = (this.active + d + this.results.length) % this.results.length; },
      choose(item) {
        const base = this.$el.dataset.list;
        if (item.type === "model") location.href = `${base}?model=${item.id}`;
        else location.href = `${base}?q=${encodeURIComponent(item.label)}`;
      },
      submit(e) { if (this.open && this.active >= 0) { e.preventDefault(); this.choose(this.results[this.active]); } },
    }));

    // "Bog'lanish" — reveal seller contacts
    Alpine.data("contactReveal", (url) => ({
      loading: false, data: null, error: false,
      async reveal() {
        if (this.data || this.loading) return;
        this.loading = true;
        try {
          const r = await fetch(url, { headers: { Accept: "application/json" } });
          if (!r.ok) throw new Error();
          this.data = await r.json();
        } catch (_) { this.error = true; } finally { this.loading = false; }
      },
      async copy() { if (this.data) { await copyText(this.data.phone); Alpine.store("toast").show(this.$el.dataset.copied || "Copied"); } },
    }));

    // Favorite toggle (heart)
    Alpine.data("favorite", (url, initial, authed, loginUrl) => ({
      on: !!initial, busy: false,
      async toggle() {
        if (!authed) { location.href = loginUrl; return; }
        if (this.busy) return;
        this.busy = true; this.on = !this.on;
        try {
          const r = await fetch(url, { method: "POST", headers: { "X-CSRFToken": csrf(), Accept: "application/json" } });
          const data = await r.json();
          this.on = data.favorite;
          window.dispatchEvent(new CustomEvent("favorites-changed", { detail: data.count }));
        } catch (_) { this.on = !this.on; } finally { this.busy = false; }
      },
    }));

    // Listing photo gallery with swipe + lightbox
    Alpine.data("gallery", (count) => ({
      index: 0, count, lightbox: false,
      go(i) { this.index = (i + this.count) % this.count; this.scrollTo(); },
      next() { this.go(this.index + 1); },
      prev() { this.go(this.index - 1); },
      scrollTo() { const track = this.$refs.track; if (track) track.scrollTo({ left: track.clientWidth * this.index, behavior: "smooth" }); },
      onScroll() { const t = this.$refs.track; if (t) this.index = Math.round(t.scrollLeft / t.clientWidth); },
    }));

    // Registration: username suggestion + availability, phone mask
    Alpine.data("registerForm", (checkUrl) => ({
      fullName: "", email: "", username: "", touched: false, status: null, message: "", timer: null,
      init() {
        this.fullName = this.$refs.fullName?.value || "";
        this.email = this.$refs.email?.value || "";
        this.username = this.clean(this.$refs.username?.value || "");
        this.touched = !!this.username;
        if (!this.username) this.suggest();
      },
      onIdentity() { if (!this.touched) this.suggest(); },
      // Browsers sometimes autofill the e-mail here: keep only the part before "@".
      clean(v) { return String(v || "").split("@")[0].toLowerCase().replace(/[^a-z0-9_.]/g, "").slice(0, 30); },
      onUsername() { this.touched = true; this.username = this.clean(this.username); this.check(); },
      query() { return `${checkUrl}?full_name=${encodeURIComponent(this.fullName)}&email=${encodeURIComponent(this.email)}&username=${encodeURIComponent(this.touched ? this.username : "")}`; },
      suggest() {
        clearTimeout(this.timer);
        this.timer = setTimeout(async () => {
          if (!this.fullName && !this.email) return;
          const r = await fetch(this.query()); const d = await r.json();
          if (!this.touched && d.suggestion) { this.username = d.suggestion; this.status = true; this.message = ""; }
        }, 250);
      },
      check() {
        clearTimeout(this.timer);
        this.timer = setTimeout(async () => {
          if (!this.username) { this.status = null; this.message = ""; return; }
          const r = await fetch(this.query()); const d = await r.json();
          this.status = d.ok; this.message = d.message || "";
          if (d.ok === false && d.suggestion) this.message += ` → ${d.suggestion}`;
        }, 300);
      },
      useSuggestion() { this.touched = false; this.suggest(); },
    }));

    // Listing create / edit form
    Alpine.data("listingForm", (cfg) => ({
      catalog: cfg.catalog, regions: cfg.regions, isOfficial: cfg.isOfficial, storeLocation: cfg.storeLocation,
      brand: cfg.initial.brand || "", model: cfg.initial.model || "", custom: !!cfg.initial.custom,
      region: cfg.initial.region || "", district: cfg.initial.district || "",
      ram: cfg.initial.ram || "", storage: cfg.initial.storage || "", condition: cfg.initial.condition || "",
      lat: cfg.initial.lat || "", lng: cfg.initial.lng || "",
      combos: { brand: { open: false, q: "", active: 0 }, model: { open: false, q: "", active: 0 }, region: { open: false, q: "", active: 0 }, district: { open: false, q: "", active: 0 } },
      existing: cfg.existing || [], removed: [], cover: "", newFiles: [], maxPhotos: cfg.maxPhotos, dragging: false,
      map: null, marker: null, circle: null,
      init() {
        this.$nextTick(() => this.initMap());
        this.$watch("district", () => this.centerOnDistrict());
      },
      // --- generic combobox helpers
      options(name) {
        if (name === "brand") return this.catalog.brands.map((b) => ({ id: b.id, label: b.name, terms: b.terms }));
        if (name === "model") return this.catalog.models.filter((m) => String(m.brand) === String(this.brand)).map((m) => ({ id: m.id, label: m.name, terms: m.terms, sub: m.year || "" }));
        if (name === "region") return this.regions.map((r) => ({ id: r.id, label: r.name, terms: norm(r.name) }));
        if (name === "district") { const r = this.regions.find((x) => String(x.id) === String(this.region)); return r ? r.districts.map((d) => ({ id: d.id, label: d.name, terms: norm(d.name) })) : []; }
        return [];
      },
      filtered(name) {
        const q = norm(this.combos[name].q);
        const opts = this.options(name);
        if (!q) return opts;
        return opts.filter((o) => norm(o.label).includes(q) || (o.terms || "").includes(q));
      },
      labelFor(name) {
        const id = this[name];
        if (name === "model" && this.custom) return cfg.otherLabel;
        const o = this.options(name).find((x) => String(x.id) === String(id));
        return o ? o.label : "";
      },
      openCombo(name) {
        if ((name === "model" && !this.brand) || (name === "district" && !this.region)) return;
        Object.keys(this.combos).forEach((k) => (this.combos[k].open = k === name ? !this.combos[k].open : false));
        this.combos[name].q = ""; this.combos[name].active = 0;
        setTimeout(() => this.$refs[`${name}Search`]?.focus(), 60);
      },
      pick(name, opt) {
        this[name] = opt ? String(opt.id) : "";
        this.combos[name].open = false;
        if (name === "brand") { this.model = ""; this.custom = false; }
        if (name === "model") { this.custom = false; }
        if (name === "region") { this.district = ""; }
      },
      pickOther() { this.model = ""; this.custom = true; this.combos.model.open = false; this.$nextTick(() => this.$refs.customModel?.focus()); },
      keyNav(name, e) {
        const list = this.filtered(name);
        const c = this.combos[name];
        if (e.key === "ArrowDown") { e.preventDefault(); c.active = Math.min(c.active + 1, list.length - 1); }
        else if (e.key === "ArrowUp") { e.preventDefault(); c.active = Math.max(c.active - 1, 0); }
        else if (e.key === "Enter") { e.preventDefault(); if (list[c.active]) this.pick(name, list[c.active]); else if (name === "model") this.pickOther(); }
        else if (e.key === "Escape") { c.open = false; }
      },
      get memoryOptions() {
        const m = this.catalog.models.find((x) => String(x.id) === String(this.model));
        return m ? m.mem : [];
      },
      pickMemory(pair) { const [r, s] = pair.split("/"); this.ram = r.trim(); this.storage = s.trim(); },
      isMemory(pair) { const [r, s] = pair.split("/"); return String(this.ram) === r.trim() && String(this.storage) === s.trim(); },
      memLabel(pair) { const [r, s] = pair.split("/").map((x) => x.trim()); return `${r}/${+s >= 1024 ? +s / 1024 + "TB" : s + "GB"}`; },
      // --- photos
      get photoCount() { return this.existing.filter((i) => !this.removed.includes(i.id)).length + this.newFiles.length; },
      addFiles(fileList) {
        const room = this.maxPhotos - this.photoCount;
        Array.from(fileList).slice(0, Math.max(room, 0)).forEach((file) => {
          const previewable = /^image\/(jpeg|png|webp|gif|avif|bmp)$/.test(file.type);
          this.newFiles.push({ file, url: previewable ? URL.createObjectURL(file) : "", name: file.name, size: file.size });
        });
        this.syncInput();
      },
      removeNew(i) { const f = this.newFiles[i]; if (f.url) URL.revokeObjectURL(f.url); this.newFiles.splice(i, 1); this.syncInput(); },
      toggleRemove(id) { this.removed = this.removed.includes(id) ? this.removed.filter((x) => x !== id) : [...this.removed, id]; if (this.cover === String(id)) this.cover = ""; },
      makeCover(id) { this.cover = String(id); },
      syncInput() {
        const dt = new DataTransfer();
        this.newFiles.forEach((f) => dt.items.add(f.file));
        this.$refs.photos.files = dt.files;
      },
      onDrop(e) { this.dragging = false; if (e.dataTransfer?.files?.length) this.addFiles(e.dataTransfer.files); },
      humanSize(b) { return b > 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.round(b / 1024) + " KB"; },
      // --- map
      currentDistrict() { const r = this.regions.find((x) => String(x.id) === String(this.region)); return r?.districts.find((d) => String(d.id) === String(this.district)); },
      initMap() {
        if (!window.L || !this.$refs.map) return;
        const d = this.currentDistrict();
        const start = this.lat && this.lng ? [parseFloat(this.lat), parseFloat(this.lng)] : d ? [d.lat, d.lng] : [41.311, 69.279];
        this.map = makeMap(this.$refs.map, start[0], start[1], this.lat || d ? 14 : 11);
        this.map.on("click", (e) => this.setPoint(e.latlng.lat, e.latlng.lng));
        if (this.lat && this.lng) this.drawPoint(parseFloat(this.lat), parseFloat(this.lng));
      },
      centerOnDistrict() {
        const d = this.currentDistrict();
        if (!d || !this.map) return;
        this.map.setView([d.lat, d.lng], 14);
        this.setPoint(d.lat, d.lng);
      },
      useStore() { if (this.storeLocation) { this.setPoint(this.storeLocation.lat, this.storeLocation.lng); this.map.setView([this.storeLocation.lat, this.storeLocation.lng], 16); } },
      setPoint(lat, lng) { this.lat = lat.toFixed(6); this.lng = lng.toFixed(6); this.drawPoint(lat, lng); },
      drawPoint(lat, lng) {
        if (!this.map) return;
        if (this.isOfficial) {
          if (!this.marker) {
            this.marker = L.marker([lat, lng], { icon: pinIcon(), draggable: true }).addTo(this.map);
            this.marker.on("dragend", () => { const p = this.marker.getLatLng(); this.lat = p.lat.toFixed(6); this.lng = p.lng.toFixed(6); });
          } else this.marker.setLatLng([lat, lng]);
        } else {
          if (!this.circle) this.circle = L.circle([lat, lng], { radius: 500, color: "#ff5a1f", weight: 2, fillOpacity: 0.15 }).addTo(this.map);
          else this.circle.setLatLng([lat, lng]);
        }
      },
    }));

    // Store profile: exact pin picker
    Alpine.data("pinPicker", (lat, lng) => ({
      lat: lat || "", lng: lng || "", map: null, marker: null,
      init() {
        this.$nextTick(() => {
          if (!window.L) return;
          const has = this.lat && this.lng;
          const start = has ? [parseFloat(this.lat), parseFloat(this.lng)] : [41.311, 69.279];
          this.map = makeMap(this.$refs.map, start[0], start[1], has ? 16 : 12);
          if (has) this.place(start[0], start[1]);
          this.map.on("click", (e) => this.place(e.latlng.lat, e.latlng.lng));
        });
      },
      place(lat, lng) {
        this.lat = lat.toFixed(6); this.lng = lng.toFixed(6);
        if (!this.marker) {
          this.marker = L.marker([lat, lng], { icon: pinIcon(), draggable: true }).addTo(this.map);
          this.marker.on("dragend", () => { const p = this.marker.getLatLng(); this.lat = p.lat.toFixed(6); this.lng = p.lng.toFixed(6); });
        } else this.marker.setLatLng([lat, lng]);
      },
      locate() {
        if (!navigator.geolocation) return;
        navigator.geolocation.getCurrentPosition((pos) => { this.place(pos.coords.latitude, pos.coords.longitude); this.map.setView([pos.coords.latitude, pos.coords.longitude], 17); });
      },
      clear() { this.lat = ""; this.lng = ""; if (this.marker) { this.map.removeLayer(this.marker); this.marker = null; } },
    }));

    // Filters (sidebar / mobile drawer)
    Alpine.data("filters", (regions, initialRegion, initialDistrict) => ({
      drawer: false, regions, region: initialRegion || "", district: initialDistrict || "",
      get districts() { const r = this.regions.find((x) => x.slug === this.region); return r ? r.districts : []; },
    }));

    // Floating AI shopping assistant
    Alpine.data("assistant", (cfg) => ({
      open: false, input: "", sending: false, messages: [], authed: cfg.authed, listingId: cfg.listingId,
      init() {
        try { this.messages = JSON.parse(sessionStorage.getItem("fonix-ai") || "[]"); } catch (_) { this.messages = []; }
        this.$watch("messages", (v) => { try { sessionStorage.setItem("fonix-ai", JSON.stringify(v.slice(-30))); } catch (_) {} });
        window.addEventListener("open-assistant", (e) => { this.open = true; if (e.detail) { this.input = e.detail; this.$nextTick(() => this.send()); } });
      },
      toggle() { this.open = !this.open; if (this.open) this.$nextTick(() => { this.scroll(); this.$refs.input?.focus(); }); },
      scroll() { const box = this.$refs.scroller; if (box) box.scrollTop = box.scrollHeight; },
      render(text) { return miniMarkdown(text); },
      price(v) { return formatThousands(v) + " " + cfg.currency; },
      clear() { this.messages = []; },
      ask(text) { this.input = text; this.send(); },
      async send() {
        const text = this.input.trim();
        if (!text || this.sending) return;
        if (!this.authed) { this.messages.push({ role: "user", content: text }, { role: "system", content: "login" }); this.input = ""; this.$nextTick(() => this.scroll()); return; }
        this.messages.push({ role: "user", content: text });
        this.input = ""; this.sending = true; this.$nextTick(() => this.scroll());
        const history = this.messages.filter((m) => m.role === "user" || m.role === "assistant").slice(-10).map((m) => ({ role: m.role, content: m.content }));
        try {
          const r = await fetch(cfg.url, {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
            body: JSON.stringify({ messages: history, listing_id: this.listingId }),
          });
          const data = await r.json();
          if (r.status === 401) { this.authed = false; this.messages.push({ role: "system", content: "login" }); }
          else if (!r.ok) this.messages.push({ role: "error", content: data.message || cfg.errorText });
          else this.messages.push({ role: "assistant", content: data.reply, listings: data.listings || [] });
        } catch (_) {
          this.messages.push({ role: "error", content: cfg.errorText });
        } finally {
          this.sending = false; this.$nextTick(() => this.scroll());
        }
      },
    }));
  });
})();
