package com.DTwin.MDM.rag;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.*;
import org.springframework.http.converter.HttpMessageConversionException;
import org.springframework.stereotype.Component;
import org.springframework.util.StringUtils;
import org.springframework.web.client.HttpStatusCodeException;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

import java.net.SocketTimeoutException;
import java.util.List;

@Component
public class RagClient {

    private static final Logger log = LoggerFactory.getLogger(RagClient.class);

    private final RestTemplate restTemplate;
    private final ObjectMapper objectMapper;

    @Value("${rag.service.url}")
    private String ragServiceUrl;

    public RagClient(RestTemplate restTemplate, ObjectMapper objectMapper) {
        this.restTemplate = restTemplate;
        this.objectMapper = objectMapper;
    }

    public RagHealthResponse checkHealth() {
        RagHealthResponse health = getJson("/health", RagHealthResponse.class, "health check");

        boolean statusOk = "ok".equalsIgnoreCase(health.getStatus());
        Integer chunks = health.getIndexedChunks();
        boolean hasChunks = chunks != null && chunks > 0;

        if (!statusOk || !hasChunks) {
            String message = !statusOk
                    ? "RAG service reported unhealthy status: " + health.getStatus()
                    : "RAG knowledge base is not indexed yet (indexed_chunks=" + (chunks == null ? 0 : chunks) + ").";
            return RagHealthResponse.builder()
                    .status(health.getStatus())
                    .indexedChunks(chunks == null ? 0 : chunks)
                    .ready(false)
                    .message(message)
                    .build();
        }

        return RagHealthResponse.builder()
                .status(health.getStatus())
                .indexedChunks(chunks)
                .ready(true)
                .message("RAG service is healthy and knowledge base is ready.")
                .build();
    }

    public RagResponse generateRecommendation(RagRequest request) {
        if (request == null || request.getPredictionId() == null || request.getPredictionId() <= 0
                || !StringUtils.hasText(request.getDisease()) || !StringUtils.hasText(request.getEyeSide())) {
            log.warn("Treatment-plan request validation failed: invalid predictionId, disease, or eyeSide");
            throw new RagServiceException(
                    HttpStatus.BAD_REQUEST,
                    "Invalid treatment-plan request: predictionId, disease, and eyeSide are required."
            );
        }
        log.info("Treatment-plan request validated for predictionId={} eyeSide={}",
                request.getPredictionId(), request.getEyeSide());

        RagResponse body = postJson("/rag/generate", request, RagResponse.class, "treatment-plan generation");

        if (!StringUtils.hasText(body.getDiseaseExplanation()) || !StringUtils.hasText(body.getFollowUp())) {
            log.warn("RAG response parsing validation failed: incomplete treatment-plan fields");
            throw new RagServiceException(
                    HttpStatus.BAD_GATEWAY,
                    "RAG service returned an incomplete treatment-plan response."
            );
        }

        log.info("RAG treatment-plan response parsed successfully (treatmentPlanItems={}, lifestyleItems={}, warningSignItems={}, sources={})",
                body.getTreatmentPlan() == null ? 0 : body.getTreatmentPlan().size(),
                body.getLifestyle() == null ? 0 : body.getLifestyle().size(),
                body.getWarningSigns() == null ? 0 : body.getWarningSigns().size(),
                body.getSources() == null ? 0 : body.getSources().size());

        return body;
    }

    public <T> T getJson(String path, Class<T> responseType, String operationLabel) {
        return exchangeJson(path, HttpMethod.GET, null, responseType, operationLabel);
    }

    public <T> T postJson(String path, Object payload, Class<T> responseType, String operationLabel) {
        return exchangeJson(path, HttpMethod.POST, payload, responseType, operationLabel);
    }

    private <T> T exchangeJson(
            String path,
            HttpMethod method,
            Object payload,
            Class<T> responseType,
            String operationLabel) {
        String url = buildUrl(path);
        log.info("Calling RAG endpoint: {} {} ({})", method.name(), url, operationLabel);
        try {
            HttpHeaders headers = new HttpHeaders();
            headers.setAccept(List.of(MediaType.APPLICATION_JSON));
            if (payload != null) {
                headers.setContentType(MediaType.APPLICATION_JSON);
            }

            HttpEntity<Object> entity = new HttpEntity<>(payload, headers);
            ResponseEntity<T> response = restTemplate.exchange(url, method, entity, responseType);
            log.info("RAG endpoint {} {} responded with HTTP {}", method.name(), url, response.getStatusCode().value());

            T body = response.getBody();
            if (body == null) {
                log.warn("RAG endpoint {} {} returned an empty response body", method.name(), url);
                throw new RagServiceException(
                        HttpStatus.BAD_GATEWAY,
                        "RAG service returned an empty response for " + operationLabel + "."
                );
            }
            return body;
        } catch (RagServiceException ex) {
            throw ex;
        } catch (ResourceAccessException ex) {
            if (isTimeout(ex)) {
                log.warn("RAG service timeout during {}", operationLabel);
                throw new RagServiceException(
                        HttpStatus.GATEWAY_TIMEOUT,
                        "RAG service timed out during " + operationLabel + ". Please try again.",
                        ex
                );
            }
            log.warn("RAG service unavailable during {}", operationLabel);
            throw new RagServiceException(
                    HttpStatus.SERVICE_UNAVAILABLE,
                    "RAG service is unavailable. Please ensure the RAG service is running on port 8001.",
                    ex
            );
        } catch (HttpStatusCodeException ex) {
            HttpStatus mappedStatus = mapUpstreamStatus(ex.getStatusCode().value());
            String detail = extractDetailMessage(ex.getResponseBodyAsString());
            String message = StringUtils.hasText(detail)
                    ? "RAG service error during " + operationLabel + ": " + detail
                    : "RAG service failed during " + operationLabel + " (HTTP " + ex.getStatusCode().value() + ").";
            log.warn("RAG service returned HTTP {} during {}", ex.getStatusCode().value(), operationLabel);
            throw new RagServiceException(mappedStatus, message, ex);
        } catch (HttpMessageConversionException ex) {
            log.warn("RAG service returned unexpected JSON during {}", operationLabel);
            throw new RagServiceException(
                    HttpStatus.BAD_GATEWAY,
                    "RAG service returned an unexpected response format during " + operationLabel + ".",
                    ex
            );
        } catch (RestClientException ex) {
            log.warn("RAG communication error during {}", operationLabel);
            throw new RagServiceException(
                    HttpStatus.BAD_GATEWAY,
                    "Failed to communicate with RAG service during " + operationLabel + ".",
                    ex
            );
        }
    }

    private String buildUrl(String path) {
        String base = ragServiceUrl == null ? "" : ragServiceUrl.trim();
        if (base.endsWith("/")) {
            base = base.substring(0, base.length() - 1);
        }
        return base + path;
    }

    private boolean isTimeout(Throwable throwable) {
        Throwable current = throwable;
        while (current != null) {
            if (current instanceof SocketTimeoutException) {
                return true;
            }
            current = current.getCause();
        }
        String msg = throwable.getMessage();
        return msg != null && msg.toLowerCase().contains("timed out");
    }

    private HttpStatus mapUpstreamStatus(int statusCode) {
        if (statusCode == 400 || statusCode == 422) {
            return HttpStatus.BAD_REQUEST;
        }
        if (statusCode == 503) {
            return HttpStatus.SERVICE_UNAVAILABLE;
        }
        if (statusCode == 504) {
            return HttpStatus.GATEWAY_TIMEOUT;
        }
        return HttpStatus.BAD_GATEWAY;
    }

    private String extractDetailMessage(String responseBody) {
        if (!StringUtils.hasText(responseBody)) {
            return null;
        }
        try {
            JsonNode root = objectMapper.readTree(responseBody);
            if (root.has("detail")) {
                JsonNode detail = root.get("detail");
                if (detail.isTextual()) {
                    return detail.asText();
                }
                if (detail.isArray() && !detail.isEmpty()) {
                    JsonNode first = detail.get(0);
                    if (first.has("msg") && first.get("msg").isTextual()) {
                        return first.get("msg").asText();
                    }
                }
            }
            if (root.has("message") && root.get("message").isTextual()) {
                return root.get("message").asText();
            }
        } catch (Exception ignored) {
            // Non-JSON upstream error body; fall back to generic status message
        }
        return null;
    }
}
