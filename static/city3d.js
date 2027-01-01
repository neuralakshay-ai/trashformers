// 3D background of the pages after sign-in: the same food city as the login page.
// Extra food falls from the sky into the dustbin robot. The robot sends it on as gift
// boxes, and a window lights up in the city. Drawn with three.js (static/three).
// Everything depends on the clock, so the scene simply continues on the next page.
(function () {
    const T = window.THREE, canvas = document.getElementById("bg3d");
    if (!canvas) return;
    // No 3D support: load the simple background instead
    function simple() {
        const script = document.createElement("script");
        script.src = canvas.dataset.simple;
        document.body.append(script);
    }
    let renderer;
    try { renderer = new T.WebGLRenderer({canvas: canvas, alpha: true, antialias: true}); } catch (e) { return simple(); }
    const {std, glow, add, box, cyl, ball, FOOD} = window.Food3D;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const {PI, sin, cos, min, max, abs} = Math, TAU = PI * 2;
    const vec = (x, y, z) => new T.Vector3(x, y, z);
    const mix = (a, b, t) => a + (b - a) * t, limit = (v, a, b) => min(b, max(a, v)), smooth = t => t * t * (3 - 2 * t);
    let seed = 11;                                  // the same "random" city on every page
    const random = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };

    // The glow colours of this kind of user (style.css)
    const css = getComputedStyle(document.body);
    const colorA = css.getPropertyValue("--glow").trim() || "#a974ff", colorB = css.getPropertyValue("--glow-2").trim() || "#2ee6ff";

    renderer.outputEncoding = T.sRGBEncoding;
    const scene = new T.Scene(), camera = new T.PerspectiveCamera(38, 1, 1, 120);
    scene.add(new T.HemisphereLight(0x9a8bff, 0x3a1240, 0.7));
    const sun = new T.DirectionalLight(0xffe9d0, 0.95); sun.position.set(-6, 10, 12); scene.add(sun);
    const lampA = new T.PointLight(colorA, 3, 40, 1.4), lampB = new T.PointLight(colorB, 3, 40, 1.4); scene.add(lampA, lampB);

    // A soft round glow, used behind bright things
    const dot = document.createElement("canvas"); dot.width = dot.height = 64;
    { const g = dot.getContext("2d"), r = g.createRadialGradient(32, 32, 0, 32, 32, 32); r.addColorStop(0, "rgba(255,255,255,.9)"); r.addColorStop(0.35, "rgba(255,255,255,.28)"); r.addColorStop(1, "rgba(255,255,255,0)"); g.fillStyle = r; g.fillRect(0, 0, 64, 64); }
    const dotTexture = new T.CanvasTexture(dot);
    function halo(parent, color, size, strength) {
        const s = new T.Sprite(new T.SpriteMaterial({map: dotTexture, color: color, transparent: true, opacity: strength, blending: T.AdditiveBlending, depthWrite: false}));
        s.scale.setScalar(size); parent.add(s); return s;
    }

    // ---------- Stars ----------
    {
        const p = [];
        for (let i = 0; i < 160; i++) p.push((random() - 0.5) * 80, random() * 40 - 12, -30);
        const g = new T.BufferGeometry(); g.setAttribute("position", new T.Float32BufferAttribute(p, 3));
        scene.add(new T.Points(g, new T.PointsMaterial({color: 0xfff0d0, size: 0.16, transparent: true, opacity: 0.8})));
    }

    // ---------- City at the bottom of the screen ----------
    const city = new T.Group(); scene.add(city);
    const HOUSES = 46, windows = [], homes = [];
    {
        const walls = ["#e0588a", "#4f7bea", "#f08a45", "#8b5be0", "#2fa3b5", "#d9486a", "#e8b04a"];
        const wall = new T.InstancedMesh(box(1, 1, 1), std("#ffffff", {roughness: 0.8}), HOUSES), roof = new T.InstancedMesh(box(1, 1, 1), std("#ffffff"), HOUSES);
        const m = new T.Object3D(), color = new T.Color();
        for (let i = 0; i < HOUSES; i++) {
            const back = i % 2, x = (i - HOUSES / 2) * 0.98 + random() * 0.4, w = 1.35 + random() * 0.4, h = (back ? 3.4 : 1.7) + random() * 2, z = back ? -2.6 : 0;
            m.rotation.set(0, 0, 0); m.position.set(x, h / 2, z); m.scale.set(w, h, 1.4); m.updateMatrix(); wall.setMatrixAt(i, m.matrix); wall.setColorAt(i, color.set(walls[i * 3 % 7]).multiplyScalar(back ? 0.2 : 0.34));
            m.position.y = h + 0.1; m.scale.set(w + 0.2, 0.2, 1.6); m.updateMatrix(); roof.setMatrixAt(i, m.matrix); roof.setColorAt(i, color.set(i % 3 ? "#24145a" : "#4a1444"));
            const home = homes.length; homes.push({x: x, y: h + 0.3, z: z});
            for (let y = 0.6; y < h - 0.3; y += 0.62) for (let k = 0; k < 3; k++) windows.push({x: x + (k - 1) * w * 0.28, y: y, z: z + 0.71, home: home, on: random() < 0.3});
        }
        city.add(wall, roof);
    }
    const windowMesh = new T.InstancedMesh(box(0.24, 0.32, 0.04), new T.MeshBasicMaterial({toneMapped: false}), windows.length);
    const DARK = new T.Color("#1a1046"), WARM = ["#ffc24a", "#ff9a4a", "#ffe39a"].map(c => new T.Color(c));
    {
        const m = new T.Object3D();
        windows.forEach(function (w, i) { m.position.set(w.x, w.y, w.z); m.updateMatrix(); windowMesh.setMatrixAt(i, m.matrix); windowMesh.setColorAt(i, w.on ? WARM[i % 3] : DARK); });
        city.add(windowMesh);
    }

    // ---------- The dustbin robot on its flying plate ----------
    const place = new T.Group(), bot = new T.Group(); scene.add(place); place.add(bot);
    const skin = std(colorA, {roughness: 0.3, side: T.DoubleSide, emissive: new T.Color(colorA), emissiveIntensity: 0.18}), cream = std("#fff0dc"), dark = std("#120a30", {roughness: 0.2}), steel = std("#8d86c9", {roughness: 0.3, metalness: 0.4});
    const light = glow(colorB, 1.3), curve = points => points.map(p => new T.Vector2(p[0], p[1]));
    add(place, new T.LatheGeometry(curve([[0, -0.42], [1.5, -0.4], [2.5, -0.08], [2.7, 0.1], [2.5, 0.06], [1.6, -0.12], [0, -0.12]]), 48), std("#4a35a0", {roughness: 0.35, side: T.DoubleSide}));
    { const ring = add(place, new T.TorusGeometry(2.68, 0.05, 8, 72), light, 0, 0.1, 0); ring.rotation.x = PI / 2; }
    add(bot, new T.LatheGeometry(curve([[0, 0.5], [0.78, 0.5], [1.05, 2.3], [1.17, 2.34], [1.17, 2.5], [1.02, 2.5], [0.8, 0.7]]), 36), skin);
    for (let i = 0; i < 12; i++) { const a = i / 12 * TAU + 0.26; if (sin(a) > 0.75) continue; const r = add(bot, box(0.1, 1.45, 0.1), cream, cos(a) * 0.94, 1.38, sin(a) * 0.94); r.rotation.order = "YXZ"; r.rotation.y = PI / 2 - a; r.rotation.x = 0.14; }
    for (const s of [-1, 1]) { const foot = add(bot, box(0.62, 0.34, 0.9), skin, s * 0.5, 0.18, 0.12); add(bot, cyl(0.13, 0.15, 0.4, 12), steel, s * 0.45, 0.5, 0); }
    {
        const h = new T.Shape(); h.moveTo(0, -0.38); h.bezierCurveTo(-0.75, 0.1, -0.42, 0.6, 0, 0.24); h.bezierCurveTo(0.42, 0.6, 0.75, 0.1, 0, -0.38);
        const heart = add(bot, new T.ExtrudeGeometry(h, {depth: 0.08, bevelSize: 0.03, bevelThickness: 0.03}), light, 0, 1.45, 0.98); heart.rotation.x = 0.14;
        halo(heart, colorB, 2.2, 0.55);
    }
    const head = new T.Group(), lid = new T.Group(); bot.add(head, lid);
    add(head, box(1.35, 0.85, 1), steel); add(head, box(1.16, 0.62, 0.1), dark, 0, 0, 0.5);
    const eyeColor = glow("#9ff6ff", 1.3), eyes = [-1, 1].map(function (s) { const e = add(head, ball(0.15, 16), eyeColor, s * 0.28, 0.04, 0.56); e.scale.set(0.85, 1.2, 0.3); return e; });
    { const smile = add(head, new T.TorusGeometry(0.12, 0.028, 8, 14, PI), eyeColor, 0, -0.14, 0.57); smile.rotation.z = PI; }
    add(lid, new T.LatheGeometry(curve([[0, 0.42], [0.45, 0.38], [0.95, 0.2], [1.22, 0.06], [1.22, -0.06], [0, -0.06]]), 36), skin, 0, 0, 1.1);
    add(lid, new T.TorusGeometry(0.24, 0.06, 8, 16, PI), steel, 0, 0.38, 1.1);
    const arms = [-1, 1].map(function (s) { const a = new T.Group(); a.position.set(s * 1.12, 2.05, 0); bot.add(a); add(a, ball(0.24, 14), cream); add(a, cyl(0.12, 0.13, 1.1, 12), steel, 0, -0.6, 0); add(a, ball(0.27, 14), skin, 0, -1.2, 0); return a; });

    // ---------- Food that falls, gift boxes that fly out ----------
    const small = innerWidth < 700, COUNT = small ? 9 : 16, EVERY = 1.9, PERIOD = COUNT * EVERY;
    const foods = [], gifts = [];
    for (let i = 0; i < COUNT; i++) {
        const g = new T.Group(); FOOD[i % FOOD.length](g);
        g.traverse(o => { if (o.isMesh && o.material.emissive) { o.material.emissive.copy(o.material.color); o.material.emissiveIntensity = 0.3; } });
        scene.add(g); foods.push({g: g, from: vec(0, 0, 0), show: 1, side: random(), depth: random(), spin: random() * 6});
    }
    for (let i = 0; i < 3; i++) {
        const g = new T.Group(); add(g, box(0.6, 0.5, 0.6), cream); add(g, box(0.63, 0.52, 0.15), light); add(g, box(0.15, 0.52, 0.63), light);
        halo(g, colorB, 2.6, 0.45); scene.add(g); gifts.push(g);
    }

    // ---------- Size ----------
    let W, H, halfW, halfH, quality = 1;
    const mouth = vec(0, 0, 0), spot = vec(0, 0, 0);
    function resize() {
        W = innerWidth; H = innerHeight;
        renderer.setPixelRatio(min(devicePixelRatio || 1, 1.25) * quality);
        renderer.setSize(W, H, false);
        camera.aspect = W / H; camera.updateProjectionMatrix();
        halfH = 24 * Math.tan(19 * PI / 180); halfW = halfH * W / H;
        city.position.set(0, -halfH - (small ? 1.6 : 1.1), -1);
        spotOf(true);
    }
    // The robot looks over the first box, in the free space beside the title of the page.
    // When there is no space, or the title is scrolled away, it stands above the city.
    const title = document.querySelector(".page-head"), goal = vec(0, 0, 0);
    let goalSize = 1, texts = [];                    // texts: places where no food may fly, so they stay easy to read
    function spotOf(now) {
        const pixel = 2 * halfH / H, area = title && title.getBoundingClientRect(), next = title && title.nextElementSibling;
        let left = 0, right = 0;
        texts = title ? Array.from(title.children, e => e.getBoundingClientRect()) : [];
        if (area && next && area.bottom > 40) {
            left = title.firstElementChild.getBoundingClientRect().right;
            right = title.children.length > 1 ? title.lastElementChild.getBoundingClientRect().left : area.right;
            if (title.children.length > 1 && title.lastElementChild.getBoundingClientRect().top > title.firstElementChild.getBoundingClientRect().bottom - 5) right = left;
        }
        if (right - left > 190) {
            goalSize = 0.95;
            const x = min((left + right) / 2, right - 90), y = next.getBoundingClientRect().top;
            goal.set(x * pixel - halfW, halfH - y * pixel - 2.15 * goalSize, 0);
        } else {
            goalSize = small ? 0.6 : 0.8;
            goal.set(halfW - (small ? 1.9 : 3), -halfH - (small ? 0.5 : 0.9), 1.5);
        }
        const k = now === true ? 1 : 0.16;
        place.position.lerp(goal, k); place.scale.setScalar(mix(place.scale.x, goalSize, k));
        lampA.position.copy(place.position).add(spot.set(4, 3, 4)); lampB.position.copy(place.position).add(spot.set(-5, 1, 4));
    }
    addEventListener("resize", function () { resize(); if (still) draw(); });

    let mouseX = 0, mouseY = 0, tiltX = 0, tiltY = 0, lastHome = -1;
    addEventListener("pointermove", function (e) { mouseX = e.clientX / W - 0.5; mouseY = e.clientY / H - 0.5; });

    function draw() {
        const t = still ? 1000.5 : (Date.now() / 1000) % 86400;
        tiltX += (mouseX - tiltX) * 0.06; tiltY += (mouseY - tiltY) * 0.06;
        camera.position.set(tiltX * 2.4, -tiltY * 1.6, 24); camera.lookAt(0, 0, 0);

        spotOf();
        // robot: floats, looks at the mouse and waves
        bot.position.y = sin(t * 1.7) * 0.05;
        place.rotation.set(0.16 + sin(t * 0.8) * 0.03, -0.12 + sin(t * 0.5) * 0.14, sin(t * 0.7) * 0.03);
        bot.rotation.y = tiltX * 0.5;
        const beat = (t % EVERY) / EVERY, open = max(limit(1 - abs(beat - 0.97) / 0.16, 0, 1), limit(1 - beat / 0.14, 0, 1));
        head.position.set(0, 2.86 - open * 0.25, 0); head.rotation.y = tiltX * 0.7;
        lid.position.set(0, 3.36 - open * 0.1, -1.1); lid.rotation.x = -open * 0.95;
        const blink = t % 3.7 < 0.13 ? 0.12 : 1.2; eyes.forEach(e => { e.scale.y = blink; e.position.x = (e === eyes[0] ? -0.28 : 0.28) + tiltX * 0.16; });
        arms[0].rotation.set(0, 0, -0.35 - max(0, sin(t * 0.45) - 0.8) * 9 * (1 + 0.15 * sin(t * 11)));
        arms[1].rotation.set(0, 0, 0.45 + sin(t * 1.7) * 0.07);
        place.updateMatrixWorld(); mouth.set(0, 3.3, 0); bot.localToWorld(mouth);

        // food: drifts down, then a curve into the bin (one arrives every EVERY seconds)
        foods.forEach(function (f, i) {
            const u = ((t + i * EVERY) % PERIOD) / PERIOD, x = mix(-halfW * 0.95, halfW * 0.9, (f.side + i * 0.618) % 1), z = mix(-5, 2, f.depth);
            const drift = min(1, u / 0.86), pull = smooth(limit((u - 0.86) / 0.14, 0, 1));
            spot.set(x + sin(t * 0.4 + f.spin) * 0.8, mix(halfH + 2.5, -halfH * 0.62, drift), z);
            f.g.position.copy(spot).lerp(mouth, pull); f.g.position.y += sin(pull * PI) * 2.2;
            const px = (f.g.position.x / halfW + 1) * W / 2, py = (1 - f.g.position.y / halfH) * H / 2;
            const hidden = pull < 0.4 && texts.some(r => px > r.left - 60 && px < r.right + 60 && py > r.top - 70 && py < r.bottom + 50);
            f.show += ((hidden ? 0.001 : 1) - f.show) * (f.seen ? 0.22 : 1); f.seen = true;
            f.g.scale.setScalar(f.show * (small ? 0.75 : 1.05) * min(1, u * 20) * mix(1, 0.3, pull * pull) * (u > 0.995 ? 0.01 : 1));
            f.g.rotation.set(0.35 + sin(t * 0.6 + f.spin) * 0.35, f.spin + t * 0.5 + pull * 7, sin(t * 0.5 + f.spin) * 0.3);
        });

        // gift boxes: from the robot to a home, and its windows light up
        gifts.forEach(function (g, i) {
            const turn = Math.floor(t / EVERY) - i, u = ((t % EVERY) + i * EVERY) / (EVERY * 2.6), home = homes[(turn * 17 + 5) % HOUSES];
            g.visible = u < 1 && u > 0.02;
            if (!g.visible) return;
            spot.set(home.x, home.y, home.z).add(city.position);
            g.position.copy(mouth).lerp(spot, u); g.position.y += sin(u * PI) * 3;
            g.rotation.set(t * 2, t * 2.6 + i, 0); g.scale.setScalar(min(1, u * 8) * (small ? 0.7 : 1));
        });
        const arrived = Math.floor((t - EVERY * 2.6) / EVERY);
        if (arrived !== lastHome) {
            lastHome = arrived;
            const lit = new Set(); for (let k = 0; k < 9; k++) lit.add(((arrived - k) * 17 + 5) % HOUSES);
            windows.forEach((w, i) => windowMesh.setColorAt(i, w.on || lit.has(w.home) ? WARM[i % 3] : DARK));
            windowMesh.instanceColor.needsUpdate = true;
        }
        renderer.render(scene, camera);
    }
    resize(); draw();
    if (still) return;

    // About 30 pictures a second are enough here. A slow computer gets fewer and smaller ones.
    let last = 0, gap = 31, slow = 0, count = 0;
    function frame(now) {
        requestAnimationFrame(frame);
        if (now - last < gap) return;
        const wait = now - last; last = now;
        if (wait < 400) { slow += wait; if (++count === 40) { if (slow / count > gap + 22) { if (quality > 0.6) { quality *= 0.75; resize(); } else gap = 80; } slow = count = 0; } }
        draw();
    }
    requestAnimationFrame(frame);
})();
