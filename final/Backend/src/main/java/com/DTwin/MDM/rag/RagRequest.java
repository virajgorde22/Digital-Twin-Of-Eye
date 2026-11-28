package com.DTwin.MDM.rag;

import lombok.*;

@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class RagRequest {

    private Long predictionId;
    private String disease;
    private Double confidence;
    private String eyeSide;

    private Integer age;
    private String gender;
    private Boolean diabetes;
    private Boolean hypertension;
    private Boolean highCholesterol;
    private Boolean familyHistory;
    private String previousEyeDisease;
    private String previousEyeTreatment;
    private String currentMedication;
    private String additionalInformation;
}