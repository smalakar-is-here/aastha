package com.aastha.backend.ml;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import jakarta.persistence.Version;

import java.time.Instant;

/** The analysis of one campaign and what the verifier found out. A table of its own: the campaign entity needs no change. */
@Entity
@Table(name = "ml_analyses")
public class MlAnalysis {

    /** WAITING: not sent yet. RUNNING: the ML service has it. ERASING: the ML service must still forget it. */
    public enum State { WAITING, RUNNING, DONE, FAILED, ERASING }

    @Id
    @Column(name = "campaign_id")
    String campaignId;

    /** Counts the changes. If somebody changed the row in the meantime, the older change is refused. */
    @Version
    @Column(name = "version", nullable = false)
    Long version;

    @Enumerated(EnumType.STRING)
    @Column(name = "state", nullable = false, columnDefinition = "varchar(16)")
    State state;

    @Column(name = "job_id")
    String jobId;

    @Column(name = "attempts", nullable = false)
    int attempts;

    @Column(name = "next_try", nullable = false)
    Instant nextTry;

    @Column(name = "changed_at", nullable = false)
    Instant changedAt;

    /** For the verifier, only when FAILED. */
    @Column(name = "error")
    String error;

    /** The answer of the ML service as JSON. */
    @Column(name = "result", columnDefinition = "text")
    String result;

    /** genuine, faulty or unsure; null: not decided. */
    @Column(name = "outcome")
    String outcome;

    /** Codes of signals that were not true, separated by commas. */
    @Column(name = "wrong_signals", columnDefinition = "text")
    String wrongSignals;

    @Column(name = "decided_by")
    String decidedBy;

    @Column(name = "decided_at")
    Instant decidedAt;

    /** False: the ML service has not received the decision yet. */
    @Column(name = "decision_sent", nullable = false)
    boolean decisionSent;

    protected MlAnalysis() {
    }
}
