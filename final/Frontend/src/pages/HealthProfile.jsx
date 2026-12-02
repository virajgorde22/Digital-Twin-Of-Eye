import { useEffect, useState } from "react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { deleteHealthProfile, saveHealthProfile } from "../services/healthService";
import { getFriendlyError } from "../utils/errors";

const GENDER_OPTIONS = ["Male", "Female", "Other", "Prefer not to say"];

const EYE_DISEASE_OPTIONS = [
  "Diabetic Retinopathy",
  "Glaucoma",
  "Cataract",
  "Age-related Macular Degeneration",
  "Hypertensive Retinopathy",
  "Other",
  "Unknown",
];

const EYE_TREATMENT_OPTIONS = [
  "None",
  "Eye drops / Medication",
  "Laser therapy",
  "Intravitreal injections",
  "Eye surgery",
  "Other",
];

const TRI_OPTIONS = [
  { value: "YES", label: "Yes" },
  { value: "NO", label: "No" },
  { value: "UNKNOWN", label: "Unknown" },
];

function boolToTri(value) {
  if (value === true) return "YES";
  if (value === false) return "NO";
  return "UNKNOWN";
}

function triToBool(value) {
  if (value === "YES") return true;
  if (value === "NO") return false;
  return null;
}

function parseSavedProfile(profile) {
  if (!profile) {
    return {
      age: "",
      gender: "",
      height: "",
      weight: "",
      diabetes: "UNKNOWN",
      hypertension: "UNKNOWN",
      highCholesterol: "UNKNOWN",
      familyHistory: "UNKNOWN",
      hasPreviousEyeDisease: "UNKNOWN",
      previousEyeDiseaseChoice: "",
      previousEyeDiseaseOther: "",
      previousEyeTreatmentChoice: "",
      previousEyeTreatmentOther: "",
      currentMedication: "",
      additionalInformation: "",
    };
  }

  const rawDisease = (profile.previousEyeDisease || "").trim();
  const rawDiseaseLower = rawDisease.toLowerCase();
  let hasPreviousEyeDisease = "UNKNOWN";
  let previousEyeDiseaseChoice = "";
  let previousEyeDiseaseOther = "";

  if (rawDiseaseLower === "no" || rawDiseaseLower === "none") {
    hasPreviousEyeDisease = "NO";
  } else if (!rawDisease || rawDiseaseLower === "unknown") {
    hasPreviousEyeDisease = "UNKNOWN";
  } else {
    hasPreviousEyeDisease = "YES";
    if (EYE_DISEASE_OPTIONS.includes(rawDisease)) {
      previousEyeDiseaseChoice = rawDisease;
    } else {
      previousEyeDiseaseChoice = "Other";
      previousEyeDiseaseOther = rawDisease;
    }
  }

  const rawTreatment = (profile.previousEyeTreatment || "").trim();
  let previousEyeTreatmentChoice = "";
  let previousEyeTreatmentOther = "";
  if (rawTreatment) {
    if (EYE_TREATMENT_OPTIONS.includes(rawTreatment)) {
      previousEyeTreatmentChoice = rawTreatment;
    } else {
      previousEyeTreatmentChoice = "Other";
      previousEyeTreatmentOther = rawTreatment;
    }
  }

  return {
    age: profile.age ?? "",
    gender: profile.gender ?? "",
    height: profile.height ?? "",
    weight: profile.weight ?? "",
    diabetes: boolToTri(profile.diabetes),
    hypertension: boolToTri(profile.hypertension),
    highCholesterol: boolToTri(profile.highCholesterol),
    familyHistory: boolToTri(profile.familyHistory),
    hasPreviousEyeDisease,
    previousEyeDiseaseChoice,
    previousEyeDiseaseOther,
    previousEyeTreatmentChoice,
    previousEyeTreatmentOther,
    currentMedication: profile.currentMedication || "",
    additionalInformation: profile.additionalInformation || "",
  };
}

function TriStateControl({ id, label, value, onChange }) {
  return (
    <div className="tri-row">
      <span className="tri-label" id={`${id}-label`}>
        {label}
      </span>
      <div className="tri-toggle" role="radiogroup" aria-labelledby={`${id}-label`}>
        {TRI_OPTIONS.map((option) => (
          <button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={value === option.value}
            className={`tri-btn ${value === option.value ? "active" : ""}`}
            onClick={() => onChange(option.value)}
          >
            {option.label}
          </button>
        ))}
      </div>
    </div>
  );
}

export default function HealthProfile() {
  const { healthProfile, setHealthProfile } = useAuth();
  const toast = useToast();
  const [form, setForm] = useState(() => parseSavedProfile(healthProfile));
  const [validationError, setValidationError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setForm(parseSavedProfile(healthProfile));
  }, [healthProfile]);

  function update(key, value) {
    setValidationError("");
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function onSubmit(e) {
    e.preventDefault();
    setValidationError("");

    if (form.age !== "") {
      const ageNum = Number(form.age);
      if (Number.isNaN(ageNum) || ageNum < 1 || ageNum > 120) {
        setValidationError("Please enter a valid age between 1 and 120.");
        return;
      }
    }

    let previousEyeDisease = null;
    let previousEyeTreatment = null;

    if (form.hasPreviousEyeDisease === "NO") {
      previousEyeDisease = "No";
    } else if (form.hasPreviousEyeDisease === "YES") {
      if (form.previousEyeDiseaseChoice === "Other") {
        previousEyeDisease = form.previousEyeDiseaseOther.trim() || "Other";
      } else {
        previousEyeDisease = form.previousEyeDiseaseChoice || "Unknown";
      }

      if (form.previousEyeTreatmentChoice === "Other") {
        previousEyeTreatment = form.previousEyeTreatmentOther.trim() || "Other";
      } else if (form.previousEyeTreatmentChoice) {
        previousEyeTreatment = form.previousEyeTreatmentChoice;
      }
    }

    setSaving(true);
    try {
      const payload = {
        age: form.age === "" ? null : Number(form.age),
        gender: form.gender || null,
        height: form.height === "" ? null : Number(form.height),
        weight: form.weight === "" ? null : Number(form.weight),
        diabetes: triToBool(form.diabetes),
        hypertension: triToBool(form.hypertension),
        highCholesterol: triToBool(form.highCholesterol),
        familyHistory: triToBool(form.familyHistory),
        previousEyeDisease,
        previousEyeTreatment,
        currentMedication: form.currentMedication.trim() || null,
        additionalInformation: form.additionalInformation.trim() || null,
      };
      const saved = await saveHealthProfile(payload);
      setHealthProfile(saved);
      toast.success("Health profile saved.");
    } catch (error) {
      const msg = getFriendlyError(error, "Unable to save your health profile.");
      setValidationError(msg);
      toast.error(msg);
    } finally {
      setSaving(false);
    }
  }

  async function onDelete() {
    try {
      await deleteHealthProfile();
      setHealthProfile(null);
      setForm(parseSavedProfile(null));
      toast.success("Health profile removed.");
    } catch (error) {
      toast.error(getFriendlyError(error, "Unable to delete the health profile."));
    }
  }

  return (
    <form className="stack" onSubmit={onSubmit}>
      <div>
        <p className="tiny">Patient clinical context</p>
        <h1 className="section-title" style={{ fontSize: 30 }}>Health profile</h1>
        <p className="muted">Select the options that best describe your health history to personalize AI-assisted clinical guidance.</p>
      </div>

      {!healthProfile ? (
        <div className="card">Your profile is empty. Select your details below to personalize clinical support.</div>
      ) : null}

      {validationError ? <div className="error-banner">{validationError}</div> : null}

      <article className="card hp-card">
        <h2 className="section-title">Basic information</h2>
        <div className="hp-grid">
          <div className="field">
            <label htmlFor="age">Age</label>
            <input
              id="age"
              type="number"
              min="1"
              max="120"
              placeholder="e.g. 54"
              value={form.age}
              onChange={(e) => update("age", e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="gender">Gender</label>
            <select
              id="gender"
              value={form.gender}
              onChange={(e) => update("gender", e.target.value)}
            >
              <option value="">Select</option>
              {GENDER_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>{opt}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="height">Height (cm) <span className="muted">(optional)</span></label>
            <input
              id="height"
              type="number"
              min="30"
              max="260"
              step="0.1"
              placeholder="e.g. 170"
              value={form.height}
              onChange={(e) => update("height", e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="weight">Weight (kg) <span className="muted">(optional)</span></label>
            <input
              id="weight"
              type="number"
              min="2"
              max="350"
              step="0.1"
              placeholder="e.g. 68"
              value={form.weight}
              onChange={(e) => update("weight", e.target.value)}
            />
          </div>
        </div>
      </article>

      <article className="card hp-card">
        <h2 className="section-title">Medical history</h2>
        <div className="tri-list">
          <TriStateControl
            id="diabetes"
            label="Diabetes"
            value={form.diabetes}
            onChange={(val) => update("diabetes", val)}
          />
          <TriStateControl
            id="hypertension"
            label="Hypertension"
            value={form.hypertension}
            onChange={(val) => update("hypertension", val)}
          />
          <TriStateControl
            id="highCholesterol"
            label="High cholesterol"
            value={form.highCholesterol}
            onChange={(val) => update("highCholesterol", val)}
          />
          <TriStateControl
            id="familyHistory"
            label="Family history of eye disease"
            value={form.familyHistory}
            onChange={(val) => update("familyHistory", val)}
          />
          <TriStateControl
            id="previousEyeDisease"
            label="Previous eye disease"
            value={form.hasPreviousEyeDisease}
            onChange={(val) => update("hasPreviousEyeDisease", val)}
          />
        </div>

        {form.hasPreviousEyeDisease === "YES" ? (
          <div className="hp-conditional">
            <div className="hp-grid">
              <div className="field">
                <label htmlFor="prevDisease">Previous eye disease</label>
                <select
                  id="prevDisease"
                  value={form.previousEyeDiseaseChoice}
                  onChange={(e) => update("previousEyeDiseaseChoice", e.target.value)}
                >
                  <option value="">Select condition</option>
                  {EYE_DISEASE_OPTIONS.map((opt) => (
                    <option key={opt} value={opt}>{opt}</option>
                  ))}
                </select>
              </div>

              <div className="field">
                <label htmlFor="prevTreatment">Previous eye treatment <span className="muted">(optional)</span></label>
                <select
                  id="prevTreatment"
                  value={form.previousEyeTreatmentChoice}
                  onChange={(e) => update("previousEyeTreatmentChoice", e.target.value)}
                >
                  <option value="">Select treatment</option>
                  {EYE_TREATMENT_OPTIONS.map((opt) => (
                    <option key={opt} value={opt}>{opt}</option>
                  ))}
                </select>
              </div>
            </div>

            {form.previousEyeDiseaseChoice === "Other" ? (
              <div className="field">
                <label htmlFor="prevDiseaseOther">Specify eye condition <span className="muted">(optional)</span></label>
                <input
                  id="prevDiseaseOther"
                  type="text"
                  maxLength={500}
                  placeholder="Enter condition name"
                  value={form.previousEyeDiseaseOther}
                  onChange={(e) => update("previousEyeDiseaseOther", e.target.value)}
                />
              </div>
            ) : null}

            {form.previousEyeTreatmentChoice === "Other" ? (
              <div className="field">
                <label htmlFor="prevTreatmentOther">Specify eye treatment <span className="muted">(optional)</span></label>
                <input
                  id="prevTreatmentOther"
                  type="text"
                  maxLength={500}
                  placeholder="Enter treatment details"
                  value={form.previousEyeTreatmentOther}
                  onChange={(e) => update("previousEyeTreatmentOther", e.target.value)}
                />
              </div>
            ) : null}
          </div>
        ) : null}
      </article>

      <article className="card hp-card">
        <h2 className="section-title">Optional information</h2>
        <div className="field">
          <label htmlFor="meds">Current eye medication <span className="muted">(optional)</span></label>
          <input
            id="meds"
            type="text"
            maxLength={500}
            placeholder="e.g. Latanoprost drops, none"
            value={form.currentMedication}
            onChange={(e) => update("currentMedication", e.target.value)}
          />
        </div>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="more">Additional medical information <span className="muted">(optional)</span></label>
          <textarea
            id="more"
            maxLength={1000}
            placeholder="Any relevant notes for your clinician"
            value={form.additionalInformation}
            onChange={(e) => update("additionalInformation", e.target.value)}
          />
        </div>
      </article>

      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        <button className="btn btn-primary" disabled={saving}>
          {saving ? "Saving..." : healthProfile ? "Update profile" : "Save profile"}
        </button>
        {healthProfile ? (
          <button type="button" className="btn btn-danger" onClick={onDelete} disabled={saving}>
            Delete profile
          </button>
        ) : null}
      </div>
    </form>
  );
}
