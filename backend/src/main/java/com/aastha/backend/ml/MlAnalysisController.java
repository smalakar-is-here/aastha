package com.aastha.backend.ml;

import com.aastha.backend.exception.ApiException;
import com.aastha.backend.ml.MlAnalysisService.AnalysisView;
import com.aastha.backend.ml.MlModels.Decision;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import java.security.Principal;
import java.util.List;

/** For the pages of verifiers and auditors. Donors and fundraisers never see these results. */
@RestController
@RequestMapping("/api/v1")
public class MlAnalysisController {

    private final MlAnalysisService service;

    public MlAnalysisController(MlAnalysisService service) {
        this.service = service;
    }

    @GetMapping("/campaigns/{campaignId}/analysis")
    @PreAuthorize("hasAnyRole('VERIFIER', 'AUDITOR')")
    public AnalysisView get(@PathVariable String campaignId) {
        return service.view(campaignId);
    }

    /** For a list of campaigns, at most 50 at once. Campaigns without an analysis are missing in the answer. */
    @GetMapping("/analyses")
    @PreAuthorize("hasAnyRole('VERIFIER', 'AUDITOR')")
    public List<AnalysisView> list(@RequestParam("campaignId") List<String> campaignIds) {
        if (campaignIds.size() > 50) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "At most 50 campaigns at once.");
        }
        return service.views(campaignIds);
    }

    /** Analyze (again), for example after a failure. */
    @PostMapping("/campaigns/{campaignId}/analysis")
    @ResponseStatus(HttpStatus.ACCEPTED)
    @PreAuthorize("hasRole('VERIFIER')")
    public AnalysisView start(@PathVariable String campaignId) {
        service.request(campaignId);
        return service.view(campaignId);
    }

    /** What the verifier found out. It changes nothing about the campaign itself: approving and rejecting stay separate. */
    @PutMapping("/campaigns/{campaignId}/analysis/decision")
    @PreAuthorize("hasRole('VERIFIER')")
    public AnalysisView decide(@PathVariable String campaignId, @Valid @RequestBody Decision decision, Principal verifier) {
        return service.decide(campaignId, decision, verifier.getName());
    }
}
