import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import RetinalImage from "../components/media/RetinalImage";
import ProbabilityBars from "../components/charts/ProbabilityBars";
import ConfidenceRing from "../components/charts/ConfidenceRing";
import TreatmentPlanSections from "../components/rag/TreatmentPlanSections";
import { getScan, getScans } from "../services/scanService";
import { getPredictionByScan } from "../services/predictionService";
import { getTreatmentPlanForPrediction } from "../services/recommendationService";
import { eyeLabel, formatDate, formatPercent, parseDate } from "../utils/format";
import { getFriendlyError } from "../utils/errors";

export default function ReportDetail() {
  const { scanId } = useParams();
  const { user, healthProfile, digitalTwin } = useAuth();
  const [scan, setScan] = useState(null);
  const [prediction, setPrediction] = useState(null);
  const [recommendation, setRecommendation] = useState(null);
  const [progression, setProgression] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    setError("");
    setScan(null);
    setPrediction(null);
    setRecommendation(null);
    setProgression([]);

    (async () => {
      try {
        const s = await getScan(scanId);
        let p = null;
        try {
          p = await getPredictionByScan(scanId);
        } catch {
          p = null;
        }
        const cachedRaw = sessionStorage.getItem(`eyetwin_prediction_${scanId}`);
        if (cachedRaw) {
          try {
            const cached = JSON.parse(cachedRaw);
            p = {
              ...cached,
              ...p,
              rfmid: p?.rfmid || cached?.rfmid,
              odir: p?.odir || cached?.odir,
              gradCamUrl: p?.gradCamUrl || cached?.gradCamUrl,
            };
          } catch {
            // Ignore malformed sessionStorage entry
          }
        }
        if (!mounted) return;
        setScan(s);
        setPrediction(p);

        const [savedPlan, allScans] = await Promise.all([
          p?.predictionId
            ? getTreatmentPlanForPrediction(p.predictionId).catch(() => null)
            : Promise.resolve(null),
          getScans().catch(() => []),
        ]);

        if (!mounted) return;
        setRecommendation(savedPlan);

        const sortedScans = [...(Array.isArray(allScans) ? allScans : [])].sort((a, b) => {
          const da = parseDate(a.scanDate)?.getTime() || 0;
          const db = parseDate(b.scanDate)?.getTime() || 0;
          if (da !== db) return da - db;
          return (a.id || 0) - (b.id || 0);
        });

        const historyEntries = await Promise.all(
          sortedScans.map(async (item) => {
            if (String(item.id) === String(scanId) && p) {
              return { scan: item, prediction: p };
            }
            try {
              const itemPred = await getPredictionByScan(item.id);
              return { scan: item, prediction: itemPred };
            } catch {
              return { scan: item, prediction: null };
            }
          })
        );

        if (mounted) {
          setProgression(historyEntries);
        }
      } catch (err) {
        if (mounted) {
          setError(getFriendlyError(err, "Unable to load this retinal report."));
        }
      } finally {
        if (mounted) {
          setLoading(false);
        }
      }
    })();

    return () => {
      mounted = false;
    };
  }, [scanId, healthProfile, digitalTwin]);

  if (loading) {
    return (
      <div className="report stack">
        <div className="skeleton" style={{ height: 90 }} />
        <div className="skeleton" style={{ height: 220 }} />
        <div className="skeleton" style={{ height: 220 }} />
      </div>
    );
  }

  if (error && !scan) {
    return <div className="error-banner">{error}</div>;
  }

  const gradCamSrc = prediction?.gradCamUrl || "";

  return (
    <div className="report stack">
      <div className="hero report-hero">
        <div>
          <p className="tiny">EyeTwin clinical report</p>
          <h1 className="section-title" style={{ fontSize: 30 }}>Digital retinal report</h1>
          <p className="muted">
            {eyeLabel(scan?.eyeSide || prediction?.eyeSide)} · {formatDate(scan?.scanDate)}
          </p>
        </div>
        <button className="btn btn-primary no-print" onClick={() => window.print()}>
          Download report
        </button>
      </div>

      <div className="report-meta-grid">
        <article className="card report-card">
          <p className="tiny">Patient</p>
          <h2 className="section-title">Patient information</h2>
          <p className="report-primary-value">{user?.name || "Patient"}</p>
          <p className="muted">{user?.email || "—"}</p>
          <p className="muted">Age {healthProfile?.age ?? "—"} · {healthProfile?.gender || "Not specified"}</p>
        </article>

        <article className="card report-card">
          <p className="tiny">Imaging session</p>
          <h2 className="section-title">Scan information</h2>
          <p className="report-primary-value">{eyeLabel(scan?.eyeSide || prediction?.eyeSide)}</p>
          <p className="muted">Scan #{scan?.id || scanId}</p>
          <p className="muted">{formatDate(scan?.scanDate)}</p>
        </article>
      </div>

      <article className="card report-card">
        <h2 className="section-title">Retinal image</h2>
        <div className="report-media-box">
          <RetinalImage
            src={scan?.imageUrl}
            className="gradcam-img"
            alt={`${eyeLabel(scan?.eyeSide)} retinal fundus image`}
            emptyLabel="Retinal image unavailable for this scan."
          />
        </div>
      </article>

      <article className="card report-card report-prediction-banner">
        <div>
          <p className="tiny">RETFound screening output</p>
          <h2 className="section-title">AI prediction</h2>
          <p className="report-disease-badge">
            {prediction?.disease || "Unavailable"}
          </p>
          {prediction?.severity ? (
            <p className="muted" style={{ marginTop: 6 }}>
              Severity: {prediction.severity}
            </p>
          ) : null}
          <p className="tiny" style={{ marginTop: 10 }}>
            AI prediction score — not a confirmed diagnosis
          </p>
        </div>
        <ConfidenceRing value={prediction?.confidence || 0} />
      </article>

      <div className="grid-2">
        <article className="card report-card">
          <h2 className="section-title">RFMiD analysis</h2>
          <ProbabilityBars data={prediction?.rfmid} animate={false} />
        </article>
        <article className="card report-card">
          <h2 className="section-title">ODIR analysis</h2>
          <ProbabilityBars data={prediction?.odir} animate={false} />
        </article>
      </div>

      <article className="card report-card">
        <h2 className="section-title">Confidence</h2>
        <p className="metric">{prediction?.confidence != null ? formatPercent(prediction.confidence) : "—"}</p>
      </article>

      <article className="card report-card">
        <h2 className="section-title">Grad-CAM</h2>
        {gradCamSrc ? (
          <div className="gradcam-panel">
            <div className="report-media-box">
              <RetinalImage
                src={gradCamSrc}
                className="gradcam-img"
                alt={`Grad-CAM attention map for ${eyeLabel(scan?.eyeSide)} scan`}
                emptyLabel="Grad-CAM visualization could not be loaded for this scan."
              />
            </div>
            <p className="muted" style={{ marginTop: 10 }}>
              Model attention heatmap highlighting retinal regions that contributed to the{" "}
              <strong>{prediction?.disease || "screening"}</strong> prediction for this scan.
            </p>
          </div>
        ) : (
          <div className="media-empty-card">
            <p className="muted">
              Grad-CAM visualization is unavailable for this scan.
            </p>
          </div>
        )}
      </article>

      <article className="card report-card">
        <h2 className="section-title">Disease progression</h2>
        {progression.length === 0 ? (
          <p className="muted">No saved retinal scans are recorded in your Digital Twin history yet.</p>
        ) : (
          <>
            <div className="progression-timeline">
              {progression.map(({ scan: itemScan, prediction: itemPred }) => {
                const isSelected = String(itemScan.id) === String(scanId);
                return (
                  <div
                    key={itemScan.id}
                    className={`progression-item ${isSelected ? "selected" : ""}`}
                  >
                    <div className="progression-dot" />
                    <div className="progression-body">
                      <div className="progression-header">
                        <strong>{formatDate(itemScan.scanDate)}</strong>
                        <div className="progression-tags">
                          <span className="progression-tag">{eyeLabel(itemScan.eyeSide)}</span>
                          {isSelected ? (
                            <span className="progression-tag current">Selected scan</span>
                          ) : null}
                        </div>
                      </div>
                      <p className="progression-disease">
                        {itemPred?.disease || "Prediction pending"}
                        {itemPred?.confidence != null
                          ? ` · ${formatPercent(itemPred.confidence)} confidence`
                          : ""}
                        {itemPred?.severity ? ` · Severity: ${itemPred.severity}` : ""}
                      </p>
                    </div>
                  </div>
                );
              })}
            </div>
            {progression.length === 1 ? (
              <p className="muted" style={{ marginTop: 12 }}>
                Only one scan is currently recorded. More scans are required to establish disease progression over time.
              </p>
            ) : (
              <p className="muted" style={{ marginTop: 12 }}>
                Chronological summary of saved Digital Twin retinal predictions across {progression.length} scans. Clinical progression must be interpreted by an ophthalmologist.
              </p>
            )}
          </>
        )}
      </article>

      <article className="card report-card">
        <h2 className="section-title">AI-assisted clinical recommendation</h2>
        {recommendation ? (
          <TreatmentPlanSections
            recommendation={recommendation}
            fallbackDisease={prediction?.disease}
          />
        ) : (
          <p className="muted">A personalized treatment plan has not been generated for this scan yet.</p>
        )}
      </article>

      <p className="disclaimer">
        Medical disclaimer: EyeTwin provides AI-assisted screening and clinical decision support. It is not a substitute for professional medical advice, diagnosis, or treatment. Final decisions must be made by a qualified ophthalmologist.
      </p>
    </div>
  );
}
