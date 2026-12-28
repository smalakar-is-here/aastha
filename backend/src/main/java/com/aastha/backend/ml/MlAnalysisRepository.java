package com.aastha.backend.ml;

import com.aastha.backend.ml.MlAnalysis.State;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.List;

interface MlAnalysisRepository extends JpaRepository<MlAnalysis, String> {

    /** One statement, so two requests at the same time cannot disturb each other. An old result and decision belong to the old evidence. */
    @Transactional
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query(nativeQuery = true, value = """
            INSERT INTO ml_analyses (campaign_id, version, state, attempts, next_try, changed_at, decision_sent)
            VALUES (:id, 0, 'WAITING', 0, :now, :now, true)
            ON CONFLICT (campaign_id) DO UPDATE SET version = ml_analyses.version + 1, state = 'WAITING', job_id = NULL, attempts = 0,
                next_try = :now, changed_at = :now, error = NULL, result = NULL, outcome = NULL, wrong_signals = NULL,
                decided_by = NULL, decided_at = NULL, decision_sent = true""")
    void startAgain(String id, Instant now);

    @Transactional
    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query(nativeQuery = true, value = """
            INSERT INTO ml_analyses (campaign_id, version, state, attempts, next_try, changed_at, decision_sent)
            VALUES (:id, 0, 'ERASING', 0, :now, :now, true)
            ON CONFLICT (campaign_id) DO UPDATE SET version = ml_analyses.version + 1, state = 'ERASING', job_id = NULL, attempts = 0,
                next_try = :now, changed_at = :now, error = NULL, result = NULL, outcome = NULL, wrong_signals = NULL,
                decided_by = NULL, decided_at = NULL, decision_sent = true""")
    void startErasing(String id, Instant now);

    List<MlAnalysis> findTop20ByStateAndNextTryLessThanEqualOrderByNextTry(State state, Instant now);

    List<MlAnalysis> findTop50ByStateAndNextTryLessThanEqualOrderByNextTry(State state, Instant now);

    List<MlAnalysis> findTop50ByStateAndDecisionSentFalseAndNextTryLessThanEqualOrderByNextTry(State state, Instant now);
}
