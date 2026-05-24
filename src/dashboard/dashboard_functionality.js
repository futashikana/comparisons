let zIndex = 3;
let activeDrag = null;
let activeResize = null;

function shieldIframes() {
    document.querySelectorAll('.window iframe').forEach(f => {
        f.style.pointerEvents = 'none';
    });
}

function unshieldIframes() {
    document.querySelectorAll('.window iframe').forEach(f => {
        f.style.pointerEvents = 'auto';
    });
}

function animateWindow(win, animClass, onComplete) {
    win.classList.add(animClass);
    win.addEventListener('animationend', () => {
        win.classList.remove(animClass);
        if (onComplete) onComplete();
    }, { once: true });
}

function createWindow(name, path) {
    const win = document.createElement('div');
    win.className = 'window';
    win.style.top = '20%';
    win.style.left = '20%';
    win.style.zIndex = zIndex++;

    win.innerHTML = `
        <div class="titlebar">
            <div>${name}</div>.
            <div class="buttons">
                <div class="btn max"></div>
                <div class="btn min"></div>
                <div class="btn close"></div>
            </div>
        </div>
        <div class="content">
            <iframe src="${path}" style="width:100%;height:100%;border:none;"></iframe>
        </div>
        <div class="resizer right"></div>
        <div class="resizer bottom"></div>
        <div class="resizer left"></div>
        <div class="resizer top"></div>
        <div class="resizer br-corner"></div>
        <div class="resizer bl-corner"></div>
        <div class="resizer tr-corner"></div>
        <div class="resizer tl-corner"></div>
    `;

    document.getElementById('desktop').appendChild(win);

    const titlebar = win.querySelector('.titlebar');
    titlebar.addEventListener('mousedown', (e) => {
        shieldIframes();
        const bounds = getBounds();
        activeDrag = { win, offsetX: e.clientX - win.offsetLeft, offsetY: e.clientY - win.offsetTop, bounds };
    });

    // CLOSE
    win.querySelector('.close').onclick = () => {
        animateWindow(win, 'win-anim-close', () => win.remove());
    };

    // MINIMIZE
    win.querySelector('.min').onclick = () => {
        animateWindow(win, 'win-anim-minimize', () => {
            win.style.display = 'none';
            win.classList.remove('win-anim-minimize');

            const chip = document.createElement('span');
            chip.textContent = name;
            chip.className = 'footer-task';
            chip.title = `Click to restore "${name}"`;
            chip.onclick = () => {
                win.style.display = '';
                animateWindow(win, 'win-anim-restore', null);
                chip.remove();

                if (document.getElementById('taskbar-items').children.length === 0) {
                    document.getElementById('footer-copyright').style.display = '';
                }
            };

            document.getElementById('taskbar-items').appendChild(chip);
            document.getElementById('footer-copyright').style.display = 'none';
        });
    };

    // MAXIMIZE
    win.querySelector('.max').onclick = () => {
        const { minTop, maxBottom } = getBounds();
        win.style.width = '100vw';
        win.style.height = (maxBottom - minTop) + 'px';
        win.style.top = minTop + 'px';
        win.style.left = '0';
        win.style.transform = 'none';
        animateWindow(win, 'win-anim-maximize', null);
    };

    function initResize(dir, e) {
        e.preventDefault();
        shieldIframes();
        const bounds = getBounds();
        activeResize = { win, dir, startX: e.clientX, startY: e.clientY, startW: parseInt(getComputedStyle(win).width), startH: parseInt(getComputedStyle(win).height), startLeft: win.offsetLeft, startTop: win.offsetTop, bounds };
    }

    win.querySelector('.resizer.right').addEventListener('mousedown', (e) => initResize('right', e));
    win.querySelector('.resizer.bottom').addEventListener('mousedown', (e) => initResize('bottom', e));
    win.querySelector('.resizer.left').addEventListener('mousedown', (e) => initResize('left', e));
    win.querySelector('.resizer.top').addEventListener('mousedown', (e) => initResize('top', e));
    win.querySelector('.resizer.br-corner').addEventListener('mousedown', (e) => initResize('br', e));
    win.querySelector('.resizer.bl-corner').addEventListener('mousedown', (e) => initResize('bl', e));
    win.querySelector('.resizer.tr-corner').addEventListener('mousedown', (e) => initResize('tr', e));
    win.querySelector('.resizer.tl-corner').addEventListener('mousedown', (e) => initResize('tl', e));
}

function getBounds() {
    const nav = document.querySelector('nav.primary-nav');
    const footer = document.querySelector('footer');
    const minTop = nav ? nav.getBoundingClientRect().bottom : 0;
    const maxBottom = footer ? footer.getBoundingClientRect().top : window.innerHeight;
    return { minTop, maxBottom };
}

document.addEventListener('mousemove', (e) => {
    if (activeDrag) {
        const { win, offsetX, offsetY, bounds } = activeDrag;
        const { minTop, maxBottom } = bounds;
        const maxTop = maxBottom - win.offsetHeight;
        const maxLeft = window.innerWidth - win.offsetWidth;

        win.style.left = Math.min(maxLeft, Math.max(0, e.clientX - offsetX)) + 'px';
        win.style.top = Math.min(maxTop, Math.max(minTop, e.clientY - offsetY)) + 'px';
    }
    if (activeResize) {
        resizeWindow(e, activeResize);
    }
});

function resizeWindow(e, { win, dir, startX, startY, startW, startH, startLeft, startTop, bounds }) {
    const dx = e.clientX - startX;
    const dy = e.clientY - startY;
    const { minTop, maxBottom } = bounds;

    if (dir === 'right')  { win.style.width = Math.max(200, startW + dx) + 'px' }
    if (dir === 'bottom') { win.style.height = Math.max(150, Math.min(startH + dy, maxBottom - win.offsetTop)) + 'px' }
    if (dir === 'left')   { win.style.width = Math.max(200, startW - dx) + 'px'; win.style.left = (startLeft + dx) + 'px' }
    if (dir === 'top') {
        const newTop = Math.max(minTop, startTop + dy);
        win.style.height = Math.max(150, startH - (newTop - startTop)) + 'px';
        win.style.top = newTop + 'px';
    }
    if (dir === 'br') { win.style.width = Math.max(200, startW + dx) + 'px'; win.style.height = Math.max(150, Math.min(startH + dy, maxBottom - win.offsetTop)) + 'px' }
    if (dir === 'bl') { win.style.width = Math.max(200, startW - dx) + 'px'; win.style.left = (startLeft + dx) + 'px'; win.style.height = Math.max(150, Math.min(startH + dy, maxBottom - win.offsetTop)) + 'px' }
    if (dir === 'tr') {
        const newTop = Math.max(minTop, startTop + dy);
        win.style.width = Math.max(200, startW + dx) + 'px';
        win.style.height = Math.max(150, startH - (newTop - startTop)) + 'px';
        win.style.top = newTop + 'px';
    }
    if (dir === 'tl') {
        const newTop = Math.max(minTop, startTop + dy);
        win.style.width = Math.max(200, startW - dx) + 'px';
        win.style.left = (startLeft + dx) + 'px';
        win.style.height = Math.max(150, startH - (newTop - startTop)) + 'px';
        win.style.top = newTop + 'px';
    }
}

document.addEventListener('mouseup', () => {
    activeDrag = null;
    activeResize = null;
    unshieldIframes();
});

function createCalendar() {
    const calendarUrl = "https://calendar.google.com/calendar/embed?wkst=1&ctz=America%2FDenver&showPrint=0&src=dHJ1ZWVnZ2xlc3RvbkBnbWFpbC5jb20&src=Y2xhc3Nyb29tMTA4Mzg5MzM4NDY0MDYzNjc0Nzk3QGdyb3VwLmNhbGVuZGFyLmdvb2dsZS5jb20&src=YTdmMmU1NjkzMWYzYjAxNDAzNTY4MTYyNTc1OGMyOTVlYmJhM2NjZTRmMWRmYmMwNTQwNDE1OTQyZTllNmYxZkBncm91cC5jYWxlbmRhci5nb29nbGUuY29t&src=ZW4udXNhI2hvbGlkYXlAZ3JvdXAudi5jYWxlbmRhci5nb29nbGUuY29t&color=%23039be5&color=%237cb342&color=%237cb342&color=%230b8043";

    createWindow('My Calendar', calendarUrl);
}

function createSettings() {
    const win = document.createElement('div');
    win.className = 'window';
    win.style.width = '95vw';
    win.style.height = 'min(80vw, 80vh)';
    win.style.top = '50%';
    win.style.left = '50%';
    win.style.transform = 'translate(-50%, -50%)';
    win.style.zIndex = zIndex++;

    win.innerHTML = `
        <div class="content">
            <iframe src="settings.html" style="width:100%;height:100%;border:none;"></iframe>
        </div>
    `;

    document.getElementById('desktop').appendChild(win);

    function handleMessage(e) {
        if (e.data?.type === 'close-settings') {
            win.remove();
            window.removeEventListener('message', handleMessage);
        }
    }

    window.addEventListener('message', handleMessage);
}

window.addEventListener('message', (event) => {
    const { type, value } = event.data || {};
    

    if (type === 'set-theme') {
        const isLight = value === 'light';
        document.body.classList.toggle('dashboard-light', isLight);
    }

    if (type === 'set-bg-color') {
        document.body.style.background = value;
    }

    if (type === 'set-brightness') {
        document.body.style.filter = `brightness(${value}%)`;
    }

    if (type === 'reset-bg') {
        document.body.style.background = '';
    }

    // WATER EFFECT
    window.addEventListener('message', (event) => {
        const { type, value } = event.data || {};
        if (type === 'toggle-water-effect') {
            waterEffectEnabled = !!value;
            if (waterEffectEnabled) {
                try {
                    $('.dashboard-body').ripples({
                        resolution: 100,
                        dropRadius: 8,
                        perturbance: 0.01,
                    });
                } catch (e) {
                    console.error('Ripples failed:', e);
                }

            } else {
                try {
                    $('.dashboard-body').ripples('destroy');
                } catch (e) {}
            }
        }
    });

    // DOT EFFECT
    if (type === 'toggle-dot-effect') {
        dotEffectActive = !!value;

        if (!value) {
            grid = grid.map(() => 0);
            ctx.clearRect(0, 0, width, height);
        }
    }

    // SPARKLE EFFECT
    if (type === 'toggle-sparkle-effect') {
        sparkleEffectEnabled = !!value;

        if (!value) {
            particles = [];
            ctx.clearRect(0, 0, canvas.width, canvas.height);
        }
    }

    // DOT SETTINGS
    switch (type) {
        case 'ce-range':
            range = value;
            break;

        case 'ce-distribution':
            distribution = value;
            break;

        case 'ce-intensity':
            intensity = value;
            break;

        case 'ce-maximum':
            maximum = value;
            break;
    }
});
