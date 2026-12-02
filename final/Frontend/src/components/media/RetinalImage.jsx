import { useEffect, useState } from "react";
import { fetchAuthenticatedImage } from "../../utils/image";
import { getToken } from "../../services/api";

export default function RetinalImage({
  src,
  alt = "Retinal fundus image",
  className = "scan-thumb",
  fallback,
  emptyLabel = "Retinal image unavailable",
}) {
  const [url, setUrl] = useState(fallback || "");
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    if (!src) {
      setUrl(fallback || "");
      return;
    }
    if (src.startsWith("blob:") || src.startsWith("data:")) {
      setUrl(src);
      return;
    }
    fetchAuthenticatedImage(src, getToken()).then((resolved) => {
      if (!cancelled) {
        setUrl(resolved || fallback || "");
      }
    });
    return () => {
      cancelled = true;
    };
  }, [src, fallback]);

  if (!url || failed) {
    return (
      <div className={`${className} media-empty`} role="status">
        {emptyLabel}
      </div>
    );
  }

  return (
    <img
      className={className}
      src={url}
      alt={alt}
      onError={() => setFailed(true)}
    />
  );
}
