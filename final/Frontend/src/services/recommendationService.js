import api from "./api";

function toDisplayText(value) {
  if (value == null) return "";
  if (typeof value === "string") return value.trim();
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value)) {
    return value.map(toDisplayText).filter(Boolean).join(" ");
  }
  if (typeof value === "object") {
    return Object.values(value).map(toDisplayText).filter(Boolean).join(" ");
  }
  return "";
}

function toStringList(value) {
  if (!value) return [];
  if (Array.isArray(value)) {
    return value.map(toDisplayText).filter(Boolean);
  }
  const single = toDisplayText(value);
  return single ? [single] : [];
}

function cleanPatientSource(source) {
  const text = toDisplayText(source).replace(/\s*\(PDF pp?\.\s*[^)]+\)/gi, "").trim();
  if (!text || text.length < 6) return "";
  const low = text.toLowerCase();
  if (
    ["general", "email", "learn more", "patient outcome criteria", "retrieved medical guideline"].includes(low) ||
    /^p\d+$/i.test(text) ||
    /https?:\/\//i.test(text)
  ) {
    return "";
  }
  return text;
}

function normalizeRecommendation(payload) {
  if (!payload) return null;

  const disease = toDisplayText(payload.disease);
  const diseaseExplanation = toDisplayText(payload.diseaseExplanation);
  const seenSources = new Set();
  const sources = toStringList(payload.sources)
    .map(cleanPatientSource)
    .filter((item) => {
      if (!item) return false;
      const key = item.toLowerCase();
      if (seenSources.has(key)) return false;
      seenSources.add(key);
      return true;
    });

  return {
    disease,
    diseaseExplanation,
    treatmentPlan: toStringList(payload.treatmentPlan),
    lifestyle: toStringList(payload.lifestyle),
    followUp: toDisplayText(payload.followUp),
    warningSigns: toStringList(payload.warningSigns),
    sources,
    disclaimer: toDisplayText(payload.disclaimer),
    summary: diseaseExplanation || disease || "",
  };
}

export async function getRagHealth() {
  const { data } = await api.get("/api/rag/health");
  return data;
}

export async function getTreatmentPlanForPrediction(predictionId) {
  if (!predictionId) return null;

  const { data } = await api.get(`/api/rag/prediction/${predictionId}`);
  return normalizeRecommendation(data);
}

export async function generateTreatmentPlanForPrediction(predictionId) {
  if (!predictionId) {
    throw new Error("Prediction ID is required to generate a treatment plan.");
  }

  const { data } = await api.post(`/api/rag/generate/${predictionId}`);
  return normalizeRecommendation(data);
}

export async function getClinicalRecommendation(context) {
  const predictionId = context?.prediction?.predictionId;

  if (predictionId) {
    try {
      return await getTreatmentPlanForPrediction(predictionId);
    } catch (error) {
      return buildLocalRecommendation(context);
    }
  }

  return buildLocalRecommendation(context);
}

export function buildLocalRecommendation({
  prediction,
  healthProfile,
  digitalTwin,
}) {
  const disease = prediction?.disease || digitalTwin?.currentDisease;
  const confidence = Number(
    prediction?.confidence ?? digitalTwin?.currentConfidence ?? 0
  );
  const score = confidence <= 1 ? confidence * 100 : confidence;
  const conditions = [];

  if (healthProfile?.diabetes) conditions.push("diabetes");
  if (healthProfile?.hypertension) conditions.push("hypertension");
  if (healthProfile?.highCholesterol) conditions.push("high cholesterol");
  if (healthProfile?.familyHistory) conditions.push("family history of eye disease");

  const summary = disease
    ? `The current AI prediction for this retinal scan is ${disease} with a model confidence of ${score.toFixed(1)}%. This is an assistive finding, not a confirmed diagnosis.`
    : "No recent AI prediction is available yet. Complete a retinal scan to generate an AI-assisted clinical summary.";

  let followUp =
    "Schedule a routine ophthalmology review and keep your Digital Twin updated with regular scans.";

  if (score >= 70 && disease && !/normal/i.test(disease)) {
    followUp =
      "A specialist review with a qualified ophthalmologist is recommended to interpret these findings in a clinical context.";
  }

  if (conditions.length) {
    followUp += ` Your health profile notes ${conditions.join(", ")}, which can be relevant to retinal health and should be discussed with your clinician.`;
  }

  const medicalInfo = disease
    ? `${disease} findings on fundus imaging can have several causes. A clinician will consider symptoms, medical history, intraocular pressure, and additional imaging before confirming any diagnosis.`
    : "Retinal imaging can help track eye health over time when interpreted by a clinician.";

  return {
    summary,
    followUp,
    medicalInfo,
    sources: [
      "AI model ensemble: RETFound + RFMiD + ODIR (assistive screening)",
      "Patient health profile (self-reported)",
      "Digital Twin scan history",
    ],
    generatedBy: "rule-based-cds",
  };
}
