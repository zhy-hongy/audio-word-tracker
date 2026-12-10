(() => {
  "use strict";

  const KEYWORD_COLORS = [
    "#22d3ee", // cyan
    "#f59e0b", // amber
    "#34d399", // emerald
    "#fb7185", // rose
    "#a78bfa", // violet
    "#fb923c", // orange
    "#38bdf8", // sky
    "#a3e635", // lime
  ];

  // DOM Elements
  const $ = (id) => document.getElementById(id);
  const dropzone = $("dropzone");
  const fileInput = $("fileInput");
  const fileNameLabel = $("fileNameLabel");
  const fileMetaLabel = $("fileMetaLabel");
  const keywordInput = $("keywordInput");
  const modelSelect = $("modelSelect");
  const langSelect = $("langSelect");
  const hotwordsCheck = $("hotwordsCheck");
  const vadCheck = $("vadCheck");
  const simplifiedCheck = $("simplifiedCheck");
  const analyzeBtn = $("analyzeBtn");
  const analyzeSpinner = $("analyzeSpinner");
  const analyzeBtnText = $("analyzeBtnText");
  const loadSampleBtn = $("loadSampleBtn");
  const historyPickerWrap = $("historyPickerWrap");
  const historySelect = $("historySelect");

  const progressWrap = $("progressWrap");
  const progressStage = $("progressStage");
  const progressPct = $("progressPct");
  const progressFill = $("progressFill");
  const progressPreview = $("progressPreview");

  const playerPanel = $("playerPanel");
  const workspaceGrid = $("workspaceGrid");
  const liveBanner = $("liveBanner");
  const liveBannerText = $("liveBannerText");
  const audioInfoPill = $("audioInfoPill");
  const langInfoPill = $("langInfoPill");

  const waveformContainer = $("waveformContainer");
  const waveformCanvas = $("waveformCanvas");
  const waveformTooltip = $("waveformTooltip");
  const audioEl = $("audioEl");

  const prevHitBtn = $("prevHitBtn");
  const back5Btn = $("back5Btn");
  const playPauseBtn = $("playPauseBtn");
  const playIcon = $("playIcon");
  const fwd5Btn = $("fwd5Btn");
  const nextHitBtn = $("nextHitBtn");
  const currentTimeLabel = $("currentTimeLabel");
  const totalTimeLabel = $("totalTimeLabel");
  const speedSelect = $("speedSelect");
  const volumeSlider = $("volumeSlider");

  const kpiLiveCard = $("kpiLiveCard");
  const liveTotalCountEl = $("liveTotalCount");
  const preTotalCountEl = $("preTotalCount");
  const keywordChipsEl = $("keywordChips");

  const wholeWordCheck = $("wholeWordCheck");
  const caseSensitiveCheck = $("caseSensitiveCheck");
  const countModeSelect = $("countModeSelect");
  const beepCheck = $("beepCheck");
  const autoScrollCheck = $("autoScrollCheck");
  const resetLogBtn = $("resetLogBtn");
  const exportCsvBtn = $("exportCsvBtn");
  const exportJsonBtn = $("exportJsonBtn");

  const transcriptList = $("transcriptList");
  const transcriptMeta = $("transcriptMeta");
  const tabLiveLog = $("tabLiveLog");
  const tabAllHits = $("tabAllHits");
  const liveLogPane = $("liveLogPane");
  const allHitsPane = $("allHitsPane");
  const liveLogCountBadge = $("liveLogCountBadge");
  const allHitsCountBadge = $("allHitsCountBadge");
  const filterStatusLabel = $("filterStatusLabel");
  const liveLogEmpty = $("liveLogEmpty");
  const liveLogTable = $("liveLogTable");
  const liveLogTbody = $("liveLogTbody");
  const allHitsEmpty = $("allHitsEmpty");
  const allHitsTable = $("allHitsTable");
  const allHitsTbody = $("allHitsTbody");
  const toastStack = $("toastStack");

  // Application State
  const state = {
    selectedFile: null,
    job: null,            // full job payload from backend
    matchResult: null,    // response from /api/jobs/{id}/match
    activeFilterKw: null, // optional keyword filter
    pollingTimer: null,
    matchDebounce: null,
    rafId: null,
    lastPlayTime: -0.001,
    isSeeking: false,
    activeSegmentId: -1,
    // Live playback tracking
    playbackLog: [],
    liveTotalCount: 0,
    livePerKeyword: {},
    uniqueTriggeredIds: new Set(),
    // Visual animations
    ripples: [],          // { xRatio, color, bornAt }
    flashTimer: null,
    audioCtx: null,
  };

  // Helpers
  function kwColor(kwIndex) {
    return KEYWORD_COLORS[kwIndex % KEYWORD_COLORS.length];
  }

  function parseKeywordsInput(raw) {
    if (!raw || !raw.trim()) return [];
    return raw
      .split(/[,，;\n\r|]+/)
      .map((s) => s.trim())
      .filter(Boolean);
  }

  function formatTime(sec) {
    if (!Number.isFinite(sec) || sec < 0) sec = 0;
    const mins = Math.floor(sec / 60);
    const rem = sec - mins * 60;
    const whole = Math.floor(rem);
    const cs = Math.floor((rem - whole) * 100);
    return `${String(mins).padStart(2, "0")}:${String(whole).padStart(2, "0")}.${String(cs).padStart(2, "0")}`;
  }

  function formatWallClock(date) {
    const h = String(date.getHours()).padStart(2, "0");
    const m = String(date.getMinutes()).padStart(2, "0");
    const s = String(date.getSeconds()).padStart(2, "0");
    const ms = String(Math.floor(date.getMilliseconds() / 10)).padStart(2, "0");
    return `${h}:${m}:${s}.${ms}`;
  }

  function formatFileSize(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showToast(msg, isError = false) {
    const el = document.createElement("div");
    el.className = `toast${isError ? " error" : ""}`;
    el.textContent = msg;
    toastStack.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity 0.25s ease";
      setTimeout(() => el.remove(), 260);
    }, 3200);
  }

  function playChime(kwIndex = 0) {
    if (!beepCheck.checked) return;
    try {
      if (!state.audioCtx) {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        state.audioCtx = new AudioCtx();
      }
      if (state.audioCtx.state === "suspended") {
        state.audioCtx.resume();
      }
      const ctx = state.audioCtx;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      const freqs = [880, 1046.5, 1174.7, 1318.5, 784, 987.8];
      osc.type = "sine";
      osc.frequency.setValueAtTime(freqs[kwIndex % freqs.length], ctx.currentTime);
      gain.gain.setValueAtTime(0.001, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.11, ctx.currentTime + 0.015);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.16);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.17);
    } catch (_) {
      // ignore autoplay audioCtx restriction
    }
  }

  // Init & Server Health / History
  async function init() {
    try {
      const res = await fetch("/api/health");
      const data = await res.json();
      if (data.has_sample) {
        loadSampleBtn.style.display = "inline-flex";
      }
      const localModels = Array.isArray(data.local_models) ? data.local_models : [];
      if (localModels.length > 0) {
        const localSet = new Set(localModels);
        Array.from(modelSelect.options).forEach((opt) => {
          if (localSet.has(opt.value) && !opt.textContent.includes("已内置离线")) {
            opt.textContent = `${opt.value}（已内置离线可用）`;
          }
        });
        if (!localSet.has(modelSelect.value)) {
          modelSelect.value = localModels[0];
        }
      }
    } catch (_) {
      showToast("无法连接到后端服务，请确认服务已启动", true);
    }
    await refreshHistory();
    bindEvents();
  }

  async function refreshHistory() {
    try {
      const res = await fetch("/api/jobs");
      const data = await res.json();
      const completed = (data.jobs || []).filter((j) => j.status === "completed");
      if (completed.length > 0) {
        historyPickerWrap.style.display = "flex";
        const currentId = state.job ? state.job.job_id : "";
        historySelect.innerHTML = `<option value="">切换已解析音频 (${completed.length})</option>`;
        for (const j of completed) {
          const opt = document.createElement("option");
          opt.value = j.job_id;
          opt.textContent = `${j.filename} (${j.model_size} · ${formatTime(j.duration)})`;
          if (j.job_id === currentId) opt.selected = true;
          historySelect.appendChild(opt);
        }
      }
    } catch (_) {
      // silent
    }
  }

  // File Selection & Upload
  function setSelectedFile(file) {
    if (!file) return;
    state.selectedFile = file;
    dropzone.classList.add("has-file");
    fileNameLabel.textContent = file.name;
    fileMetaLabel.textContent = `${formatFileSize(file.size)} · 点击可重新选择`;
    analyzeBtn.disabled = false;
  }

  async function startAnalysis() {
    if (!state.selectedFile) return;
    setAnalyzingUI(true, "正在上传音频文件...");

    const form = new FormData();
    form.append("file", state.selectedFile);
    form.append("keywords", keywordInput.value || "");
    form.append("model_size", modelSelect.value);
    form.append("language", langSelect.value);
    form.append("use_hotwords", String(hotwordsCheck.checked));
    form.append("vad_filter", String(vadCheck.checked));
    form.append("to_simplified", String(simplifiedCheck.checked));

    try {
      const res = await fetch("/api/analyze", { method: "POST", body: form });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || "上传失败");
      }
      const job = await res.json();
      pollJob(job.job_id);
    } catch (err) {
      setAnalyzingUI(false);
      showToast(`启动解析失败：${err.message}`, true);
    }
  }

  async function startSampleAnalysis() {
    setAnalyzingUI(true, "正在启动内置中英演示音频解析...");
    try {
      const res = await fetch("/api/analyze-sample", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          keywords: keywordInput.value || "AI, Whisper, 音频, 模型",
          model_size: modelSelect.value,
          language: langSelect.value,
          use_hotwords: hotwordsCheck.checked,
          vad_filter: vadCheck.checked,
          to_simplified: simplifiedCheck.checked,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || "加载演示音频失败");
      }
      const job = await res.json();
      dropzone.classList.add("has-file");
      fileNameLabel.textContent = job.filename;
      fileMetaLabel.textContent = "内置中英混合演示音频";
      pollJob(job.job_id);
    } catch (err) {
      setAnalyzingUI(false);
      showToast(`演示音频解析失败：${err.message}`, true);
    }
  }

  function setAnalyzingUI(busy, stageText = "") {
    analyzeBtn.disabled = busy || !state.selectedFile;
    loadSampleBtn.disabled = busy;
    analyzeSpinner.hidden = !busy;
    analyzeBtnText.textContent = busy ? "解析中..." : "开始解析音频";
    if (busy) {
      progressWrap.hidden = false;
      if (stageText) progressStage.textContent = stageText;
      progressPct.textContent = "0%";
      progressFill.style.width = "2%";
      progressPreview.textContent = "";
    }
  }

  function pollJob(jobId) {
    if (state.pollingTimer) clearInterval(state.pollingTimer);

    const tick = async () => {
      try {
        const res = await fetch(`/api/jobs/${jobId}`);
        if (!res.ok) throw new Error("查询任务状态失败");
        const data = await res.json();

        progressWrap.hidden = false;
        progressStage.textContent = data.stage_label || data.status;
        progressPct.textContent = `${Math.round(data.progress || 0)}%`;
        progressFill.style.width = `${Math.max(3, data.progress || 0)}%`;
        if (data.preview_text) {
          progressPreview.textContent = `实时转写预览：${data.preview_text}`;
        }

        if (data.status === "completed") {
          clearInterval(state.pollingTimer);
          state.pollingTimer = null;
          setAnalyzingUI(false);
          progressStage.textContent = data.stage_label || "解析完成";
          progressPct.textContent = "100%";
          progressFill.style.width = "100%";
          await loadCompletedJob(data);
          await refreshHistory();
          showToast(`解析完成：${data.filename}（共 ${data.segments.length} 个语音片段）`);
        } else if (data.status === "error") {
          clearInterval(state.pollingTimer);
          state.pollingTimer = null;
          setAnalyzingUI(false);
          progressStage.textContent = `解析出错：${data.error}`;
          showToast(`解析失败：${data.error}`, true);
        }
      } catch (err) {
        clearInterval(state.pollingTimer);
        state.pollingTimer = null;
        setAnalyzingUI(false);
        showToast(err.message, true);
      }
    };

    tick();
    state.pollingTimer = setInterval(tick, 500);
  }

  async function loadJobById(jobId) {
    if (!jobId) return;
    try {
      const res = await fetch(`/api/jobs/${jobId}`);
      if (!res.ok) throw new Error("加载历史记录失败");
      const data = await res.json();
      if (data.status !== "completed") {
        pollJob(jobId);
        return;
      }
      if (data.initial_keywords && data.initial_keywords.length && !keywordInput.value.trim()) {
        keywordInput.value = data.initial_keywords.join(", ");
      }
      await loadCompletedJob(data);
      showToast(`已载入：${data.filename}`);
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function loadCompletedJob(jobData) {
    state.job = jobData;
    state.activeFilterKw = null;
    resetPlaybackLog(false);

    playerPanel.hidden = false;
    workspaceGrid.hidden = false;

    audioInfoPill.textContent = `${jobData.filename} · 模型 ${jobData.model_size}`;
    const langText = jobData.detected_language
      ? `检测主语言: ${jobData.detected_language.toUpperCase()} (${Math.round((jobData.language_probability || 0) * 100)}%)`
      : "中英混合";
    langInfoPill.textContent = langText;

    // Load audio source
    audioEl.pause();
    audioEl.src = `${jobData.audio_url}?t=${Date.now()}`;
    audioEl.playbackRate = parseFloat(speedSelect.value) || 1.0;
    audioEl.volume = parseFloat(volumeSlider.value);
    audioEl.load();

    currentTimeLabel.textContent = formatTime(0);
    totalTimeLabel.textContent = formatTime(jobData.duration || 0);
    playIcon.textContent = "▶";
    liveBanner.classList.remove("playing", "flash");
    liveBannerText.textContent = "解析完成 · 点击播放按钮，经过目标单词时将自动实时识别并记录";

    await runKeywordMatch();
    resizeCanvas();
    drawWaveform();
  }

  // Instant Keyword Matching (No re-transcription needed!)
  async function runKeywordMatch() {
    if (!state.job) return;
    const keywords = parseKeywordsInput(keywordInput.value);

    try {
      const res = await fetch(`/api/jobs/${state.job.job_id}/match`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          keywords,
          case_sensitive: caseSensitiveCheck.checked,
          whole_word_english: wholeWordCheck.checked,
          normalize_zh: simplifiedCheck.checked,
        }),
      });
      if (!res.ok) throw new Error("关键词匹配失败");
      state.matchResult = await res.json();

      // Clear active filter if removed
      if (state.activeFilterKw && !state.matchResult.keywords.includes(state.activeFilterKw)) {
        state.activeFilterKw = null;
      }

      // Reset playback log when keywords/matching criteria change so counts stay aligned
      resetPlaybackLog(false);
      renderKeywordStats();
      renderTranscript();
      renderAllHitsTable();
      drawWaveform();
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function scheduleMatch() {
    if (!state.job) return;
    if (state.matchDebounce) clearTimeout(state.matchDebounce);
    state.matchDebounce = setTimeout(runKeywordMatch, 220);
  }

  // Playback Log & Live Detection Engine
  function resetPlaybackLog(notify = true) {
    state.playbackLog = [];
    state.liveTotalCount = 0;
    state.livePerKeyword = {};
    state.uniqueTriggeredIds = new Set();
    state.ripples = [];
    state.lastPlayTime = audioEl.currentTime > 0 ? audioEl.currentTime - 0.001 : -0.001;

    if (state.matchResult) {
      for (const kw of state.matchResult.keywords) {
        state.livePerKeyword[kw] = 0;
      }
    }

    renderLiveCounts();
    renderLiveLogTable();
    renderAllHitsTable();
    if (notify) {
      liveBannerText.textContent = "已清空播放记录 · 继续播放将重新累计";
      showToast("播放识别记录已重置");
    }
  }

  function triggerHitDetection(hit) {
    const mode = countModeSelect.value;
    const alreadySeen = state.uniqueTriggeredIds.has(hit.id);
    const color = kwColor(hit.keyword_index);

    // Visual ripple on waveform
    const dur = getAudioDuration();
    if (dur > 0) {
      state.ripples.push({
        xRatio: Math.max(0, Math.min(1, hit.start / dur)),
        color,
        bornAt: performance.now(),
      });
    }

    // In unique mode, do not duplicate log/counts if already captured
    if (mode === "unique" && alreadySeen) {
      flashBanner(
        `重播经过「${hit.keyword}」· ${formatTime(hit.start)}（去重模式已记录）`,
        color
      );
      return;
    }

    state.uniqueTriggeredIds.add(hit.id);
    state.liveTotalCount += 1;
    state.livePerKeyword[hit.keyword] = (state.livePerKeyword[hit.keyword] || 0) + 1;

    const record = {
      seq: state.playbackLog.length + 1,
      hitId: hit.id,
      keyword: hit.keyword,
      keywordIndex: hit.keyword_index,
      matchedText: hit.matched_text,
      audioTime: hit.start,
      audioEnd: hit.end,
      wallClock: formatWallClock(new Date()),
      keywordPlayCount: state.livePerKeyword[hit.keyword],
      audioOccurrence: hit.keyword_occurrence,
      context: hit.context,
    };
    state.playbackLog.push(record);

    playChime(hit.keyword_index);
    flashBanner(
      `实时命中「${hit.keyword}」 · 音频 ${formatTime(hit.start)} · 本词第 ${record.keywordPlayCount} 次 / 总第 ${state.liveTotalCount} 次`,
      color
    );

    kpiLiveCard.classList.remove("pop");
    void kpiLiveCard.offsetWidth;
    kpiLiveCard.classList.add("pop");

    renderLiveCounts();
    prependLiveLogRow(record);
    markHitPlayedInAllTable(hit.id);
  }

  function flashBanner(text, color) {
    liveBannerText.textContent = text;
    liveBanner.style.setProperty("--flash-color", color);
    liveBanner.classList.add("flash");
    if (state.flashTimer) clearTimeout(state.flashTimer);
    state.flashTimer = setTimeout(() => {
      liveBanner.classList.remove("flash");
    }, 1100);
  }

  function checkHitsUpTo(now) {
    if (audioEl.paused || audioEl.ended || audioEl.seeking || state.isSeeking) {
      return;
    }
    const hits = state.matchResult ? state.matchResult.hits : [];
    const dt = now - state.lastPlayTime;
    const maxStep = document.hidden ? 4.0 : 1.5;
    // Normal forward progression (guard against large seek jumps)
    if (dt > 0 && dt < maxStep && hits.length > 0) {
      for (const hit of hits) {
        if (hit.start > state.lastPlayTime && hit.start <= now) {
          triggerHitDetection(hit);
        } else if (hit.start > now) {
          break; // hits are sorted by start
        }
      }
    }
    if (dt >= 0) {
      state.lastPlayTime = now;
    }
  }

  function processPlaybackFrame() {
    const now = audioEl.currentTime;
    currentTimeLabel.textContent = formatTime(now);
    checkHitsUpTo(now);
    updateActiveTranscript(now);
    drawWaveform();

    if (!audioEl.paused && !audioEl.ended) {
      state.rafId = requestAnimationFrame(processPlaybackFrame);
    } else if (state.ripples.length > 0) {
      state.rafId = requestAnimationFrame(processPlaybackFrame);
    } else {
      state.rafId = null;
    }
  }

  function ensureRafRunning() {
    if (!state.rafId) {
      state.rafId = requestAnimationFrame(processPlaybackFrame);
    }
  }

  function getAudioDuration() {
    if (Number.isFinite(audioEl.duration) && audioEl.duration > 0) {
      return audioEl.duration;
    }
    return state.job ? state.job.duration || 0 : 0;
  }

  function seekTo(seconds, autoPlay = false) {
    const dur = getAudioDuration();
    const clamped = Math.max(0, Math.min(dur || seconds, seconds));
    if (Math.abs(audioEl.currentTime - clamped) > 0.001) {
      state.isSeeking = true;
      audioEl.currentTime = clamped;
    }
    state.lastPlayTime = clamped > 0 ? clamped - 0.001 : -0.001;
    currentTimeLabel.textContent = formatTime(clamped);
    updateActiveTranscript(clamped);
    drawWaveform();
    if (autoPlay) {
      audioEl.play().catch(() => {});
    }
  }

  function seekToHit(hit) {
    // Seek slightly before onset so the user hears the full word and sees the live trigger fire
    const target = Math.max(0, hit.start - 0.12);
    seekTo(target, true);
  }

  function jumpRelativeHit(direction) {
    if (!state.matchResult || !state.matchResult.hits.length) return;
    const hits = getFilteredHits();
    if (!hits.length) return;
    const now = audioEl.currentTime;

    if (direction > 0) {
      const next = hits.find((h) => h.start > now + 0.15) || hits[0];
      seekToHit(next);
    } else {
      let prev = null;
      for (let i = hits.length - 1; i >= 0; i--) {
        if (hits[i].start < now - 0.35) {
          prev = hits[i];
          break;
        }
      }
      seekToHit(prev || hits[hits.length - 1]);
    }
  }

  function getFilteredHits() {
    if (!state.matchResult) return [];
    if (!state.activeFilterKw) return state.matchResult.hits;
    return state.matchResult.hits.filter((h) => h.keyword === state.activeFilterKw);
  }

  // Rendering Functions
  function renderLiveCounts() {
    liveTotalCountEl.textContent = String(state.liveTotalCount);
    preTotalCountEl.textContent = String(state.matchResult ? state.matchResult.total_hits : 0);
    liveLogCountBadge.textContent = String(state.playbackLog.length);
    allHitsCountBadge.textContent = String(getFilteredHits().length);

    // Update chip stats
    const chips = keywordChipsEl.querySelectorAll(".kw-chip");
    chips.forEach((chip) => {
      const kw = chip.dataset.keyword;
      const total = state.matchResult?.per_keyword?.[kw] || 0;
      const played = state.livePerKeyword[kw] || 0;
      const statEl = chip.querySelector(".kw-stat");
      if (statEl) statEl.textContent = `${played} / ${total}`;
    });
  }

  function renderKeywordStats() {
    const res = state.matchResult;
    if (!res || !res.keywords.length) {
      keywordChipsEl.innerHTML = `<span class="empty-hint">请在上方输入至少一个中文或英文目标单词</span>`;
      renderLiveCounts();
      return;
    }

    keywordChipsEl.innerHTML = "";
    res.keywords.forEach((kw, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `kw-chip${state.activeFilterKw === kw ? " active-filter" : ""}`;
      btn.dataset.keyword = kw;
      btn.style.setProperty("--kw-color", kwColor(idx));
      btn.title = `点击筛选「${kw}」的命中记录（当前：已播 ${state.livePerKeyword[kw] || 0} / 总共 ${res.per_keyword[kw] || 0}）`;
      btn.innerHTML = `
        <span class="kw-dot"></span>
        <span>${escapeHtml(kw)}</span>
        <span class="kw-stat">${state.livePerKeyword[kw] || 0} / ${res.per_keyword[kw] || 0}</span>
      `;
      btn.addEventListener("click", () => {
        state.activeFilterKw = state.activeFilterKw === kw ? null : kw;
        filterStatusLabel.textContent = state.activeFilterKw
          ? `已筛选：${state.activeFilterKw}（再次点击取消）`
          : "";
        renderKeywordStats();
        renderLiveLogTable();
        renderAllHitsTable();
        drawWaveform();
      });
      keywordChipsEl.appendChild(btn);
    });

    renderLiveCounts();
  }

  function buildHighlightedTextHtml(seg) {
    const text = seg.text || "";
    const highlights = (seg.highlights || []).slice();
    if (!highlights.length) return escapeHtml(text);

    // Pick non-overlapping display spans (leftmost, then longest)
    highlights.sort((a, b) => a.raw_start - b.raw_start || b.raw_end - a.raw_end);
    const chosen = [];
    let cursor = 0;
    for (const hl of highlights) {
      if (hl.raw_start >= cursor && hl.raw_end <= text.length && hl.raw_end > hl.raw_start) {
        chosen.push(hl);
        cursor = hl.raw_end;
      }
    }

    let html = "";
    let pos = 0;
    for (const hl of chosen) {
      if (hl.raw_start > pos) {
        html += escapeHtml(text.slice(pos, hl.raw_start));
      }
      const slice = text.slice(hl.raw_start, hl.raw_end);
      const color = kwColor(hl.keyword_index);
      html += `<mark class="word-hit" data-hit-id="${escapeHtml(hl.hit_id)}" data-start="${hl.start}" data-end="${hl.end}" style="--kw-color: ${color}" title="命中「${escapeHtml(hl.keyword)}」(${formatTime(hl.start)})，点击跳转">${escapeHtml(slice)}</mark>`;
      pos = hl.raw_end;
    }
    if (pos < text.length) {
      html += escapeHtml(text.slice(pos));
    }
    return html;
  }

  function renderTranscript() {
    const segs = state.matchResult ? state.matchResult.segments : [];
    transcriptMeta.textContent = `共 ${segs.length} 段 · 点击句子或高亮词跳转`;

    if (!segs.length) {
      transcriptList.innerHTML = `<div class="empty-state"><p>未识别到语音内容</p><span>请确认音频中含清晰人声，或关闭「静音过滤」后重新解析</span></div>`;
      return;
    }

    const frag = document.createDocumentFragment();
    for (const seg of segs) {
      const row = document.createElement("div");
      row.className = "seg-item";
      row.dataset.segId = String(seg.id);
      row.dataset.start = String(seg.start);
      row.dataset.end = String(seg.end);
      row.innerHTML = `
        <div class="seg-time">${formatTime(seg.start)}</div>
        <div class="seg-text">${buildHighlightedTextHtml(seg)}</div>
      `;
      row.addEventListener("click", (e) => {
        const mark = e.target.closest(".word-hit");
        if (mark) {
          const hitStart = parseFloat(mark.dataset.start);
          seekTo(Math.max(0, hitStart - 0.12), true);
          return;
        }
        seekTo(seg.start, true);
      });
      frag.appendChild(row);
    }
    transcriptList.innerHTML = "";
    transcriptList.appendChild(frag);
  }

  function updateActiveTranscript(now) {
    const items = transcriptList.querySelectorAll(".seg-item");
    let currentSegEl = null;

    items.forEach((el) => {
      const s = parseFloat(el.dataset.start);
      const e = parseFloat(el.dataset.end);
      const isActive = now >= s - 0.05 && now <= e + 0.12;
      el.classList.toggle("active", isActive);
      if (isActive) currentSegEl = el;
    });

    if (currentSegEl) {
      const segId = parseInt(currentSegEl.dataset.segId, 10);
      if (segId !== state.activeSegmentId) {
        state.activeSegmentId = segId;
        if (autoScrollCheck.checked) {
          currentSegEl.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
      }
    }

    // Highlight word marks currently being spoken
    const marks = transcriptList.querySelectorAll(".word-hit");
    marks.forEach((m) => {
      const s = parseFloat(m.dataset.start);
      const e = parseFloat(m.dataset.end);
      m.classList.toggle("speaking", now >= s - 0.04 && now <= e + 0.25);
    });
  }

  function createLiveLogRow(record, animate = false) {
    const tr = document.createElement("tr");
    if (animate) tr.classList.add("just-added");
    const color = kwColor(record.keywordIndex);
    tr.title = `上下文：${record.context}（点击跳转回听）`;
    tr.innerHTML = `
      <td class="mono">${record.seq}</td>
      <td><span class="kw-pill" style="--kw-color: ${color}">${escapeHtml(record.keyword)}</span></td>
      <td class="mono">${formatTime(record.audioTime)}</td>
      <td class="mono">${record.wallClock}</td>
      <td class="mono">第 ${record.keywordPlayCount} 次</td>
    `;
    tr.addEventListener("click", () => {
      seekTo(Math.max(0, record.audioTime - 0.12), true);
    });
    return tr;
  }

  function prependLiveLogRow(record) {
    if (state.activeFilterKw && record.keyword !== state.activeFilterKw) {
      return;
    }
    liveLogEmpty.hidden = true;
    liveLogTable.hidden = false;
    const row = createLiveLogRow(record, true);
    liveLogTbody.prepend(row);
  }

  function renderLiveLogTable() {
    const filtered = state.activeFilterKw
      ? state.playbackLog.filter((r) => r.keyword === state.activeFilterKw)
      : state.playbackLog;

    liveLogTbody.innerHTML = "";
    if (!filtered.length) {
      liveLogEmpty.hidden = false;
      liveLogTable.hidden = true;
      return;
    }
    liveLogEmpty.hidden = true;
    liveLogTable.hidden = false;

    const frag = document.createDocumentFragment();
    for (let i = filtered.length - 1; i >= 0; i--) {
      frag.appendChild(createLiveLogRow(filtered[i], false));
    }
    liveLogTbody.appendChild(frag);
  }

  function renderAllHitsTable() {
    const hits = getFilteredHits();
    allHitsCountBadge.textContent = String(hits.length);
    allHitsTbody.innerHTML = "";

    if (!hits.length) {
      allHitsEmpty.hidden = false;
      allHitsTable.hidden = true;
      return;
    }
    allHitsEmpty.hidden = true;
    allHitsTable.hidden = false;

    const frag = document.createDocumentFragment();
    hits.forEach((hit, idx) => {
      const tr = document.createElement("tr");
      tr.dataset.hitId = hit.id;
      const color = kwColor(hit.keyword_index);
      const played = state.uniqueTriggeredIds.has(hit.id);
      tr.innerHTML = `
        <td class="mono">${idx + 1}</td>
        <td><span class="kw-pill" style="--kw-color: ${color}">${escapeHtml(hit.keyword)}</span></td>
        <td class="mono">${formatTime(hit.start)} - ${formatTime(hit.end)}</td>
        <td><span class="status-pill ${played ? "played" : "pending"}">${played ? "已播放命中" : "待播放"}</span></td>
        <td class="context-cell" title="${escapeHtml(hit.context)}">${escapeHtml(hit.context)}</td>
      `;
      tr.addEventListener("click", () => seekToHit(hit));
      frag.appendChild(tr);
    });
    allHitsTbody.appendChild(frag);
  }

  function markHitPlayedInAllTable(hitId) {
    const tr = allHitsTbody.querySelector(`tr[data-hit-id="${CSS.escape(hitId)}"]`);
    if (!tr) return;
    const badge = tr.querySelector(".status-pill");
    if (badge) {
      badge.className = "status-pill played";
      badge.textContent = "已播放命中";
    }
  }

  // Waveform Canvas Drawing
  function resizeCanvas() {
    const rect = waveformContainer.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const dpr = window.devicePixelRatio || 1;
    waveformCanvas.width = Math.round(rect.width * dpr);
    waveformCanvas.height = Math.round(rect.height * dpr);
    const ctx = waveformCanvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function drawWaveform() {
    const rect = waveformContainer.getBoundingClientRect();
    const w = rect.width;
    const h = rect.height;
    if (!w || !h) return;

    const ctx = waveformCanvas.getContext("2d");
    ctx.clearRect(0, 0, w, h);

    // Subtle baseline & grid
    const midY = h * 0.56;
    ctx.strokeStyle = "rgba(148, 163, 184, 0.12)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, midY);
    ctx.lineTo(w, midY);
    ctx.stroke();

    const peaks = state.job?.peaks || [];
    const dur = getAudioDuration();
    const progressRatio = dur > 0 ? Math.max(0, Math.min(1, audioEl.currentTime / dur)) : 0;

    if (peaks.length > 0) {
      const barCount = peaks.length;
      const step = w / barCount;
      const barW = Math.max(1.2, step * 0.65);
      const maxAmp = h * 0.36;

      const playedGrad = ctx.createLinearGradient(0, midY - maxAmp, 0, midY + maxAmp);
      playedGrad.addColorStop(0, "#22d3ee");
      playedGrad.addColorStop(0.5, "#6366f1");
      playedGrad.addColorStop(1, "#22d3ee");

      for (let i = 0; i < barCount; i++) {
        const x = i * step;
        const amp = Math.max(2, peaks[i] * maxAmp);
        const ratio = i / barCount;
        ctx.fillStyle = ratio <= progressRatio ? playedGrad : "rgba(148, 163, 184, 0.28)";
        ctx.fillRect(x, midY - amp, barW, amp * 2);
      }
    }

    // Keyword hit markers
    const hits = getFilteredHits();
    if (dur > 0 && hits.length > 0) {
      for (const hit of hits) {
        const x = (hit.start / dur) * w;
        const endX = Math.max(x + 2, (hit.end / dur) * w);
        const color = kwColor(hit.keyword_index);
        const played = state.uniqueTriggeredIds.has(hit.id);

        // Shaded span
        ctx.fillStyle = `${color}28`;
        ctx.fillRect(x, 22, endX - x, h - 24);

        // Vertical line
        ctx.strokeStyle = played ? color : `${color}bb`;
        ctx.lineWidth = played ? 2 : 1.4;
        ctx.beginPath();
        ctx.moveTo(x, 16);
        ctx.lineTo(x, h);
        ctx.stroke();

        // Top pin dot
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(x, 12, played ? 4.8 : 3.8, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // Live ripple pulses on hit detection
    const nowMs = performance.now();
    state.ripples = state.ripples.filter((r) => nowMs - r.bornAt < 850);
    for (const r of state.ripples) {
      const t = (nowMs - r.bornAt) / 850;
      const rx = r.xRatio * w;
      const radius = 6 + t * 44;
      ctx.save();
      ctx.globalAlpha = 1 - t;
      ctx.strokeStyle = r.color;
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.arc(rx, midY, radius, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }

    // Playhead cursor
    const playX = progressRatio * w;
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(playX, 0);
    ctx.lineTo(playX, h);
    ctx.stroke();

    ctx.fillStyle = "#ffffff";
    ctx.beginPath();
    ctx.moveTo(playX - 5, 0);
    ctx.lineTo(playX + 5, 0);
    ctx.lineTo(playX, 7);
    ctx.closePath();
    ctx.fill();
  }

  // Export CSV / JSON
  function downloadBlob(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function exportCsv() {
    if (!state.job || !state.matchResult) return;
    const rows = [
      ["记录类型", "序号", "关键词", "识别文本", "音频开始时间(s)", "音频开始(mm:ss)", "音频结束(mm:ss)", "播放记录时刻", "本词累计次数", "上下文"],
    ];

    if (state.playbackLog.length > 0) {
      for (const r of state.playbackLog) {
        rows.push([
          "播放实时记录",
          r.seq,
          r.keyword,
          r.matchedText,
          r.audioTime.toFixed(3),
          formatTime(r.audioTime),
          formatTime(r.audioEnd),
          r.wallClock,
          r.keywordPlayCount,
          r.context,
        ]);
      }
    }

    for (const h of state.matchResult.hits) {
      rows.push([
        "音频预解析位置",
        h.global_occurrence,
        h.keyword,
        h.matched_text,
        h.start.toFixed(3),
        formatTime(h.start),
        formatTime(h.end),
        state.uniqueTriggeredIds.has(h.id) ? "已播放命中" : "未播放",
        h.keyword_occurrence,
        h.context,
      ]);
    }

    const csvText =
      "\uFEFF" +
      rows
        .map((row) =>
          row
            .map((cell) => `"${String(cell ?? "").replace(/"/g, '""')}"`)
            .join(",")
        )
        .join("\r\n");

    const baseName = state.job.filename.replace(/\.[^.]+$/, "");
    downloadBlob(csvText, `${baseName}_词频时间记录.csv`, "text/csv;charset=utf-8;");
    showToast("已导出 CSV 报告（Excel 可直接打开）");
  }

  function exportJson() {
    if (!state.job || !state.matchResult) return;
    const payload = {
      filename: state.job.filename,
      duration_seconds: state.job.duration,
      model_size: state.job.model_size,
      exported_at: new Date().toISOString(),
      keywords: state.matchResult.keywords,
      summary: {
        pre_analyzed_total: state.matchResult.total_hits,
        pre_analyzed_per_keyword: state.matchResult.per_keyword,
        playback_detected_total: state.liveTotalCount,
        playback_detected_per_keyword: state.livePerKeyword,
        count_mode: countModeSelect.value,
      },
      playback_log: state.playbackLog,
      pre_analyzed_hits: state.matchResult.hits,
    };
    const baseName = state.job.filename.replace(/\.[^.]+$/, "");
    downloadBlob(
      JSON.stringify(payload, null, 2),
      `${baseName}_词频时间记录.json`,
      "application/json;charset=utf-8;"
    );
    showToast("已导出 JSON 报告");
  }

  // Event Binding
  function bindEvents() {
    dropzone.addEventListener("click", () => fileInput.click());
    dropzone.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        fileInput.click();
      }
    });

    fileInput.addEventListener("change", () => {
      if (fileInput.files && fileInput.files[0]) {
        setSelectedFile(fileInput.files[0]);
      }
    });

    dropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropzone.classList.add("drag-over");
    });
    dropzone.addEventListener("dragleave", () => {
      dropzone.classList.remove("drag-over");
    });
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("drag-over");
      if (e.dataTransfer.files && e.dataTransfer.files[0]) {
        setSelectedFile(e.dataTransfer.files[0]);
      }
    });

    analyzeBtn.addEventListener("click", startAnalysis);
    loadSampleBtn.addEventListener("click", startSampleAnalysis);
    historySelect.addEventListener("change", () => {
      if (historySelect.value) loadJobById(historySelect.value);
    });

    // Live re-matching when keywords or match rules change
    keywordInput.addEventListener("input", scheduleMatch);
    wholeWordCheck.addEventListener("change", runKeywordMatch);
    caseSensitiveCheck.addEventListener("change", runKeywordMatch);
    simplifiedCheck.addEventListener("change", runKeywordMatch);

    // Transport controls
    playPauseBtn.addEventListener("click", () => {
      if (audioEl.paused) {
        audioEl.play().catch((e) => showToast(`播放失败：${e.message}`, true));
      } else {
        audioEl.pause();
      }
    });
    back5Btn.addEventListener("click", () => seekTo(audioEl.currentTime - 5));
    fwd5Btn.addEventListener("click", () => seekTo(audioEl.currentTime + 5));
    prevHitBtn.addEventListener("click", () => jumpRelativeHit(-1));
    nextHitBtn.addEventListener("click", () => jumpRelativeHit(1));

    speedSelect.addEventListener("change", () => {
      audioEl.playbackRate = parseFloat(speedSelect.value) || 1.0;
    });
    volumeSlider.addEventListener("input", () => {
      audioEl.volume = parseFloat(volumeSlider.value);
    });

    resetLogBtn.addEventListener("click", () => resetPlaybackLog(true));
    exportCsvBtn.addEventListener("click", exportCsv);
    exportJsonBtn.addEventListener("click", exportJson);

    // Audio lifecycle events
    audioEl.addEventListener("loadedmetadata", () => {
      totalTimeLabel.textContent = formatTime(getAudioDuration());
      drawWaveform();
    });

    audioEl.addEventListener("play", () => {
      playIcon.textContent = "⏸";
      liveBanner.classList.add("playing");
      state.isSeeking = audioEl.seeking;
      state.lastPlayTime = audioEl.currentTime > 0 ? audioEl.currentTime - 0.001 : -0.001;
      ensureRafRunning();
    });

    audioEl.addEventListener("pause", () => {
      playIcon.textContent = "▶";
      liveBanner.classList.remove("playing");
      drawWaveform();
    });

    audioEl.addEventListener("seeking", () => {
      state.isSeeking = true;
    });

    audioEl.addEventListener("seeked", () => {
      state.lastPlayTime = audioEl.currentTime > 0 ? audioEl.currentTime - 0.001 : -0.001;
      state.isSeeking = false;
      currentTimeLabel.textContent = formatTime(audioEl.currentTime);
      updateActiveTranscript(audioEl.currentTime);
      drawWaveform();
    });

    audioEl.addEventListener("timeupdate", () => {
      if (document.hidden) {
        checkHitsUpTo(audioEl.currentTime);
      }
    });

    audioEl.addEventListener("ended", () => {
      playIcon.textContent = "▶";
      liveBanner.classList.remove("playing");
      // Catch any hit at the very tail of the track
      const dur = getAudioDuration();
      const hits = state.matchResult ? state.matchResult.hits : [];
      for (const hit of hits) {
        if (hit.start > state.lastPlayTime && hit.start <= dur + 0.05) {
          triggerHitDetection(hit);
        }
      }
      state.lastPlayTime = dur;
      drawWaveform();
    });

    // Waveform click & hover tooltip
    waveformContainer.addEventListener("click", (e) => {
      const rect = waveformContainer.getBoundingClientRect();
      const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
      const dur = getAudioDuration();
      if (dur <= 0) return;

      // Snap to nearby hit pin if clicked close to one
      const clickSec = ratio * dur;
      const hits = getFilteredHits();
      const snapWindow = Math.max(0.25, dur * 0.012);
      const nearHit = hits.find((h) => Math.abs(h.start - clickSec) <= snapWindow);
      if (nearHit) {
        seekToHit(nearHit);
      } else {
        seekTo(clickSec, false);
      }
    });

    waveformContainer.addEventListener("mousemove", (e) => {
      const rect = waveformContainer.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const ratio = Math.max(0, Math.min(1, x / rect.width));
      const dur = getAudioDuration();
      if (dur <= 0) return;

      const hoverSec = ratio * dur;
      const hits = getFilteredHits();
      const snapWindow = Math.max(0.25, dur * 0.012);
      const nearHit = hits.find((h) => Math.abs(h.start - hoverSec) <= snapWindow);

      waveformTooltip.hidden = false;
      waveformTooltip.style.left = `${Math.max(54, Math.min(rect.width - 54, x))}px`;
      if (nearHit) {
        waveformTooltip.textContent = `🎯 ${nearHit.keyword} · ${formatTime(nearHit.start)}`;
      } else {
        waveformTooltip.textContent = formatTime(hoverSec);
      }
    });

    waveformContainer.addEventListener("mouseleave", () => {
      waveformTooltip.hidden = true;
    });

    // Right column tabs
    const switchTab = (tabName) => {
      const isLive = tabName === "liveLog";
      tabLiveLog.classList.toggle("active", isLive);
      tabAllHits.classList.toggle("active", !isLive);
      liveLogPane.hidden = !isLive;
      allHitsPane.hidden = isLive;
    };
    tabLiveLog.addEventListener("click", () => switchTab("liveLog"));
    tabAllHits.addEventListener("click", () => switchTab("allHits"));

    // Keyboard shortcuts
    window.addEventListener("keydown", (e) => {
      if (!state.job) return;
      const tag = (e.target.tagName || "").toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select") return;

      if (e.code === "Space") {
        e.preventDefault();
        playPauseBtn.click();
      } else if (e.code === "ArrowLeft") {
        e.preventDefault();
        seekTo(audioEl.currentTime - 5);
      } else if (e.code === "ArrowRight") {
        e.preventDefault();
        seekTo(audioEl.currentTime + 5);
      } else if (e.key === "[") {
        e.preventDefault();
        jumpRelativeHit(-1);
      } else if (e.key === "]") {
        e.preventDefault();
        jumpRelativeHit(1);
      }
    });

    window.addEventListener("resize", () => {
      resizeCanvas();
      drawWaveform();
    });
  }

  init();
})();
