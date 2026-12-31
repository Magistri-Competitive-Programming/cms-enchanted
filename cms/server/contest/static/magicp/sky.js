// SPDX-License-Identifier: AGPL-3.0-or-later
// Independent light, meteor and reflection layers above the landscape.
function animateSky(canvas) {
    "use strict";
    const ctx = canvas.getContext("2d");
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    if (!ctx || motion.matches) return;
    const random = (a, b) => a + Math.random() * (b - a);
    const seeds = Array.from({length: 135}, () => ({
        x: Math.random(), y: Math.random(), size: random(.7, 2.4),
        phase: random(0, Math.PI * 2), speed: random(.5, 1.8)
    }));
    let previous = 0;
    let width, height, imageX, imageY, imageWidth, imageHeight;

    function resize() {
        width = canvas.clientWidth;
        height = canvas.clientHeight;
        const ratio = Math.min(2, window.devicePixelRatio || 1);
        canvas.width = width * ratio;
        canvas.height = height * ratio;
        ctx.scale(ratio, ratio);
        const mobile = matchMedia("(max-width:680px)").matches;
        const compact = matchMedia("(max-width:1040px)").matches;
        const w = Math.min(width, 1840);
        imageHeight = mobile ? Math.min(368, Math.max(256, width * .68)) : Math.max(w / 3, height);
        imageWidth = imageHeight * 3;
        const anchor = mobile ? 1 : width <= 840 ? .84 : compact ? .78 : width < 1191 ? .66 : .5;
        imageX = (width - imageWidth) * anchor;
        imageY = (height - imageHeight) * (mobile ? 1 : width < 1191 ? .5 : .3);
    }

    function light(x, y, radius, intensity, color) {
        const glow = ctx.createRadialGradient(x, y, 0, x, y, radius);
        glow.addColorStop(0, color);
        glow.addColorStop(1, "transparent");
        ctx.globalAlpha = intensity;
        ctx.fillStyle = glow;
        ctx.fillRect(x - radius, y - radius, radius * 2, radius * 2);
    }

    function paint(ms) {
        if (!canvas.isConnected || motion.matches) {
            ctx.clearRect(0, 0, width, height);
            return;
        }
        requestAnimationFrame(paint);
        if (ms - previous < 32 || canvas.getBoundingClientRect().bottom < 0) return;
        previous = ms;
        const t = ms / 1000;
        ctx.clearRect(0, 0, width, height);
        ctx.globalCompositeOperation = "lighter";
        light(imageX + imageWidth * .85, imageY + imageHeight * .19,
            imageHeight * .28, .12 + .07 * Math.sin(t * 1.7), "#b377ff");
        light(imageX + imageWidth * .79, imageY + imageHeight * .55,
            imageHeight * .12, .17 + .075 * Math.sin(t * 3.4), "#569aff");
        for (const [i, p] of seeds.entries()) {
            const wave = Math.sin(t * p.speed + p.phase);
            const intensity = (wave + 1) / 2;
            if (i < 72) {
                const x = Math.round(p.x * width), y = Math.round(p.y * height * .38);
                const r = Math.round(p.size);
                ctx.globalAlpha = .12 + intensity * .72;
                ctx.fillStyle = "#d5b5ff";
                ctx.fillRect(x, y, r, r);
                if (r > 1 && intensity > .9) {
                    ctx.globalAlpha = (intensity - .9) * 4;
                    ctx.fillRect(x - 3, y, 8, 2);
                    ctx.fillRect(x, y - 3, 2, 8);
                }
            } else if (i < 100) {
                // Reflected castle light ripples in short horizontal bands.
                const y = .719 + p.y * .18;
                const x = .632 + (p.x - .5) * (.15 - .09 * p.y);
                ctx.globalAlpha = intensity * .59;
                ctx.fillStyle = i % 3 === 0 ? "#ffc095" : "#df9fff";
                ctx.fillRect(imageX + x * imageWidth + wave * 4, imageY + y * imageHeight,
                    p.size * (4 + 5 * intensity), 1.6);
            } else {
                const progress = (p.y + t * .075 * p.speed) % 1;
                const x = imageX + (.708 + p.x * .296) * imageWidth + Math.sin(t + p.phase) * 11;
                const y = imageY + (.98 - progress * .45) * imageHeight;
                const alpha = Math.sin(Math.PI * progress) * (.55 + .4 * wave);
                light(x, y, p.size * 5, alpha * .65, "#b963ff");
                ctx.globalAlpha = alpha;
                ctx.fillStyle = "#ffd1ff";
                ctx.fillRect(x, y, p.size, p.size);
            }
        }
        // Short streaks with a bright moving head and a fading tail.
        for (let i = 0; i < 2; i++) {
            const progress = ((t + i * 3.7) % 7.4) / 1.25;
            if (progress >= 1) continue;
            const x = imageX + imageWidth * (.76 - i * .23 - .21 * progress);
            const y = imageY + imageHeight * (.025 + .29 * progress);
            const tail = ctx.createLinearGradient(x, y, x + 110, y - 51);
            tail.addColorStop(0, "#ffeaff");
            tail.addColorStop(.24, "#c078ff");
            tail.addColorStop(1, "transparent");
            ctx.globalAlpha = Math.sin(progress * Math.PI) * .9;
            ctx.fillStyle = tail;
            for (let j = 0; j < 55; j++) ctx.fillRect(x + j * 2, Math.round(y - j * .92), 2, j < 4 ? 3 : 1.5);
            light(x, y, 9, Math.sin(progress * Math.PI), "#eea3ff");
        }
    }

    resize();
    const observer = new ResizeObserver(() => {
        if (canvas.isConnected) resize();
        else observer.disconnect();
    });
    observer.observe(canvas);
    requestAnimationFrame(paint);
}

// Keep the scenery crisp on large projectors without drawing at native 4K.
function animateDisplaySky(canvas) {
    "use strict";
    const ctx = canvas.getContext("2d");
    if (!ctx) return () => {};
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const particles = Array.from({length: 96}, () => ({
        x: Math.random(), y: Math.random(), speed: .5 + Math.random(),
        phase: Math.random() * Math.PI * 2
    }));
    let frame, previous = 0;
    canvas.style.imageRendering = "pixelated";

    function resize() {
        const scale = Math.max(1, canvas.clientWidth / 960, canvas.clientHeight / 720);
        canvas.width = Math.round(canvas.clientWidth / scale);
        canvas.height = Math.round(canvas.clientHeight / scale);
    }

    function paint(ms) {
        frame = requestAnimationFrame(paint);
        if (ms - previous < 32 || document.hidden) return;
        previous = ms;
        const {width, height} = canvas;
        const scene = canvas.parentElement.dataset.landscape;
        const t = ms / 1000;
        ctx.clearRect(0, 0, width, height);
        for (const p of particles) {
            const wave = Math.sin(t * p.speed + p.phase);
            const edge = .12 + .8 * Math.abs(2 * p.x - 1);
            const size = p.speed > 1.15 ? 2 : 1;
            let x = Math.round(p.x * width);
            if (scene === "magicp") {
                const y = Math.round(p.y * height * .64);
                ctx.fillStyle = "#ece0ff";
                ctx.globalAlpha = edge * (.55 + .45 * wave);
                ctx.fillRect(x, y, size, size);
                if (size === 2 && wave > .85) {
                    ctx.globalAlpha = edge * (wave - .85) * 4;
                    ctx.fillRect(x - 2, y, 6, 2);
                    ctx.fillRect(x, y - 2, 2, 6);
                }
            } else if (scene === "estate") {
                x += Math.round(wave * 6);
                ctx.globalAlpha = edge * (.5 + .5 * wave);
                if (p.y > .7) {
                    ctx.fillStyle = "#b5f7ff";
                    ctx.fillRect(x, Math.round(p.y * height), Math.round(6 + wave * 4), 1);
                } else {
                    const y = Math.round(p.y * height + Math.cos(t + p.phase) * 5);
                    ctx.fillStyle = "#ffe075";
                    ctx.fillRect(x, y, size, size);
                    ctx.globalAlpha *= .18;
                    ctx.fillRect(x - 2, y - 2, size + 4, size + 4);
                }
            } else {
                const petals = scene === "pasqua";
                const y = Math.round(((p.y + t * p.speed * .04) % 1) * (height + 8)) - 4;
                x += Math.round(wave * (petals ? 23 : 8));
                ctx.fillStyle = petals ? "#ffb9d6" : "#e4f4ff";
                ctx.globalAlpha = edge * (.77 + .21 * wave);
                ctx.fillRect(x, y, size, size);
                if (petals) ctx.fillRect(x + Math.round(2 * wave), y + size, size + 1, size);
            }
        }
        const progress = (t % 8) / 1.2;
        if (scene === "magicp" && progress < 1) {
            const x = Math.round(width * (.98 - .26 * progress));
            const y = Math.round(height * .06 + width * .12 * progress);
            ctx.fillStyle = "#ffeaff";
            for (let i = 0; i < 32; i++) {
                ctx.globalAlpha = Math.sin(progress * Math.PI) * (1 - i / 32);
                ctx.fillRect(x + i * 2, y - i, 2, i < 3 ? 2 : 1);
            }
        }
    }

    function updateMotion() {
        cancelAnimationFrame(frame);
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        if (!motion.matches) frame = requestAnimationFrame(paint);
    }
    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    motion.addEventListener("change", updateMotion);
    updateMotion();
    return () => {
        cancelAnimationFrame(frame);
        observer.disconnect();
        motion.removeEventListener("change", updateMotion);
    };
}
