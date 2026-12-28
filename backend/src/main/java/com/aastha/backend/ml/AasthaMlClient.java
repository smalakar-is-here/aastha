package com.aastha.backend.ml;

import com.aastha.backend.ml.MlModels.AnalysisResult;
import com.aastha.backend.ml.MlModels.CampaignInput;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

import java.net.http.HttpClient;
import java.time.Duration;
import java.util.Optional;

/** Calls the Aastha ML service. See integration/ML_INTEGRATION_GUIDE.md. */
@Component
public class AasthaMlClient {

    private static final Logger log = LoggerFactory.getLogger(AasthaMlClient.class);

    private final RestClient rest;

    public AasthaMlClient(
            @Value("${aastha.ml.base-url:http://localhost:8000}") String baseUrl,
            @Value("${aastha.ml.api-key:}") String apiKey,
            @Value("${aastha.ml.read-timeout-seconds:120}") long readTimeoutSeconds) {
        // HTTP/1.1: the default of the JDK client asks for an upgrade to HTTP/2, which uvicorn does not support
        HttpClient http = HttpClient.newBuilder()
                .version(HttpClient.Version.HTTP_1_1)
                .connectTimeout(Duration.ofSeconds(5))
                .build();
        JdkClientHttpRequestFactory factory = new JdkClientHttpRequestFactory(http);
        factory.setReadTimeout(Duration.ofSeconds(readTimeoutSeconds)); // reading scanned pages takes seconds per page
        RestClient.Builder builder = RestClient.builder().baseUrl(baseUrl).requestFactory(factory);
        if (!apiKey.isBlank()) {
            builder.defaultHeader("X-API-Key", apiKey);
        }
        this.rest = builder.build();
    }

    /** Analyzes a campaign of the platform and remembers it, so that later campaigns are compared with it. */
    public Optional<AnalysisResult> analyzeCampaign(CampaignInput campaign) {
        return post("/v1/analyze/campaign", campaign);
    }

    /** The same analysis for a post from elsewhere (e.g. Facebook). It is compared, but not remembered. */
    public Optional<AnalysisResult> analyzeExternalPost(CampaignInput post) {
        return post("/v1/analyze/external-post", post);
    }

    /** Makes the service forget a campaign, for example when its owner asks for erasure. False: not done, try again later. */
    public boolean eraseCampaign(String campaignId) {
        try {
            rest.delete().uri("/v1/cases/{id}", campaignId).retrieve().toBodilessEntity();
            return true;
        } catch (HttpClientErrorException.NotFound e) {
            return true; // it was not known
        } catch (RestClientException e) {
            log.warn("Erasing campaign {} in the ML service failed: {}", campaignId, e.getMessage());
            return false;
        }
    }

    /** Empty when the service cannot be reached or refuses the request: show "not analyzed" and let a person check. */
    private Optional<AnalysisResult> post(String path, CampaignInput body) {
        try {
            return Optional.ofNullable(rest.post().uri(path)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(body)
                    .retrieve()
                    .body(AnalysisResult.class));
        } catch (RestClientException e) {
            log.warn("ML analysis of campaign {} failed: {}", body.campaignId(), e.getMessage());
            return Optional.empty();
        }
    }
}
