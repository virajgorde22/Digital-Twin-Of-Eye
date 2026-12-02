package com.DTwin.MDM.prediction;

import com.DTwin.MDM.digitaltwin.DigitalTwin;
import com.DTwin.MDM.digitaltwin.DigitalTwinRepository;
import com.DTwin.MDM.scan.EyeScan;
import com.DTwin.MDM.scan.EyeScanRepository;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.StringUtils;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Base64;

@Service
public class PredictionService {

    private final PredictionRepository predictionRepository;
    private final EyeScanRepository eyeScanRepository;
    private final DigitalTwinRepository digitalTwinRepository;
    private final AiServiceClient aiServiceClient;

    @Value("${ai.service.url}")
    private String aiServiceUrl;

    public PredictionService(
            PredictionRepository predictionRepository,
            EyeScanRepository eyeScanRepository,
            DigitalTwinRepository digitalTwinRepository,
            AiServiceClient aiServiceClient) {

        this.predictionRepository = predictionRepository;
        this.eyeScanRepository = eyeScanRepository;
        this.digitalTwinRepository = digitalTwinRepository;
        this.aiServiceClient = aiServiceClient;
    }


    // =========================================================
    // ANALYZE SCAN
    // =========================================================

    @Transactional
    public PredictionResultResponse analyzeScan(
            Long scanId,
            MultipartFile image) {
        return analyzeScan(scanId, image, null);
    }

    @Transactional
    public PredictionResultResponse analyzeScan(
            Long scanId,
            MultipartFile image,
            String authenticatedEmail) {

        // -----------------------------------------------------
        // 1. Find Eye Scan
        // -----------------------------------------------------

        EyeScan scan =
                eyeScanRepository.findById(scanId)
                        .orElseThrow(() ->
                                new ResponseStatusException(
                                        HttpStatus.NOT_FOUND,
                                        "Eye scan not found"
                                )
                        );

        verifyScanAccess(scan, authenticatedEmail);


        // -----------------------------------------------------
        // 2. Send image to FastAPI
        // -----------------------------------------------------

        AiPredictionResponse aiResponse =
                aiServiceClient.predict(image);


        if (aiResponse == null) {

            throw new RuntimeException(
                    "No response received from AI service"
            );
        }


        // -----------------------------------------------------
        // 3. Validate ODIR prediction
        // -----------------------------------------------------

        if (aiResponse.getOdirTopPrediction() == null) {

            throw new RuntimeException(
                    "ODIR top prediction not received"
            );
        }


        // -----------------------------------------------------
        // 4. Select primary prediction
        // -----------------------------------------------------

        AiPredictionResponse.TopPrediction
                primaryPrediction =
                aiResponse.getOdirTopPrediction();


        // -----------------------------------------------------
        // 5. Find existing prediction
        // -----------------------------------------------------

        Prediction prediction =
                predictionRepository
                        .findByScanId(scanId)
                        .orElse(null);


        // -----------------------------------------------------
        // 6. Create OR Update Prediction
        // -----------------------------------------------------

        if (prediction == null) {

            // First analysis of this scan
            prediction =
                    Prediction.builder()
                            .scan(scan)
                            .build();
        }


        // Update values
        prediction.setDisease(
                primaryPrediction.getDisease()
        );

        prediction.setConfidence(
                primaryPrediction.getConfidence()
        );

        // Currently not returned by FastAPI
        prediction.setSeverity(null);

        // Save real Grad-CAM visualization if provided by FastAPI
        String resolvedGradCamUrl = resolveAndSaveGradCamUrl(scanId, aiResponse);
        prediction.setGradCamUrl(resolvedGradCamUrl);


        // Save
        Prediction savedPrediction =
                predictionRepository.save(prediction);


        // -----------------------------------------------------
        // 7. Update Digital Twin
        // -----------------------------------------------------

        DigitalTwin digitalTwin =
                scan.getDigitalTwin();


        digitalTwin.setCurrentDisease(
                primaryPrediction.getDisease()
        );

        digitalTwin.setCurrentConfidence(
                primaryPrediction.getConfidence()
        );

        digitalTwin.setCurrentSeverity(null);

        digitalTwin.setLastScanDate(
                scan.getScanDate()
        );


        digitalTwinRepository.save(digitalTwin);


        // -----------------------------------------------------
        // 8. Return COMPLETE AI RESPONSE
        // -----------------------------------------------------

        return PredictionResultResponse.builder()

                // Scan information
                .scanId(scan.getId())

                .eyeSide(
                        scan.getEyeSide().name()
                )

                .filename(
                        aiResponse.getFilename()
                )

                // Complete RFMiD results
                .rfmid(
                        aiResponse.getRfmid()
                )

                // Complete ODIR results
                .odir(
                        aiResponse.getOdir()
                )

                // Top predictions
                .rfmidTopPrediction(
                        aiResponse.getRfmidTopPrediction()
                )

                .odirTopPrediction(
                        aiResponse.getOdirTopPrediction()
                )

                // Database prediction
                .predictionId(
                        savedPrediction.getId()
                )

                .disease(
                        savedPrediction.getDisease()
                )

                .severity(
                        savedPrediction.getSeverity()
                )

                .confidence(
                        savedPrediction.getConfidence()
                )

                .gradCamUrl(
                        savedPrediction.getGradCamUrl()
                )

                .build();
    }


    // =========================================================
    // GET STORED PREDICTION
    // =========================================================

    @Transactional(readOnly = true)
    public PredictionResultResponse getPrediction(
            Long scanId) {
        return getPrediction(scanId, null);
    }

    @Transactional(readOnly = true)
    public PredictionResultResponse getPrediction(
            Long scanId,
            String authenticatedEmail) {

        Prediction prediction =
                predictionRepository
                        .findByScanId(scanId)
                        .orElseThrow(() ->
                                new ResponseStatusException(
                                        HttpStatus.NOT_FOUND,
                                        "Prediction not found"
                                )
                        );

        EyeScan scan =
                prediction.getScan();

        verifyScanAccess(scan, authenticatedEmail);

        return PredictionResultResponse.builder()

                .scanId(scan.getId())

                .eyeSide(
                        scan.getEyeSide().name()
                )

                .predictionId(
                        prediction.getId()
                )

                .disease(
                        prediction.getDisease()
                )

                .severity(
                        prediction.getSeverity()
                )

                .confidence(
                        prediction.getConfidence()
                )

                .gradCamUrl(
                        prediction.getGradCamUrl()
                )

                .build();
    }

    private String resolveAndSaveGradCamUrl(Long scanId, AiPredictionResponse aiResponse) {
        if (aiResponse == null) {
            return null;
        }
        if (StringUtils.hasText(aiResponse.getGradCamImage())) {
            try {
                byte[] imageBytes = Base64.getDecoder().decode(aiResponse.getGradCamImage().trim());
                if (imageBytes.length > 0) {
                    Path gradCamDir = Paths.get("uploads", "gradcam");
                    Files.createDirectories(gradCamDir);
                    String filename = "gradcam_scan_" + scanId + "_" + System.currentTimeMillis() + ".png";
                    Files.write(gradCamDir.resolve(filename), imageBytes);
                    return "/uploads/gradcam/" + filename;
                }
            } catch (Exception ignored) {
                // Keep prediction intact even if Grad-CAM saving fails
            }
        }
        if (StringUtils.hasText(aiResponse.getGradCamUrl())) {
            String url = aiResponse.getGradCamUrl().trim();
            if (url.startsWith("/") && StringUtils.hasText(aiServiceUrl)) {
                String base = aiServiceUrl.trim().replaceAll("/+$", "");
                return base + url;
            }
            return url;
        }
        return null;
    }

    private void verifyScanAccess(EyeScan scan, String authenticatedEmail) {
        if (authenticatedEmail == null) {
            return;
        }
        String ownerEmail = scan.getDigitalTwin().getUser().getEmail();
        if (!ownerEmail.equalsIgnoreCase(authenticatedEmail)) {
            throw new ResponseStatusException(
                    HttpStatus.FORBIDDEN,
                    "You cannot access another patient's scan prediction"
            );
        }
    }
}