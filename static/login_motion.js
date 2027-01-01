// Spring movements of the login page, made with the open-source library Motion (motion.dev):
// the panel comes in and leans to the mouse, the title jumps in letter by letter, and the bin can be grabbed.
// The page also works without this file.
(function () {
    if (!window.Motion || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const { animate, stagger } = Motion, $ = id => document.getElementById(id);
    const main = document.querySelector("main"), sign = $("sign"), hand = $("hand"), title = $("loginTitle");
    const mouse = matchMedia("(hover: hover) and (min-width: 901px)").matches;

    // The title, letter by letter. Screen readers still get the whole title.
    window.newTitle = function () {
        const text = title.textContent;
        title.setAttribute("aria-label", text);
        title.replaceChildren(...[...text].map(function (letter) {
            const span = document.createElement("span");
            span.ariaHidden = "true";
            span.textContent = letter;
            return span;
        }));
        animate(title.children, { y: [26, 0], rotate: [14, 0], opacity: [0, 1] }, { type: "spring", duration: .7, bounce: .45, delay: stagger(.022) });
    };
    newTitle();
    if (!document.documentElement.dataset.again) {
        animate(sign, { opacity: [0, 1], x: [90, 0], rotateY: [-28, 0] }, { type: "spring", duration: 1.3, bounce: .22, delay: .1 });
        animate([...$("form").children].slice(1), { y: [34, 0], opacity: [0, 1] }, { type: "spring", duration: .9, bounce: .25, delay: stagger(.06, { startDelay: .3 }) });
    }

    // The panel leans to the mouse, and the button is pulled a little towards it
    const soft = { type: "spring", stiffness: 140, damping: 18 };
    if (mouse) {
        sign.addEventListener("pointermove", function (e) {
            const box = $("form").getBoundingClientRect();
            const x = (e.clientX - box.left) / box.width - .5, y = (e.clientY - box.top) / box.height - .5;
            animate(sign, { rotateY: x * 9, rotateX: -y * 7 }, soft);
        });
        sign.addEventListener("pointerleave", function () { animate(sign, { rotateY: 0, rotateX: 0 }, soft); });
        const go = document.querySelector(".go");
        go.addEventListener("pointermove", function (e) {
            animate(go, { x: (e.offsetX / go.offsetWidth - .5) * 12, y: (e.offsetY / go.offsetHeight - .5) * 8 }, soft);
        });
        go.addEventListener("pointerleave", function () { animate(go, { x: 0, y: 0 }, soft); });
    }

    // Grab the bin and turn it
    let held = false, near = false;
    const overPicture = e => !e.target.closest(".side, button, a") && document.documentElement.classList.contains("live");
    main.addEventListener("pointerdown", function (e) {
        if (!overPicture(e) || !film.grab || !film.grab(e.clientX)) return;
        held = true;
        main.classList.add("held");
        main.setPointerCapture(e.pointerId);
        if (mouse) animate(hand, { scale: .72 }, soft);
    });
    function hide() { if (near && !held) { near = false; animate(hand, { opacity: 0, scale: .3 }, { duration: .2 }); } }
    // a press in the form hides the sign at once
    addEventListener("pointerdown", function (e) { if (!overPicture(e)) hide(); });
    addEventListener("focusin", hide);
    main.addEventListener("pointermove", function (e) {
        if (held) film.turn(e.clientX);
        if (!mouse) return;
        // the round sign shows only near the bin
        const show = held || overPicture(e) && Math.abs(e.clientX / innerWidth - .37) < .2 && e.clientY > innerHeight * .12;
        animate(hand, { x: e.clientX, y: e.clientY }, { type: "spring", stiffness: 520, damping: 38 });
        if (show !== near) { near = show; animate(hand, { opacity: show ? 1 : 0, scale: show ? 1 : .3 }, { type: "spring", duration: .5, bounce: .35 }); }
    });
    function drop() {
        if (!held) return;
        held = false;
        main.classList.remove("held");
        film.letGo();
        if (mouse) animate(hand, { scale: 1 }, { type: "spring", duration: .6, bounce: .5 });
    }
    main.addEventListener("pointerup", drop);
    main.addEventListener("pointercancel", drop);
    main.addEventListener("pointerleave", hide);
})();
