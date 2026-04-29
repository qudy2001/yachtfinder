import { useEffect, useMemo, useState } from "react";
import "./App.css";

const formatGbp = (value) => {
  if (value === null || value === undefined) {
    return "-";
  }
  return new Intl.NumberFormat("en-GB", {
    style: "currency",
    currency: "GBP",
    maximumFractionDigits: 0,
  }).format(value);
};

const formatNumber = (value) =>
  value === null || value === undefined
    ? "-"
    : new Intl.NumberFormat("en-GB").format(value);

const formatDate = (value) => {
  if (!value) {
    return "-";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("en-GB", { dateStyle: "medium" }).format(date);
};

const formatDateTime = (value) => {
  if (!value) {
    return "-";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
};

const normalizeDailyTime = (value, fallback = "16:00") => {
  const match = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(value || "");
  if (!match) {
    return fallback;
  }
  return `${match[1]}:${match[2]}`;
};

const parseDateValue = (value) => {
  if (!value) {
    return null;
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return null;
  }
  return date;
};

const getListingPriceValue = (listing) => {
  const raw =
    listing?.price_gbp !== null && listing?.price_gbp !== undefined
      ? listing.price_gbp
      : listing?.price;
  const value = Number(raw);
  if (!Number.isFinite(value) || value <= 0) {
    return null;
  }
  return value;
};

const extractYear = (text) => {
  if (!text) {
    return "";
  }
  const match = String(text).match(/\b(19|20)\d{2}\b/);
  return match ? match[0] : "";
};

const normalizeModelName = (text, year) => {
  let name = String(text || "").trim();
  if (year) {
    const pattern = new RegExp(`\\b${year}\\b`, "g");
    name = name.replace(pattern, "").replace(/\s{2,}/g, " ").trim();
    name = name.replace(/^\W+|\W+$/g, "").trim();
  }
  return name || "Unknown model";
};

const getModelKey = (item) => {
  const yearValue =
    item?.year !== null && item?.year !== undefined && item?.year !== ""
      ? String(item.year)
      : extractYear(item?.name || item?.url || "");
  const baseName = item?.model || item?.name || "Unknown model";
  const modelName = normalizeModelName(baseName, yearValue);
  return normalizeKey(modelName);
};

const normalizeKey = (value) =>
  (value || "").toLowerCase().replace(/[^a-z0-9]+/g, "");

const splitTokens = (value) =>
  (value || "")
    .split(",")
    .map((token) => token.trim())
    .filter(Boolean);

const toNumber = (value) => {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  const parsed = Number(value);
  return Number.isNaN(parsed) ? null : parsed;
};

const deriveMake = (listing) => {
  const text = (listing?.model || listing?.name || "").trim();
  if (!text) {
    return "";
  }
  const parts = text.split(/\s+/);
  if (parts.length === 0) {
    return "";
  }
  if (/^\d{4}$/.test(parts[0]) && parts.length > 1) {
    return parts[1];
  }
  return parts[0];
};

const US_STATE_CODES = new Set([
  "AL",
  "AK",
  "AZ",
  "AR",
  "CA",
  "CO",
  "CT",
  "DE",
  "FL",
  "GA",
  "HI",
  "ID",
  "IL",
  "IN",
  "IA",
  "KS",
  "KY",
  "LA",
  "ME",
  "MD",
  "MA",
  "MI",
  "MN",
  "MS",
  "MO",
  "MT",
  "NE",
  "NV",
  "NH",
  "NJ",
  "NM",
  "NY",
  "NC",
  "ND",
  "OH",
  "OK",
  "OR",
  "PA",
  "RI",
  "SC",
  "SD",
  "TN",
  "TX",
  "UT",
  "VT",
  "VA",
  "WA",
  "WV",
  "WI",
  "WY",
  "DC",
]);

const CA_PROVINCES = new Set([
  "AB",
  "BC",
  "MB",
  "NB",
  "NL",
  "NS",
  "NT",
  "NU",
  "ON",
  "PE",
  "QC",
  "SK",
  "YT",
]);

const COUNTRY_RULES = [
  { regex: /\bunited kingdom\b/i, code: "GB" },
  { regex: /\buk\b/i, code: "GB" },
  { regex: /\bu\.k\.\b/i, code: "GB" },
  { regex: /\bunited states\b/i, code: "US" },
  { regex: /\busa\b/i, code: "US" },
  { regex: /\bu\.s\.\b/i, code: "US" },
  { regex: /\bu\.s\.a\.\b/i, code: "US" },
  { regex: /\bcanada\b/i, code: "CA" },
  { regex: /\baustralia\b/i, code: "AU" },
  { regex: /\bsouth africa\b/i, code: "ZA" },
  { regex: /\bnew zealand\b/i, code: "NZ" },
];

const deriveCountryCode = (location) => {
  if (!location) {
    return "";
  }
  for (const rule of COUNTRY_RULES) {
    if (rule.regex.test(location)) {
      return rule.code;
    }
  }

  const tokens = location
    .split(/[\s,|]+/)
    .map((token) => token.trim())
    .filter(Boolean);

  for (const token of tokens) {
    if (token.length === 2 && token === token.toUpperCase()) {
      if (CA_PROVINCES.has(token)) {
        return "CA";
      }
      if (US_STATE_CODES.has(token)) {
        return "US";
      }
      return token;
    }
  }

  if (/\b\d{5}(?:-\d{4})?\b/.test(location)) {
    return "US";
  }

  return "";
};

const formatLocation = (location) => {
  if (!location) {
    return "";
  }
  const code = deriveCountryCode(location);
  if (!code) {
    return location;
  }
  if (location.includes(`(${code})`)) {
    return location;
  }
  return `${location} (${code})`;
};

const defaultFilters = {
  mode: "include",
  model: "",
  make: "",
  location: "",
  source: "",
  sort: "first_seen_desc",
  minPrice: "",
  maxPrice: "",
  minYear: "",
  maxYear: "",
  includeDropped: false,
};

const formatSearchLabel = (search) => {
  if (!search) {
    return "Unknown run";
  }
  if (search.generated_at) {
    const date = new Date(search.generated_at);
    if (!Number.isNaN(date.getTime())) {
      return new Intl.DateTimeFormat("en-GB", {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date);
    }
  }
  if (search.date) {
    return search.date;
  }
  return search.id || "Unknown run";
};

function App() {
  const [searches, setSearches] = useState([]);
  const [selectedSearchIds, setSelectedSearchIds] = useState([]);
  const [reportsById, setReportsById] = useState({});
  const [models, setModels] = useState([]);
  const [modelInput, setModelInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [runState, setRunState] = useState({ running: false, error: "" });
  const [runOptions, setRunOptions] = useState({
    mode: "all",
    models: [],
  });
  const [filters, setFilters] = useState({ ...defaultFilters });
  const [collapsedPanels, setCollapsedPanels] = useState({
    filters: false,
    counts: false,
    prices: false,
  });
  const [expandedGroups, setExpandedGroups] = useState({});
  const [dailySettings, setDailySettings] = useState({
    daily_time: "16:00",
    daily_models: [],
  });
  const [settingsStatus, setSettingsStatus] = useState({
    saving: false,
    error: "",
    saved: false,
  });

  const loadSearchesAndModels = async () => {
    const [searchRes, modelsRes, settingsRes] = await Promise.all([
      fetch("/api/searches"),
      fetch("/api/models"),
      fetch("/api/settings"),
    ]);
    const searchesPayload = await searchRes.json();
    const modelsPayload = await modelsRes.json();
    const settingsPayload = settingsRes.ok
      ? await settingsRes.json()
      : { daily_time: "16:00", daily_models: [] };
    const nextSearches = searchesPayload.searches || [];
    const nextModels = modelsPayload.models || [];
    setSearches(nextSearches);
    setModels(nextModels);
    setSelectedSearchIds((prev) => {
      const available = new Set(nextSearches.map((item) => item.id));
      const filtered = prev.filter((id) => available.has(id));
      if (filtered.length > 0) {
        return filtered;
      }
      return nextSearches.length > 0 ? [nextSearches[0].id] : [];
    });
    const fallbackDailyModels =
      Array.isArray(settingsPayload.daily_models) &&
      settingsPayload.daily_models.length > 0
        ? settingsPayload.daily_models
        : nextModels;
    setDailySettings((prev) => ({
      daily_time: normalizeDailyTime(
        settingsPayload.daily_time || prev.daily_time || "16:00"
      ),
      daily_models: fallbackDailyModels.filter((model) =>
        nextModels.includes(model)
      ),
    }));
    setRunOptions((prev) => ({
      ...prev,
      models: prev.models.filter((model) => nextModels.includes(model)),
    }));
    return { nextSearches, nextModels };
  };

  const fetchReport = async (searchId) => {
    const res = await fetch(`/api/search/${searchId}`);
    if (!res.ok) {
      throw new Error("Report not found");
    }
    return res.json();
  };

  useEffect(() => {
    const loadInitial = async () => {
      try {
        await loadSearchesAndModels();
      } catch (err) {
        setError("Unable to load initial data.");
      }
    };
    loadInitial();
  }, []);

  useEffect(() => {
    const loadMissing = async () => {
      if (selectedSearchIds.length === 0) {
        return;
      }
      const missing = selectedSearchIds.filter(
        (id) => !reportsById[id]
      );
      if (missing.length === 0) {
        return;
      }
      setLoading(true);
      setError("");
      try {
        const results = await Promise.all(
          missing.map(async (id) => [id, await fetchReport(id)])
        );
        setReportsById((prev) => {
          const next = { ...prev };
          results.forEach(([id, payload]) => {
            next[id] = payload;
          });
          return next;
        });
      } catch (err) {
        setError("Unable to load report data.");
      } finally {
        setLoading(false);
      }
    };
    loadMissing();
  }, [selectedSearchIds, reportsById]);

  const addModel = async (event) => {
    event.preventDefault();
    if (!modelInput.trim()) {
      return;
    }
    try {
      const res = await fetch("/api/models", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model: modelInput.trim() }),
      });
      const payload = await res.json();
      if (!res.ok) {
        throw new Error(payload.error || "Failed to add model");
      }
      setModels(payload.models || []);
      setModelInput("");
    } catch (err) {
      setError(err.message || "Failed to add model.");
    }
  };

  const toggleRunModel = (model) => {
    setRunOptions((prev) => {
      const exists = prev.models.includes(model);
      const nextModels = exists
        ? prev.models.filter((item) => item !== model)
        : [...prev.models, model];
      return { ...prev, models: nextModels };
    });
  };

  const toggleSearchSelection = (searchId) => {
    setSelectedSearchIds((prev) => {
      if (prev.includes(searchId)) {
        const next = prev.filter((id) => id !== searchId);
        return next;
      }
      return [...prev, searchId];
    });
  };

  const toggleModelFilter = (model) => {
    setFilters((prev) => {
      const tokens = splitTokens(prev.model);
      const exists = tokens.some(
        (item) => item.toLowerCase() === model.toLowerCase()
      );
      const nextTokens = exists
        ? tokens.filter((item) => item.toLowerCase() !== model.toLowerCase())
        : [...tokens, model];
      return { ...prev, model: nextTokens.join(", ") };
    });
  };

  const toggleGroupExpanded = (key) => {
    setExpandedGroups((prev) => ({
      ...prev,
      [key]: !prev[key],
    }));
  };

  const toggleDailyModel = (model) => {
    setDailySettings((prev) => {
      const exists = prev.daily_models.includes(model);
      const nextModels = exists
        ? prev.daily_models.filter((item) => item !== model)
        : [...prev.daily_models, model];
      return { ...prev, daily_models: nextModels };
    });
  };

  const saveDailySettings = async () => {
    if (dailySettings.daily_models.length === 0) {
      setSettingsStatus({
        saving: false,
        error: "Select at least one model for daily runs.",
        saved: false,
      });
      return;
    }
    const normalizedTime = normalizeDailyTime(dailySettings.daily_time, "");
    if (!normalizedTime) {
      setSettingsStatus({
        saving: false,
        error: "Run time must be in HH:MM (24-hour) format.",
        saved: false,
      });
      return;
    }
    setSettingsStatus({ saving: true, error: "", saved: false });
    const sanitized = {
      ...dailySettings,
      daily_time: normalizedTime,
    };
    try {
      const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(sanitized),
      });
      const payload = await res.json();
      if (!res.ok) {
        throw new Error(payload.error || "Failed to save settings");
      }
      setDailySettings({
        ...payload,
        daily_time: normalizeDailyTime(payload.daily_time),
      });
      setSettingsStatus({ saving: false, error: "", saved: true });
      setTimeout(() => {
        setSettingsStatus((prev) => ({ ...prev, saved: false }));
      }, 2000);
    } catch (err) {
      setSettingsStatus({
        saving: false,
        error: err.message || "Failed to save settings.",
        saved: false,
      });
    }
  };

  const triggerRun = async () => {
    const runModels =
      runOptions.mode === "selected" ? runOptions.models : [];
    if (runOptions.mode === "selected" && runModels.length === 0) {
      setRunState({ running: false, error: "Select at least one model." });
      return;
    }
    setRunState({ running: true, error: "" });
    setError("");
    try {
      const res = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ models: runModels }),
      });
      if (!res.ok) {
        const payload = await res.json();
        throw new Error(payload.error || "Pipeline run failed");
      }
      const { nextSearches } = await loadSearchesAndModels();
      const latestSearch = nextSearches[0]?.id || selectedSearchIds[0];
      if (latestSearch) {
        setSelectedSearchIds([latestSearch]);
      }
    } catch (err) {
      setRunState({ running: false, error: err.message || "Run failed" });
      return;
    }
    setRunState({ running: false, error: "" });
  };

  const updateFirstSeen = async (listing, value) => {
    if (!value) {
      return;
    }
    const reportDate = listing._search_date || listing.search_date || "";
    const runId =
      listing._run_id ||
      listing._search_id ||
      listing.search_id ||
      listing.run_id ||
      selectedSearchIds[0] ||
      "";
    const searchId = listing._search_id || runId;
    try {
      const res = await fetch("/api/listings/first-seen", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          source_id: listing.source_id,
          listing_id: listing.listing_id,
          first_seen_date: value,
          report_date: reportDate,
          run_id: runId,
        }),
      });
      if (!res.ok) {
        const payload = await res.json();
        throw new Error(payload.error || "Update failed");
      }
      setReportsById((prev) => {
        if (!searchId || !prev[searchId]) {
          return prev;
        }
        const updateItem = (item) =>
          item.source_id === listing.source_id &&
          item.listing_id === listing.listing_id
            ? { ...item, first_seen_date: value }
            : item;
        return {
          ...prev,
          [searchId]: {
            ...prev[searchId],
            listings: (prev[searchId].listings || []).map(updateItem),
            dropped: (prev[searchId].dropped || []).map(updateItem),
          },
        };
      });
    } catch (err) {
      setError(err.message || "Failed to update first seen date.");
    }
  };

  const report = useMemo(() => {
    if (selectedSearchIds.length === 0) {
      return null;
    }
    const combinedListings = [];
    const combinedDropped = [];
    const buildKey = (item) =>
      item.url || `${item.source_id || "source"}:${item.listing_id || ""}`;
    const getListingTimestamp = (item) =>
      parseDateValue(
        item._search_timestamp || item._search_date || item.retrieved_at
      );
    const getFirstSeenCandidate = (item) =>
      parseDateValue(
        item.first_seen_date ||
          item._search_date ||
          item._search_timestamp ||
          item.retrieved_at
      );
    const getFirstSeenValue = (item) =>
      item.first_seen_date ||
      item._search_date ||
      item._search_timestamp ||
      item.retrieved_at ||
      "";

    selectedSearchIds.forEach((id) => {
      const rep = reportsById[id];
      if (!rep) {
        return;
      }
      const runId = rep.run_id || id;
      const searchDate = rep.date || "";
      const searchTimestamp = rep.generated_at || rep.run_timestamp || "";
      (rep.listings || []).forEach((item) => {
        combinedListings.push({
          ...item,
          _search_id: id,
          _run_id: runId,
          _search_date: searchDate,
          _search_timestamp: searchTimestamp,
        });
      });
      (rep.dropped || []).forEach((item) => {
        combinedDropped.push({
          ...item,
          _search_id: id,
          _run_id: runId,
          _search_date: searchDate,
          _search_timestamp: searchTimestamp,
        });
      });
    });

    const latestSearch = selectedSearchIds
      .map((id) => {
        const rep = reportsById[id];
        if (!rep) {
          return null;
        }
        const timestamp = parseDateValue(
          rep.generated_at || rep.run_timestamp || rep.date
        );
        return { id, timestamp };
      })
      .filter(Boolean)
      .sort((a, b) => {
        const left = a.timestamp ? a.timestamp.getTime() : 0;
        const right = b.timestamp ? b.timestamp.getTime() : 0;
        return right - left;
      })[0];

    const latestUrlSet = new Set();
    const latestModelSet = new Set();
    let latestSearchTimestamp = null;
    if (latestSearch) {
      const latestReport = reportsById[latestSearch.id];
      latestSearchTimestamp = parseDateValue(
        latestReport?.generated_at ||
          latestReport?.run_timestamp ||
          latestReport?.date
      );
      (latestReport?.listings || []).forEach((item) => {
        latestUrlSet.add(buildKey(item));
        const modelKey = getModelKey(item);
        if (modelKey) {
          latestModelSet.add(modelKey);
        }
      });
    }

    let mergedListings = combinedListings;
    if (selectedSearchIds.length > 1) {
      const map = new Map();
      combinedListings.forEach((item) => {
        const key = buildKey(item);
        const entry = map.get(key);
        const itemTimestamp = getListingTimestamp(item);
        const firstSeenCandidate = getFirstSeenCandidate(item);
        const modelKey = getModelKey(item);
        if (!entry) {
          map.set(key, {
            latest: item,
            latestTimestamp: itemTimestamp,
            earliestFirstSeen: firstSeenCandidate,
            earliestFirstSeenValue: getFirstSeenValue(item),
            appearances: itemTimestamp ? [itemTimestamp] : [],
            modelKey,
          });
          return;
        }
        if (
          itemTimestamp &&
          (!entry.latestTimestamp ||
            itemTimestamp > entry.latestTimestamp)
        ) {
          entry.latest = item;
          entry.latestTimestamp = itemTimestamp;
        }
        if (
          firstSeenCandidate &&
          (!entry.earliestFirstSeen ||
            firstSeenCandidate < entry.earliestFirstSeen)
        ) {
          entry.earliestFirstSeen = firstSeenCandidate;
          entry.earliestFirstSeenValue = getFirstSeenValue(item);
        }
        if (itemTimestamp) {
          entry.appearances.push(itemTimestamp);
        }
        if (!entry.modelKey && modelKey) {
          entry.modelKey = modelKey;
        }
      });
      mergedListings = Array.from(map.values()).map((entry) => {
        const merged = {
          ...entry.latest,
          first_seen_date:
            entry.earliestFirstSeenValue || entry.latest.first_seen_date,
        };
        if (latestSearch) {
          const modelInLatest =
            entry.modelKey && latestModelSet.has(entry.modelKey);
          const inLatest = latestUrlSet.has(buildKey(merged));
          if (!inLatest && modelInLatest) {
            merged.off_market = true;
          }
          if (inLatest) {
            const appearances = entry.appearances
              .filter(Boolean)
              .sort((a, b) => a.getTime() - b.getTime());
            const latestTs =
              latestSearchTimestamp || entry.latestTimestamp || null;
            if (latestTs && appearances.length > 1) {
              const previous = appearances
                .filter((ts) => ts.getTime() < latestTs.getTime())
                .slice(-1)[0];
              if (previous) {
                const gapDays = Math.floor(
                  (latestTs.getTime() - previous.getTime()) / 86400000
                );
                if (gapDays >= 7) {
                  merged.back_to_market_days = gapDays;
                }
              }
            }
          }
        }
        return merged;
      });
    } else if (latestSearch) {
      mergedListings = combinedListings.map((item) => {
        const modelKey = getModelKey(item);
        const inLatest = latestUrlSet.has(buildKey(item));
        const modelInLatest = modelKey && latestModelSet.has(modelKey);
        return {
          ...item,
          off_market: !inLatest && modelInLatest,
        };
      });
    }

    const countsBySource = {};
    const countsByModel = {};
    mergedListings.forEach((item) => {
      if (item.source_id) {
        countsBySource[item.source_id] =
          (countsBySource[item.source_id] || 0) + 1;
      }
      if (item.model) {
        countsByModel[item.model] = (countsByModel[item.model] || 0) + 1;
      }
    });

    const singleReport =
      selectedSearchIds.length === 1 ? reportsById[selectedSearchIds[0]] : null;
    return {
      date:
        selectedSearchIds.length === 1
          ? singleReport?.date || ""
          : `${selectedSearchIds.length} runs selected`,
      generated_at:
        selectedSearchIds.length === 1 ? singleReport?.generated_at || "" : "",
      run_id:
        selectedSearchIds.length === 1
          ? singleReport?.run_id || selectedSearchIds[0]
          : "",
      listings: mergedListings,
      dropped: combinedDropped,
      summary: {
        counts_by_source: countsBySource,
        counts_by_model: countsByModel,
      },
    };
  }, [selectedSearchIds, reportsById]);

  const listings = report?.listings ?? [];
  const droppedListings = report?.dropped ?? [];
  const summary = report?.summary ?? {};

  const combinedListings = useMemo(() => {
    if (!filters.includeDropped) {
      return listings;
    }
    const dropped = droppedListings.map((item) => ({
      ...item,
      is_dropped: true,
    }));
    return [...listings, ...dropped];
  }, [listings, droppedListings, filters.includeDropped]);

  const filteredListings = useMemo(() => {
    const modelTokens = splitTokens(filters.model);
    const makeTokens = splitTokens(filters.make);
    const locationTokens = splitTokens(filters.location);
    const sourceTokens = splitTokens(filters.source);
    const minPrice = toNumber(filters.minPrice);
    const maxPrice = toNumber(filters.maxPrice);
    const minYear = toNumber(filters.minYear);
    const maxYear = toNumber(filters.maxYear);

    const hasFilters =
      modelTokens.length > 0 ||
      makeTokens.length > 0 ||
      locationTokens.length > 0 ||
      sourceTokens.length > 0 ||
      minPrice !== null ||
      maxPrice !== null ||
      minYear !== null ||
      maxYear !== null;

    const matchesText = (value, tokens) => {
      if (tokens.length === 0) {
        return true;
      }
      const haystack = normalizeKey(value);
      return tokens.some((token) => haystack.includes(normalizeKey(token)));
    };

    const matchesRange = (value, min, max) => {
      if (min === null && max === null) {
        return true;
      }
      if (value === null || value === undefined) {
        return false;
      }
      if (min !== null && value < min) {
        return false;
      }
      if (max !== null && value > max) {
        return false;
      }
      return true;
    };

    const results = hasFilters
      ? combinedListings.filter((listing) => {
          const modelHaystack = `${listing.model || ""} ${listing.name || ""}`;
          const make = deriveMake(listing);
          const location = formatLocation(listing.location || "");
          const priceValue =
            listing.price_gbp !== null && listing.price_gbp !== undefined
              ? listing.price_gbp
              : listing.price;
          const yearValue = listing.year;

          const match =
            matchesText(modelHaystack, modelTokens) &&
            matchesText(make, makeTokens) &&
            matchesText(location, locationTokens) &&
            matchesText(listing.source_id || "", sourceTokens) &&
            matchesRange(priceValue, minPrice, maxPrice) &&
            matchesRange(yearValue, minYear, maxYear);

          return filters.mode === "exclude" ? !match : match;
        })
      : combinedListings;

    if (!filters.sort) {
      return results;
    }

    const compareNumbers = (a, b, direction) => {
      if (a === null || a === undefined) {
        return b === null || b === undefined ? 0 : 1;
      }
      if (b === null || b === undefined) {
        return -1;
      }
      return direction * (a - b);
    };

    const compareStrings = (a, b, direction) => {
      const left = (a || "").trim();
      const right = (b || "").trim();
      if (!left && !right) {
        return 0;
      }
      if (!left) {
        return 1;
      }
      if (!right) {
        return -1;
      }
      return direction * left.localeCompare(right);
    };

    const getPriceValue = (listing) =>
      listing.price_gbp !== null && listing.price_gbp !== undefined
        ? listing.price_gbp
        : listing.price;

    const getCountryKey = (listing) => {
      const location = listing.location || "";
      const code = deriveCountryCode(location);
      return code || location;
    };

    const getFirstSeenValue = (listing) => {
      if (!listing.first_seen_date) {
        return null;
      }
      const date = new Date(listing.first_seen_date);
      return Number.isNaN(date.getTime()) ? null : date.getTime();
    };

    const sorted = [...results].sort((a, b) => {
      switch (filters.sort) {
        case "price_desc":
          return compareNumbers(getPriceValue(b), getPriceValue(a), 1);
        case "price_asc":
          return compareNumbers(getPriceValue(a), getPriceValue(b), 1);
        case "country_asc":
          return compareStrings(getCountryKey(a), getCountryKey(b), 1);
        case "country_desc":
          return compareStrings(getCountryKey(b), getCountryKey(a), 1);
        case "first_seen_desc":
          return compareNumbers(getFirstSeenValue(b), getFirstSeenValue(a), 1);
        case "first_seen_asc":
          return compareNumbers(getFirstSeenValue(a), getFirstSeenValue(b), 1);
        default:
          return 0;
      }
    });

    return sorted;
  }, [combinedListings, filters]);

  const activeModelFilters = useMemo(
    () => splitTokens(filters.model).map((token) => token.toLowerCase()),
    [filters.model]
  );

  const groupedListings = useMemo(() => {
    const map = new Map();
    const ordered = [];

    filteredListings.forEach((item) => {
      const yearValue =
        item.year !== null && item.year !== undefined && item.year !== ""
          ? String(item.year)
          : extractYear(item.name || item.url || "");
      const baseName = item.model || item.name || "Unknown model";
      const modelName = normalizeModelName(baseName, yearValue);
      const locationValue = formatLocation(item.location || "");
      const key = `${normalizeKey(modelName)}|${yearValue}|${normalizeKey(
        locationValue
      )}`;
      let group = map.get(key);
      if (!group) {
        group = {
          key,
          model: modelName,
          year: yearValue,
          location: locationValue,
          image_url: null,
          listings: [],
        };
        map.set(key, group);
        ordered.push(group);
      }
      if (!group.image_url && item.image_url) {
        group.image_url = item.image_url;
      }
      group.listings.push(item);
    });

    return ordered.map((group) => {
      let firstSeen = null;
      let lastSeen = null;
      const prices = [];
      group.listings.forEach((item) => {
        const firstCandidate = parseDateValue(
          item.first_seen_date ||
            item._search_date ||
            item._search_timestamp ||
            item.retrieved_at
        );
        if (firstCandidate && (!firstSeen || firstCandidate < firstSeen)) {
          firstSeen = firstCandidate;
        }
        const lastCandidate = parseDateValue(
          item.retrieved_at || item._search_timestamp || item._search_date
        );
        if (lastCandidate && (!lastSeen || lastCandidate > lastSeen)) {
          lastSeen = lastCandidate;
        }
        const priceValue = getListingPriceValue(item);
        if (priceValue !== null) {
          prices.push(priceValue);
        }
      });
      const avgPrice =
        prices.length > 0
          ? prices.reduce((total, value) => total + value, 0) / prices.length
          : null;
      return {
        ...group,
        firstSeen,
        lastSeen,
        avgPrice,
      };
    });
  }, [filteredListings]);

  const modelOptions = useMemo(() => {
    const set = new Set();
    combinedListings.forEach((item) => {
      if (item.model) {
        set.add(item.model);
      } else if (item.name) {
        set.add(item.name);
      }
    });
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [combinedListings]);

  const makeOptions = useMemo(() => {
    const set = new Set();
    combinedListings.forEach((item) => {
      const make = deriveMake(item);
      if (make) {
        set.add(make);
      }
    });
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [combinedListings]);

  const locationOptions = useMemo(() => {
    const set = new Set();
    combinedListings.forEach((item) => {
      if (item.location) {
        set.add(formatLocation(item.location));
      }
    });
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [combinedListings]);

  const yearOptions = useMemo(() => {
    const set = new Set();
    combinedListings.forEach((item) => {
      if (item.year) {
        set.add(item.year);
      }
    });
    return Array.from(set).sort((a, b) => a - b);
  }, [combinedListings]);

  const sourceOptions = useMemo(() => {
    const set = new Set();
    combinedListings.forEach((item) => {
      if (item.source_id) {
        set.add(item.source_id);
      }
    });
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [combinedListings]);

  const totalListings = listings.length;
  const sources = Object.keys(summary.counts_by_source || {});
  const modelsSummary = Object.keys(summary.counts_by_model || {});

  const modelPriceStats = useMemo(() => {
    const modelTokens = splitTokens(filters.model);
    const singleModelFilter =
      modelTokens.length === 1 && filters.mode === "include";
    const statsMap = new Map();

    const addValue = (key, value) => {
      if (!key) {
        return;
      }
      const current = statsMap.get(key) || {
        model: key,
        count: 0,
        total: 0,
        min: null,
        max: null,
      };
      current.count += 1;
      current.total += value;
      current.min = current.min === null ? value : Math.min(current.min, value);
      current.max = current.max === null ? value : Math.max(current.max, value);
      statsMap.set(key, current);
    };

    filteredListings.forEach((item) => {
      const priceValue =
        item.price_gbp !== null && item.price_gbp !== undefined
          ? item.price_gbp
          : item.price;
      if (priceValue === null || priceValue === undefined) {
        return;
      }
      if (singleModelFilter) {
        addValue(modelTokens[0], priceValue);
        return;
      }
      const key = item.model || item.name || "Unknown";
      addValue(key, priceValue);
    });

    const stats = Array.from(statsMap.values()).map((entry) => ({
      ...entry,
      avg: entry.count ? entry.total / entry.count : null,
    }));

    return stats;
  }, [filteredListings, filters.model, filters.mode]);

  const averagePriceStats = useMemo(() => {
    return [...modelPriceStats].sort((a, b) => (b.avg || 0) - (a.avg || 0));
  }, [modelPriceStats]);

  const highestPriceStats = useMemo(() => {
    return [...modelPriceStats].sort((a, b) => (b.max || 0) - (a.max || 0));
  }, [modelPriceStats]);

  const lowestPriceStats = useMemo(() => {
    return [...modelPriceStats].sort((a, b) => (b.min || 0) - (a.min || 0));
  }, [modelPriceStats]);

  const countsByModelSorted = useMemo(() => {
    return Object.entries(summary.counts_by_model || {}).sort(
      (a, b) => (b[1] || 0) - (a[1] || 0)
    );
  }, [summary.counts_by_model]);

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">YF</div>
          <div>
            <p className="brand-title">Yacht Finder</p>
            <p className="brand-subtitle">Daily price intelligence</p>
          </div>
        </div>

        <div className="section">
          <p className="section-title">Search History</p>
          <div className="date-list">
            {searches.length === 0 && (
              <p className="empty">No searches yet.</p>
            )}
            {searches.map((search) => (
              <button
                key={search.id}
                className={`date-pill ${
                  selectedSearchIds.includes(search.id) ? "active" : ""
                }`}
                onClick={() => toggleSearchSelection(search.id)}
                type="button"
              >
                <span>{formatSearchLabel(search)}</span>
              </button>
            ))}
          </div>
          {selectedSearchIds.length > 0 && (
            <div className="date-actions">
              <button
                type="button"
                className="date-action"
                onClick={() => setSelectedSearchIds([])}
              >
                Clear selection
              </button>
            </div>
          )}
        </div>

        <div className="section">
          <p className="section-title">Boat Models</p>
          <div className="chip-grid">
            {models.map((model) => (
              <button
                type="button"
                className={`chip ${
                  activeModelFilters.includes(model.toLowerCase())
                    ? "selected"
                    : ""
                }`}
                key={model}
                onClick={() => toggleModelFilter(model)}
              >
                {model}
              </button>
            ))}
          </div>
          <form className="model-form" onSubmit={addModel}>
            <input
              type="text"
              placeholder="Add model"
              value={modelInput}
              onChange={(event) => setModelInput(event.target.value)}
            />
            <button type="submit">Add</button>
          </form>
          <div className="daily-config">
            <p className="section-subtitle">Daily Job</p>
            <label className="daily-time">
              Run time
              <input
                type="text"
                inputMode="numeric"
                placeholder="HH:MM"
                value={dailySettings.daily_time}
                onChange={(event) =>
                  setDailySettings((prev) => ({
                    ...prev,
                    daily_time: event.target.value,
                  }))
                }
              />
            </label>
            <div className="daily-models">
              {models.map((model) => (
                <label className="daily-model-option" key={model}>
                  <input
                    type="checkbox"
                    checked={dailySettings.daily_models.includes(model)}
                    onChange={() => toggleDailyModel(model)}
                  />
                  {model}
                </label>
              ))}
            </div>
            <div className="daily-actions">
              <button
                type="button"
                className="daily-action"
                onClick={() =>
                  setDailySettings((prev) => ({
                    ...prev,
                    daily_models: [...models],
                  }))
                }
              >
                Select all
              </button>
              <button
                type="button"
                className="daily-action ghost"
                onClick={() =>
                  setDailySettings((prev) => ({
                    ...prev,
                    daily_models: [],
                  }))
                }
              >
                Clear
              </button>
            </div>
            <button
              type="button"
              className="daily-save"
              onClick={saveDailySettings}
              disabled={settingsStatus.saving}
            >
              {settingsStatus.saving ? "Saving..." : "Save daily settings"}
            </button>
            {settingsStatus.error && (
              <p className="daily-status error">{settingsStatus.error}</p>
            )}
            {settingsStatus.saved && (
              <p className="daily-status success">Saved.</p>
            )}
          </div>
        </div>
      </aside>

      <main className="main">
        <header className="hero">
          <div>
            <p className="eyebrow">Live from the docks</p>
            <h1>Market snapshot for {report?.date || "latest run"}</h1>
            <p className="hero-sub">
              Aggregated listings with GBP-normalized pricing and model focus.
            </p>
            {report?.generated_at && (
              <p className="hero-sub">
                Run time: {formatSearchLabel({ generated_at: report.generated_at })}
              </p>
            )}
            <div className="hero-actions">
              <button
                type="button"
                className="run-button"
                onClick={triggerRun}
                disabled={
                  runState.running ||
                  (runOptions.mode === "selected" &&
                    runOptions.models.length === 0)
                }
              >
                {runState.running ? "Searching..." : "Search now"}
              </button>
              <div className="run-controls">
                <div className="run-mode">
                  <label>
                    <input
                      type="radio"
                      name="run-mode"
                      value="all"
                      checked={runOptions.mode === "all"}
                      onChange={() =>
                        setRunOptions((prev) => ({ ...prev, mode: "all" }))
                      }
                    />
                    All models
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="run-mode"
                      value="selected"
                      checked={runOptions.mode === "selected"}
                      onChange={() =>
                        setRunOptions((prev) => ({ ...prev, mode: "selected" }))
                      }
                    />
                    Selected models
                  </label>
                </div>
                {runOptions.mode === "selected" && (
                  <div className="run-models">
                    {models.map((model) => (
                      <label className="run-model-option" key={model}>
                        <input
                          type="checkbox"
                          checked={runOptions.models.includes(model)}
                          onChange={() => toggleRunModel(model)}
                        />
                        {model}
                      </label>
                    ))}
                    <button
                      type="button"
                      className="run-model-clear"
                      onClick={() =>
                        setRunOptions((prev) => ({ ...prev, models: [] }))
                      }
                    >
                      Clear
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>
          <div className="hero-metrics">
            <div>
              <p className="metric-label">Listings</p>
              <p className="metric-value">{formatNumber(totalListings)}</p>
            </div>
            <div>
              <p className="metric-label">Sources</p>
              <p className="metric-value">{formatNumber(sources.length)}</p>
            </div>
            <div>
              <p className="metric-label">Models</p>
              <p className="metric-value">{formatNumber(modelsSummary.length)}</p>
            </div>
          </div>
        </header>

        {error && <div className="banner error">{error}</div>}
        {runState.error && <div className="banner error">{runState.error}</div>}
        {runState.running && (
          <div className="banner">Running on-demand search...</div>
        )}
        {loading && <div className="banner">Loading report data...</div>}

        {!loading && report && (
          <>
            <section className="panel-section">
              <div className="section-header">
                <h2>Listing Counts</h2>
                <button
                  type="button"
                  className="collapse-button"
                  onClick={() =>
                    setCollapsedPanels((prev) => ({
                      ...prev,
                      counts: !prev.counts,
                    }))
                  }
                >
                  {collapsedPanels.counts ? "Expand" : "Collapse"}
                </button>
              </div>
              {!collapsedPanels.counts && (
                <div className="cards">
                  <div className="card">
                    <h3>Counts by Source</h3>
                    <div className="stat-list">
                      {Object.entries(summary.counts_by_source || {}).map(
                        ([key, value]) => (
                          <div key={key}>
                            <p>{key}</p>
                            <span>{formatNumber(value)}</span>
                          </div>
                        )
                      )}
                    </div>
                  </div>
                  <div className="card">
                    <h3>Counts by Model</h3>
                    <div className="stat-list">
                      {countsByModelSorted.map(([key, value]) => (
                        <div key={key}>
                          <p>{key}</p>
                          <span>{formatNumber(value)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </section>

            <section className="panel-section">
              <div className="section-header">
                <h2>Prices</h2>
                <button
                  type="button"
                  className="collapse-button"
                  onClick={() =>
                    setCollapsedPanels((prev) => ({
                      ...prev,
                      prices: !prev.prices,
                    }))
                  }
                >
                  {collapsedPanels.prices ? "Expand" : "Collapse"}
                </button>
              </div>
              {!collapsedPanels.prices && (
                <div className="cards">
                  <div className="card">
                    <h3>Average Prices</h3>
                    <div className="stat-list">
                      {averagePriceStats.map((item) => (
                        <div key={item.model}>
                          <p>{item.model}</p>
                          <span>{formatGbp(item.avg)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div className="card">
                    <h3>Highest Prices</h3>
                    <div className="stat-list">
                      {highestPriceStats.map((item) => (
                        <div key={item.model}>
                          <p>{item.model}</p>
                          <span>{formatGbp(item.max)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div className="card">
                    <h3>Lowest Prices</h3>
                    <div className="stat-list">
                      {lowestPriceStats.map((item) => (
                        <div key={item.model}>
                          <p>{item.model}</p>
                          <span>{formatGbp(item.min)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </section>

            <section className="listings">
              <div className="listings-header">
                <h2>Listings</h2>
                <p>
                  {groupedListings.length} groups • {filteredListings.length} listings
                </p>
              </div>
              <div className="filter-shell">
                <div className="section-header">
                  <h2>Filters</h2>
                  <button
                    type="button"
                    className="collapse-button"
                    onClick={() =>
                      setCollapsedPanels((prev) => ({
                        ...prev,
                        filters: !prev.filters,
                      }))
                    }
                  >
                    {collapsedPanels.filters ? "Expand" : "Collapse"}
                  </button>
                </div>
                {!collapsedPanels.filters && (
                  <div className="filters">
                    <div className="filter-row">
                      <label>
                        Filter type
                        <select
                          value={filters.mode}
                          onChange={(event) =>
                            setFilters((prev) => ({
                              ...prev,
                              mode: event.target.value,
                            }))
                          }
                        >
                          <option value="include">Include matches</option>
                          <option value="exclude">Exclude matches</option>
                        </select>
                      </label>
                      <label>
                        Model
                        <input
                          list="model-options"
                          value={filters.model}
                          onChange={(event) =>
                            setFilters((prev) => ({
                              ...prev,
                              model: event.target.value,
                            }))
                          }
                          placeholder="Any"
                        />
                      </label>
                      <label>
                        Make
                        <input
                          list="make-options"
                          value={filters.make}
                          onChange={(event) =>
                            setFilters((prev) => ({
                              ...prev,
                              make: event.target.value,
                            }))
                          }
                          placeholder="Any"
                        />
                      </label>
                      <label>
                        Location
                        <input
                          list="location-options"
                          value={filters.location}
                          onChange={(event) =>
                            setFilters((prev) => ({
                              ...prev,
                              location: event.target.value,
                            }))
                          }
                          placeholder="Any"
                        />
                      </label>
                      <label>
                        Source
                        <input
                          list="source-options"
                          value={filters.source}
                          onChange={(event) =>
                            setFilters((prev) => ({
                              ...prev,
                              source: event.target.value,
                            }))
                          }
                          placeholder="Any"
                        />
                      </label>
                    </div>
                    <div className="filter-row">
                      <label>
                        Min price (GBP)
                        <input
                          type="number"
                          inputMode="numeric"
                          placeholder="200000"
                          value={filters.minPrice}
                          onChange={(event) =>
                            setFilters((prev) => ({
                              ...prev,
                              minPrice: event.target.value,
                            }))
                          }
                        />
                      </label>
                      <label>
                        Max price (GBP)
                        <input
                          type="number"
                          inputMode="numeric"
                          placeholder="800000"
                          value={filters.maxPrice}
                          onChange={(event) =>
                            setFilters((prev) => ({
                              ...prev,
                              maxPrice: event.target.value,
                            }))
                          }
                        />
                      </label>
                      <label>
                        Min year
                        <input
                          list="year-options"
                          value={filters.minYear}
                          onChange={(event) =>
                            setFilters((prev) => ({
                              ...prev,
                              minYear: event.target.value,
                            }))
                          }
                          placeholder="Any"
                        />
                      </label>
                      <label>
                        Max year
                        <input
                          list="year-options"
                          value={filters.maxYear}
                          onChange={(event) =>
                            setFilters((prev) => ({
                              ...prev,
                              maxYear: event.target.value,
                            }))
                          }
                          placeholder="Any"
                        />
                      </label>
                      <label>
                        Sort by
                        <select
                          value={filters.sort}
                          onChange={(event) =>
                            setFilters((prev) => ({
                              ...prev,
                              sort: event.target.value,
                            }))
                          }
                        >
                          <option value="">None</option>
                          <option value="price_desc">Price: High to Low</option>
                          <option value="price_asc">Price: Low to High</option>
                          <option value="country_asc">Country: A to Z</option>
                          <option value="country_desc">Country: Z to A</option>
                          <option value="first_seen_desc">
                            First seen: Newest
                          </option>
                          <option value="first_seen_asc">First seen: Oldest</option>
                        </select>
                      </label>
                    </div>
                    <div className="filter-row filter-actions">
                      <label className="filter-toggle">
                        <input
                          type="checkbox"
                          checked={filters.includeDropped}
                          onChange={(event) =>
                            setFilters((prev) => ({
                              ...prev,
                              includeDropped: event.target.checked,
                            }))
                          }
                        />
                        Include dropped listings
                      </label>
                      <button
                        type="button"
                        className="filter-reset"
                        onClick={() => setFilters({ ...defaultFilters })}
                      >
                        Reset filters
                      </button>
                    </div>
                  </div>
                )}
              </div>
              <datalist id="model-options">
                {modelOptions.map((model) => (
                  <option key={model} value={model} />
                ))}
              </datalist>
              <datalist id="make-options">
                {makeOptions.map((make) => (
                  <option key={make} value={make} />
                ))}
              </datalist>
              <datalist id="location-options">
                {locationOptions.map((location) => (
                  <option key={location} value={location} />
                ))}
              </datalist>
              <datalist id="year-options">
                {yearOptions.map((year) => (
                  <option key={year} value={String(year)} />
                ))}
              </datalist>
              <datalist id="source-options">
                {sourceOptions.map((source) => (
                  <option key={source} value={source} />
                ))}
              </datalist>
              <div className="listing-grid">
                {groupedListings.map((group) => {
                  const isExpanded = !!expandedGroups[group.key];
                  const displayYear = group.year || "Year TBD";
                  const title = `${group.model} (${displayYear})`;
                  return (
                    <article className="listing-card" key={group.key}>
                      <div className="listing-image">
                        {group.image_url ? (
                          <img src={group.image_url} alt={title} />
                        ) : (
                          <div className="image-fallback">No image</div>
                        )}
                      </div>
                      <div className="listing-body">
                        <div>
                          <div className="listing-title-row">
                            <p className="listing-title">{title}</p>
                            {group.listings.length > 1 && (
                              <span className="listing-multi">
                                Multiple listings
                              </span>
                            )}
                          </div>
                          <p className="listing-sub">
                            {group.location || "Location TBD"}
                          </p>
                        </div>
                        <div className="listing-summary">
                          <div>
                            <span>First seen</span>
                            <strong>{formatDate(group.firstSeen)}</strong>
                          </div>
                          <div>
                            <span>Last seen</span>
                            <strong>{formatDateTime(group.lastSeen)}</strong>
                          </div>
                          <div>
                            <span>Average price</span>
                            <strong>{formatGbp(group.avgPrice)}</strong>
                          </div>
                        </div>
                        <button
                          type="button"
                          className="listing-toggle"
                          onClick={() => toggleGroupExpanded(group.key)}
                        >
                          {isExpanded ? "Collapse details" : "Expand details"}
                        </button>
                        {isExpanded && (
                          <div className="listing-details">
                            {group.listings.map((item, index) => {
                              const priceValue = getListingPriceValue(item);
                              return (
                                <div
                                  className="listing-detail"
                                  key={`${item.listing_id}-${item._search_id || index}`}
                                >
                                  {(item.is_dropped ||
                                    item.off_market ||
                                    item.back_to_market_days) && (
                                    <div className="listing-detail-header">
                                      {item.back_to_market_days && (
                                        <span className="listing-back">
                                          Back to market after{" "}
                                          {item.back_to_market_days} days
                                        </span>
                                      )}
                                      {item.off_market && (
                                        <span className="listing-off">
                                          Off the market
                                        </span>
                                      )}
                                      {item.is_dropped && (
                                        <span className="listing-tag">
                                          Dropped
                                        </span>
                                      )}
                                      {item.is_dropped && item.drop_reason && (
                                        <p className="listing-reason">
                                          {item.drop_reason}
                                        </p>
                                      )}
                                    </div>
                                  )}
                                  <div className="listing-first-seen">
                                    <label>First seen</label>
                                    <input
                                      type="date"
                                      value={item.first_seen_date || ""}
                                      onChange={(event) =>
                                        updateFirstSeen(
                                          item,
                                          event.target.value
                                        )
                                      }
                                    />
                                  </div>
                                  <div className="listing-detail-meta">
                                    <div className="detail-row">
                                      <span>Last searched</span>
                                      <strong>
                                        {formatDate(
                                          item._search_date ||
                                            item._search_timestamp
                                        )}
                                      </strong>
                                    </div>
                                    <div className="detail-row">
                                      <span>Last seen</span>
                                      <strong>
                                        {formatDateTime(item.retrieved_at)}
                                      </strong>
                                    </div>
                                    <div className="detail-row">
                                      <span>Price</span>
                                      <strong>
                                        {priceValue
                                          ? formatGbp(priceValue)
                                          : "-"}
                                      </strong>
                                    </div>
                                    <div className="detail-row detail-link-row">
                                      <span>URL</span>
                                      <a
                                        href={item.url}
                                        className="detail-link"
                                      >
                                        {item.url}
                                      </a>
                                    </div>
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    </article>
                  );
                })}
              </div>
            </section>
          </>
        )}

        {!loading && !report && !error && (
          <div className="empty-state">
            <h2>No report selected</h2>
            <p>Run the pipeline to generate the first report.</p>
          </div>
        )}
      </main>
    </div>
  );
}

export default App;
