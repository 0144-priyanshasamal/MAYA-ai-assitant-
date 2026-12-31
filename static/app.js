const chatLog = document.getElementById("chat-log");
const chatForm = document.getElementById("chat-form");
const messageInput = document.getElementById("message-input");
const sendBtn = document.getElementById("send-btn");
const memoryList = document.getElementById("memory-list");
const clearHistoryBtn = document.getElementById("clear-history-btn");
const uploadForm = document.getElementById("upload-form");
const fileInput = document.getElementById("file-input");
const uploadBtn = document.getElementById("upload-btn");
const uploadStatus = document.getElementById("upload-status");
const docList = document.getElementById("doc-list");
const proposalsBox = document.getElementById("proposals-box");
const proposalList = document.getElementById("proposal-list");
const approveTasksBtn = document.getElementById("approve-tasks-btn");
const taskList = document.getElementById("task-list");
const voiceBtn = document.getElementById("voice-btn");
const voiceNote = document.getElementById("voice-note");
const ttsToggle = document.getElementById("tts-toggle");
const ttsLabel = document.getElementById("tts-label");
const gcalSyncBtn = document.getElementById("gcal-sync-btn");
const syncStatus = document.getElementById("sync-status");
const hudClock = document.getElementById("hud-clock");
const dorotaCore = document.getElementById("dorota-core");
const progressArc = document.getElementById("progress-arc");
const progressPct = document.getElementById("progress-pct");
const statDocs = document.getElementById("stat-docs");
const statMems = document.getElementById("stat-mems");
const clapBtn = document.getElementById("clap-btn");
const alwaysListenBtn = document.getElementById("always-listen-btn");
const emailBtn = document.getElementById("email-btn");
const camFlipBtn = document.getElementById("cam-flip-btn");
const camToggleBtn = document.getElementById("cam-toggle-btn");
const visionVideo = document.getElementById("vision-video");
const visionCanvas = document.getElementById("vision-canvas");
const visionStatus = document.getElementById("vision-status");
const visionPrompt = document.getElementById("vision-prompt");
const scanBtn = document.getElementById("scan-btn");
const screenScanBtn = document.getElementById("screen-scan-btn");

let currentProposals = [];
let cachedTasksForReminders = [];
const firedReminders = new Set();
let cameraStream = null;
let cameraFacingMode = "environment";
let screenStream = null;
let screenVideo = null;
let clapStream = null;
let clapContext = null;
let clapActive = false;
let lastClapTime = 0;
let clapCooldownUntil = 0;

function updateClock() {
  const now = new Date();
  hudClock.textContent = now.toLocaleString();
}
setInterval(updateClock, 1000);
updateClock();

function updateProgress(tasks, docs, memories) {
  const total = tasks.length;
  const done = tasks.filter((t) => t.done).length;
  const pct = total === 0 ? 0 : Math.round((done / total) * 100);
  const circumference = 113.1;
  progressArc.style.strokeDashoffset = circumference - (pct / 100) * circumference;
  progressPct.textContent = `${pct}%`;
  statDocs.textContent = String(docs.length);
  statMems.textContent = String(memories.length);
}

const SpeechRecognitionAPI =
  window.SpeechRecognition || window.webkitSpeechRecognition;

let isListening = false;
let isBusy = false;
let handsFreeActive = false;
let speechInterrupted = false;
let speechGeneration = 0;
let currentAudio = null;
let currentAudioUrl = null;
let activeUtterance = null;
let bargeInFrames = 0;
let recognition = null;

let signatureVoice = null;

function pickSignatureVoice() {
  if (!("speechSynthesis" in window)) return null;
  const voices = window.speechSynthesis.getVoices();
  if (!voices.length) return null;

  // Prefer articulate British English female voices (closest built-in character)
  const preferredOrder = [
    (v) => /google uk english female/i.test(v.name),
    (v) => /sonia|libby|hazel|kate|serena|martha/i.test(v.name) && /en-gb/i.test(v.lang),
    (v) => /en-gb/i.test(v.lang) && /female/i.test(v.name),
    (v) => /en-gb/i.test(v.lang),
    (v) => v.lang.startsWith("en") && /(zira|aria|jenny|samantha|victoria|female)/i.test(v.name),
    (v) => v.lang.startsWith("en"),
  ];

  for (const matcher of preferredOrder) {
    const found = voices.find(matcher);
    if (found) {
      signatureVoice = found;
      return found;
    }
  }
  signatureVoice = voices[0];
  return signatureVoice;
}

if ("speechSynthesis" in window) {
  pickSignatureVoice();
  window.speechSynthesis.onvoiceschanged = pickSignatureVoice;
} else {
  ttsLabel.classList.add("hidden");
}

function setHandsFree(enabled) {
  handsFreeActive = enabled;
  alwaysListenBtn.textContent = enabled ? "Always Listen: ON" : "Always Listen: OFF";
  alwaysListenBtn.classList.toggle("on", enabled);
}

alwaysListenBtn.addEventListener("click", () => {
  if (handsFreeActive) {
    setHandsFree(false);
    if (recognition && isListening) {
      try {
        recognition.stop();
      } catch (_err) {
        // Ignore stop errors
      }
    }
  } else {
    setHandsFree(true);
    startListening();
  }
});

function startListening() {
  if (!recognition || isListening) return;
  try {
    isListening = true;
    voiceBtn.disabled = true;
    voiceBtn.textContent = "Listening...";
    dorotaCore.classList.add("active");
    recognition.start();
  } catch (_err) {
    isListening = false;
  }
}

if (SpeechRecognitionAPI) {
  voiceBtn.classList.remove("hidden");
  voiceNote.classList.remove("hidden");

  recognition = new SpeechRecognitionAPI();
  recognition.lang = "en-US";
  recognition.interimResults = false;

  voiceBtn.addEventListener("click", () => {
    interruptAndListen();
  });

  recognition.addEventListener("result", (event) => {
    const transcript = event.results[0][0].transcript;
    // When Dorota's window is not focused (e.g. you are in another window), require saying "Dorota" first.
    if (!document.hasFocus()) {
      const wakeMatch = transcript.match(/\b(?:maya|maia|mya)\b[,:\s]*(.*)/i);
      if (!wakeMatch) {
        return;
      }
      const command = wakeMatch[1].trim();
      if (!command) {
        const ack = "Yes? How can I help?";
        appendMessage("assistant", ack);
        speakReply(ack);
        return;
      }
      messageInput.value = command;
      chatForm.requestSubmit();
      return;
    }
    messageInput.value = transcript;
    chatForm.requestSubmit();
  });

  recognition.addEventListener("error", (event) => {
    if (event.error === "no-speech" || event.error === "aborted") {
      return;
    }
    if (event.error === "not-allowed" || event.error === "audio-capture" || event.error === "service-not-allowed") {
      appendMessage("error", `Voice input error: ${event.error}`);
    }
  });

  recognition.addEventListener("end", () => {
    isListening = false;
    voiceBtn.disabled = false;
    voiceBtn.textContent = "Speak";
    dorotaCore.classList.remove("active");
    if (
      handsFreeActive &&
      !isBusy &&
      !isSpeakingNow()
    ) {
      setTimeout(() => {
        if (handsFreeActive && !isBusy && !isListening) {
          startListening();
        }
      }, 250);
    }
  });
}

function isSpeakingNow() {
  const audioPlaying = Boolean(currentAudio && !currentAudio.paused && !currentAudio.ended);
  const synthSpeaking = Boolean("speechSynthesis" in window && window.speechSynthesis.speaking);
  return audioPlaying || synthSpeaking;
}

function stopAllSpeech() {
  speechGeneration += 1;
  speechInterrupted = true;
  if (currentAudio) {
    currentAudio.pause();
    currentAudio.currentTime = 0;
    currentAudio = null;
  }
  if (currentAudioUrl) {
    URL.revokeObjectURL(currentAudioUrl);
    currentAudioUrl = null;
  }
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  activeUtterance = null;
  dorotaCore.classList.remove("active");
  if (!isListening) {
    voiceBtn.textContent = "Speak";
  }
}

function interruptAndListen() {
  setHandsFree(true);
  if (isSpeakingNow()) {
    stopAllSpeech();
  }
  startListening();
}

dorotaCore.addEventListener("click", () => {
  interruptAndListen();
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    interruptAndListen();
  }
});

function splitSpeechChunks(text, maxLen = 130) {
  const sentences = text.replace(/\s+/g, " ").trim().split(/(?<=[.!?])\s+/);
  const chunks = [];
  let current = "";
  for (const s of sentences) {
    if (!s) continue;
    if ((current + " " + s).trim().length <= maxLen) {
      current = (current + " " + s).trim();
    } else {
      if (current) chunks.push(current);
      current = s;
    }
  }
  if (current) chunks.push(current);
  return chunks.length ? chunks : [text];
}

function browserSpeakFallback(text, gen, onEnd) {
  if (!("speechSynthesis" in window)) {
    if (onEnd) onEnd();
    return;
  }
  const chunks = splitSpeechChunks(text);
  const chosen = signatureVoice || pickSignatureVoice();
  speechInterrupted = false;
  dorotaCore.classList.add("active");
  voiceBtn.textContent = "Interrupt";

  let idx = 0;
  function speakNext() {
    if (speechInterrupted || gen !== speechGeneration) {
      return;
    }
    if (idx >= chunks.length) {
      activeUtterance = null;
      dorotaCore.classList.remove("active");
      if (!isListening) voiceBtn.textContent = "Speak";
      clapCooldownUntil = performance.now() + 1200;
      if (onEnd) {
        onEnd();
      } else if (handsFreeActive) {
        startListening();
      }
      return;
    }
    const utterance = new SpeechSynthesisUtterance(chunks[idx++]);
    activeUtterance = utterance;
    if (chosen) utterance.voice = chosen;
    utterance.pitch = 1.05;
    utterance.rate = 0.98;
    utterance.onend = speakNext;
    utterance.onerror = () => {
      activeUtterance = null;
      dorotaCore.classList.remove("active");
      if (!isListening) voiceBtn.textContent = "Speak";
      if (handsFreeActive && !isBusy) setTimeout(() => startListening(), 300);
    };
    window.speechSynthesis.speak(utterance);
  }
  // Short delay after cancel() prevents Chrome from clipping the start of the sentence
  setTimeout(speakNext, 60);
}

async function speakReply(text, onEnd) {
  if (!ttsToggle.checked) {
    if (onEnd) {
      onEnd();
    } else if (handsFreeActive && !isBusy) {
      startListening();
    }
    return;
  }

  stopAllSpeech();
  const myGen = speechGeneration;
  dorotaCore.classList.add("active");
  voiceBtn.textContent = "Interrupt";

  // Speak short 2-4 word confirmations immediately (~50ms) instead of waiting on /tts round-trip
  if (text.trim().length <= 35 && "speechSynthesis" in window) {
    browserSpeakFallback(text, myGen, onEnd);
    return;
  }

  try {
    const res = await fetch("/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    if (!res.ok || myGen !== speechGeneration) {
      throw new Error("TTS unavailable");
    }
    const blob = await res.blob();
    if (myGen !== speechGeneration) return;

    const url = URL.createObjectURL(blob);
    currentAudioUrl = url;
    const audio = new Audio(url);
    currentAudio = audio;

    audio.addEventListener("ended", () => {
      if (myGen !== speechGeneration) return;
      stopAllSpeech();
      clapCooldownUntil = performance.now() + 1000;
      if (onEnd) {
        onEnd();
      } else if (handsFreeActive && !isBusy) {
        startListening();
      }
    });

    audio.addEventListener("error", () => {
      if (myGen !== speechGeneration) return;
      stopAllSpeech();
      browserSpeakFallback(text, myGen, onEnd);
    });

    await audio.play();
  } catch (_err) {
    if (myGen !== speechGeneration) return;
    browserSpeakFallback(text, myGen, onEnd);
  }
}

async function startClapWake() {
  if (clapActive) return;
  try {
    clapStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    clapContext = new (window.AudioContext || window.webkitAudioContext)();
    if (clapContext.state === "suspended") {
      await clapContext.resume();
    }
    const source = clapContext.createMediaStreamSource(clapStream);
    const analyser = clapContext.createAnalyser();
    analyser.fftSize = 512;
    source.connect(analyser);
    const data = new Uint8Array(analyser.fftSize);

    clapActive = true;
    clapBtn.textContent = "Clap Wake: ON";
    clapBtn.classList.add("on");

    function monitor() {
      if (!clapActive) return;
      analyser.getByteTimeDomainData(data);
      let peak = 0;
      for (let i = 0; i < data.length; i++) {
        const amp = Math.abs(data[i] - 128) / 128;
        if (amp > peak) peak = amp;
      }

      // Voice barge-in: require a strong sustained voice/clap so Maya's own speaker doesn't interrupt herself.
      if (isSpeakingNow()) {
        if (peak > 0.65) {
          bargeInFrames += 1;
          if (bargeInFrames >= 6) {
            bargeInFrames = 0;
            interruptAndListen();
          }
        } else {
          bargeInFrames = 0;
        }
        requestAnimationFrame(monitor);
        return;
      }
      bargeInFrames = 0;

      if (isListening) {
        requestAnimationFrame(monitor);
        return;
      }

      const now = performance.now();
      if (peak > 0.32 && now > clapCooldownUntil) {
        if (now - lastClapTime >= 150 && now - lastClapTime <= 1200) {
          clapCooldownUntil = now + 3000;
          lastClapTime = 0;
          setHandsFree(true);
          const greeting = "Maya is online. How can I help?";
          appendMessage("assistant", greeting);
          speakReply(greeting, () => startListening());
        } else {
          lastClapTime = now;
          clapCooldownUntil = now + 140;
        }
      }
      requestAnimationFrame(monitor);
    }
    requestAnimationFrame(monitor);
  } catch (_err) {
    clapBtn.textContent = "Clap Wake: Click to Allow Mic";
    // Retry automatically on first user click if browser blocked auto-mic
    document.addEventListener("click", () => startClapWake(), { once: true });
  }
}

async function stopClapWake() {
  clapActive = false;
  if (clapStream) {
    clapStream.getTracks().forEach((t) => t.stop());
    clapStream = null;
  }
  if (clapContext) {
    await clapContext.close();
    clapContext = null;
  }
  clapBtn.textContent = "Clap Wake: OFF";
  clapBtn.classList.remove("on");
}

// Clap-twice wake detector using Web Audio API
clapBtn.addEventListener("click", async () => {
  if (clapActive) {
    await stopClapWake();
  } else {
    await startClapWake();
  }
});

async function ensureCameraStarted() {
  if (cameraStream) return true;
  try {
    cameraStream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: cameraFacingMode } },
    });
    visionVideo.srcObject = cameraStream;
    visionVideo.classList.remove("hidden");
    scanBtn.disabled = false;
    camToggleBtn.textContent = "Stop Camera";
    visionStatus.textContent = "Camera active.";
    await new Promise((resolve) => {
      if (visionVideo.readyState >= 2) return resolve();
      visionVideo.onloadeddata = () => resolve();
      setTimeout(resolve, 1000);
    });
    return true;
  } catch (err) {
    visionStatus.textContent = `Camera error: ${err.message}`;
    return false;
  }
}

camFlipBtn.addEventListener("click", async () => {
  cameraFacingMode = cameraFacingMode === "environment" ? "user" : "environment";
  camFlipBtn.textContent = cameraFacingMode === "environment" ? "Back Cam" : "Front Cam";
  if (cameraStream) {
    cameraStream.getTracks().forEach((t) => t.stop());
    cameraStream = null;
    await ensureCameraStarted();
  }
});

async function runVisionScan(promptText) {
  const ready = await ensureCameraStarted();
  if (!ready) return;

  scanBtn.disabled = true;
  isBusy = true;
  dorotaCore.classList.add("scanning");
  visionStatus.textContent = "Scanning object...";

  try {
    visionCanvas.width = visionVideo.videoWidth || 640;
    visionCanvas.height = visionVideo.videoHeight || 480;
    const ctx = visionCanvas.getContext("2d");
    ctx.drawImage(visionVideo, 0, 0, visionCanvas.width, visionCanvas.height);
    const dataUrl = visionCanvas.toDataURL("image/jpeg", 0.85);

    const res = await fetch("/vision", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ image_data_url: dataUrl, prompt: promptText }),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Vision scan failed");
    }
    appendMessage("assistant", data.reply);
    isBusy = false;
    speakReply(data.reply);
    if (/\bpdf\b/i.test(text)) {
      const pdfUrl = `/plan.pdf?plan_text=${encodeURIComponent(data.reply)}`;
      appendLinkMessage("Day Plan PDF", pdfUrl);
    }
    await loadState();
    visionStatus.textContent = "Scan complete.";
  } catch (err) {
    visionStatus.textContent = `Error: ${err.message}`;
    appendMessage("error", `Vision error: ${err.message}`);
  } finally {
    isBusy = false;
    scanBtn.disabled = false;
    dorotaCore.classList.remove("scanning");
    if (
      handsFreeActive &&
      !isListening &&
      !(window.speechSynthesis && window.speechSynthesis.speaking)
    ) {
      setTimeout(() => startListening(), 250);
    }
  }
}

// Computer Vision Webcam Scanner
camToggleBtn.addEventListener("click", async () => {
  if (cameraStream) {
    cameraStream.getTracks().forEach((t) => t.stop());
    cameraStream = null;
    visionVideo.srcObject = null;
    visionVideo.classList.add("hidden");
    scanBtn.disabled = true;
    camToggleBtn.textContent = "Start Camera";
    visionStatus.textContent = "Camera offline.";
    return;
  }
  await ensureCameraStarted();
});

scanBtn.addEventListener("click", async () => {
  const promptText =
    visionPrompt.value.trim() ||
    "What object am I showing? Identify it clearly and concisely.";
  appendMessage("user", `[Vision Scan] ${promptText}`);
  await runVisionScan(promptText);
});

async function ensureScreenShared() {
  if (screenStream && screenStream.active) {
    return true;
  }
  screenStream = await navigator.mediaDevices.getDisplayMedia({ video: true });
  const track = screenStream.getVideoTracks()[0];
  if (track) {
    track.addEventListener("ended", () => {
      screenStream = null;
      screenVideo = null;
    });
  }
  screenVideo = document.createElement("video");
  screenVideo.srcObject = screenStream;
  screenVideo.muted = true;
  await screenVideo.play();
  await new Promise((r) => setTimeout(r, 250));
  return true;
}

async function runScreenScan(promptText) {
  screenScanBtn.disabled = true;
  isBusy = true;
  dorotaCore.classList.add("scanning");
  visionStatus.textContent = "Capturing screen...";

  try {
    await ensureScreenShared();

    visionCanvas.width = screenVideo.videoWidth || 1280;
    visionCanvas.height = screenVideo.videoHeight || 720;
    const ctx = visionCanvas.getContext("2d");
    ctx.drawImage(screenVideo, 0, 0, visionCanvas.width, visionCanvas.height);
    const dataUrl = visionCanvas.toDataURL("image/jpeg", 0.8);

    const res = await fetch("/vision", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ image_data_url: dataUrl, prompt: promptText }),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Screen scan failed");
    }
    appendMessage("assistant", data.reply);
    isBusy = false;
    speakReply(data.reply);
    if (/\bpdf\b/i.test(text)) {
      const pdfUrl = `/plan.pdf?plan_text=${encodeURIComponent(data.reply)}`;
      appendLinkMessage("Day Plan PDF", pdfUrl);
    }
    await loadState();
    visionStatus.textContent = "Screen scan complete.";
  } catch (err) {
    const msg =
      err.name === "NotAllowedError"
        ? "Click 'Scan Screen' once to share your screen, then ask by voice anytime."
        : err.message;
    visionStatus.textContent = `Screen error: ${msg}`;
    appendMessage("error", `Screen scan: ${msg}`);
  } finally {
    isBusy = false;
    screenScanBtn.disabled = false;
    dorotaCore.classList.remove("scanning");
    if (
      handsFreeActive &&
      !isListening &&
      !(window.speechSynthesis && window.speechSynthesis.speaking)
    ) {
      setTimeout(() => startListening(), 250);
    }
  }
}

screenScanBtn.addEventListener("click", () => {
  const promptText =
    visionPrompt.value.trim() ||
    "What is on my screen right now? Summarize it concisely.";
  appendMessage("user", `[Screen Scan] ${promptText}`);
  runScreenScan(promptText);
});

function appendMessage(role, text) {
  const div = document.createElement("div");
  div.className = `msg msg-${role}`;
  // Always use textContent (never innerHTML) to prevent script injection (XSS).
  div.textContent = text;
  chatLog.appendChild(div);
  chatLog.scrollTop = chatLog.scrollHeight;
}

function renderProposals(proposals) {
  currentProposals = proposals.map((t) => ({
    title: t.title,
    due: t.due,
    remind_at: t.remind_at || "",
  }));
  proposalList.innerHTML = "";
  if (currentProposals.length === 0) {
    proposalsBox.classList.add("hidden");
    return;
  }
  proposalsBox.classList.remove("hidden");

  currentProposals.forEach((task, index) => {
    const li = document.createElement("li");
    li.className = "proposal-row";

    const titleInput = document.createElement("input");
    titleInput.type = "text";
    titleInput.value = task.title;
    titleInput.addEventListener("input", () => {
      currentProposals[index].title = titleInput.value;
    });

    const dueInput = document.createElement("input");
    dueInput.type = "date";
    dueInput.value = task.due;
    dueInput.addEventListener("input", () => {
      currentProposals[index].due = dueInput.value;
    });

    const timeInput = document.createElement("input");
    timeInput.type = "time";
    timeInput.value = task.remind_at;
    timeInput.title = "Optional reminder time (HH:MM)";
    timeInput.addEventListener("input", () => {
      currentProposals[index].remind_at = timeInput.value;
    });

    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "btn-delete";
    removeBtn.textContent = "Discard";
    removeBtn.addEventListener("click", () => {
      currentProposals.splice(index, 1);
      renderProposals(currentProposals);
    });

    li.appendChild(titleInput);
    li.appendChild(dueInput);
    li.appendChild(timeInput);
    li.appendChild(removeBtn);
    proposalList.appendChild(li);
  });
}

function renderTasks(tasks) {
  taskList.innerHTML = "";
  if (!tasks || tasks.length === 0) {
    const empty = document.createElement("li");
    empty.className = "hint";
    empty.textContent = "No saved tasks yet.";
    taskList.appendChild(empty);
    return;
  }

  for (const task of tasks) {
    const li = document.createElement("li");
    li.className = "item-row";

    const left = document.createElement("label");
    left.className = "task-left";

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = Boolean(task.done);
    checkbox.addEventListener("change", async () => {
      try {
        const res = await fetch(`/tasks/${task.id}/toggle`, { method: "PATCH" });
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.detail || "Could not update task");
        }
        await loadState();
      } catch (err) {
        appendMessage("error", `Error: ${err.message}`);
      }
    });

    const span = document.createElement("span");
    const timeTag = task.remind_at ? ` @ ${task.remind_at}` : "";
    span.textContent = `${task.title} (${task.due}${timeTag})`;
    if (task.done) {
      span.className = "task-done";
    }

    left.appendChild(checkbox);
    left.appendChild(span);

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn-delete";
    delBtn.textContent = "Delete";
    delBtn.addEventListener("click", async () => {
      try {
        const res = await fetch(`/tasks/${task.id}`, { method: "DELETE" });
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.detail || "Could not delete task");
        }
        await loadState();
      } catch (err) {
        appendMessage("error", `Error: ${err.message}`);
      }
    });

    li.appendChild(left);
    li.appendChild(delBtn);
    taskList.appendChild(li);
  }
}

function renderMemories(memories) {
  memoryList.innerHTML = "";
  if (!memories || memories.length === 0) {
    const empty = document.createElement("li");
    empty.className = "hint";
    empty.textContent = "No saved facts yet.";
    memoryList.appendChild(empty);
    return;
  }

  for (const mem of memories) {
    const li = document.createElement("li");
    li.className = "item-row";

    const span = document.createElement("span");
    span.textContent = mem.text;

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn-delete";
    delBtn.textContent = "Delete";
    delBtn.addEventListener("click", async () => {
      try {
        const res = await fetch(`/memories/${mem.id}`, { method: "DELETE" });
        if (!res.ok) {
          const data = await res.json();
          throw new Error(data.detail || "Could not delete memory");
        }
        await loadState();
      } catch (err) {
        appendMessage("error", `Error: ${err.message}`);
      }
    });

    li.appendChild(span);
    li.appendChild(delBtn);
    memoryList.appendChild(li);
  }
}

function renderDocuments(documents) {
  docList.innerHTML = "";
  if (!documents || documents.length === 0) {
    const empty = document.createElement("li");
    empty.className = "hint";
    empty.textContent = "No documents uploaded yet.";
    docList.appendChild(empty);
    return;
  }

  for (const doc of documents) {
    const li = document.createElement("li");
    li.className = "item-row";

    const span = document.createElement("span");
    span.textContent = `${doc.doc} (${doc.chunk_count} chunks)`;

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn-delete";
    delBtn.textContent = "Delete";
    delBtn.addEventListener("click", async () => {
      try {
        const res = await fetch(`/documents/${encodeURIComponent(doc.doc)}`, {
          method: "DELETE",
        });
        if (!res.ok) {
          const data = await res.json();
          throw new Error(data.detail || "Could not delete document");
        }
        await loadState();
      } catch (err) {
        appendMessage("error", `Error: ${err.message}`);
      }
    });

    li.appendChild(span);
    li.appendChild(delBtn);
    docList.appendChild(li);
  }
}

async function loadState() {
  try {
    const response = await fetch("/state");
    if (!response.ok) {
      throw new Error(`Failed to load state (${response.status})`);
    }
    const data = await response.json();
    chatLog.innerHTML = "";
    for (const msg of data.messages || []) {
      appendMessage(msg.role, msg.text);
    }
    const memories = data.memories || [];
    const docs = data.documents || [];
    const tasks = data.tasks || [];
    cachedTasksForReminders = tasks;
    renderMemories(memories);
    renderDocuments(docs);
    renderTasks(tasks);
    updateProgress(tasks, docs, memories);
  } catch (err) {
    appendMessage("error", `Error: ${err.message}`);
  }
}

approveTasksBtn.addEventListener("click", async () => {
  if (currentProposals.length === 0) {
    return;
  }
  approveTasksBtn.disabled = true;
  try {
    const res = await fetch("/tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tasks: currentProposals }),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Could not save tasks");
    }
    renderProposals([]);
    await loadState();
  } catch (err) {
    appendMessage("error", `Error: ${err.message}`);
  } finally {
    approveTasksBtn.disabled = false;
  }
});

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = fileInput.files[0];
  if (!file) {
    uploadStatus.textContent = "Choose a .pdf or .txt file first.";
    return;
  }

  uploadBtn.disabled = true;
  uploadStatus.textContent = "Uploading...";
  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch("/upload", { method: "POST", body: formData });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Upload failed");
    }
    uploadStatus.textContent = `Uploaded ${data.doc} (${data.chunks} chunks).`;
    fileInput.value = "";
    await loadState();
  } catch (err) {
    uploadStatus.textContent = `Error: ${err.message}`;
  } finally {
    uploadBtn.disabled = false;
  }
});

clearHistoryBtn.addEventListener("click", async () => {
  try {
    const res = await fetch("/messages", { method: "DELETE" });
    if (!res.ok) {
      throw new Error(`Failed to clear history (${res.status})`);
    }
    chatLog.innerHTML = "";
  } catch (err) {
    appendMessage("error", `Error: ${err.message}`);
  }
});

function isEmailIntent(text) {
  return /\b(read\s+(my\s+)?emails?|check\s+(my\s+)?(email|emails|inbox)|latest\s+emails?|any\s+new\s+emails?)\b/i.test(text);
}

async function readRecentEmails() {
  emailBtn.disabled = true;
  isBusy = true;
  dorotaCore.classList.add("active");
  try {
    const res = await fetch("/emails?limit=5");
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Could not read emails");
    }
    const emails = data.emails || [];
    if (emails.length === 0) {
      const msg = "Your inbox is empty.";
      appendMessage("assistant", msg);
      isBusy = false;
      speakReply(msg);
      return;
    }
    const lines = emails.map(
      (e, i) => `${i + 1}. From ${e.from}: ${e.subject}${e.snippet ? " — " + e.snippet : ""}`
    );
    const summary = `You have ${emails.length} recent email(s):\n` + lines.join("\n");
    appendMessage("assistant", summary);
    const spoken =
      `You have ${emails.length} recent emails. ` +
      emails
        .slice(0, 3)
        .map((e, i) => `Email ${i + 1} from ${e.from}, subject: ${e.subject}.`)
        .join(" ");
    isBusy = false;
    speakReply(spoken);
  } catch (err) {
    appendMessage("error", `Email error: ${err.message}`);
  } finally {
    isBusy = false;
    emailBtn.disabled = false;
    dorotaCore.classList.remove("active");
    if (
      handsFreeActive &&
      !isListening &&
      !(window.speechSynthesis && window.speechSynthesis.speaking)
    ) {
      setTimeout(() => startListening(), 250);
    }
  }
}

emailBtn.addEventListener("click", () => {
  appendMessage("user", "Read my latest emails.");
  readRecentEmails();
});

function isSleepIntent(text) {
  return /\b(goodbye\s+maya|goodbye|close\s+yourself|go\s+to\s+sleep|stop\s+listening|stop\s+maya|sleep\s+maya)\b/i.test(text);
}

function isScreenVisionIntent(text) {
  return /\b(what('s|\s+is)\s+on\s+(my\s+)?screen|scan\s+(my\s+)?screen|look\s+at\s+(my\s+)?screen|read\s+(my\s+)?screen|check\s+(my\s+)?screen|see\s+(my\s+)?screen)\b/i.test(text);
}

const SITE_URLS = {
  youtube: "https://www.youtube.com",
  google: "https://www.google.com",
  github: "https://github.com",
  gmail: "https://mail.google.com",
  calendar: "https://calendar.google.com",
  linkedin: "https://www.linkedin.com",
  instagram: "https://www.instagram.com",
  whatsapp: "https://web.whatsapp.com",
  chatgpt: "https://chatgpt.com",
  gemini: "https://gemini.google.com",
  drive: "https://drive.google.com",
  "google drive": "https://drive.google.com",
  docs: "https://docs.google.com",
  meet: "https://meet.google.com",
  notion: "https://www.notion.so",
  leetcode: "https://leetcode.com",
  stackoverflow: "https://stackoverflow.com",
  "stack overflow": "https://stackoverflow.com",
  spotify: "https://open.spotify.com",
  netflix: "https://www.netflix.com",
  reddit: "https://www.reddit.com",
  x: "https://x.com",
  twitter: "https://x.com",
  discord: "https://discord.com/app",
  vscode: "https://vscode.dev",
  "vs code": "https://vscode.dev",
  calculator: "https://www.google.com/search?q=calculator",
  calc: "https://www.google.com/search?q=calculator",
  notepad: "https://keep.google.com",
  paint: "https://jspaint.app",
};
const openedSiteTabs = {};

function cleanTarget(raw) {
  return raw.replace(/\s+(?:tab|page|window|app|website|site|for\s+me|please)+$/i, "").trim();
}

function extractSearchIntent(text) {
  const match = text.match(
    /^\s*(?:(?:hey\s+)?maya[,\s]+)?(?:(?:please|can\s+you|could\s+you)\s+)*(?:search|find|look\s+up)\s+(?:for\s+)?(.+?)\s+(?:on|in)\s+([a-zA-Z\s]+?)[.!?]*$/i
  );
  if (!match) return null;
  return { query: match[1].trim(), site: cleanTarget(match[2]) };
}

function isDraftEmailIntent(text) {
  return /\b(draft|write|compose)\s+(?:an?\s+)?email\b/i.test(text);
}

function extractLaunchTarget(text) {
  const match = text.match(
    /^\s*(?:(?:hey\s+)?maya[,\s]+)?(?:(?:please|can\s+you|could\s+you|would\s+you|will\s+you)\s+)*(?:open|launch|start)\s+(?:the\s+)?(.+?)[.!?]*$/i
  );
  return match ? cleanTarget(match[1]) : null;
}

function extractCloseTarget(text) {
  const match = text.match(
    /^\s*(?:(?:hey\s+)?maya[,\s]+)?(?:(?:please|can\s+you|could\s+you|would\s+you|will\s+you)\s+)*(?:close|exit|quit)\s+(?:the\s+)?(.+?)[.!?]*$/i
  );
  return match ? cleanTarget(match[1]) : null;
}

function isVisionIntent(text) {
  return /\b((in|on)\s+my\s+hands?|what('s|\s+is|\s+are)?\s+(this|it|that|these|this\s+thing)|what\s+this\s+thing\s+is|what\s+am\s+i\s+holding|scan\s+(this|it|object|that)|look\s+at\s+(this|that)|how\s+(many|much)\s+calorie|identify\s+(this|it|that)|turn\s+on\s+(the\s+)?camera)\b/i.test(text);
}

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = messageInput.value.trim();
  if (!text) {
    return;
  }

  appendMessage("user", text);
  messageInput.value = "";

  if (isSleepIntent(text)) {
    setHandsFree(false);
    const bye = "Goodbye.";
    appendMessage("assistant", bye);
    speakReply(bye, () => {});
    return;
  }

  if (isScreenVisionIntent(text)) {
    const ack = "Scanning your screen now.";
    appendMessage("assistant", ack);
    speakReply(ack, () => {});
    await runScreenScan(text);
    return;
  }

const isLocalHost = ["127.0.0.1", "localhost", "0.0.0.0", "[::1]"].includes(window.location.hostname);

function buildClientSearchUrl(query, site) {
  const q = query.trim();
  const key = site.toLowerCase().replace(/\s+/g, "");
  if (key === "youtube") {
    return { label: "YouTube", url: `https://www.youtube.com/results?search_query=${encodeURIComponent(q)}` };
  }
  if (key === "linkedin") {
    const isJob = /\bjobs?\b/i.test(q);
    const cleaned = q.replace(/\bjobs?\b(\s+(?:on|in|for))?/gi, "").trim() || q;
    const url = isJob
      ? `https://www.linkedin.com/jobs/search/?keywords=${encodeURIComponent(cleaned)}`
      : `https://www.linkedin.com/search/results/all/?keywords=${encodeURIComponent(cleaned)}`;
    return { label: isJob ? "LinkedIn Jobs" : "LinkedIn", url };
  }
  const map = {
    google: ["Google", `https://www.google.com/search?q=${encodeURIComponent(q)}`],
    github: ["GitHub", `https://github.com/search?q=${encodeURIComponent(q)}`],
    spotify: ["Spotify", `https://open.spotify.com/search/${encodeURIComponent(q)}`],
    netflix: ["Netflix", `https://www.netflix.com/search?q=${encodeURIComponent(q)}`],
    reddit: ["Reddit", `https://www.reddit.com/search/?q=${encodeURIComponent(q)}`],
  };
  if (map[key]) {
    return { label: map[key][0], url: map[key][1] };
  }
  return null;
}

function appendLinkMessage(label, url) {
  const div = document.createElement("div");
  div.className = "msg msg-assistant";
  const a = document.createElement("a");
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  a.textContent = `Open ${label}`;
  a.style.color = "#00e5ff";
  div.appendChild(a);
  chatLog.appendChild(div);
  chatLog.scrollTop = chatLog.scrollHeight;
}

function openUrlSafely(url, label, successMsg) {
  const win = window.open(url, "_blank", "noopener");
  if (win) {
    appendMessage("assistant", successMsg);
    speakReply(successMsg);
  } else {
    appendMessage("assistant", `${successMsg} (Popup blocked—click below or allow popups for this site.)`);
    appendLinkMessage(label, url);
    speakReply("Popup was blocked by your browser. Click the link in chat or allow popups.");
  }
}

  const searchReq = extractSearchIntent(text);
  if (searchReq) {
    if (!isLocalHost) {
      const target = buildClientSearchUrl(searchReq.query, searchReq.site);
      if (!target) {
        appendMessage("error", `Search is not supported for '${searchReq.site}'.`);
        return;
      }
      openUrlSafely(target.url, target.label, `Searching ${target.label} for ${searchReq.query}.`);
      return;
    }
    isBusy = true;
    try {
      const res = await fetch("/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(searchReq),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Search failed");
      }
      appendMessage("assistant", data.reply);
      isBusy = false;
      speakReply(data.reply);
    } catch (err) {
      appendMessage("error", `Search error: ${err.message}`);
    } finally {
      isBusy = false;
      if (
        handsFreeActive &&
        !isListening &&
        !(window.speechSynthesis && window.speechSynthesis.speaking)
      ) {
        setTimeout(() => startListening(), 250);
      }
    }
    return;
  }

  if (isDraftEmailIntent(text)) {
    isBusy = true;
    dorotaCore.classList.add("active");
    try {
      const res = await fetch("/emails/draft", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ instruction: text }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Draft failed");
      }
      appendMessage("assistant", data.reply);
      isBusy = false;
      speakReply(data.reply);
    } catch (err) {
      appendMessage("error", `Email draft error: ${err.message}`);
    } finally {
      isBusy = false;
      dorotaCore.classList.remove("active");
      if (
        handsFreeActive &&
        !isListening &&
        !(window.speechSynthesis && window.speechSynthesis.speaking)
      ) {
        setTimeout(() => startListening(), 250);
      }
    }
    return;
  }

  const launchTarget = extractLaunchTarget(text);
  if (launchTarget) {
    if (!isLocalHost) {
      const rawKey = launchTarget.toLowerCase().replace(/\s+/g, " ").trim();
      const siteKey = SITE_URLS[rawKey] ? rawKey : rawKey.replace(/\s+/g, "");
      if (SITE_URLS[siteKey]) {
        openUrlSafely(SITE_URLS[siteKey], launchTarget, `Opening ${launchTarget}.`);
      } else {
        const msg = `Desktop apps like '${launchTarget}' can only be launched when running Maya locally on Windows.`;
        appendMessage("assistant", msg);
        speakReply(msg);
      }
      return;
    }
    isBusy = true;
    try {
      const res = await fetch("/launch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target: launchTarget }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Could not open target");
      }
      appendMessage("assistant", data.reply);
      isBusy = false;
      speakReply(data.reply);
    } catch (err) {
      appendMessage("error", `Launch error: ${err.message}`);
    } finally {
      isBusy = false;
      if (
        handsFreeActive &&
        !isListening &&
        !(window.speechSynthesis && window.speechSynthesis.speaking)
      ) {
        setTimeout(() => startListening(), 250);
      }
    }
    return;
  }

  const closeTarget = extractCloseTarget(text);
  if (closeTarget) {
    if (!isLocalHost) {
      const msg = "Closing external tabs/apps is only available when running Maya locally on Windows.";
      appendMessage("assistant", msg);
      speakReply(msg);
      return;
    }
    isBusy = true;
    try {
      const res = await fetch("/close", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target: closeTarget }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Could not close target");
      }
      appendMessage("assistant", data.reply);
      isBusy = false;
      speakReply(data.reply);
    } catch (err) {
      appendMessage("error", `Close error: ${err.message}`);
    } finally {
      isBusy = false;
      if (
        handsFreeActive &&
        !isListening &&
        !(window.speechSynthesis && window.speechSynthesis.speaking)
      ) {
        setTimeout(() => startListening(), 250);
      }
    }
    return;
  }

  if (isVisionIntent(text)) {
    const ack = "Scanning that for you right now.";
    appendMessage("assistant", ack);
    speakReply(ack, () => {});
    await runVisionScan(text);
    return;
  }

  if (isEmailIntent(text)) {
    const ack = "Checking your inbox now.";
    appendMessage("assistant", ack);
    speakReply(ack, () => {});
    await readRecentEmails();
    return;
  }

  const weatherMatch = text.match(/\bweather(?:\s+in\s+([a-zA-Z\s]+))?/i);
  const isLoc = /\b(where\s+am\s+i|my\s+(current\s+)?location)\b/i.test(text);
  const newsMatch = text.match(/\b(?:latest\s+|live\s+|top\s+)?news(?:\s+(?:about|on)\s+([a-zA-Z0-9\s]+))?/i);

let visitorGeoCache = null;

async function getVisitorLocation() {
  if (visitorGeoCache) return visitorGeoCache;

  // 1. Try browser geolocation (exact device location if permitted)
  if ("geolocation" in navigator) {
    try {
      const pos = await new Promise((resolve, reject) =>
        navigator.geolocation.getCurrentPosition(resolve, reject, { timeout: 3000 })
      );
      visitorGeoCache = {
        lat: pos.coords.latitude,
        lon: pos.coords.longitude,
        city: "",
      };
      // Enrich city name from browser IP without blocking on failure
      try {
        const ipRes = await fetch("https://ipwho.is/");
        const ipData = await ipRes.json();
        if (ipData && ipData.city) visitorGeoCache.city = ipData.city;
      } catch (_e) {}
      return visitorGeoCache;
    } catch (_err) {
      // Fall through to browser-side IP lookup
    }
  }

  // 2. Browser-side IP lookup (uses visitor's IP, not Render's Oregon server IP)
  try {
    const res = await fetch("https://ipwho.is/");
    const data = await res.json();
    if (data && data.latitude != null && data.longitude != null) {
      visitorGeoCache = {
        lat: data.latitude,
        lon: data.longitude,
        city: data.city || "",
        region: data.region || "",
        country: data.country || "",
      };
      return visitorGeoCache;
    }
  } catch (_err) {}
  return null;
}

  if (weatherMatch || isLoc || newsMatch) {
    isBusy = true;
    try {
      let url = "/location";
      if (weatherMatch) {
        const city = (weatherMatch[1] || "").trim();
        if (city) {
          url = `/weather?city=${encodeURIComponent(city)}`;
        } else {
          const geo = await getVisitorLocation();
          url = geo
            ? `/weather?lat=${encodeURIComponent(geo.lat)}&lon=${encodeURIComponent(geo.lon)}&city=${encodeURIComponent(geo.city || "")}`
            : "/weather";
        }
      } else if (isLoc) {
        const geo = await getVisitorLocation();
        if (geo && (geo.city || geo.country)) {
          const parts = [geo.city, geo.region, geo.country].filter(Boolean);
          const reply = `You are currently in ${parts.join(", ")}.`;
          appendMessage("assistant", reply);
          isBusy = false;
          speakReply(reply);
          return;
        }
      } else if (newsMatch) {
        const topic = (newsMatch[1] || "").trim();
        url = topic ? `/news?topic=${encodeURIComponent(topic)}` : "/news";
      }
      const res = await fetch(url);
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Live info request failed");
      }
      appendMessage("assistant", data.reply);
      isBusy = false;
      speakReply(data.reply);
    } catch (err) {
      appendMessage("error", `Live info error: ${err.message}`);
    } finally {
      isBusy = false;
      if (
        handsFreeActive &&
        !isListening &&
        !(window.speechSynthesis && window.speechSynthesis.speaking)
      ) {
        setTimeout(() => startListening(), 250);
      }
    }
    return;
  }

  sendBtn.disabled = true;
  sendBtn.textContent = "Sending...";
  isBusy = true;
  dorotaCore.classList.add("active");

  try {
    const response = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text }),
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || `Request failed (${response.status})`);
    }
    appendMessage("assistant", data.reply);
    isBusy = false;
    speakReply(data.reply);
    if (/\bpdf\b/i.test(text)) {
      const pdfUrl = `/plan.pdf?plan_text=${encodeURIComponent(data.reply)}`;
      appendLinkMessage("Day Plan PDF", pdfUrl);
    }
    await loadState();
    if (data.proposed_tasks && data.proposed_tasks.length > 0) {
      renderProposals(data.proposed_tasks);
    }
  } catch (err) {
    appendMessage("error", `Error: ${err.message}`);
  } finally {
    isBusy = false;
    sendBtn.disabled = false;
    sendBtn.textContent = "Send";
    dorotaCore.classList.remove("active");
    messageInput.focus();
    if (
      handsFreeActive &&
      !isListening &&
      !(window.speechSynthesis && window.speechSynthesis.speaking)
    ) {
      setTimeout(() => startListening(), 250);
    }
  }
});

gcalSyncBtn.addEventListener("click", async () => {
  const confirmed = window.confirm(
    "Approve syncing all open tasks to your Google Calendar?"
  );
  if (!confirmed) {
    return;
  }

  gcalSyncBtn.disabled = true;
  syncStatus.textContent = "Syncing to Google Calendar...";
  try {
    const res = await fetch("/calendar/google/sync", { method: "POST" });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Google Calendar sync failed");
    }
    const count = (data.created || []).length;
    syncStatus.textContent = `Synced ${count} open task(s) to Google Calendar.`;
  } catch (err) {
    syncStatus.textContent = `Error: ${err.message}`;
  } finally {
    gcalSyncBtn.disabled = false;
  }
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    if (recognition && isListening) {
      try {
        recognition.stop();
      } catch (_err) {
        // Ignore stop errors
      }
    }
    return;
  }
  if (handsFreeActive && !isListening && !isBusy && !isSpeakingNow()) {
    startListening();
  }
});

// Watchdog: keep listening continuously whenever hands-free mode is active
setInterval(() => {
  if (
    handsFreeActive &&
    !isListening &&
    !isBusy &&
    !document.hidden &&
    !isSpeakingNow()
  ) {
    startListening();
  }
}, 1000);

// Timed session reminder checker (speaks aloud + browser notification at HH:MM)
setInterval(() => {
  const now = new Date();
  const yyyy = now.getFullYear();
  const mm = String(now.getMonth() + 1).padStart(2, "0");
  const dd = String(now.getDate()).padStart(2, "0");
  const todayStr = `${yyyy}-${mm}-${dd}`;
  const hhmm = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;

  for (const task of cachedTasksForReminders) {
    if (task.done || !task.remind_at) continue;
    const key = `${task.id}-${todayStr}-${task.remind_at}`;
    if (task.due === todayStr && task.remind_at === hhmm && !firedReminders.has(key)) {
      firedReminders.add(key);
      const alertMsg = `Session reminder: it is time for ${task.title}.`;
      appendMessage("assistant", alertMsg);
      speakReply(alertMsg);
      if ("Notification" in window && Notification.permission === "granted") {
        new Notification("Maya Session Reminder", { body: task.title });
      }
    }
  }
}, 15000);

loadState();
startClapWake();
