// Coloured smoke that moves like real smoke. film.js draws it into the picture of the login page.
// The method and the formulas come from "WebGL Fluid Simulation" by Pavel Dobryakov (MIT licence,
// github.com/PavelDoGreat/WebGL-Fluid-Simulation, licence text in static/licences.txt), made shorter for this page.
function makeSmoke(gl, compile) {
    if (!gl.getExtension("EXT_color_buffer_float") && !gl.getExtension("EXT_color_buffer_half_float")) return null;
    const HEAD = `#version 300 es
    precision highp float;
    in vec2 v; out vec4 o;
    uniform sampler2D a, b;
    uniform vec2 px, spot;
    uniform vec3 paint;
    uniform float dt, fade, size, page;
    #define tex(s, u) textureLod(s, u, 0.)
    #define L (v - vec2(px.x, 0.))
    #define R (v + vec2(px.x, 0.))
    #define T (v + vec2(0., px.y))
    #define B (v - vec2(0., px.y))
    void main() {`;
    const step = {};
    for (const [name, code] of Object.entries({
        splat: "vec2 p = v - spot; p.x *= page; o = vec4(tex(a, v).rgb + exp(-dot(p, p) / size) * paint, 1.);",
        move: "o = tex(b, v - dt * tex(a, v).xy * px) / (1. + fade * dt);",
        curl: "o = vec4(.5 * (tex(a, R).y - tex(a, L).y - tex(a, T).x + tex(a, B).x), 0., 0., 1.);",
        swirl: `vec2 f = .5 * vec2(abs(tex(b, T).x) - abs(tex(b, B).x), abs(tex(b, R).x) - abs(tex(b, L).x));
                f = f / (length(f) + .0001) * 22. * tex(b, v).x * vec2(1., -1.);
                o = vec4(clamp(tex(a, v).xy + f * dt, -1000., 1000.), 0., 1.);`,
        spread: `vec2 c = tex(a, v).xy;
                float l = L.x < 0. ? -c.x : tex(a, L).x, r = R.x > 1. ? -c.x : tex(a, R).x;
                float t = T.y > 1. ? -c.y : tex(a, T).y, d = B.y < 0. ? -c.y : tex(a, B).y;
                o = vec4(.5 * (r - l + t - d), 0., 0., 1.);`,
        push: "o = vec4((tex(a, L).x + tex(a, R).x + tex(a, T).x + tex(a, B).x - tex(b, v).x) * .25, 0., 0., 1.);",
        even: "o = vec4(tex(b, v).xy - vec2(tex(a, R).x - tex(a, L).x, tex(a, T).x - tex(a, B).x), 0., 1.);",
    })) step[name] = compile(HEAD + code + "}", ["a", "b", "px", "spot", "paint", "dt", "fade", "size", "page"]);

    function field(w, h) {
        const t = gl.createTexture(), f = gl.createFramebuffer();
        gl.bindTexture(gl.TEXTURE_2D, t);
        for (const [k, x] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, x);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16F, w, h, 0, gl.RGBA, gl.HALF_FLOAT, null);
        gl.bindFramebuffer(gl.FRAMEBUFFER, f);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
        gl.viewport(0, 0, w, h);
        gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT);
        return { t: t, f: f, w: w, h: h };
    }
    const pair = (w, h) => ({ now: field(w, h), next: field(w, h) });
    const speed = pair(192, 108), colour = pair(640, 360), press = pair(192, 108), one = field(192, 108);
    const ok = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    if (!ok) return null;

    // Run one step: read a and b, write into a field (or into the second half of a pair)
    function run(name, to, a, b, more) {
        const s = step[name], out = to.now ? to.next : to;
        gl.useProgram(s.program);
        gl.bindFramebuffer(gl.FRAMEBUFFER, out.f);
        gl.viewport(0, 0, out.w, out.h);
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, a.t); gl.uniform1i(s.a, 0);
        if (b) { gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, b.t); gl.uniform1i(s.b, 1); }
        gl.uniform2f(s.px, 1 / 192, 1 / 108);
        if (more) more(s);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        if (to.now) [to.now, to.next] = [to.next, to.now];
    }
    const waiting = [];
    return {
        // x, y: place (0 to 1), dx, dy: direction, paint: colour, size: how big
        puff(x, y, dx, dy, paint, size) { if (waiting.length < 24) waiting.push([x, y, dx, dy, paint, size || .0022]); },
        update(dt, page) {
            for (const [x, y, dx, dy, paint, size] of waiting.splice(0)) {
                const spot = s => { gl.uniform2f(s.spot, x, y); gl.uniform1f(s.size, size); gl.uniform1f(s.page, page); };
                run("splat", speed, speed.now, null, s => { spot(s); gl.uniform3f(s.paint, dx, dy, 0); });
                run("splat", colour, colour.now, null, s => { spot(s); gl.uniform3f(s.paint, ...paint); });
            }
            run("curl", one, speed.now);
            run("swirl", speed, speed.now, one, s => gl.uniform1f(s.dt, dt));
            run("spread", one, speed.now);
            for (let i = 0; i < 12; i++) run("push", press, press.now, one);
            run("even", speed, press.now, speed.now);
            run("move", speed, speed.now, speed.now, s => { gl.uniform1f(s.dt, dt); gl.uniform1f(s.fade, .35); });
            run("move", colour, speed.now, colour.now, s => { gl.uniform1f(s.dt, dt); gl.uniform1f(s.fade, .75); });
            gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        },
        get colour() { return colour.now.t; },
        get speed() { return speed.now.t; }
    };
}
