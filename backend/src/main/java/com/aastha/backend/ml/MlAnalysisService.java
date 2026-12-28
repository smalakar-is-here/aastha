package com.aastha.backend.ml;

import com.aastha.backend.exception.ApiException;
import com.aastha.backend.ml.MlAnalysis.State;
import com.aastha.backend.ml.MlModels.AnalysisResult;
import com.aastha.backend.ml.MlModels.CampaignInput;
import com.aastha.backend.ml.MlModels.Decision;
import com.aastha.backend.ml.MlModels.Job;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.dao.ConcurrencyFailureException;
import org.springframework.http.HttpStatus;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.json.JsonMapper;

import java.time.Duration;
import java.time.Instant;
import java.util.Collection;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.TimeUnit;
import java.util.function.Function;
import java.util.stream.Collectors;

/**
 * Has campaigns analyzed in the background. The campaign part of the backend calls request() when a campaign was submitted or changed,
 * and erase() when it was deleted. Everything else happens in work(): nobody waits, and what fails because the ML service or this
 * backend was down is done later.
 */
@Service
public class MlAnalysisService {

    private static final Logger log = LoggerFactory.getLogger(MlAnalysisService.class);
    private static final int MAX_LOAD_ATTEMPTS = 5;

    private final MlAnalysisRepository analyses;
    private final AasthaMlClient client;
    private final ObjectProvider<CampaignEvidence> evidence;
    private final JsonMapper json;

    public MlAnalysisService(MlAnalysisRepository analyses, AasthaMlClient client, ObjectProvider<CampaignEvidence> evidence, JsonMapper json) {
        this.analyses = analyses;
        this.client = client;
        this.evidence = evidence;
        this.json = json;
    }

    // ---------- for the campaign part of the backend ----------

    /** Analyze this campaign, or analyze it again after a change. Inside a transaction it starts only when that one is committed. */
    public void request(String campaignId) {
        analyses.startAgain(campaignId, Instant.now());
    }

    /** The campaign was deleted: its result is removed now, and the ML service forgets it as soon as it can be reached. */
    public void erase(String campaignId) {
        analyses.startErasing(campaignId, Instant.now());
    }

    // ---------- for the verifier ----------

    /** state NONE: never requested. */
    public AnalysisView view(String campaignId) {
        return views(List.of(campaignId)).stream().findFirst()
                .orElse(new AnalysisView(campaignId, "NONE", null, null, null, null));
    }

    /** Only those that were requested. */
    public List<AnalysisView> views(Collection<String> campaignIds) {
        return analyses.findAllById(campaignIds).stream().filter(a -> a.state != State.ERASING).map(this::view).toList();
    }

    @Transactional
    public AnalysisView decide(String campaignId, Decision decision, String verifier) {
        MlAnalysis a = analyses.findById(campaignId).filter(x -> x.state == State.DONE)
                .orElseThrow(() -> new ApiException(HttpStatus.CONFLICT, "This campaign has no finished analysis."));
        a.outcome = decision.outcome();
        a.wrongSignals = decision.wrongSignals() == null ? "" : String.join(",", decision.wrongSignals());
        a.decidedBy = verifier;
        a.decidedAt = Instant.now();
        a.decisionSent = false;
        a.attempts = 0;
        a.nextTry = a.decidedAt;
        return view(analyses.saveAndFlush(a));
    }

    // ---------- background ----------

    @Scheduled(initialDelayString = "${aastha.ml.poll-seconds:5}", fixedDelayString = "${aastha.ml.poll-seconds:5}", timeUnit = TimeUnit.SECONDS)
    public void work() {
        Instant now = Instant.now();
        analyses.findTop20ByStateAndNextTryLessThanEqualOrderByNextTry(State.WAITING, now).forEach(a -> attempt(a, this::send));
        collect(analyses.findTop50ByStateAndNextTryLessThanEqualOrderByNextTry(State.RUNNING, now));
        analyses.findTop50ByStateAndDecisionSentFalseAndNextTryLessThanEqualOrderByNextTry(State.DONE, now)
                .forEach(a -> attempt(a, this::sendDecision));
        analyses.findTop50ByStateAndNextTryLessThanEqualOrderByNextTry(State.ERASING, now).forEach(a -> attempt(a, this::eraseNow));
    }

    /** One campaign with a problem must not stop the others. */
    private void attempt(MlAnalysis a, java.util.function.Consumer<MlAnalysis> step) {
        try {
            step.accept(a);
        } catch (ConcurrencyFailureException e) {
            log.debug("Analysis of campaign {} was changed in the meantime", a.campaignId); // the newer version is handled next time
        } catch (RuntimeException e) {
            log.error("Analysis of campaign {}: unexpected error", a.campaignId, e);
        }
    }

    private void send(MlAnalysis a) {
        CampaignEvidence source = evidence.getIfAvailable();
        if (source == null) {
            log.warn("No class implements CampaignEvidence, so no campaign can be analyzed. See integration/ML_INTEGRATION_GUIDE.md");
            later(a);
            return;
        }
        Optional<CampaignInput> input;
        try {
            input = source.load(a.campaignId);
        } catch (RuntimeException e) {
            log.warn("Campaign {} could not be loaded for its analysis", a.campaignId, e);
            if (a.attempts + 1 >= MAX_LOAD_ATTEMPTS) {
                failed(a, "The campaign or its files could not be loaded.");
            } else {
                later(a);
            }
            return;
        }
        if (input.isEmpty()) {
            failed(a, "The campaign was not found.");
            return;
        }
        try {
            Optional<Job> job = client.submitJob(input.get());
            if (job.isEmpty()) {
                later(a);
                return;
            }
            a.jobId = job.get().jobId();
            a.attempts = 0;
            change(a, State.RUNNING);
        } catch (AasthaMlClient.RefusedException e) {
            failed(a, e.getMessage());
        }
    }

    private void collect(List<MlAnalysis> running) {
        if (running.isEmpty()) {
            return;
        }
        Optional<List<Job>> answer = client.getJobs(running.stream().map(a -> a.jobId).toList());
        if (answer.isEmpty()) {
            return; // not reachable: ask again next time
        }
        Map<String, Job> jobs = answer.get().stream().collect(Collectors.toMap(Job::jobId, Function.identity()));
        for (MlAnalysis a : running) {
            attempt(a, x -> take(x, jobs.get(x.jobId)));
        }
    }

    private void take(MlAnalysis a, Job job) {
        String state = job == null ? "unknown" : job.state();
        switch (state) {
            case "done" -> {
                a.result = json.writeValueAsString(job.result());
                change(a, State.DONE);
            }
            case "failed" -> failed(a, "The ML service could not analyze this campaign.");
            case "queued", "running" -> {
                a.nextTry = Instant.now(); // to the end of the line, so that every running one gets its turn
                analyses.save(a);
            }
            default -> { // unknown (a service without database was restarted) or replaced: send it again
                a.jobId = null;
                change(a, State.WAITING);
            }
        }
    }

    private void sendDecision(MlAnalysis a) {
        if (client.sendDecision(a.campaignId, new Decision(a.outcome, list(a.wrongSignals)))) {
            a.decisionSent = true;
            analyses.save(a);
        } else {
            later(a);
        }
    }

    private void eraseNow(MlAnalysis a) {
        if (client.eraseCampaign(a.campaignId)) {
            analyses.delete(a);
        } else {
            later(a);
        }
    }

    /** Again after 10, 20, 40 ... seconds, at most 10 minutes. */
    private void later(MlAnalysis a) {
        a.nextTry = Instant.now().plus(Duration.ofSeconds(Math.min(600, 10L << Math.min(a.attempts, 6))));
        a.attempts++;
        analyses.save(a);
    }

    private void failed(MlAnalysis a, String error) {
        a.error = error;
        change(a, State.FAILED);
    }

    private void change(MlAnalysis a, State state) {
        a.state = state;
        a.changedAt = a.nextTry = Instant.now();
        analyses.save(a);
    }

    // ---------- answer ----------

    /** result is the answer of the ML service, unchanged. */
    public record AnalysisView(String campaignId, String state, Instant changedAt, String error, AnalysisResult result, DecisionView decision) {
    }

    public record DecisionView(String outcome, List<String> wrongSignals, String decidedBy, Instant decidedAt) {
    }

    private AnalysisView view(MlAnalysis a) {
        return new AnalysisView(a.campaignId, a.state.name(), a.changedAt, a.error,
                a.result == null ? null : json.readValue(a.result, AnalysisResult.class),
                a.outcome == null ? null : new DecisionView(a.outcome, list(a.wrongSignals), a.decidedBy, a.decidedAt));
    }

    private static List<String> list(String codes) {
        return codes == null || codes.isEmpty() ? List.of() : List.of(codes.split(","));
    }
}
