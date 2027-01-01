// Food models and small building blocks, used by opening3d.js
import * as THREE from "three";

export function randomFrom(seed) {                           // same "random" numbers every time
    return () => (seed = (seed * 16807) % 2147483647) / 2147483647;
}

export const plain = (color, roughness = 0.6) => new THREE.MeshStandardMaterial({ color, roughness });
export function mesh(geometry, material, x = 0, y = 0, z = 0) {
    const m = new THREE.Mesh(geometry, material);
    m.position.set(x, y, z);
    m.castShadow = m.receiveShadow = true;
    return m;
}
export function group(...children) {
    const g = new THREE.Group();
    g.add(...children);
    return g;
}
export const ball = (r, material, x, y, z) => mesh(new THREE.SphereGeometry(r, 32, 24), material, x, y, z);
export const box = (w, h, d, material, x, y, z) => mesh(new THREE.BoxGeometry(w, h, d), material, x, y, z);

// ---------- Food. "stale" is the thrown away look, "fresh" the look on the plate ----------
export const foodColors = [];
export function food(color, roughness = 0.5) {
    const material = plain(color, roughness);
    const fresh = new THREE.Color(color);
    foodColors.push({ material, fresh, stale: fresh.clone().lerp(new THREE.Color("#4d4b3c"), 0.72) });
    return material;
}
const leaf = food("#4fae3d");

export function apple() {
    const outline = [];
    for (let i = 0; i <= 24; i++) {
        const a = i / 24 * Math.PI;
        outline.push(new THREE.Vector2(Math.max(0.001, Math.sin(a) * 0.42 * (1 + 0.12 * Math.cos(a))),
                                       Math.cos(a) * 0.38 - 0.15 * Math.exp(-((a / 0.4) ** 2))));
    }
    const body = mesh(new THREE.LatheGeometry(outline.reverse(), 40), food("#dc2f2b", 0.28));
    const stem = mesh(new THREE.CylinderGeometry(0.02, 0.03, 0.24, 8), food("#6b4424"), 0.01, 0.36, 0);
    const blade = ball(0.12, leaf, 0.12, 0.42, 0);
    blade.scale.set(1, 0.2, 0.55);
    return group(body, stem, blade);
}
export function carrot() {
    const g = group(mesh(new THREE.ConeGeometry(0.2, 1.05, 24), food("#ff7d1a"), 0, -0.2, 0),
                    ball(0.2, food("#ff7d1a"), 0, 0.32, 0));
    g.children[0].rotation.x = Math.PI;
    g.children[1].scale.y = 0.45;
    for (let i = 0; i < 5; i++) {
        const top = mesh(new THREE.ConeGeometry(0.05, 0.42, 8), leaf, Math.cos(i * 1.26) * 0.08, 0.55, Math.sin(i * 1.26) * 0.08);
        top.rotation.set(Math.sin(i * 1.26) * 0.4, 0, -Math.cos(i * 1.26) * 0.4);
        g.add(top);
    }
    return group(g);
}
export function bread() {
    const s = new THREE.Shape();
    s.moveTo(-0.34, -0.38); s.lineTo(0.34, -0.38); s.lineTo(0.34, 0.12);
    s.bezierCurveTo(0.6, 0.2, 0.48, 0.5, 0.2, 0.47); s.lineTo(-0.2, 0.47);
    s.bezierCurveTo(-0.48, 0.5, -0.6, 0.2, -0.34, 0.12); s.lineTo(-0.34, -0.38);
    const make = (depth, bevel, material) => {
        const g = new THREE.ExtrudeGeometry(s, { depth, bevelSize: bevel, bevelThickness: 0.03, bevelSegments: 4 });
        return mesh(g.translate(0, 0, -depth / 2), material);
    };
    const crumb = make(0.2, 0.01, food("#fbe3b0", 0.9));
    crumb.scale.set(0.9, 0.9, 1);
    return group(make(0.14, 0.04, food("#c47a35", 0.8)), crumb);
}
export function banana() {
    const curve = new THREE.QuadraticBezierCurve3(new THREE.Vector3(-0.5, 0.2, 0), new THREE.Vector3(0, -0.42, 0),
                                                  new THREE.Vector3(0.5, 0.2, 0));
    const tip = food("#6b5420");
    const body = mesh(new THREE.TubeGeometry(curve, 28, 0.13, 7), food("#ffd52e", 0.45));
    return group(body, ball(0.115, tip, -0.51, 0.21, 0), ball(0.115, tip, 0.51, 0.21, 0));
}
export function tomato() {
    const body = ball(0.36, food("#ef3b24", 0.22));
    body.scale.y = 0.8;
    const g = group(body);
    for (let i = 0; i < 5; i++) {
        const l = ball(0.13, leaf, Math.cos(i * 1.26) * 0.11, 0.285, Math.sin(i * 1.26) * 0.11);
        l.scale.set(1, 0.18, 0.4);
        l.rotation.y = -i * 1.26;
        g.add(l);
    }
    return g;
}
export function broccoli() {
    const top = food("#2f9e44", 0.9), g = group(mesh(new THREE.CylinderGeometry(0.11, 0.15, 0.42, 14), food("#a9d66b"), 0, -0.2, 0));
    const random = randomFrom(77);
    for (let i = 0; i < 15; i++) {
        const a = i * 2.4, r = 0.3 * Math.sqrt(i / 15);
        g.add(mesh(new THREE.IcosahedronGeometry(0.13 + random() * 0.06, 1), top, Math.cos(a) * r, 0.2 - r * 0.5, Math.sin(a) * r));
    }
    return g;
}
