package com.DTwin.MDM.prediction;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import lombok.*;

import java.util.Map;

@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@JsonIgnoreProperties(ignoreUnknown = true)
public class AiPredictionResponse {

    private String filename;

    private Map<String, Double> rfmid;

    private Map<String, Double> odir;

    private TopPrediction rfmidTopPrediction;

    private TopPrediction odirTopPrediction;

    private String gradCamUrl;

    private String gradCamImage;

    @Getter
    @Setter
    @NoArgsConstructor
    @AllArgsConstructor
    public static class TopPrediction {

        private String disease;

        private Double confidence;
    }
}
