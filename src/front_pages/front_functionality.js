(function () {
    "use strict";

    function initCardGlint() {
        const cards = document.querySelectorAll(
            ".feature-card, .contributor-card"
        );

        cards.forEach((card) => {
            card.addEventListener("mousemove", (e) => {
                const rect = card.getBoundingClientRect();
                card.style.setProperty("--mx", e.clientX - rect.left + "px");
                card.style.setProperty("--my", e.clientY - rect.top  + "px");
            });
        });
    }

    function initScrollReveal() {
        const revealEls = document.querySelectorAll(".reveal");
        if (!revealEls.length) return;

        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (!entry.isIntersecting) return;

                    const section = entry.target.closest("section");
                    const siblings = section
                        ? section.querySelectorAll(".reveal")
                        : [entry.target];

                    siblings.forEach((el, i) => {
                        setTimeout(() => el.classList.add("visible"), i * 90);
                    });

                    observer.unobserve(entry.target);
                });
            },
            { threshold: 0.12 }
        );

        revealEls.forEach((el) => observer.observe(el));
    }

    function initNavHighlight() {
        const sections = document.querySelectorAll("section[id]");
        const navLinks = document.querySelectorAll(".nav-link");
        if (!sections.length || !navLinks.length) return;

        function onScroll() {
            const scrollY = window.scrollY + window.innerHeight / 3;

            sections.forEach((sec) => {
                const inView =
                    scrollY >= sec.offsetTop &&
                    scrollY < sec.offsetTop + sec.offsetHeight;

                navLinks.forEach((a) => {
                    if (a.dataset.section === sec.id) {
                        a.classList.toggle("btn-outline", inView);
                        a.classList.toggle("btn-filled",  !inView);
                    }
                });
            });
        }

        window.addEventListener("scroll", onScroll, { passive: true });
        onScroll();
    }

    document.addEventListener('mousemove', (e) => {
        document.body.style.setProperty('--mx', `${e.clientX}px`);
        document.body.style.setProperty('--my', `${e.clientY}px`);
    });

    document.addEventListener("DOMContentLoaded", () => {
        initCardGlint();
        initScrollReveal();
        initNavHighlight();
    });
})();