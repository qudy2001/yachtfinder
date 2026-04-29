import express from "express";
import cors from "cors";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import { spawn } from "child_process";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const root = path.resolve(__dirname, "..");

const reportsDir = path.join(root, "reports", "data");
const runsDir = path.join(root, "reports", "runs");
const modelsFile = path.join(root, "config", "models.json");
const settingsFile = path.join(root, "config", "settings.json");
const pythonPath = fs.existsSync(path.join(root, ".venv", "bin", "python"))
  ? path.join(root, ".venv", "bin", "python")
  : "python";

let runInProgress = false;
let dailyRunTimer = null;
const DEFAULT_DAILY_TIME = "16:00";

function ensureDir(dirPath) {
  fs.mkdirSync(dirPath, { recursive: true });
}

function ensureParentDir(filePath) {
  ensureDir(path.dirname(filePath));
}

ensureParentDir(modelsFile);
ensureParentDir(settingsFile);
ensureDir(reportsDir);
ensureDir(runsDir);

function runPython(args) {
  return new Promise((resolve, reject) => {
    const proc = spawn(pythonPath, args, { cwd: root });
    let stdout = "";
    let stderr = "";
    proc.stdout.on("data", (chunk) => {
      stdout += chunk.toString();
    });
    proc.stderr.on("data", (chunk) => {
      stderr += chunk.toString();
    });
    proc.on("close", (code) => {
      if (code === 0) {
        resolve({ stdout, stderr });
      } else {
        reject(new Error(stderr || stdout || `Process exited with ${code}`));
      }
    });
  });
}

const app = express();
app.use(cors());
app.use(express.json());

function readModels() {
  if (!fs.existsSync(modelsFile)) {
    return { models: [] };
  }
  try {
    const data = fs.readFileSync(modelsFile, "utf-8");
    const parsed = JSON.parse(data);
    return {
      models: Array.isArray(parsed.models) ? parsed.models : [],
    };
  } catch (err) {
    return { models: [] };
  }
}

function writeModels(models) {
  ensureParentDir(modelsFile);
  fs.writeFileSync(modelsFile, JSON.stringify({ models }, null, 2));
}

function normalizeDailyTime(value) {
  const match = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(value || "");
  if (!match) {
    return DEFAULT_DAILY_TIME;
  }
  return `${match[1]}:${match[2]}`;
}

function readSettings() {
  const fallbackModels = readModels().models;
  if (!fs.existsSync(settingsFile)) {
    return {
      daily_time: DEFAULT_DAILY_TIME,
      daily_models: fallbackModels,
    };
  }
  try {
    const data = JSON.parse(fs.readFileSync(settingsFile, "utf-8"));
    const dailyTime = normalizeDailyTime(data.daily_time);
    const dailyModels = Array.isArray(data.daily_models)
      ? data.daily_models.filter((item) => typeof item === "string" && item.trim())
      : fallbackModels;
    return {
      daily_time: dailyTime,
      daily_models: dailyModels.length > 0 ? dailyModels : fallbackModels,
    };
  } catch (err) {
    return {
      daily_time: DEFAULT_DAILY_TIME,
      daily_models: fallbackModels,
    };
  }
}

function writeSettings(settings) {
  ensureParentDir(settingsFile);
  fs.writeFileSync(settingsFile, JSON.stringify(settings, null, 2));
}

function getNextRunDate(timeValue) {
  const normalized = normalizeDailyTime(timeValue);
  const [hourText, minuteText] = normalized.split(":");
  const hour = Number(hourText);
  const minute = Number(minuteText);
  const now = new Date();
  const next = new Date(now);
  next.setHours(hour, minute, 0, 0);
  if (next <= now) {
    next.setDate(next.getDate() + 1);
  }
  return next;
}

function scheduleDailyRun() {
  if (dailyRunTimer) {
    clearTimeout(dailyRunTimer);
    dailyRunTimer = null;
  }
  const settings = readSettings();
  const nextRun = getNextRunDate(settings.daily_time);
  const delayMs = Math.max(nextRun.getTime() - Date.now(), 0);
  dailyRunTimer = setTimeout(async () => {
    const current = readSettings();
    const runModels = Array.isArray(current.daily_models)
      ? current.daily_models
      : [];
    if (runInProgress) {
      scheduleDailyRun();
      return;
    }
    runInProgress = true;
    const args = ["-m", "pipeline.main"];
    if (runModels.length > 0) {
      args.push("--models", runModels.join(","));
    }
    try {
      await runPython(args);
    } catch (err) {
      console.error("Daily run failed:", err.message || err);
    } finally {
      runInProgress = false;
      scheduleDailyRun();
    }
  }, delayMs);
}

function listDates() {
  if (!fs.existsSync(reportsDir)) {
    return [];
  }
  const files = fs.readdirSync(reportsDir);
  return files
    .filter((file) => file.endsWith(".json"))
    .map((file) => file.replace(".json", ""))
    .sort((a, b) => (a < b ? 1 : -1));
}

function listSearches() {
  if (fs.existsSync(runsDir)) {
    const files = fs
      .readdirSync(runsDir)
      .filter((file) => file.endsWith(".json"));
    if (files.length > 0) {
      const searches = files
        .map((file) => {
          const filePath = path.join(runsDir, file);
          try {
            const data = JSON.parse(fs.readFileSync(filePath, "utf-8"));
            return {
              id: data.run_id || file.replace(".json", ""),
              date: data.date || "",
              generated_at: data.generated_at || "",
            };
          } catch (err) {
            return null;
          }
        })
        .filter(Boolean)
        .sort((a, b) => (a.generated_at < b.generated_at ? 1 : -1));
      const runDates = new Set(searches.map((search) => search.date));
      const dateFallbacks = listDates()
        .filter((date) => !runDates.has(date))
        .map((date) => {
          const filePath = path.join(reportsDir, `${date}.json`);
          let generatedAt = "";
          if (fs.existsSync(filePath)) {
            try {
              const data = JSON.parse(fs.readFileSync(filePath, "utf-8"));
              generatedAt = data.generated_at || "";
            } catch (err) {
              generatedAt = "";
            }
          }
          return { id: date, date, generated_at: generatedAt };
        });
      return [...searches, ...dateFallbacks].sort((a, b) =>
        (a.generated_at || "") < (b.generated_at || "") ? 1 : -1
      );
    }
  }

  return listDates().map((date) => {
    const filePath = path.join(reportsDir, `${date}.json`);
    let generatedAt = "";
    if (fs.existsSync(filePath)) {
      try {
        const data = JSON.parse(fs.readFileSync(filePath, "utf-8"));
        generatedAt = data.generated_at || "";
      } catch (err) {
        generatedAt = "";
      }
    }
    return { id: date, date, generated_at: generatedAt };
  });
}

app.get("/api/health", (req, res) => {
  res.json({ status: "ok" });
});

app.get("/api/dates", (req, res) => {
  res.json({ dates: listDates() });
});

app.get("/api/searches", (req, res) => {
  res.json({ searches: listSearches() });
});

app.get("/api/search/:id", (req, res) => {
  const id = req.params.id;
  const runPath = path.join(runsDir, `${id}.json`);
  if (fs.existsSync(runPath)) {
    const data = fs.readFileSync(runPath, "utf-8");
    res.type("json").send(data);
    return;
  }
  const filePath = path.join(reportsDir, `${id}.json`);
  if (!fs.existsSync(filePath)) {
    res.status(404).json({ error: "Search not found" });
    return;
  }
  const data = fs.readFileSync(filePath, "utf-8");
  res.type("json").send(data);
});

app.get("/api/report/:date", (req, res) => {
  const date = req.params.date;
  const filePath = path.join(reportsDir, `${date}.json`);
  if (!fs.existsSync(filePath)) {
    res.status(404).json({ error: "Report not found" });
    return;
  }
  const data = fs.readFileSync(filePath, "utf-8");
  res.type("json").send(data);
});

app.get("/api/models", (req, res) => {
  res.json(readModels());
});

app.post("/api/models", (req, res) => {
  const input = (req.body?.model || "").trim();
  if (!input) {
    res.status(400).json({ error: "Model is required" });
    return;
  }

  const current = readModels().models;
  const exists = current.some(
    (item) => item.toLowerCase() === input.toLowerCase()
  );
  if (exists) {
    res.status(200).json({ models: current });
    return;
  }

  const next = [...current, input];
  writeModels(next);
  res.status(201).json({ models: next });
});

app.get("/api/settings", (req, res) => {
  res.json(readSettings());
});

app.post("/api/settings", (req, res) => {
  const dailyTime = normalizeDailyTime(req.body?.daily_time);
  const inputModels = Array.isArray(req.body?.daily_models)
    ? req.body.daily_models
    : [];
  const available = readModels().models;
  const sanitized = inputModels
    .map((item) => String(item).trim())
    .filter((item) => item && available.includes(item));
  if (sanitized.length === 0) {
    res.status(400).json({ error: "Select at least one model for daily runs." });
    return;
  }
  const payload = { daily_time: dailyTime, daily_models: sanitized };
  writeSettings(payload);
  scheduleDailyRun();
  res.json(payload);
});

app.post("/api/run", async (req, res) => {
  if (runInProgress) {
    res.status(409).json({ error: "Pipeline run already in progress" });
    return;
  }
  runInProgress = true;
  const { models, date } = req.body || {};
  const args = ["-m", "pipeline.main"];
  if (date) {
    args.push("--date", date);
  }
  if (Array.isArray(models) && models.length > 0) {
    args.push("--models", models.join(","));
  }
  try {
    await runPython(args);
    res.json({ status: "ok" });
  } catch (err) {
    res.status(500).json({ error: err.message || "Run failed" });
  } finally {
    runInProgress = false;
  }
});

app.post("/api/listings/first-seen", async (req, res) => {
  const sourceId = (req.body?.source_id || "").trim();
  const listingId = (req.body?.listing_id || "").trim();
  const firstSeenDate = (req.body?.first_seen_date || "").trim();
  const reportDate = (req.body?.report_date || "").trim();
  const runId = (req.body?.run_id || "").trim();

  if (!sourceId || !listingId || !firstSeenDate) {
    res.status(400).json({ error: "source_id, listing_id, first_seen_date required" });
    return;
  }

  const args = [
    "-m",
    "pipeline.update_first_seen",
    "--source-id",
    sourceId,
    "--listing-id",
    listingId,
    "--first-seen-date",
    firstSeenDate,
  ];
  if (reportDate) {
    args.push("--report-date", reportDate);
  }
  if (runId) {
    args.push("--run-id", runId);
  }

  try {
    await runPython(args);
    res.json({ status: "ok" });
  } catch (err) {
    res.status(500).json({ error: err.message || "Update failed" });
  }
});

const port = process.env.PORT || 4000;
app.listen(port, () => {
  console.log(`Yacht Finder server running on port ${port}`);
  scheduleDailyRun();
});
