(() => {
    const canvas = document.getElementById('sparkleCanvas');
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let particles = [];
    const mouse = { x: null, y: null };
    let sparkleEffectEnabled = false;

    function resizeCanvas() {
        canvas.width = window.innerWidth;
        canvas.height = window.innerHeight;
    }

    window.addEventListener('resize', resizeCanvas);
    resizeCanvas();

    window.addEventListener('mousemove', (e) => {
        mouse.x = e.clientX;
        mouse.y = e.clientY;

        for (let i = 0; i < 2; i++) {
            particles.push(new Particle());
        }
    });

    class Particle {
        constructor() {
            this.x = mouse.x;
            this.y = mouse.y;
            this.size = Math.random() * 5 + 1;
            this.speedX = Math.random() * 3 - 1.5;
            this.speedY = Math.random() * 3 - 1.5;
            this.color = `hsl(${Math.random() * 40 + 180}, 100%, 70%)`;
            this.alpha = 1;
        }

        update() {
            this.x += this.speedX;
            this.y += this.speedY;
            if (this.size > 0.2) this.size -= 0.05;
            this.alpha -= 0.01;
        }

        draw() {
            ctx.save();
            ctx.globalAlpha = this.alpha;
            ctx.fillStyle = this.color;
            ctx.shadowBlur = 10;
            ctx.shadowColor = this.color;
            ctx.beginPath();
            ctx.arc(this.x, this.y, this.size, 0, Math.PI * 2);
            ctx.fill();
            ctx.restore();
        }
    }

    function animateMagicEffect() {
        ctx.clearRect(0, 0, canvas.width, canvas.height);

        if (sparkleEffectEnabled) {

            ctx.fillStyle = 'rgba(0, 0, 0, 0.15)';
            ctx.fillRect(0, 0, canvas.width, canvas.height);

            if (mouse.x !== null) {
                particles.push(new Particle());
            }

            for (let i = 0; i < particles.length; i++) {
                particles[i].update();
                particles[i].draw();

                if (particles[i].alpha <= 0) {
                    particles.splice(i, 1);
                    i--;
                }
            }

        } else {
            particles = [];
        }

        requestAnimationFrame(animateMagicEffect);
    }

    window.addEventListener('message', (event) => {
        const { type, value } = event.data ?? {};
        if (type === 'toggle-sparkle-effect') {
            sparkleEffectEnabled = !!value;
        }
    });

    window.magicSparkleEffect = {
        enable() {
            sparkleEffectEnabled = true;
        },
        disable() {
            sparkleEffectEnabled = false;
        },
        toggle() {
            sparkleEffectEnabled = !sparkleEffectEnabled;
            return sparkleEffectEnabled;
        },
        isEnabled() {
            return sparkleEffectEnabled;
        }
    };

    animateMagicEffect();
})();