import { useEffect, useMemo, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import ProbabilityBars from "../components/charts/ProbabilityBars";
import ConfidenceRing from "../components/charts/ConfidenceRing";
import RetinalImage from "../components/media/RetinalImage";
import DigitalEyeTwin from "../components/twin/DigitalEyeTwin";
import TreatmentPlanSections from "../components/rag/TreatmentPlanSections";
import { getScan } from "../services/scanService";
import { getPredictionByScan } from "../services/predictionService";
import {
  generateTreatmentPlanForPrediction,
  getTreatmentPlanForPrediction,
} from "../services/recommendationService";
import { eyeLabel, formatDate, formatPercent } from "../utils/format";
import { getFriendlyError } from "../utils/errors";

export default function ScanResult() {
  const { scanId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const [scan, setScan] = useState(location.state?.scan || null);
  const [prediction, setPrediction] = useState(location.state?.prediction || null);
  const [error, setError] = useState("");
  const [mode, setMode] = useState("overlay");
  const [overlay, setOverlay] = useState(55);
  const [recommendation, setRecommendation] = useState(null);
  const [loadingSavedPlan, setLoadingSavedPlan] = useState(false);
  const [isGeneratingPlan, setIsGeneratingPlan] = useState(false);
  const [planError, setPlanError] = useState("");
  const previewUrl = location.state?.previewUrl;

  useEffect(() => {
    let mounted = true;
    setError("");
    setPlanError("");
    setRecommendation(null);
    (async () => {
      try {
        let currentPrediction = location.state?.prediction || null;
        const cached = sessionStorage.getItem(`eyetwin_prediction_${scanId}`);
        if (cached && !currentPrediction) {
          currentPrediction = JSON.parse(cached);
          if (mounted) setPrediction(currentPrediction);
        }
        const s = location.state?.scan || (await getScan(scanId));
        if (mounted) setScan(s);
        if (!currentPrediction?.rfmid || !currentPrediction?.predictionId || !currentPrediction?.gradCamUrl) {
          try {
            const p = await getPredictionByScan(scanId);
            if (mounted) {
              setPrediction((current) => ({
                ...current,
                ...p,
                rfmid: p?.rfmid || current?.rfmid,
                odir: p?.odir || current?.odir,
                gradCamUrl: p?.gradCamUrl || current?.gradCamUrl,
              }));
            }
          } catch (err) {
            if (!currentPrediction && mounted) {
              setError(getFriendlyError(err, "No prediction is available for this scan yet."));
            }
          }
        }
      } catch (err) {
        if (mounted) setError(getFriendlyError(err));
      }
    })();
    return () => {
      mounted = false;
    };
  }, [scanId]);

  useEffect(() => {
    if (!prediction?.predictionId) {
      setRecommendation(null);
      return;
    }

    let active = true;
    setLoadingSavedPlan(true);
    setPlanError("");
    getTreatmentPlanForPrediction(prediction.predictionId)
      .then((next) => {
        if (active) setRecommendation(next);
      })
      .catch((err) => {
        if (!active) return;
        setRecommendation(null);
        if (err?.response?.status && err.response.status !== 404) {
          setPlanError(
            getFriendlyError(err, "Unable to retrieve the saved treatment plan.")
          );
        }
      })
      .finally(() => {
        if (active) setLoadingSavedPlan(false);
      });

    return () => {
      active = false;
    };
  }, [prediction?.predictionId]);

  async function handleGeneratePlan() {
    if (!prediction?.predictionId || isGeneratingPlan) {
      return;
    }

    setIsGeneratingPlan(true);
    setPlanError("");

    try {
      const next = await generateTreatmentPlanForPrediction(prediction.predictionId);
      setRecommendation(next);
    } catch (err) {
      const message = getFriendlyError(
        err,
        "Unable to generate the personalized treatment plan right now."
      );
      setPlanError(message);
    } finally {
      setIsGeneratingPlan(false);
    }
  }

  const imageSrc = previewUrl || prediction?.previewUrl || scan?.imageUrl;
  const hasHeatmap = Boolean(prediction?.gradCamUrl);
  const missingHealthProfile = /health profile/i.test(planError);

  const compare = useMemo(() => {
    if (!hasHeatmap) return null;
    return (
      <div>
        <div className="eye-tabs">
          {["original", "heatmap", "overlay"].map((item) => (
            <button key={item} className={`eye-tab ${mode === item ? "active" : ""}`} onClick={() => setMode(item)}>
              {item}
            </button>
          ))}
        </div>
        <div className="compare">
          <RetinalImage src={imageSrc} className="gradcam-img" />
          <div className="overlay-box">
            <RetinalImage
              src={mode === "original" ? imageSrc : prediction.gradCamUrl}
              className="gradcam-img"
              alt="AI attention visualization"
              emptyLabel="Grad-CAM visualization unavailable."
            />
            {mode === "overlay" ? (
              <div style={{ position: "absolute", inset: 0, opacity: overlay / 100 }}>
                <RetinalImage src={prediction.gradCamUrl} className="gradcam-img" alt="" />
              </div>
            ) : null}
          </div>
        </div>
        {mode === "overlay" ? (
          <input className="range" type="range" min="0" max="100" value={overlay} onChange={(e) => setOverlay(Number(e.target.value))} aria-label="Heatmap overlay amount" />
        ) : null}
      </div>
    );
  }, [hasHeatmap, imageSrc, mode, overlay, prediction]);

  if (error && !prediction) {
    return <div className="error-banner">{error === "NO_PREDICTION" ? "No prediction is available for this scan yet." : error}</div>;
  }

  return (
    <div className="stack">
      <div className="hero">
        <div>
          <p className="tiny">Detailed result</p>
          <h1 className="section-title" style={{ fontSize: 30 }}>AI analysis complete</h1>
          <p className="muted">
            {eyeLabel(prediction?.eyeSide || scan?.eyeSide)} · {formatDate(scan?.scanDate)}
          </p>
        </div>
        <button className="btn btn-ghost" onClick={() => navigate(`/reports/${scanId}`)}>
          Open report
        </button>
      </div>

      <div className="grid-2">
        <article className="card">
          <h2 className="section-title">Retinal image</h2>
          <RetinalImage src={imageSrc} />
        </article>
        <article className="card" style={{ display: "grid", gridTemplateColumns: "1fr auto", gap: 16, alignItems: "center" }}>
          <div>
            <p className="tiny">AI prediction</p>
            <h2 className="section-title">{prediction?.disease || "Unavailable"}</h2>
            <p className="muted">Model confidence {prediction?.confidence != null ? formatPercent(prediction.confidence) : "—"}</p>
            <p className="tiny" style={{ marginTop: 10 }}>Not a confirmed medical diagnosis</p>
          </div>
          <ConfidenceRing value={prediction?.confidence || 0} />
        </article>
      </div>

      <div className="grid-2">
        <article className="card">
          <h2 className="section-title">RFMiD analysis</h2>
          <p className="muted" style={{ marginBottom: 12 }}>AI prediction scores</p>
          <ProbabilityBars data={prediction?.rfmid} />
        </article>
        <article className="card">
          <h2 className="section-title">ODIR analysis</h2>
          <p className="muted" style={{ marginBottom: 12 }}>AI prediction scores</p>
          <ProbabilityBars data={prediction?.odir} />
        </article>
      </div>

      <article className="card">
        <h2 className="section-title">AI attention visualization</h2>
        {hasHeatmap ? compare : <p className="muted">Grad-CAM is not available for this scan yet. When the AI service provides a heatmap, original, heatmap, and overlay views will appear here.</p>}
      </article>

      <div className="grid-2">
        <article className="card twin-card">
          <p className="tiny" style={{ color: "#20D9E8" }}>Digital Twin</p>
          <h2 className="section-title" style={{ color: "white" }}>Twin updated</h2>
          <DigitalEyeTwin compact />
        </article>
        <article className="card">
          <h2 className="section-title">Personalized treatment planning</h2>
          {prediction?.predictionId && !recommendation ? (
            <div style={{ marginBottom: 12 }}>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                <button
                  className="btn btn-primary"
                  onClick={handleGeneratePlan}
                  disabled={isGeneratingPlan || loadingSavedPlan || !prediction?.predictionId}
                >
                  {isGeneratingPlan
                    ? "Generating personalized clinical guidance..."
                    : planError
                    ? "Retry Generate Treatment Plan"
                    : "Generate Treatment Plan"}
                </button>
                {missingHealthProfile ? (
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => navigate("/profile")}
                  >
                    Complete Health Profile
                  </button>
                ) : null}
              </div>
              {planError ? (
                <div className="error-banner" style={{ marginTop: 12, marginBottom: 0 }}>
                  {planError}
                </div>
              ) : null}
            </div>
          ) : null}

          {loadingSavedPlan ? (
            <div className="skeleton" style={{ height: 120 }} />
          ) : recommendation ? (
            <TreatmentPlanSections
              recommendation={recommendation}
              fallbackDisease={prediction?.disease}
            />
          ) : (
            <p className="muted">
              Click &ldquo;Generate Treatment Plan&rdquo; to retrieve personalized clinical guidance based on your saved prediction and health profile.
            </p>
          )}
        </article>
      </div>
    </div>
  );
}
