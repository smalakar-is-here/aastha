package com.aastha.backend.controller;

import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.time.Instant;

@RestController
@RequestMapping("/api/v1")
public class HealthController {

    private final JdbcTemplate jdbcTemplate;

    public HealthController(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    @GetMapping("/health")
    public ResponseEntity<HealthResponse> checkHealth() {
        Integer result = jdbcTemplate.queryForObject("SELECT 1", Integer.class);
        String dbStatus = (result != null && result == 1) ? "CONNECTED" : "DEGRADED";

        return ResponseEntity.ok(new HealthResponse(
                "UP",
                "aastha-backend",
                dbStatus,
                Instant.now()
        ));
    }

    public record HealthResponse(
            String status,
            String service,
            String database,
            Instant timestamp
    ) {}
}