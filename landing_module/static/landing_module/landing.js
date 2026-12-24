const toggle = document.querySelector("#menu-toggle");
const navigation = document.querySelector("#navigation");
const links = [...navigation.querySelectorAll("a")];

function showMenu(open) {
    navigation.classList.toggle("open", open);
    toggle.setAttribute("aria-expanded", String(open));
    toggle.querySelector("i").className = open ? "fa-solid fa-xmark" : "fa-solid fa-bars";
}

toggle.addEventListener("click", event => {
    const opening = !navigation.classList.contains("open");
    showMenu(opening);
    if (opening && event.detail === 0) links[0].focus();
});
document.addEventListener("click", event => {
    if (navigation.classList.contains("open") && !toggle.contains(event.target)) showMenu(false);
});
document.addEventListener("keydown", event => {
    if (event.key === "Escape" && navigation.classList.contains("open")) {
        showMenu(false);
        toggle.focus();
    }
});
document.querySelector(".navbar").addEventListener("focusout", event => {
    if (!event.currentTarget.contains(event.relatedTarget)) showMenu(false);
});

const sections = links.map(link => document.querySelector(link.hash));
let activeLink;
function markCurrent() {
    const current = sections.filter(section => section.getBoundingClientRect().top <= innerHeight * .35).pop();
    const nextLink = links[sections.indexOf(current)] || links[0];
    if (nextLink === activeLink) return;
    activeLink?.removeAttribute("aria-current");
    nextLink.setAttribute("aria-current", "location");
    activeLink = nextLink;
}
markCurrent();
window.addEventListener("scroll", markCurrent, { passive: true });
window.addEventListener("resize", markCurrent);

const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
if (!reducedMotion.matches && "IntersectionObserver" in window) {
    const observer = new IntersectionObserver(entries => {
        for (const entry of entries) {
            if (!entry.isIntersecting) continue;
            entry.target.classList.add("visible");
            observer.unobserve(entry.target);
        }
    });
    document.querySelectorAll("[data-reveal]").forEach(element => observer.observe(element));
}

const sky = document.querySelector(".sky");
const school = sky.querySelector(".school");
sky.addEventListener("pointermove", event => {
    if (reducedMotion.matches || event.pointerType !== "mouse") return;
    const bounds = sky.getBoundingClientRect();
    const pitch = .5 - (event.clientY - bounds.top) / bounds.height;
    const yaw = (event.clientX - bounds.left) / bounds.width - .5;
    school.style.setProperty("--pitch", pitch * 12 + "deg");
    school.style.setProperty("--yaw", yaw * 16 + "deg");
});
sky.addEventListener("pointerleave", () => {
    school.style.removeProperty("--pitch");
    school.style.removeProperty("--yaw");
});
