package com.aastha.backend.ml;

import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;

/** The background work of MlAnalysisService and the roles of MlAnalysisController. Harmless if another class enables them, too. */
@Configuration
@EnableScheduling
@EnableMethodSecurity
class MlConfig {
}
