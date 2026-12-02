package com.DTwin.MDM.rag;

import com.DTwin.MDM.health.HealthProfile;
import com.DTwin.MDM.health.HealthProfileRepository;
import com.DTwin.MDM.prediction.Prediction;
import com.DTwin.MDM.prediction.PredictionRepository;
import com.DTwin.MDM.scan.EyeScan;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.dao.DataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.util.StringUtils;
import org.springframework.web.server.ResponseStatusException;

import java.util.Collections;
import java.util.List;
import java.util.Optional;

@Service
public class RagService {

    private final RagClient ragClient;
    private final PredictionRepository predictionRepository;
    private final HealthProfileRepository healthProfileRepository;
    private final RagRecommendationRepository recommendationRepository;
    private final ObjectMapper objectMapper;
    private final TransactionTemplate readTransactionTemplate;
    private final TransactionTemplate writeTransactionTemplate;

    public RagService(
            RagClient ragClient,
            PredictionRepository predictionRepository,
            HealthProfileRepository healthProfileRepository,
            RagRecommendationRepository recommendationRepository,
            ObjectMapper objectMapper) {
        this(
                ragClient,
                predictionRepository,
                healthProfileRepository,
                recommendationRepository,
                objectMapper,
                null
        );
    }

    @Autowired
    public RagService(
            RagClient ragClient,
            PredictionRepository predictionRepository,
            HealthProfileRepository healthProfileRepository,
            RagRecommendationRepository recommendationRepository,
            ObjectMapper objectMapper,
            PlatformTransactionManager transactionManager) {

        this.ragClient = ragClient;
        this.predictionRepository = predictionRepository;
        this.healthProfileRepository = healthProfileRepository;
        this.recommendationRepository = recommendationRepository;
        this.objectMapper = objectMapper;

        if (transactionManager != null) {
            this.readTransactionTemplate = new TransactionTemplate(transactionManager);
            this.readTransactionTemplate.setReadOnly(true);
            this.writeTransactionTemplate = new TransactionTemplate(transactionManager);
            this.writeTransactionTemplate.setPropagationBehavior(TransactionDefinition.PROPAGATION_REQUIRED);
        } else {
            this.readTransactionTemplate = null;
            this.writeTransactionTemplate = null;
        }
    }

    public RagHealthResponse getRagHealth() {
        return ragClient.checkHealth();
    }

    public RagResponse generateRecommendation(
            Long predictionId,
            String authenticatedEmail) {

        validatePredictionId(predictionId);

        PreparedGeneration prepared = readInTransaction(() -> prepareGeneration(predictionId, authenticatedEmail));
        if (prepared.existingResponse() != null) {
            return prepared.existingResponse();
        }

        RagResponse response = ragClient.generateRecommendation(prepared.ragRequest());
        RagResponse normalized = normalizeResponse(response, prepared.disease());

        return writeInTransaction(() -> saveRecommendation(predictionId, normalized));
    }

    @Transactional(readOnly = true)
    public RagResponse getRecommendation(
            Long predictionId,
            String authenticatedEmail) {

        validatePredictionId(predictionId);

        Prediction prediction = predictionRepository.findById(predictionId)
                .orElseThrow(() -> new ResponseStatusException(
                        HttpStatus.NOT_FOUND, "Prediction not found"));

        verifyPredictionAccess(prediction, authenticatedEmail);

        RagRecommendation saved = recommendationRepository
                .findByPredictionId(predictionId)
                .orElseThrow(() -> new ResponseStatusException(
                        HttpStatus.NOT_FOUND,
                        "Recommendation not found"));

        return mapSavedRecommendation(prediction, saved);
    }

    private PreparedGeneration prepareGeneration(Long predictionId, String authenticatedEmail) {
        Prediction prediction = predictionRepository.findById(predictionId)
                .orElseThrow(() -> new ResponseStatusException(
                        HttpStatus.NOT_FOUND, "Prediction not found"));

        verifyPredictionAccess(prediction, authenticatedEmail);

        Optional<RagRecommendation> existing = recommendationRepository.findByPredictionId(predictionId);
        if (existing.isPresent()) {
            return new PreparedGeneration(
                    mapSavedRecommendation(prediction, existing.get()),
                    null,
                    prediction.getDisease()
            );
        }

        EyeScan scan = prediction.getScan();
        if (scan == null || scan.getEyeSide() == null) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST,
                    "Prediction is missing associated retinal scan eye side information"
            );
        }

        if (!StringUtils.hasText(prediction.getDisease())) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST,
                    "Prediction is missing detected disease information"
            );
        }

        Long userId = scan.getDigitalTwin().getUser().getId();

        HealthProfile profile = healthProfileRepository
                .findByUserId(userId)
                .orElseThrow(() -> new ResponseStatusException(
                        HttpStatus.NOT_FOUND,
                        "Health profile not found. Please complete your Health Profile before generating a treatment plan."));

        RagRequest request = RagRequest.builder()
                .predictionId(prediction.getId())
                .disease(limitLength(prediction.getDisease().trim(), 200))
                .confidence(prediction.getConfidence())
                .eyeSide(limitLength(scan.getEyeSide().name(), 20))
                .age(sanitizeAge(profile.getAge()))
                .gender(limitLength(safeString(profile.getGender()), 40))
                .diabetes(profile.getDiabetes())
                .hypertension(profile.getHypertension())
                .highCholesterol(profile.getHighCholesterol())
                .familyHistory(profile.getFamilyHistory())
                .previousEyeDisease(limitLength(safeString(profile.getPreviousEyeDisease()), 500))
                .previousEyeTreatment(limitLength(safeString(profile.getPreviousEyeTreatment()), 500))
                .currentMedication(limitLength(safeString(profile.getCurrentMedication()), 500))
                .additionalInformation(limitLength(safeString(profile.getAdditionalInformation()), 1000))
                .build();

        return new PreparedGeneration(null, request, prediction.getDisease());
    }

    private RagResponse saveRecommendation(Long predictionId, RagResponse response) {
        try {
            Optional<RagRecommendation> existing = recommendationRepository.findByPredictionId(predictionId);
            Prediction prediction = predictionRepository.findById(predictionId)
                    .orElseThrow(() -> new ResponseStatusException(
                            HttpStatus.NOT_FOUND, "Prediction not found"));

            if (existing.isPresent()) {
                return mapSavedRecommendation(prediction, existing.get());
            }

            RagRecommendation recommendation = new RagRecommendation();
            recommendation.setPrediction(prediction);
            recommendation.setDiseaseExplanation(response.getDiseaseExplanation());
            recommendation.setTreatmentPlan(toJson(response.getTreatmentPlan()));
            recommendation.setLifestyle(toJson(response.getLifestyle()));
            recommendation.setFollowUp(response.getFollowUp());
            recommendation.setWarningSigns(toJson(response.getWarningSigns()));
            recommendation.setSources(toJson(response.getSources()));
            recommendation.setDisclaimer(response.getDisclaimer());

            recommendationRepository.save(recommendation);
            return response;
        } catch (DataAccessException ex) {
            throw new ResponseStatusException(
                    HttpStatus.INTERNAL_SERVER_ERROR,
                    "Failed to save generated treatment plan. Please retry.",
                    ex
            );
        }
    }

    private RagResponse mapSavedRecommendation(Prediction prediction, RagRecommendation saved) {
        return RagResponse.builder()
                .disease(prediction.getDisease())
                .diseaseExplanation(saved.getDiseaseExplanation())
                .treatmentPlan(fromJson(saved.getTreatmentPlan()))
                .lifestyle(fromJson(saved.getLifestyle()))
                .followUp(saved.getFollowUp())
                .warningSigns(fromJson(saved.getWarningSigns()))
                .sources(fromJson(saved.getSources()))
                .disclaimer(saved.getDisclaimer())
                .build();
    }

    private RagResponse normalizeResponse(RagResponse response, String fallbackDisease) {
        return RagResponse.builder()
                .disease(StringUtils.hasText(response.getDisease()) ? response.getDisease() : fallbackDisease)
                .diseaseExplanation(response.getDiseaseExplanation())
                .treatmentPlan(response.getTreatmentPlan() == null ? Collections.emptyList() : response.getTreatmentPlan())
                .lifestyle(response.getLifestyle() == null ? Collections.emptyList() : response.getLifestyle())
                .followUp(response.getFollowUp())
                .warningSigns(response.getWarningSigns() == null ? Collections.emptyList() : response.getWarningSigns())
                .sources(response.getSources() == null ? Collections.emptyList() : response.getSources())
                .disclaimer(response.getDisclaimer())
                .build();
    }

    private void validatePredictionId(Long predictionId) {
        if (predictionId == null || predictionId <= 0) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST,
                    "Invalid prediction ID"
            );
        }
    }

    private void verifyPredictionAccess(
            Prediction prediction,
            String authenticatedEmail) {

        if (prediction.getScan() == null
                || prediction.getScan().getDigitalTwin() == null
                || prediction.getScan().getDigitalTwin().getUser() == null) {
            throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND,
                    "Prediction ownership record not found");
        }

        String ownerEmail = prediction.getScan()
                .getDigitalTwin()
                .getUser()
                .getEmail();

        if (!ownerEmail.equalsIgnoreCase(authenticatedEmail)) {
            throw new ResponseStatusException(
                    HttpStatus.FORBIDDEN,
                    "You cannot access another patient's prediction");
        }
    }

    private Integer sanitizeAge(Integer age) {
        if (age == null) {
            return null;
        }
        if (age < 0 || age > 130) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST,
                    "Health profile age must be between 0 and 130");
        }
        return age;
    }

    private String safeString(Object value) {
        if (value == null) {
            return null;
        }
        String text = value.toString().trim();
        return text.isEmpty() ? null : text;
    }

    private String limitLength(String value, int maxLength) {
        if (value == null || value.length() <= maxLength) {
            return value;
        }
        return value.substring(0, maxLength);
    }

    private String toJson(List<String> values) {
        try {
            return objectMapper.writeValueAsString(
                    values == null ? Collections.emptyList() : values);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException(
                    "Could not serialize RAG response", e);
        }
    }

    private List<String> fromJson(String json) {
        try {
            if (json == null || json.isBlank()) {
                return Collections.emptyList();
            }

            return objectMapper.readValue(
                    json,
                    new TypeReference<List<String>>() {});
        } catch (JsonProcessingException e) {
            throw new IllegalStateException(
                    "Could not deserialize saved RAG response", e);
        }
    }

    private <T> T readInTransaction(java.util.function.Supplier<T> action) {
        if (readTransactionTemplate != null) {
            return readTransactionTemplate.execute(status -> action.get());
        }
        return action.get();
    }

    private <T> T writeInTransaction(java.util.function.Supplier<T> action) {
        if (writeTransactionTemplate != null) {
            return writeTransactionTemplate.execute(status -> action.get());
        }
        return action.get();
    }

    private record PreparedGeneration(
            RagResponse existingResponse,
            RagRequest ragRequest,
            String disease) {
    }
}
