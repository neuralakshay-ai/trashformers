// The effect when a menu section is clicked. The old page is covered (0.36 seconds), then the
// new page opens in the same way. The style changes with the section: plate, pizza, trays, boxes.
// Loaded at the start of <body>, so the new page is covered before it is shown.
(function () {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const css = getComputedStyle(document.body);
    const GLOW = css.getPropertyValue("--glow").trim(), GLOW2 = css.getPropertyValue("--glow-2").trim();
    const STYLES = ["plate", "pizza", "trays", "boxes"], FOOD = ["🍕", "🍔", "🍩", "🍜", "🥛", "🍎", "🎁", "🍚"];
    const COVER = 360, OPEN = 620;
    const TAU = Math.PI * 2, limit = v => Math.min(1, Math.max(0, v)), ease = t => 1 - Math.pow(1 - t, 3);
    let canvas, ctx, W, H, running = 0;

    function start() {
        if (canvas) canvas.remove();
        canvas = document.createElement("canvas");
        canvas.className = "jump";
        W = canvas.width = innerWidth; H = canvas.height = innerHeight;
        ctx = canvas.getContext("2d");
        document.body.append(canvas);
        return ++running;
    }
    function stop() { running++; if (canvas) canvas.remove(); canvas = null; }

    // Draw one cover. p = 0: nothing is covered, p = 1: all is covered
    const SHAPES = {
        plate(p, x, y) {                                    // a plate with a wavy edge grows from the click
            const r = p * Math.hypot(Math.max(x, W - x), Math.max(y, H - y)) * 1.06;
            for (let i = 0; i <= 96; i++) { const a = i / 96 * TAU, q = r * (1 + 0.035 * Math.sin(a * 16)); ctx.lineTo(x + Math.cos(a) * q, y + Math.sin(a) * q); }
        },
        pizza(p) {                                          // eight pizza slices close
            const r = Math.hypot(W, H);
            for (let i = 0; i < 8; i++) { const a = i / 8 * TAU + p * 0.8; ctx.moveTo(W / 2, H / 2); ctx.arc(W / 2, H / 2, r, a, a + TAU / 8 * Math.min(1, p) + (p >= 1 ? 0.02 : 0)); ctx.closePath(); }
        },
        trays(p) {                                          // food trays slide in from both sides
            const h = H / 7;
            for (let i = 0; i < 7; i++) { const w = W * limit(p * 1.5 - (i % 4) * 0.166); ctx.rect(i % 2 ? W - w : 0, i * h - 0.5, w, h + 1); }
        },
        boxes(p, x, y) {                                    // gift boxes grow, first near the click
            const s = Math.max(90, W / 11), far = Math.hypot(W, H);
            for (let j = 0; j * s < H; j++) for (let i = 0; i * s < W; i++) {
                const cx = (i + 0.5) * s, cy = (j + 0.5) * s, k = limit(p * 1.9 - Math.hypot(cx - x, cy - y) / far * 0.9) * (s + 2) / 2;
                if (k > 0) ctx.rect(cx - k, cy - k, k * 2, k * 2);
            }
        }
    };
    function layer(style, p, x, y, color) { if (p <= 0) return; ctx.beginPath(); SHAPES[style](Math.min(p, 1), x, y); ctx.fillStyle = color; ctx.fill(); }
    function cover(jump, p) {                               // two glow colours run ahead of the dark cover
        const both = ctx.createLinearGradient(0, 0, W, H); both.addColorStop(0, GLOW); both.addColorStop(1, GLOW2);
        layer(jump.style, p * 1.45, jump.x, jump.y, GLOW2);
        layer(jump.style, p * 1.22, jump.x, jump.y, both);
        layer(jump.style, p, jump.x, jump.y, "#120a30");
    }
    function sign(jump, alpha) {                            // the name of the section
        if (alpha <= 0) return;
        ctx.save();
        ctx.globalAlpha = alpha; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillStyle = "#fff";
        ctx.shadowColor = GLOW; ctx.shadowBlur = 40;
        ctx.font = "800 " + Math.min(46, W / 11) + "px 'Plus Jakarta Sans', 'Segoe UI', sans-serif"; ctx.fillText(jump.name, W / 2, H / 2);
        ctx.restore();
    }
    function throwFood(x, y, n) {
        return Array.from({length: n}, function (_, i) {
            const a = i / n * TAU + Math.random() * 0.5, v = 350 + Math.random() * 800;
            return {x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 260, spin: Math.random() * 14 - 7, size: 26 + Math.random() * 44, food: i % 3 ? FOOD[i % FOOD.length] : ""};
        });
    }
    function drawFood(pieces, seconds, alpha) {
        for (const p of pieces) {
            const x = p.x + p.vx * seconds, y = p.y + p.vy * seconds + 900 * seconds * seconds, near = 0.5 + seconds * 1.6;     // they fly towards you
            ctx.save(); ctx.globalAlpha = limit(alpha); ctx.translate(x, y); ctx.rotate(p.spin * seconds);
            if (p.food) { ctx.font = p.size * near + "px 'Segoe UI Emoji', 'Apple Color Emoji', 'Noto Color Emoji', sans-serif"; ctx.textAlign = "center"; ctx.fillStyle = "#fff"; ctx.fillText(p.food, 0, 0); }
            else { ctx.fillStyle = p.spin > 0 ? GLOW : GLOW2; ctx.fillRect(-6, -6, 12, 12); }
            ctx.restore();
        }
    }

    // ---------- 1. Click: cover the page, then open the link ----------
    function leave(link, x, y) {
        const places = Array.from(document.querySelectorAll(".sidebar nav a")), number = Math.max(0, places.indexOf(link)), icon = link.querySelector(".ico");
        const label = icon ? icon.nextSibling.textContent.trim() : "Trashformers";
        const jump = {style: STYLES[number % 4], x: x, y: y, name: label, time: Date.now()};
        const me = start(), food = throwFood(x, y, 26), begin = performance.now();
        let gone = false;
        if (window.cityScene) cityScene.jump();
        (function step(now) {
            if (me !== running) return;
            const ms = Math.max(0, now - begin), p = limit(ms / COVER);
            ctx.clearRect(0, 0, W, H);
            cover(jump, p * p * (3 - 2 * p));
            drawFood(food, ms / 1000, 1.5 - ms / 500);
            sign(jump, p * 2 - 0.6);
            if (ms > 8000) return stop();                   // the server does not answer: show the page again
            requestAnimationFrame(step);
        })(begin);
        // setTimeout, so the link also opens if the drawing is slow
        setTimeout(function () {
            if (gone) return; gone = true;
            jump.x /= W; jump.y /= H; jump.time = Date.now();
            try { sessionStorage.setItem("jump", JSON.stringify(jump)); } catch (e) { /* no effect on the next page */ }
            jump.x *= W; jump.y *= H;
            location.href = link.href;
        }, COVER);
    }
    document.addEventListener("click", function (e) {
        const link = e.target.closest(".sidebar nav a, .brand");
        if (!link || !link.href || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
        e.preventDefault();
        const r = link.getBoundingClientRect();
        leave(link, e.clientX || r.left + r.width / 2, e.clientY || r.top + r.height / 2);
    });
    window.addEventListener("pageshow", function (e) { if (e.persisted) stop(); });      // Back button

    // ---------- 2. New page: open the cover ----------
    let jump = null;
    try { jump = JSON.parse(sessionStorage.getItem("jump")); sessionStorage.removeItem("jump"); } catch (e) { /* no effect */ }
    if (!jump || Date.now() - jump.time > 8000 || !SHAPES[jump.style]) return;
    const me = start();
    jump.x *= W; jump.y *= H;
    document.documentElement.classList.add("jumped");       // style.css: the boxes flip in
    cover(jump, 1); sign(jump, 1);
    let begin = 0;
    const food = throwFood(W / 2, H / 2 - 40, 30);
    requestAnimationFrame(function step(now) {
        if (me !== running) return;
        if (!begin) begin = now;
        const ms = now - begin, p = limit(ms / OPEN);
        ctx.clearRect(0, 0, W, H);
        cover(jump, 1 - ease(p));
        sign(jump, 1 - p * 2.2);
        drawFood(food, ms / 1000, 1.6 - ms / 480);
        if (ms > OPEN + 250) stop(); else requestAnimationFrame(step);
    });
    setTimeout(function () { if (me === running) stop(); }, 3000);
})();
