package com.aastha.backend.ml;

import com.aastha.backend.ml.MlModels.CampaignInput;

import java.util.Optional;

/**
 * The only class the campaign part of the backend has to write: it turns a stored campaign into the request of the ML service.
 * Example in integration/ML_INTEGRATION_GUIDE.md. Called in the background, with no transaction open.
 */
public interface CampaignEvidence {

    /** Text, names, amount and the uploaded files. Empty: there is no such campaign. */
    Optional<CampaignInput> load(String campaignId);
}
