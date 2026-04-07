const cfg = window.__BOOK__;

const canvas = document.getElementById("pdfCanvas");
const ctx = canvas.getContext("2d");

const lockOverlay = document.getElementById("readerLock");

const timeSpentEl = document.getElementById("timeSpent");
const statusEl = document.getElementById("statusText");
const pageInfoEl = document.getElementById("pageInfo");
const progressInfoEl = document.getElementById("progressInfo");

const btnStart = document.getElementById("btnStart");
const btnPause = document.getElementById("btnPause");
const btnResume = document.getElementById("btnResume");
const btnReset = document.getElementById("btnReset");
const btnPrev = document.getElementById("btnPrev");
const btnNext = document.getElementById("btnNext");

// Modal elements
const resumeModal = document.getElementById("resumeModal");
const resumeInfo = document.getElementById("resumeInfo");
const modalResumeBtn = document.getElementById("modalResumeBtn");
const modalStartOverBtn = document.getElementById("modalStartOverBtn");
const modalCancelBtn = document.getElementById("modalCancelBtn");

let pdfDoc = null;
let totalPages = 1;
let pageNum = cfg.startOver ? 1 : (cfg.lastPage || 1);

let running = false;
let canNavigate = false; //  locked until Start/Resume
let seconds = cfg.startOver ? 0 : (cfg.secondsSpent || 0);

let lastActivity = Date.now();
const INACTIVITY_MS = 120000; // 2 min

function mmss(s){
  const m = Math.floor(s/60);
  const r = s%60;
  return `${m}:${r.toString().padStart(2,"0")}`;
}

function setStatus(txt){ statusEl.textContent = txt; }
function updateTimerUI(){ timeSpentEl.textContent = mmss(seconds); }
function updatePageUI(){
  pageInfoEl.textContent = `${pageNum} / ${totalPages}`;
  const pct = Math.round((pageNum / totalPages) * 100);
  progressInfoEl.textContent = `${pct}%`;
}

function setNavEnabled(enabled){
  canNavigate = enabled;
  btnPrev.disabled = !enabled;
  btnNext.disabled = !enabled;
  btnPause.disabled = !enabled;
  btnReset.disabled = !enabled;
}

function showLock(show){
  lockOverlay.style.display = show ? "flex" : "none";
}

let currentRating = 0;

async function saveProgress(status="in_progress"){
  await fetch("/api/progress/update", {
    method: "POST",
    headers: {"Content-Type":"application/json"},
    body: JSON.stringify({
      book_id: cfg.id,
      last_page: pageNum,
      total_pages: totalPages,
      seconds_spent: seconds,
      status,
      rating: currentRating
    })
  });
}

async function renderPage(num){
  const page = await pdfDoc.getPage(num);
  const viewport = page.getViewport({ scale: 1.25 });
  canvas.height = viewport.height;
  canvas.width = viewport.width;
  await page.render({ canvasContext: ctx, viewport }).promise;
  updatePageUI();
}

function clampPage(n){
  if (n < 1) return 1;
  if (n > totalPages) return totalPages;
  return n;
}

async function nextPage(){
  if (!canNavigate) return;
  pageNum = clampPage(pageNum + 1);
  await renderPage(pageNum);
  lastActivity = Date.now();
  await saveProgress("in_progress");
  if (pageNum === totalPages){
    await completeBook();
  }
}

async function prevPage(){
  if (!canNavigate) return;
  pageNum = clampPage(pageNum - 1);
  await renderPage(pageNum);
  lastActivity = Date.now();
  await saveProgress("in_progress");
}

function startSession(){
  running = true;
  setStatus("IN PROGRESS");
  setNavEnabled(true);
  showLock(false);

  //  start button disabled once started
  btnStart.disabled = true;

  // resume button only for paused state later
  btnResume.style.display = "none";
}

function pauseSession(){
  if (!running) return;
  running = false;
  setStatus("PAUSED");
  saveProgress("in_progress");

  //  show resume only after user actually paused
  btnResume.style.display = "inline-block";
  btnResume.disabled = false;
}

function resumeSession(){
  running = true;
  setStatus("IN PROGRESS");
  setNavEnabled(true);
  showLock(false);
}

async function resetSession(){
  running = false;
  seconds = 0;
  pageNum = 1;
  updateTimerUI();
  setStatus("RESET");
  setNavEnabled(false);
  showLock(true);
  btnStart.disabled = false;
  btnResume.style.display = "none";
  await renderPage(pageNum);
  await saveProgress("in_progress");
}

async function completeBook(){
  running = false;
  setStatus("COMPLETED");
  setNavEnabled(false);
  
  const ratingModal = document.getElementById("ratingModal");
  if (!ratingModal) {
      await saveProgress("completed");
      alert("🎉 Congratulations! You finished the book.");
      window.location.href = "/category/" + cfg.categoryId;
      return;
  }
  
  ratingModal.style.display = "flex";
  
  const stars = document.querySelectorAll(".star");
  const btnSubmitRating = document.getElementById("btnSubmitRating");
  
  stars.forEach(star => {
    star.onclick = () => {
      currentRating = parseInt(star.getAttribute("data-val"));
      stars.forEach(s => {
        s.textContent = parseInt(s.getAttribute("data-val")) <= currentRating ? "★" : "☆";
      });
      btnSubmitRating.disabled = false;
    };
  });
  
  document.getElementById("btnSubmitRating").onclick = async () => {
    await saveProgress("completed");
    window.location.href = "/category/" + cfg.categoryId;
  };
  
  document.getElementById("btnSkipRating").onclick = async () => {
    currentRating = 0;
    await saveProgress("completed");
    window.location.href = "/category/" + cfg.categoryId;
  };
}

// Timer loop
setInterval(() => {
  if (!running) return;

  if (Date.now() - lastActivity > INACTIVITY_MS) {
    pauseSession();
    alert("Auto-paused due to inactivity.");
    return;
  }

  seconds += 1;
  updateTimerUI();
  if (seconds % 10 === 0) saveProgress("in_progress");
}, 1000);

document.addEventListener("mousemove", () => lastActivity = Date.now());

//  lock arrow keys until started/resumed
document.addEventListener("keydown", (e) => {
  lastActivity = Date.now();
  if (!canNavigate) return;
  if (e.key === "ArrowRight") nextPage();
  if (e.key === "ArrowLeft") prevPage();
});

// Buttons
btnStart.addEventListener("click", () => startSession());
btnPause.addEventListener("click", () => pauseSession());
btnResume.addEventListener("click", () => resumeSession());
btnReset.addEventListener("click", () => resetSession());
btnPrev.addEventListener("click", () => prevPage());
btnNext.addEventListener("click", () => nextPage());

// PDF.js worker
pdfjsLib.GlobalWorkerOptions.workerSrc =
  "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";

// Load PDF
pdfjsLib.getDocument(cfg.pdfUrl).promise.then(async (pdf) => {
  pdfDoc = pdf;
  totalPages = pdf.numPages;

  // show first page but LOCK navigation until Start/Resume
  updateTimerUI();
  await renderPage(pageNum);

  setNavEnabled(false);
  showLock(true);
  setStatus("Not started");

  //  Resume popup only if progress exists AND user previously spent time
  const hasResume = (cfg.hasProgress === 1 && cfg.secondsSpent > 0 && cfg.status !== "completed" && !cfg.startOver);

  if (hasResume) {
    resumeInfo.textContent = `You stopped at page ${cfg.lastPage}. Time spent: ${mmss(cfg.secondsSpent)}.`;
    resumeModal.style.display = "flex";

    // Start button disabled until user chooses
    btnStart.disabled = true;

    modalResumeBtn.onclick = () => {
      resumeModal.style.display = "none";
      // resume automatically (no extra clicking)
      startSession();
      resumeSession();
    };

    modalStartOverBtn.onclick = async () => {
      resumeModal.style.display = "none";
      btnStart.disabled = false;
      await resetSession();
    };

    modalCancelBtn.onclick = () => {
      resumeModal.style.display = "none";
      // allow user to press Start if they want new session
      btnStart.disabled = false;
    };

  } else {
    // New book: Resume hidden
    btnResume.style.display = "none";
    btnStart.disabled = false;
  }

}).catch(() => {
  alert("Failed to load PDF. Use Open PDF link.");
});