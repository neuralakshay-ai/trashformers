// 3D film on the opening page, drawn live with three.js.
// Story: good food falls into a bin -> the bin transforms into a big golden plate
//        -> the food becomes meals -> people get them. Then it starts again.
// Everything is calculated from one number, the film time t, so the film can be
// paused and repeated.
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { randomFrom, plain, mesh, group, ball, box, foodColors,
         apple, bread, carrot, tomato, broccoli, banana } from "./food3d.js";

const canvas = document.getElementById("film");
const LENGTH = Number(canvas.dataset.length);         // seconds, comes from app.py
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---------- Small helpers ----------
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const part = (t, a, b) => clamp((t - a) / (b - a));   // 0 before a, 1 after b
const smooth = x => x * x * (3 - 2 * x);
const strong = x => x < 0.5 ? 16 * x ** 5 : 1 - (-2 * x + 2) ** 5 / 2;
const bounce = x => x <= 0 ? 0 : x >= 1 ? 1 : 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2;
const mix = THREE.MathUtils.lerp;

// ---------- Stage ----------
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.shadowMap.enabled = true;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 100);
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.55;

const sun = new THREE.DirectionalLight("#fff1d6", 2.6);
sun.position.set(4, 9, 5);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.radius = 5;
Object.assign(sun.shadow.camera, { left: -7, right: 7, top: 7, bottom: -7 });
scene.add(sun);
const rim = new THREE.DirectionalLight("#2ee6ff", 2.6);
rim.position.set(-6, 4, -7);
scene.add(rim);
const glow = new THREE.PointLight("#ffb52e", 0, 14, 1.4);
glow.position.y = 1.2;
scene.add(glow);

// Background: cold and grey at first, glowing violet with a golden light after the change
const sky = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
    depthTest: false, depthWrite: false,
    uniforms: { warm: { value: 0 }, aspect: { value: 1 } },
    vertexShader: "varying vec2 p; void main(){ p = position.xy; gl_Position = vec4(position.xy, 0.0, 1.0); }",
    fragmentShader: `varying vec2 p; uniform float warm; uniform float aspect;
        float noise(vec2 q){ return fract(sin(dot(q, vec2(12.9898, 78.233))) * 43758.5453); }
        void main(){
            vec2 q = vec2(p.x * max(aspect, 1.0) * 0.8, p.y - 0.25);
            float d = clamp(length(q) / 1.7, 0.0, 1.0);
            vec3 cold = mix(vec3(0.135, 0.125, 0.210), vec3(0.028, 0.024, 0.060), sqrt(d));
            vec3 rich = mix(vec3(0.480, 0.130, 0.640), vec3(0.055, 0.025, 0.180), sqrt(d));
            rich += vec3(0.50, 0.20, 0.02) * pow(1.0 - d, 3.5);
            vec3 c = mix(cold, rich, warm);
            c *= mix(0.45, 1.0, smoothstep(-1.0, -0.1, p.y));     // darker behind the words
            gl_FragColor = vec4(c + (noise(gl_FragCoord.xy) - 0.5) / 160.0, 1.0);
        }`,
}));
sky.frustumCulled = false;
sky.renderOrder = -10;
scene.add(sky);

const floor = new THREE.Mesh(new THREE.CircleGeometry(16, 48), new THREE.ShadowMaterial({ opacity: 0.42 }));
floor.rotation.x = -Math.PI / 2;
floor.position.y = -0.14;
floor.receiveShadow = true;
scene.add(floor);

// ---------- Materials and building blocks ----------
const metal = (color, roughness) => new THREE.MeshStandardMaterial({ color, metalness: 0.9, roughness });
const STEEL = metal("#8d9c97", 0.42), DARK = metal("#3c4a46", 0.5);
const GOLD = metal("#f2b23c", 0.26), DEEP_GOLD = metal("#d18f22", 0.34), BOWL = metal("#e9efec", 0.2);

function panel(bottom, top, h, d, material, y, z) {   // a flat panel, wider at the top
    const m = box(1, h, d, material, 0, y, z), p = m.geometry.attributes.position;
    for (let i = 0; i < p.count; i++) p.setX(i, p.getX(i) * (p.getY(i) > 0 ? top : bottom));
    return m;
}

// ---------- The machine: 14 hinged panels, steel outside and gold inside ----------
const PANELS = 14, STEP = Math.PI * 2 / PANELS;
const machine = new THREE.Group();
scene.add(machine);
machine.add(mesh(new THREE.CylinderGeometry(1.08, 1.0, 0.12, 56), DARK, 0, -0.07, 0),
            mesh(new THREE.CylinderGeometry(1.04, 1.04, 0.05, 56), GOLD, 0, 0.0, 0));

const bladeShape = new THREE.Shape();                 // thin wedge that slides out between the panels
bladeShape.absarc(0, 0, 2.62, Math.PI / 2 - STEP / 2 - 0.02, Math.PI / 2 + STEP / 2 + 0.02, false);
bladeShape.absarc(0, 0, 0.9, Math.PI / 2 + STEP / 2, Math.PI / 2 - STEP / 2, true);
const bladeGeometry = new THREE.ExtrudeGeometry(bladeShape, { depth: 0.03, bevelEnabled: false, curveSegments: 10 });
bladeGeometry.rotateX(Math.PI / 2);                   // lies flat, points along +z

const panels = [];
for (let i = 0; i < PANELS; i++) {
    const holder = new THREE.Group();
    holder.rotation.y = i * STEP;
    const lower = new THREE.Group(), upper = new THREE.Group();
    lower.position.set(0, 0.03, 1.0);
    upper.position.y = 1.6;
    lower.add(panel(0.46, 0.55, 1.58, 0.035, STEEL, 0.8, 0.02), panel(0.4, 0.48, 1.5, 0.02, GOLD, 0.8, -0.008),
              box(0.09, 1.46, 0.05, DARK, 0, 0.8, 0.04),
              box(0.51, 0.09, 0.07, DARK, 0, 0.42, 0.035), box(0.56, 0.09, 0.07, DARK, 0, 1.2, 0.035), upper);
    const hinge = mesh(new THREE.CylinderGeometry(0.045, 0.045, 0.5, 12), DARK, 0, 0, 0.02);
    hinge.rotation.z = Math.PI / 2;
    upper.add(hinge, panel(0.55, 0.59, 0.56, 0.035, STEEL, 0.29, 0.02), panel(0.48, 0.52, 0.5, 0.02, GOLD, 0.29, -0.008),
              box(0.61, 0.08, 0.1, DARK, 0, 0.58, 0.02));
    const blade = mesh(bladeGeometry, i % 2 ? DEEP_GOLD : GOLD, 0, 0.0, 0);
    blade.rotation.y = STEP / 2;
    holder.add(lower, blade);
    machine.add(holder);
    panels.push({ holder, lower, upper, blade });
}

const lid = new THREE.Group();                        // turns around its back edge
{
    const handle = mesh(new THREE.TorusGeometry(0.24, 0.05, 12, 28, Math.PI), DARK, 0, 0.17, 1.32);
    lid.add(mesh(new THREE.CylinderGeometry(1.2, 1.36, 0.17, 56), STEEL, 0, 0.09, 1.32),
            mesh(new THREE.TorusGeometry(1.35, 0.045, 10, 56).rotateX(Math.PI / 2), DARK, 0, 0.02, 1.32), handle);
}
machine.add(lid);

// from = where it falls from, plate = place on the golden plate, lie = how it rests there
const items = [
    { make: apple,    at: 0.3, from: [-4.6, 1.5],  plate: [-0.36, 0.42, 0.42],  lie: [0, 0, 0.1] },
    { make: bread,    at: 0.8, from: [4.4, 1.0],   plate: [0.0, 0.52, -0.5],    lie: [-0.35, 0.2, 0] },
    { make: carrot,   at: 1.2, from: [-3.6, -1.5], plate: [0.62, 0.42, 0.02],   lie: [0.5, 0, -0.85] },
    { make: tomato,   at: 1.6, from: [3.8, 2.0],   plate: [0.36, 0.34, 0.5],    lie: [0, 0, -0.1] },
    { make: broccoli, at: 2.0, from: [-4.2, 0.6],  plate: [-0.62, 0.46, -0.12], lie: [0.1, 0, 0.25] },
    { make: banana,   at: 2.4, from: [4.2, -0.6],  plate: [0.02, 0.86, 0.0],    lie: [0.3, 0.35, 0.05] },
];
const random = randomFrom(2026);
for (const item of items) {
    item.model = item.make();
    item.spin = [3 + random() * 4, 2 + random() * 4, 3 + random() * 3];
    machine.add(item.model);
}

// ---------- Meals (small steel bowls) and the people who get them ----------
const bowlLine = [[0.001, 0], [0.24, 0], [0.36, 0.1], [0.42, 0.28], [0.45, 0.29], [0.4, 0.09], [0.26, -0.04], [0.001, -0.04]]
    .map(p => new THREE.Vector2(p[0], p[1]));
const bowlGeometry = new THREE.LatheGeometry(bowlLine, 36);
const DISHES = ["#f6b21b", "#fff7e6", "#c9401c", "#5aa02c", "#fff7e6", "#f6b21b", "#a8481d"];   // dal, rice, curry...
const CLOTHES = ["#ff7a45", "#2fb7a3", "#ffc53d", "#e64980", "#4c8dff", "#9b6bff", "#ff9f1c"];
const SKIN = ["#8d5a3b", "#c68a5e", "#a86f48", "#6f4530", "#d39b6f", "#9a6543", "#b97b52"];
const HEIGHT = [1.0, 0.72, 1.08, 0.94, 1.02, 0.7, 1.05];

const guests = [];
for (let i = 0; i < 7; i++) {
    // They stand in a half circle behind the plate, so nobody hides it
    const angle = Math.PI + (i - 3) * 0.63, h = HEIGHT[i];
    const person = new THREE.Group();
    const cloth = plain(CLOTHES[i], 0.75), skin = plain(SKIN[i], 0.65), hair = plain("#1d1512", 0.85);
    const body = mesh(new THREE.LatheGeometry([[0.001, 0], [0.42, 0], [0.45, 0.08], [0.36, 0.6], [0.27, 1.0], [0.13, 1.14], [0.001, 1.16]]
        .map(p => new THREE.Vector2(p[0], p[1])), 32), cloth);
    const hairCap = mesh(new THREE.SphereGeometry(0.315, 28, 18, 0, Math.PI * 2, 0, Math.PI * 0.52), hair, 0, 1.44, -0.03);
    hairCap.rotation.x = -0.35;
    person.add(body, ball(0.3, skin, 0, 1.42, 0), hairCap,
               ball(0.032, hair, -0.1, 1.44, 0.285), ball(0.032, hair, 0.1, 1.44, 0.285));
    const smile = new THREE.Mesh(new THREE.TorusGeometry(0.085, 0.016, 8, 16, Math.PI), hair);
    smile.position.set(0, 1.36, 0.285);
    smile.rotation.z = Math.PI;
    person.add(smile);
    const arms = [-1, 1].map(side => {
        const arm = group(mesh(new THREE.CapsuleGeometry(0.075, 0.42, 6, 12), cloth, 0, -0.22, 0), ball(0.095, skin, 0, -0.5, 0));
        arm.position.set(side * 0.29, 0.93, 0.04);
        person.add(arm);
        return { arm, side };
    });
    person.scale.setScalar(h);
    person.rotation.y = angle + Math.PI;              // look at the plate
    scene.add(person);

    const mound = ball(0.37, plain(DISHES[i], 0.8), 0, 0.2, 0);
    mound.scale.y = 0.48;
    const bowl = group(mesh(bowlGeometry, BOWL), mound, ball(0.06, plain("#3fae49"), 0.06, 0.37, 0.05), ball(0.05, plain("#3fae49"), -0.07, 0.36, -0.03));
    BOWL.side = THREE.DoubleSide;
    scene.add(bowl);
    guests.push({ person, bowl, angle, h, arms });
}

// ---------- Golden crumbs that burst out when the bin opens ----------
const CRUMBS = 220;
const crumbs = new THREE.InstancedMesh(new THREE.TetrahedronGeometry(0.075),
    new THREE.MeshStandardMaterial({ roughness: 0.4, emissive: "#7a4a00", emissiveIntensity: 0.6 }), CRUMBS);
const crumbData = [];
for (let i = 0; i < CRUMBS; i++) {
    const a = random() * Math.PI * 2, s = 1.2 + random() * 4.2;
    crumbData.push({ vx: Math.cos(a) * s, vz: Math.sin(a) * s, vy: 4 + random() * 6.5, spin: random() * 12, size: 0.5 + random() });
    crumbs.setColorAt(i, new THREE.Color(["#ffb52e", "#ff4f9a", "#2ee6ff", "#fff6df"][i % 4]));
}
crumbs.frustumCulled = false;
scene.add(crumbs);
const dummy = new THREE.Object3D();

// ============================================================
// One picture of the film at time t (seconds)
// ============================================================
let mouseX = 0, mouseY = 0, lookX = 0, lookY = 0;
const at = new THREE.Vector3();

function setPicture(t) {
    const fold = part(t, LENGTH - 2.2, LENGTH - 0.5);          // back to a bin at the end
    const open = strong(part(t, 5.6, 7.5)) * (1 - strong(fold));
    const lift = smooth(part(t, 6.0, 7.6)) * (1 - smooth(fold));
    const warm = smooth(part(t, 5.6, 7.4)) * (1 - smooth(fold));
    sky.material.uniforms.warm.value = warm;

    // The bin shakes before it changes
    const shake = smooth(part(t, 4.2, 5.5)) * (1 - part(t, 5.55, 5.8));
    machine.position.set(Math.sin(t * 47) * 0.05 * shake, lift * 0.5 + Math.abs(Math.sin(t * 31)) * 0.07 * shake, 0);
    machine.rotation.z = Math.sin(t * 39) * 0.035 * shake;
    machine.rotation.y = strong(part(t, 5.5, 8.2)) * Math.PI * 2 - strong(part(t, LENGTH - 2.4, LENGTH - 0.3)) * Math.PI * 2
                         + 0.35 + Math.sin(t / LENGTH * Math.PI * 2) * 0.12;
    glow.intensity = shake * 30 + 90 * part(t, 5.4, 5.8) * (1 - smooth(part(t, 6.0, 8.4))) + warm * 4;
    glow.position.y = mix(1.2, 3.4, smooth(part(t, 6.4, 8.4)) * (1 - smooth(fold)));

    panels.forEach((p, i) => {
        const late = (i % 2) * 0.22 + (i / PANELS) * 0.25;     // panels open one after the other
        const o = clamp(strong(part(t, 5.6 + late, 7.3 + late)) * (1 - strong(part(t, LENGTH - 2.2 + late * 0.6, LENGTH - 0.75 + late * 0.6))));
        p.lower.rotation.x = mix(0.13 + shake * 0.05 * (i % 2), Math.PI / 2, o);
        p.upper.rotation.x = mix(0, -0.55, o);
        const out = smooth(clamp((o - 0.45) / 0.55));
        p.blade.visible = out > 0.01;
        p.blade.scale.set(mix(0.25, 1, out), 1, mix(0.25, 1, out));
    });

    // Lid: open while food falls, shut, blown away, back at the end
    const lidOpen = smooth(part(t, 0, 0.4)) - bounce(part(t, 3.55, 4.0));
    const fly = part(t, 5.55, 6.6), back = 1 - bounce(part(t, LENGTH - 1.1, LENGTH - 0.25));
    const away = t < LENGTH - 1.2 ? fly * fly * 9 + fly * 3 : back * 9;
    lid.position.set(0, 2.24 + away, -1.32);
    lid.rotation.set(-1.95 * lidOpen - (t < LENGTH - 1.2 ? fly * 5 : back * 0.8), 0, 0);
    lid.visible = away < 11.9;

    // Food falls in, comes out fresh
    const fresh = smooth(part(t, 6.2, 7.6));
    for (const c of foodColors) c.material.color.lerpColors(c.stale, c.fresh, fresh);
    items.forEach((item, i) => {
        const m = item.model, falling = part(t, item.at, item.at + 1.15);
        if (t < 6) {
            const inside = 0.45 + i * 0.1;
            const x = mix(item.from[0], 0, smooth(falling)), z = mix(item.from[1], 0, smooth(falling));
            m.position.set(x, mix(4.4, inside, falling * falling) + Math.sin(falling * Math.PI) * 1.4, z);
            m.rotation.set(falling * item.spin[0], falling * item.spin[1], falling * item.spin[2]);
            m.scale.setScalar(falling > 0 ? 0.85 : 0.0001);
        } else {
            const k = part(t, 6.0 + i * 0.12, 7.9 + i * 0.12), end = 1 - smooth(part(t, LENGTH - 2.9, LENGTH - 2.2));
            const e = smooth(k), turn = (1 - e) * 7;
            m.position.set(item.plate[0] * e, mix(0.6, item.plate[1], e) + Math.sin(k * Math.PI) * 2.3, item.plate[2] * e);
            m.rotation.set(item.lie[0] + turn, item.lie[1] + turn, item.lie[2] + turn * 0.6);
            m.scale.setScalar(Math.max(0.0001, 0.95 * end));
        }
    });

    // People come, bowls fly to them
    guests.forEach((guest, i) => {
        const order = Math.abs(i - 3) * 0.16;
        const come = bounce(part(t, 9.6 + order, 10.6 + order)) * (1 - smooth(part(t, LENGTH - 3.0, LENGTH - 2.2)));
        const got = smooth(part(t, 12.4 + order * 1.5, 12.9 + order * 1.5));
        const hop = Math.abs(Math.sin((t - 12.6 - order) * 5.2)) * 0.13 * got * (1 - part(t, 15.5, 16.4));
        const { person, bowl, angle, h } = guest;
        person.position.set(Math.sin(angle) * 3.95, -0.14 + hop, Math.cos(angle) * 3.95);
        person.scale.set(h * mix(0.6, 1, come), h * Math.max(0.0001, come), h * mix(0.6, 1, come));
        person.visible = come > 0.01;
        const reach = smooth(part(t, 11.3 + order, 11.9 + order));
        for (const { arm, side } of guest.arms) arm.rotation.set(mix(0, -1.25, reach), 0, side * mix(0.32, -0.12, reach));

        const pop = bounce(part(t, 8.0 + i * 0.1, 8.6 + i * 0.1)) * (1 - smooth(part(t, LENGTH - 3.0, LENGTH - 2.4)));
        const go = smooth(part(t, 11.4 + order * 1.5, 12.7 + order * 1.5));
        const r = mix(1.92, 3.95 - 0.55 * h, go);
        const plateY = machine.position.y + 0.14, handY = -0.14 + 0.72 * h + hop;
        bowl.position.set(Math.sin(angle) * r, mix(plateY, handY, go) + Math.sin(go * Math.PI) * 1.25, Math.cos(angle) * r);
        bowl.scale.setScalar(Math.max(0.0001, pop * mix(1, 0.86, go)));
        bowl.visible = pop > 0.01;
    });

    // Crumbs
    const b = t - 5.6;
    crumbs.visible = b > 0 && b < 2.2;
    if (crumbs.visible) {
        crumbData.forEach((c, i) => {
            dummy.position.set(c.vx * b, 1.2 + c.vy * b - 4.9 * b * b, c.vz * b);
            dummy.rotation.set(c.spin * b, c.spin * b * 1.3, 0);
            dummy.scale.setScalar(c.size * (1 - part(b, 1.3, 2.2)));
            dummy.updateMatrix();
            crumbs.setMatrixAt(i, dummy.matrix);
        });
        crumbs.instanceMatrix.needsUpdate = true;
    }

    // Camera: low in front of the bin, then higher to look into the plate
    const aspect = canvas.clientWidth / canvas.clientHeight;
    const rise = smooth(part(t, 5.4, 8.0)) * (1 - smooth(part(t, LENGTH - 2.2, LENGTH - 0.3)));
    const wide = smooth(part(t, 8.8, 10.8)) * (1 - smooth(part(t, LENGTH - 2.2, LENGTH - 0.3)));
    lookX += (mouseX - lookX) * 0.05;
    lookY += (mouseY - lookY) * 0.05;
    const up = mix(0.24, 0.62, rise) - lookY * 0.18, side = lookX * 0.5;
    const seen = mix(mix(4.6, 6.6, rise), 9.4, wide);          // width that must fit on the screen
    const tall = mix(mix(7.4, 6.8, rise), 7.7, wide);          // height that must fit
    const half = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const distance = Math.max(seen / (2 * half * aspect), tall / (2 * half)) * 1.02;
    at.set(0, mix(1.5, 0.65, rise), mix(0, -0.55, wide));
    camera.position.set(Math.sin(side) * Math.cos(up) * distance, at.y + Math.sin(up) * distance,
                        at.z + Math.cos(side) * Math.cos(up) * distance);
    camera.lookAt(at);
}

// ---------- Size, mouse, play and pause ----------
function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    // Not more than about 2.6 million dots, so it also runs smoothly on a normal laptop
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2, Math.sqrt(2600000 / (w * h))));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.setViewOffset(w, h, 0, h * 0.16, w, h);             // the action is above the words
    camera.updateProjectionMatrix();
    sky.material.uniforms.aspect.value = w / h;
}
addEventListener("resize", () => { resize(); draw(); });
addEventListener("pointermove", e => {
    mouseX = e.clientX / innerWidth - 0.5;
    mouseY = e.clientY / innerHeight - 0.5;
});

let time = reduceMotion ? 14.5 : 0, playing = !reduceMotion, last = 0, request = 0;
function draw() {
    setPicture(time);
    renderer.render(scene, camera);
    window.showCaption(time);
}
function frame(now) {
    if (!playing) return;
    time = (time + Math.min((now - last) / 1000, 0.05)) % LENGTH;
    last = now;
    draw();
    request = requestAnimationFrame(frame);
}
function play() {
    cancelAnimationFrame(request);
    playing = true;
    last = performance.now();
    request = requestAnimationFrame(frame);
}

resize();
draw();
if (playing) play();

// Used by the pause button, and to jump to one moment of the film
window.film = {
    get playing() { return playing; },
    play, pause() { playing = false; },
    jump(t) { playing = false; time = t; draw(); },
};
document.body.classList.add("film-ready");
