// Simple background for computers without 3D support: food floats up through the dark,
// near pieces bigger and faster than far ones. Drawn with plain JavaScript on a <canvas>.
(function () {
    const canvas = document.getElementById("bg3d"), ctx = canvas && canvas.getContext("2d");
    if (!ctx) return;
    const FOOD = ["🍔", "🍜", "🍩", "🥛", "🍕", "🍎", "🎁", "💚"];
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let W, H;
    function resize() {
        W = canvas.width = innerWidth; H = canvas.height = innerHeight;
        canvas.style.width = W + "px"; canvas.style.height = H + "px";
    }
    function draw(now) {
        ctx.clearRect(0, 0, W, H);
        ctx.textAlign = "center"; ctx.textBaseline = "middle";
        for (let i = 0; i < 30; i++) {
            const near = 0.3 + (i / 30) * 0.7, way = H + 160;
            const x = ((i * 0.618) % 1) * W + Math.sin(now * 0.0004 + i) * 40 * near;
            const y = way - 80 - (now * 0.03 * near + i * 173) % way;
            ctx.save();
            ctx.globalAlpha = near * 0.8;
            ctx.translate(x, y);
            ctx.rotate(Math.sin(now * 0.0005 + i * 2) * 0.5);
            ctx.scale(Math.cos(now * 0.0007 + i), 1);              // turns around like a coin
            ctx.font = 60 * near + "px 'Segoe UI Emoji', 'Apple Color Emoji', 'Noto Color Emoji', sans-serif";
            ctx.fillText(FOOD[i % FOOD.length], 0, 0);
            ctx.restore();
        }
        if (!still) requestAnimationFrame(draw);
    }
    addEventListener("resize", resize);
    resize();
    requestAnimationFrame(draw);
})();
