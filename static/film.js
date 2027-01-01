// The living picture of the login page. It mixes three things in one drawing:
//   1. the Blender films (static/film, made by blender/scene.py): open, idle and close for every section.
//      All start or end with the closed bin, so the bin can fold up and open again with other content.
//      Below each picture are two depth maps: a sharp one cuts out the bin, a soft one gives the 3D move.
//   2. the big words. They stand on the street behind the bin and are mirrored in the wet road.
//   3. coloured smoke that follows the mouse (smoke.js).
(function () {
    const canvas = document.getElementById("scene"), root = document.documentElement;
    // sharper films for computers, smaller ones for phones and slow computers
    let folder = matchMedia("(min-width: 901px)").matches && canvas.dataset.sharp || canvas.dataset.films;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const gl = !calm && canvas.getContext("webgl2", { alpha: false, antialias: false, powerPreference: "high-performance" });

    // Less motion wanted, or no 3D support: show a still picture of the section and the words as normal text
    function still(role) {
        canvas.hidden = true;
        root.classList.remove("live");
        document.getElementById("stage").style.backgroundImage = `url(${folder}${role}.jpg)`;
    }
    if (!gl) {
        still(root.dataset.role);
        window.film = { role: still, look() {}, alarm() {}, signIn() {}, sound() {}, key() {} };
        return;
    }

    /* ---------- drawing ---------- */
    const VERTEX = "#version 300 es\nin vec2 p;out vec2 v;void main(){v=p*.5+.5;gl_Position=vec4(p,0.,1.);}";
    const FRAGMENT = `#version 300 es
    precision highp float;
    in vec2 v; out vec4 o;
    uniform sampler2D a, b, words, smoke, flow;
    uniform vec2 size, mouse;
    uniform vec4 glass;
    uniform vec3 tint, glow;
    uniform float fade, time, dark, alarm, go, ready, shift, rush, rise, shape, wave, hasSmoke;
    // without looking for a smaller version of the picture: the graphics card gets ready much faster
    #define tex(s, u) textureLod(s, u, 0.)
    const float THIRD = 1. / 3.;                    // the depth maps are the lowest third of the film
    vec2 inPic(vec2 u) { u = clamp(u, .002, .998); return vec2(u.x, THIRD + u.y * (1. - THIRD)); }
    vec2 inSharp(vec2 u) { u = clamp(u, .003, .996); return vec2(u.x * .5, u.y * THIRD); }
    vec2 inSoft(vec2 u) { u = clamp(u, .004, .996); return vec2(.5 + u.x * .5, u.y * THIRD); }
    float softAt(vec2 u) { float x = tex(a, inSoft(u)).r; return fade < 1. ? mix(tex(b, inSoft(u)).r, x, fade) : x; }
    float sharpAt(vec2 u) { float x = tex(a, inSharp(u)).r; return fade < 1. ? mix(tex(b, inSharp(u)).r, x, fade) : x; }
    vec3 colourAt(vec2 u) { vec3 x = tex(a, inPic(u)).rgb; return fade < 1. ? mix(tex(b, inPic(u)).rgb, x, fade) : x; }
    float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float rain(vec2 u, float n, float speed) {
        u.x += u.y * .06;
        vec2 cell = vec2(floor(u.x * n), 0.);
        float y = u.y * 2.2 + time * speed * (.8 + .4 * hash(cell)) + hash(cell + 3.) * 9.;
        cell.y = floor(y);
        float x = abs(fract(u.x * n) - .2 - .6 * hash(cell));
        return step(.80, hash(cell + 7.)) * smoothstep(.09, .0, x) * smoothstep(.0, .5, fract(y)) * smoothstep(.75, .5, fract(y));
    }
    // The words. x: along the street, y: 0 is the road, 1 the top of the letters. Returns letter and light around it
    const float ROAD = .435, TALL = .285;
    vec3 word(vec2 u, float mirror, float way) {
        float x = (u.x - .37) * 16. / 9.;
        float y = (u.y - ROAD) / (TALL * (1. + .22 * x * x)) * mirror;       // the row of letters is bent around the bin
        if (y < -.2 || y > 1.2) return vec3(0.);
        float up = clamp(rise * 1.7 - .7 * clamp(u.x, 0., 1.), 0., 1.);       // the letters come out of the road one after the other
        float ground = smoothstep(-.02, .01, y);
        y += (1. - up) * 1.15;
        vec2 at = vec2(x / (TALL * shape) + way * shift + (y - .5) * rush * .010, y * .72 + .148);
        vec3 sum = vec3(0.);
        if (rush < .02) sum = tex(words, at).rgb * 5.;
        else for (int i = -2; i < 3; i++) sum += tex(words, at + vec2(float(i) * rush * .0035, 0.)).rgb;
        return sum * .2 * vec3(ground, mix(.4, 1., ground), ground) * smoothstep(1.2, 1.1, y) * smoothstep(-.2, -.1, y) * smoothstep(0., .1, up);
    }
    void main() {
        // fill the page with the picture; the bin (at 37% of the width) stays in view
        float page = size.x / size.y, film = 16. / 9.;
        vec2 part = page > film ? vec2(1., film / page) : vec2(page / film, 1.);
        part *= .955 - .30 * go * go;
        vec2 low = vec2(clamp(.375 - part.x * .5, .022, max(.022, .978 - part.x)), (1. - part.y) * mix(.85, .5, step(page, film)));
        vec2 u = low + v * part;

        // a ring runs through the picture when the section changes
        vec2 from = (u - vec2(.37, .50)) * vec2(film, 1.);
        float far = length(from), edge = wave * 1.7 - far;
        float hit = wave > 0. && wave < 1. ? exp(-edge * edge * 90.) * (1. - wave) : 0.;
        u -= from / max(far, .001) / vec2(film, 1.) * hit * .075;

        vec2 move = mouse * vec2(.020, .013), w = u;
        for (int i = 0; i < 3; i++) w = u - move * (softAt(w) - .45);
        float d = softAt(w), near = 0.;
        // soft edge for the cut-out: look at five points
        for (int i = 0; i < 5; i++) near += smoothstep(.27, .36, sharpAt(w + vec2(i % 2 * 2 - 1, i / 2 * 2 - 1) * (i < 4 ? 1. : 0.) * vec2(.0008, .0014)));
        near /= 5.;
        vec3 c = colourAt(w);
        if (go > .01) for (int i = 1; i < 9; i++) c += colourAt(mix(w, vec2(.37, .55), float(i) * .035 * go)) * go;
        c /= 1. + 8. * go * step(.01, go);

        // calm, dark street: the bin, the food and the words carry the picture
        float grey = dot(c, vec3(.3, .55, .15));
        vec3 street = mix(vec3(grey), c, .62) * vec3(.80, .84, 1.06);
        c = mix(street * mix(.30, .95, smoothstep(.22, .8, max(c.r, max(c.g, c.b)))), c, near);
        c = mix(c, c * c * (3. - 2. * c), .35);

        // the words behind the bin; the smoke bends them a little like hot air
        vec3 fume = vec3(0.);
        vec2 wind = vec2(0.);
        if (hasSmoke > .5) { fume = 1. - exp(-tex(smoke, v).rgb); wind = clamp(tex(flow, v).xy * .000022, -.008, .008); }
        vec2 g = u - move * (.27 - .45) - wind;
        vec3 letter = word(g, 1., 1.), line = word(g - vec2(0., TALL * 1.13), 1., -.7);
        vec2 inside = smoothstep(vec2(0.), vec2(.012, .02), v - glass.xy) * smoothstep(vec2(0.), vec2(.012, .02), glass.zw - v);
        float pane = inside.x * inside.y;
        letter = mix(letter, vec3(0., letter.g * .7, 0.), pane);
        line = mix(line, vec3(0., line.g * .5, 0.), pane);
        vec3 wet = word(g + vec2(sin(g.y * 160. + time * 1.6) * .0022 + sin(g.x * 41. + g.y * 90.) * .0018, 0.), -1., 1.);
        float high = clamp((g.y - ROAD) / TALL, 0., 1.);
        vec3 light = mix(glow, mix(tint, vec3(1.), .55), smoothstep(-.1, .75, high));
        float on = (1. - .80 * dark) * (1. + hit * 3.);
        vec3 behind = mix(c, light * (.90 + .10 * high) * on, letter.r * .96) + glow * letter.g * .55 * on;
        line *= 1. - .85 * smoothstep(.24, .14, v.x) * smoothstep(.86, .92, v.y);   // the name of the page stays readable
        behind += mix(glow, tint, .55) * (line.b * .55 + line.g * .12) * on;
        behind += light * (wet.r * .13 + wet.g * .42) * smoothstep(ROAD - TALL * .8, ROAD, g.y) * on;
        c = mix(behind, c + glow * letter.g * .05 * on, near);

        // password: the street lights go out, only the bin stays lit
        float cone = smoothstep(.62, .12, distance((w - vec2(.37, .55)) * vec2(1.5, 1.), vec2(0.)));
        c *= mix(1., mix(.16, .22 + .78 * cone, near), dark);

        // smoke, mostly behind the bin
        c += fume * mix(.95, .22, near) * (1. - .45 * dark);

        // rain falls behind and in front of the bin
        vec2 r = vec2(v.x * page, v.y);
        float drops = rain(r - mouse * .01, 46., 3.4) * (1. - near) * .6 + rain(r - mouse * .03, 17., 4.6) * .55;
        c += drops * vec3(.62, .68, .80) * .16 * (1. - .6 * dark) * ready;
        c += hit * mix(glow, vec3(1.), .4) * .55;

        // wrong password: red light over the street
        float beat = alarm * (.55 + .45 * sin(time * 13.));
        c = mix(c, vec3(dot(c, vec3(.4, .5, .1))) * vec3(1.7, .16, .10) + vec3(.05, 0., 0.), beat * (1. - .55 * near));
        // sign in: move closer into the light
        c += go * go * mix(tint, vec3(1.), .5) * (.25 + .75 * cone);

        c *= 1. - .42 * pow(distance(v, vec2(.45, .55)) * 1.15, 2.2);
        c += (hash(gl_FragCoord.xy + fract(time) * 91.) - .5) * .028;
        o = vec4(c, 1.);
    }`;
    function shader(type, text) {
        const s = gl.createShader(type);
        gl.shaderSource(s, text);
        gl.compileShader(s);
        return s;
    }
    const vertex = shader(gl.VERTEX_SHADER, VERTEX);
    // The graphics card gets the programs ready in the background. Asking for a result too early would stop the page,
    // so the places of the values are looked up in whenReady().
    const parallel = gl.getExtension("KHR_parallel_shader_compile"), waiting = [];
    function whenReady(start) {
        if (parallel && !waiting.every(x => gl.getProgramParameter(x[0].program, parallel.COMPLETION_STATUS_KHR))) return setTimeout(whenReady, 40, start);
        for (const [all, names, part] of waiting) {
            if (!gl.getProgramParameter(all.program, gl.LINK_STATUS)) { console.error(gl.getShaderInfoLog(part) || gl.getProgramInfoLog(all.program)); return still(wanted); }
            for (const name of names) all[name] = gl.getUniformLocation(all.program, name);
        }
        start();
    }
    function compile(text, names) {
        const program = gl.createProgram(), part = shader(gl.FRAGMENT_SHADER, text), all = { program: program };
        gl.attachShader(program, vertex);
        gl.attachShader(program, part);
        gl.bindAttribLocation(program, 0, "p");
        gl.linkProgram(program);
        waiting.push([all, names, part]);
        return all;
    }
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const U = compile(FRAGMENT, ["a", "b", "words", "smoke", "flow", "size", "mouse", "tint", "glow", "fade", "time", "dark", "alarm", "go",
                                 "ready", "glass", "shift", "rush", "rise", "shape", "wave", "hasSmoke"]);
    const smoke = window.makeSmoke ? makeSmoke(gl, compile) : null;
    let smokeOn = Boolean(smoke);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
    function texture(start, wrap) {
        const t = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, t);
        for (const [k, x] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, wrap || gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, x);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, 1, 1, 0, gl.RGB, gl.UNSIGNED_BYTE, new Uint8Array(start));
        return t;
    }
    let front = texture([4, 4, 7]), back = texture([4, 4, 7]);

    /* ---------- the big words: drawn once, then moved by the shader ---------- */
    const words = texture([0, 0, 0], gl.REPEAT);
    let shape = 12;
    function drawWords() {
        const text = canvas.dataset.words, high = 512, pen = document.createElement("canvas").getContext("2d");
        const font = '800 520px Urbanist, "Segoe UI", sans-serif';
        pen.font = font;
        const long = pen.measureText(text).width, wide = Math.min(Math.round(long), gl.getParameter(gl.MAX_TEXTURE_SIZE), 8192);
        pen.canvas.width = wide; pen.canvas.height = high;
        pen.font = font;
        pen.fillRect(0, 0, wide, high);                     // solid black, so that soft edges stay soft
        pen.globalCompositeOperation = "lighter";
        pen.scale(wide / long, 1);
        // red: the letters, green: the soft light around them (also drawn over the ends, because the row repeats)
        const small = document.createElement("canvas"), soft = small.getContext("2d");
        small.width = Math.round(wide / 8); small.height = high / 8;
        soft.fillRect(0, 0, small.width, small.height);
        soft.scale(small.width / long, 1 / 8);
        soft.font = font; soft.fillStyle = "#0f0"; soft.filter = "blur(3.2px)";
        for (const x of [-long, 0, long]) soft.fillText(text, x, 436);
        pen.drawImage(small, 0, 0, long, high);
        pen.strokeStyle = "#00f"; pen.lineWidth = 7; pen.lineJoin = "round";
        pen.strokeText(text, 0, 436);
        pen.fillStyle = "#f00";
        pen.fillText(text, 0, 436);
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, words);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, pen.canvas);
        shape = long / high / .72 * .86;                    // .86: a little narrower than the font
    }

    /* ---------- values that move with springs (Motion, motion.dev) ---------- */
    const at = { rise: 0, rush: 0, wave: 0 }, runs = {};
    function glide(name, from, to, options) {
        if (runs[name]) runs[name].stop();
        if (!window.Motion) { at[name] = to; return; }
        runs[name] = Motion.animate(from, to, { ...options, onUpdate: x => { at[name] = x; } });
    }

    /* ---------- the films ---------- */
    const films = {};
    function film(role, part) {
        const name = role + "_" + part;
        if (!films[name]) {
            const v = document.createElement("video");
            v.muted = v.playsInline = true;
            v.preload = "auto";
            v.loop = part === "idle";
            v.src = folder + name + ".mp4";
            v.addEventListener("ended", function () { if (v === now) next(); });
            v.addEventListener("error", function () { if (v === now) smaller(); });
            // draw only when the film has a new picture
            if (v.requestVideoFrameCallback) {
                const tick = function () { if (v === now) newPicture = true; v.requestVideoFrameCallback(tick); };
                v.requestVideoFrameCallback(tick);
            }
            films[name] = v;
        }
        return films[name];
    }
    // The computer cannot play the sharper film: use the smaller one
    function smaller() {
        if (folder === canvas.dataset.films) return still(wanted);
        folder = canvas.dataset.films;
        for (const name in films) { films[name].pause(); films[name].removeAttribute("src"); delete films[name]; }
        now = null;
        play(wanted, "idle");
    }
    let newPicture = true, sinking = false, running = false;
    let now = null, part = "", shown = "", wanted = root.dataset.role, fadeStart = 0, fresh = false, seen = false;
    function play(role, which, from) {
        const v = film(role, which);
        if (which !== "close") setTimeout(function () { sinking = false; });
        if (now && now !== v) now.pause();
        now = v; part = which; shown = role; fresh = false; hold = null;
        v.playbackRate = which === "close" ? 1.7 : 1;
        v.loop = which === "idle";
        v.currentTime = from || 0;
        const started = v.play();
        // the browser does not allow the film: show the still picture
        if (started) started.catch(function (e) { if (e.name === "NotAllowedError") still(wanted); });
        if (which !== "idle") whirr(which === "open" ? 2.4 : 1.4, which === "open");
        if (which === "open") {                             // the letters come out of the road, smoke comes out of the bin
            glide("rise", at.rise, 1, { type: "spring", duration: 1.7, bounce: .12, delay: .45 });
            setTimeout(burst, 650);
        }
        if (which === "idle" && (at.rise < .99 || sinking)) glide("rise", at.rise, 1, { type: "spring", duration: 1.4, bounce: .12 });
    }
    function next() {
        if (part === "open") play(shown, wanted === shown ? "idle" : "close");
        else if (part === "close") play(wanted, "open");
        else play(shown, wanted === shown ? "idle" : "close");
    }
    function role(name) {
        if (canvas.hidden) return still(name);
        wanted = name;
        if (!running) return;                               // the first film starts soon, with this section
        film(name, "open"); film(name, "idle"); film(name, "close");
        glide("wave", .02, 1, { duration: 1.3, ease: [.2, .7, .3, 1] });
        glide("rush", at.rush + 9, 0, { duration: 2.2, ease: [.2, .6, .2, 1] });
        if (name === shown) { if (part === "close") turnBack("open"); return; }
        sinking = true;
        glide("rise", at.rise, 0, { duration: .7, ease: [.5, 0, .8, .4] });
        if (part === "idle") comeBack();
        else if (part === "open") turnBack("close");
    }
    // The bin can only close where the camera started. The idle film goes there and back over the same
    // pictures, so jump to the same picture on the way back and hurry to the end.
    function comeBack() {
        const length = now.duration || 8;
        if (hold) { hold = null; now.play(); }
        if (!now.loop) return;
        now.loop = false;
        if (now.currentTime < length / 2) now.currentTime = length - now.currentTime;
        now.playbackRate = Math.max(1, Math.min(6, (length - Math.max(now.currentTime, length / 2)) / .7));
    }
    // Open and close are the same pictures in the other direction: go on from the same picture
    function turnBack(to) {
        const length = now.duration || 2.5;
        play(shown, to, Math.max(0, length - now.currentTime));
    }

    /* ---------- grab the bin and turn it: the hand moves the camera film forwards and backwards ---------- */
    let hold = null;                                        // while the bin is held: time in the film
    const half = () => (now.duration || 8) / 2;
    function grab(x) {
        if (canvas.hidden || part !== "idle" || !now.loop || !now.duration) return false;
        const t = now.currentTime;
        hold = { start: t < half() ? t : half() * 2 - t, x: x, to: 0, t: 0, free: false };
        hold.t = hold.to = hold.start;
        now.pause();
        return true;
    }
    function turn(x) {
        if (!hold || hold.free) return;
        hold.to = Math.max(0, Math.min(half() - .05, hold.start + (x - hold.x) / innerWidth * half() * 1.5));
    }
    function letGo() { if (hold) hold.free = true; }

    /* ---------- mouse, mood and drawing loop ---------- */
    const LOOK = { admin: [[.81, .88, 1], [.50, .45, 1]], restaurant: [[1, .83, .69], [1, .33, .50]], ngo: [[.84, .97, .81], [.16, .85, .48]] };
    const tint = [...LOOK[wanted][0]], glow = [...LOOK[wanted][1]];
    const mouse = { x: 0, y: 0, tx: 0, ty: 0 };
    let dark = 0, darkTo = 0, alarm = 0, go = 0, goTo = 0, ready = 0, shift = 0, lastX = null, lastY = null;
    const paint = k => glow.map(x => x * k);
    function burst() {
        if (!smoke) return;
        for (let i = 0; i < 7; i++) {
            const angle = Math.PI * (.12 + .76 * i / 6);
            smoke.puff(.37 + Math.cos(angle) * .05, .30, Math.cos(angle) * 900, Math.sin(angle) * 700, paint(.55), .004);
        }
    }
    addEventListener("pointermove", function (e) {
        const x = e.clientX / innerWidth, y = 1 - e.clientY / innerHeight;
        mouse.tx = x * 2 - 1; mouse.ty = y * 2 - 1;
        const box = canvas.getBoundingClientRect(), sx = (e.clientX - box.left) / box.width, sy = 1 - (e.clientY - box.top) / box.height;
        if (smoke && running && lastX !== null && Math.hypot(sx - lastX, sy - lastY) > .002)
            smoke.puff(sx, sy, (sx - lastX) * 5200, (sy - lastY) * 5200, paint(.16), .0014);
        lastX = sx; lastY = sy;
    });
    addEventListener("deviceorientation", function (e) {
        if (e.gamma === null) return;
        mouse.tx = Math.max(-1, Math.min(1, e.gamma / 25));
        mouse.ty = Math.max(-1, Math.min(1, (e.beta - 45) / 25));
    });
    // A slow computer draws a smaller picture first and then leaves the smoke out.
    // Where the browser allows it, the time of the graphics card is measured, else the time between two pictures.
    let sharp = Math.min(devicePixelRatio || 1, 1.5), heavy = 0, cost = 0, query = null, asked = false;
    const timer = gl.getExtension("EXT_disjoint_timer_query_webgl2");
    function measure() {                                    // start of a picture
        if (!timer) return;
        if (query && asked && gl.getQueryParameter(query, gl.QUERY_RESULT_AVAILABLE)) {
            if (!gl.getParameter(timer.GPU_DISJOINT_EXT)) cost += (gl.getQueryParameter(query, gl.QUERY_RESULT) / 1e6 - cost) * .15;
            asked = false;
        }
        if (asked) return;
        query = query || gl.createQuery();
        gl.beginQuery(timer.TIME_ELAPSED_EXT, query);
        measuring = true;
    }
    let measuring = false;
    function measured() { if (measuring) { gl.endQuery(timer.TIME_ELAPSED_EXT); measuring = false; asked = true; } }
    function watch(ms) {
        if (document.hidden || ms > 400) return;            // the page was in the background
        heavy = Math.max(0, heavy + (ms > 42 || cost > 13 ? 1 : -1));      // 30 pictures a second is normal on battery
        if (heavy < 40) return;
        heavy = 0; cost = 0;
        if (sharp > .8) sharp = Math.max(.75, sharp * .8);
        else smokeOn = false;
    }
    // place of the sign-in panel in the picture
    const panel = document.getElementById("sign");
    let glass = [2, 2, 2, 2], lost = false;
    function findPanel() {
        const c = canvas.getBoundingClientRect(), p = panel.parentElement.getBoundingClientRect(), low = p.top + panel.offsetHeight;
        glass = [(p.left - c.left) / c.width, 1 - (low - c.top) / c.height, (p.right - c.left) / c.width, 1 - (p.top - c.top) / c.height];
    }
    if (window.ResizeObserver) { const seen = new ResizeObserver(findPanel); seen.observe(panel); seen.observe(canvas); }
    addEventListener("scroll", findPanel, { passive: true });
    // the graphics card was reset (for example after sleep): show the still picture
    canvas.addEventListener("webglcontextlost", function () { lost = true; still(wanted); });
    let last = 0, breath = 0;
    function draw(ms) {
        requestAnimationFrame(draw);
        if (canvas.hidden || lost || ms - last < 12.5) return;        // 60 to 75 pictures a second are enough
        if (last) watch(ms - last);
        measure();
        const dt = Math.min(.05, (ms - last) / 1000), k = 1 - Math.exp(-dt * 5);
        last = ms;
        const w = Math.round(canvas.clientWidth * sharp), h = Math.round(canvas.clientHeight * sharp);
        if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
        mouse.x += (mouse.tx - mouse.x) * k; mouse.y += (mouse.ty - mouse.y) * k;
        dark += (darkTo - dark) * k; go += (goTo - go) * k * .6;
        alarm = Math.max(0, alarm - dt / 1.8);
        for (let i = 0; i < 3; i++) {
            tint[i] += (LOOK[wanted][0][i] - tint[i]) * k * .7;
            glow[i] += (LOOK[wanted][1][i] - glow[i]) * k * .7;
        }
        if (hold) {
            const before = hold.t;
            hold.t += (hold.to - hold.t) * (1 - Math.exp(-dt * 9));
            shift -= (hold.t - before) * .02;
            if (!now.seeking && Math.abs(now.currentTime - hold.t) > .02) now.currentTime = hold.t;
            if (hold.free && Math.abs(hold.to - hold.t) < .03) { hold = null; now.play(); }
        }
        shift += dt * (.030 + at.rush * .035);
        if (now && now.readyState >= 2 && !now.seeking && (newPicture || !fresh || !now.requestVideoFrameCallback)) {
            newPicture = false;
            if (!fresh) {                                   // a new film: fade from the last picture
                fresh = true;
                [front, back] = [back, front];
                fadeStart = seen ? ms : -1e4;
                if (!seen) { seen = true; canvas.classList.add("on"); root.classList.add("live"); }
            }
            gl.activeTexture(gl.TEXTURE0);
            gl.bindTexture(gl.TEXTURE_2D, front);
            gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, now);
        }
        if (seen) ready = Math.min(1, ready + dt);
        if (smokeOn) {
            breath += dt;
            if (seen && breath > .12) {                     // quiet smoke over the road, also without a mouse
                breath = 0;
                const t = ms / 1000;
                smoke.puff(.37 + .30 * Math.sin(t * .43), .20 + .06 * Math.sin(t * .9), 170 * Math.cos(t * .43), 60 + 50 * Math.sin(t * 1.7), alarm > .2 ? [.2, .01, .01] : paint(.045), .006);
            }
            smoke.update(Math.min(dt, .033), w / h);
        }
        gl.viewport(0, 0, w, h);
        gl.useProgram(U.program);
        [front, back, words, smokeOn ? smoke.colour : words, smokeOn ? smoke.speed : words].forEach(function (t, i) {
            gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t);
        });
        ["a", "b", "words", "smoke", "flow"].forEach(function (name, i) { gl.uniform1i(U[name], i); });
        gl.uniform2f(U.size, w, h);
        gl.uniform2f(U.mouse, mouse.x, mouse.y);
        gl.uniform3f(U.tint, ...tint); gl.uniform3f(U.glow, ...glow);
        const f = now && part === "idle" && now.duration ? now.currentTime / now.duration * 2 : 0;
        const values = {
            fade: fresh ? Math.min(1, (ms - fadeStart) / 260) : 1, time: ms / 1000 % 600, dark: dark, alarm: alarm, go: go, ready: ready,
            shift: shift + .022 * (1 - Math.cos(Math.PI * f)),   // the camera goes around the bin: the words move with the street
            rush: at.rush, rise: at.rise, shape: shape, wave: at.wave < 1 ? at.wave : 0, hasSmoke: smokeOn ? 1 : 0
        };
        for (const name in values) gl.uniform1f(U[name], values[name]);
        gl.uniform4f(U.glass, ...glass);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        measured();
    }

    /* ---------- sound: made in code, off until asked for ---------- */
    let audio = null, loud = null;
    function sound(on) {
        if (on && !audio) {
            audio = new (window.AudioContext || window.webkitAudioContext)();
            loud = audio.createGain();
            loud.connect(audio.destination);
            const noise = audio.createBuffer(1, audio.sampleRate * 3, audio.sampleRate), data = noise.getChannelData(0);
            for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
            const fall = audio.createBufferSource(), low = audio.createBiquadFilter(), quiet = audio.createGain();
            fall.buffer = noise; fall.loop = true;
            low.type = "lowpass"; low.frequency.value = 1500; quiet.gain.value = .05;
            fall.connect(low).connect(quiet).connect(loud);
            fall.start();
        }
        if (audio) { audio.resume(); loud.gain.setTargetAtTime(on ? 1 : 0, audio.currentTime, .1); }
        if (on) whirr(.5, true);
    }
    // the motors of the bin
    function whirr(seconds, up) {
        if (!audio || audio.state !== "running") return;
        const t = audio.currentTime, o = audio.createOscillator(), f = audio.createBiquadFilter(), g = audio.createGain();
        o.type = "sawtooth";
        o.frequency.setValueAtTime(up ? 60 : 150, t);
        o.frequency.exponentialRampToValueAtTime(up ? 170 : 55, t + seconds);
        f.type = "lowpass"; f.frequency.value = 520;
        g.gain.setValueAtTime(0, t);
        g.gain.linearRampToValueAtTime(.05, t + .15);
        g.gain.linearRampToValueAtTime(0, t + seconds);
        o.connect(f).connect(g).connect(loud);
        o.start(t); o.stop(t + seconds);
    }

    window.film = {
        role: role, grab: grab, turn: turn, letGo: letGo, sound: sound,
        look(isPassword) { darkTo = isPassword ? 1 : 0; },
        alarm() { alarm = 1; if (smoke && running) for (let i = 0; i < 5; i++) smoke.puff(.2 + .1 * i, .35, 0, 500, [.7, .03, .03], .006); },
        signIn() { goTo = 1; darkTo = 0; glide("rush", at.rush + 12, 0, { duration: 2 }); },
        // every letter typed in the form lets a little smoke out of the bin
        key() { if (smoke && running) { const s = Math.random() * 2 - 1; smoke.puff(.37 + s * .04, .42, s * 700, 420, paint(.32), .0022); } },
        get state() { return { part: part, shown: shown, wanted: wanted, time: now && now.currentTime, dark: dark, held: Boolean(hold), rise: at.rise, sharp: sharp, smoke: smokeOn }; }
    };
    // Coming back from another page with the back button: end the sign-in move
    addEventListener("pageshow", function (e) { if (e.persisted) { goTo = go = 0; if (now) now.play(); } });

    // draw the letters when their font is there, but do not wait longer than half a second
    let drawn = false;
    const once = function () { if (!drawn) { drawn = true; drawWords(); } };
    if (document.fonts) document.fonts.load('800 520px Urbanist', canvas.dataset.words).then(once, once);
    setTimeout(once, 500);
    film(wanted, "open"); film(wanted, "idle");
    whenReady(function () {
    running = true;
    requestAnimationFrame(draw);
    // After a wrong password the bin is already open
    play(wanted, root.dataset.again ? "idle" : "open");
    // load the films of the other sections when the first one runs
    films[wanted + "_" + part].addEventListener("playing", function () {
        const list = [[wanted, "close"]];
        for (const x of ["open", "idle", "close"]) for (const r of (canvas.dataset.roles || "").split(" ")) if (r) list.push([r, x]);
        list.forEach(function (item, i) { setTimeout(function () { film(...item); }, 2600 + i * 500); });
    }, { once: true });
    });
})();
