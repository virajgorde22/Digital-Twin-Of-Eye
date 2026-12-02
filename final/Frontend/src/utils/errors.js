export function getFriendlyError(error, fallback = "Something went wrong. Please try again.") {
  if (!error) return fallback;

  if (!error.response) {
    if (error.code === "ECONNABORTED") {
      return "The request timed out. Please try again.";
    }
    return "Unable to connect to the server.";
  }

  const status = error.response.status;
  const data = error.response.data;
  const message =
    typeof data === "string"
      ? data
      : data?.message || data?.detail || data?.error || "";

  if (status === 401) {
    return "Your session has expired. Please sign in again.";
  }
  if (status === 403) {
    return message && message !== "Forbidden"
      ? message
      : "You do not have permission to complete this action.";
  }
  if (status === 404) {
    if (message && message !== "Not Found") {
      return message;
    }
    return "The requested record could not be found.";
  }
  if (status === 400) {
    if (/image/i.test(message)) return "This image could not be used. Please upload a JPG or PNG retinal fundus image.";
    return message || "Please check the information you entered and try again.";
  }
  if (status === 502 || status === 503 || status === 504) {
    return message || fallback;
  }
  if (status >= 500) {
    if (/AI service|FastAPI|predict/i.test(message)) {
      return "AI analysis service is temporarily unavailable.";
    }
    if (/Health profile not found/i.test(message)) {
      return "NO_PROFILE";
    }
    if (/Digital Twin not found/i.test(message)) {
      return "NO_TWIN";
    }
    if (/Prediction not found/i.test(message)) {
      return "NO_PREDICTION";
    }
    return message && message !== "Internal Server Error" ? message : fallback;
  }

  return message || fallback;
}
