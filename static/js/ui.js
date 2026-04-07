document.addEventListener("DOMContentLoaded", () => {
  const drawer = document.getElementById("drawer");
  const menuBtn = document.getElementById("menuBtn");
  const closeBtn = document.getElementById("closeDrawer");
  const brandHome = document.getElementById("brandHome");

  const open = () => drawer && drawer.classList.add("open");
  const close = () => drawer && drawer.classList.remove("open");

  if (menuBtn) menuBtn.addEventListener("click", (e) => {
    e.preventDefault();
    open();
  });

  if (closeBtn) closeBtn.addEventListener("click", (e) => {
    e.preventDefault();
    close();
  });

  if (brandHome) brandHome.addEventListener("click", () => {
    close();
    
  });

  document.addEventListener("click", (e) => {
    if (!drawer) return;
    if (!drawer.classList.contains("open")) return;
    if (drawer.contains(e.target) || e.target === menuBtn) return;
    close();
  });
});