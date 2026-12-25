// Shared by the scenes. Everything here is a function of timeline time: no clock, no Math.random.
window.film = {
  // Numbers in [0, 1) from a seed (mulberry32).
  rng(seed) {
    return () => {
      seed = (seed + 0x6d2b79f5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  },

  // The camera that puts painting point (px, py) at screen point (sx, sy).
  cam(px, py, scale, sx = 960, sy = 540) {
    return { x: sx - px * scale, y: sy - py * scale, scale };
  },

  // A lamp that catches: a few uneven flashes, then steady at `to`.
  flicker(tl, target, at, seed = 1, to = 1) {
    const next = film.rng(seed);
    let t = at;
    for (const level of [0.7, 0.05, 0.9, 0.25]) {
      tl.set(target, { opacity: level * to }, t);
      t += 0.03 + next() * 0.05;
    }
    tl.set(target, { opacity: to }, t);
  },

  // Split an element's text into <span class="w"> words; an element inside it keeps its own class.
  words(el) {
    for (const node of [...el.childNodes]) {
      if (node.nodeType === 1 && node.tagName !== "BR") film.words(node);
      if (node.nodeType !== 3) continue;
      const parts = node.textContent.split(/(\s+)/).map((part) => {
        if (!part.trim()) return part;
        const span = document.createElement("span");
        span.className = "w";
        span.textContent = part;
        return span;
      });
      node.replaceWith(...parts);
    }
    return el.querySelectorAll(".w");
  },

  // The same for letters: <span class="c">. Used where text is typed.
  letters(el) {
    const spans = [...el.textContent].map((char) => {
      const span = document.createElement("span");
      span.className = "c";
      span.textContent = char;
      return span;
    });
    el.replaceChildren(...spans);
    return spans;
  },

  // The CSS matrix3d that lays a w x h box onto four points: top left, top right, bottom right, bottom left.
  quad(w, h, [[x0, y0], [x1, y1], [x2, y2], [x3, y3]]) {
    const dx1 = x1 - x2, dx2 = x3 - x2, dx3 = x0 - x1 + x2 - x3;
    const dy1 = y1 - y2, dy2 = y3 - y2, dy3 = y0 - y1 + y2 - y3;
    const det = dx1 * dy2 - dx2 * dy1;
    const g = (dx3 * dy2 - dx2 * dy3) / det, k = (dx1 * dy3 - dx3 * dy1) / det;
    const m = [
      (x1 - x0 + g * x1) / w, (y1 - y0 + g * y1) / w, 0, g / w,
      (x3 - x0 + k * x3) / h, (y3 - y0 + k * y3) / h, 0, k / h,
      0, 0, 1, 0,
      x0, y0, 0, 1,
    ];
    return `matrix3d(${m.map((n) => +n.toFixed(9)).join(",")})`;
  },

  // Call draw(t) with the scene's time on every seek, by tweening a property that draws when it is set.
  onTime(tl, duration, draw) {
    const clock = { now: 0, get t() { return this.now; }, set t(v) { this.now = v; draw(v); } };
    tl.fromTo(clock, { t: 0 }, { t: duration, duration, ease: "none" }, 0);
    draw(0);
  },

  // Move a w x h element from one four-cornered place to the next. `first` is where it starts; each move is
  // { at, for, to, ease }, with the corners in the order film.quad takes them.
  lay(tl, duration, el, w, h, first, moves) {
    film.onTime(tl, duration, (t) => {
      let place = first;
      for (const move of moves) {
        if (t < move.at) break;
        const p = gsap.parseEase(move.ease)(Math.min(1, (t - move.at) / move.for));
        place = place.map((from, i) => from.map((v, axis) => v + (move.to[i][axis] - v) * p));
      }
      el.style.transform = film.quad(w, h, place);
    });
  },

  // The corners of an upright box, and of four painting points seen through a camera.
  box(x, y, w, h) {
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]];
  },
  seen(cam, points) {
    return points.map(([x, y]) => [cam.x + x * cam.scale, cam.y + y * cam.scale]);
  },

  // Welding. Each weld is { x, y, from, to, seed, size }; the canvas is in painting pixels, times `res`.
  welds(tl, duration, canvas, welds, res = 2) {
    const ctx = canvas.getContext("2d");
    const RATE = 90; // sparks a second
    const sparks = welds.map((weld) => {
      const next = film.rng(weld.seed);
      return Array.from({ length: Math.ceil((weld.to - weld.from) * RATE) }, (_, i) => ({
        born: weld.from + (i + next()) / RATE,
        life: 0.18 + next() * next() * 0.6,
        angle: -Math.PI * (0.02 + next() * 0.96),
        speed: (90 + next() * 330) * weld.size,
        hot: next(),
      }));
    });
    film.onTime(tl, duration, (t) => {
      ctx.setTransform(res, 0, 0, res, 0, 0);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.globalCompositeOperation = "lighter";
      ctx.lineCap = "round";
      welds.forEach((weld, w) => {
        const power = film.arc(weld, t);
        if (power > 0) {
          const r = (34 + 62 * power) * weld.size;
          const glow = ctx.createRadialGradient(weld.x, weld.y, 0, weld.x, weld.y, r);
          glow.addColorStop(0, `rgba(255,255,255,${power})`);
          glow.addColorStop(0.12, `rgba(190,225,255,${0.95 * power})`);
          glow.addColorStop(0.35, `rgba(50,120,255,${0.5 * power})`);
          glow.addColorStop(1, "rgba(20,60,255,0)");
          ctx.fillStyle = glow;
          ctx.fillRect(weld.x - r, weld.y - r, 2 * r, 2 * r);
        }
        for (const s of sparks[w]) {
          const age = t - s.born;
          if (age < 0 || age > s.life) continue;
          const at = (a) => [
            weld.x + Math.cos(s.angle) * s.speed * a,
            weld.y + Math.sin(s.angle) * s.speed * a + 420 * a * a,
          ];
          const left = 1 - age / s.life;
          ctx.strokeStyle = s.hot > 0.75 ? `rgba(255,240,215,${left})` : `rgba(255,${120 + 80 * left},40,${left})`;
          ctx.lineWidth = (0.7 + s.hot) * weld.size;
          ctx.beginPath();
          ctx.moveTo(...at(Math.max(0, age - 0.035)));
          ctx.lineTo(...at(age));
          ctx.stroke();
        }
      });
    });
  },

  // How bright a weld's arc is at t: 0 when it is off, else uneven between 0.45 and 1, new every 1/20 s.
  arc(weld, t) {
    if (t < weld.from || t >= weld.to) return 0;
    return 0.45 + 0.55 * film.rng(weld.seed * 1000 + Math.floor(t * 20))();
  },
};
