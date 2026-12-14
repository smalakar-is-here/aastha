package com.aastha.gateway.service;

import com.aastha.gateway.dto.MonceTriDtos.DocumentInput;
import com.aastha.gateway.dto.MonceTriDtos.MonceTriRequest;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.web.reactive.function.client.ExchangeFilterFunction;
import reactor.core.publisher.Mono;

/**
 * Bangladesh-specific PII redaction interceptor ensuring that National ID (NID) numbers
 * (10-digit Smart Card, 13-digit legacy, and 17-digit birth-year-prefixed formats) and
 * Bangladesh mobile / MFS (bKash, Nagad, Rocket, Upay) numbers ({@code +8801[3-9]xxxxxxxx}
 * and local {@code 01[3-9]xxxxxxxx} variants, including Bengali Unicode numerals) are
 * redacted before structured logging or cryptographic hashing.
 */
@Service
public class PiiRedactionInterceptor {

    private static final Logger log = LoggerFactory.getLogger(PiiRedactionInterceptor.class);

    public static final String REDACTED_BD_MOBILE = "[REDACTED_BD_MOBILE]";
    public static final String REDACTED_BD_NID = "[REDACTED_BD_NID]";

    private static final String SHA256_ALGORITHM = "SHA-256";
    private static final HexFormat HEX = HexFormat.of();

    /**
     * Matches Bangladesh mobile / bKash / Nagad / Rocket numbers:
     * <ul>
     *   <li>International: {@code +8801[3-9]xxxxxxxx} or {@code 8801[3-9]xxxxxxxx} (with optional space/hyphen)</li>
     *   <li>Local 11-digit: {@code 01[3-9]xxxxxxxx} (with optional hyphen after prefix)</li>
     * </ul>
     * Evaluated on ASCII-normalized digits so Bengali numerals ({@code ০-৯}) are also caught.
     */
    private static final Pattern BD_MOBILE_PATTERN = Pattern.compile(
            "(?<![0-9A-Za-z])(?:\\+?880[\\s-]?1[3-9]\\d{2}[\\s-]?\\d{6}|01[3-9]\\d{2}[\\s-]?\\d{6})(?![0-9A-Za-z])"
    );

    /**
     * Matches Bangladesh NID numbers in 17-digit (modern), 13-digit (legacy), and
     * 10-digit (Smart Card) formats, ordered longest-first to avoid partial matches.
     * Negative lookaround excludes alphanumeric identifiers and 0x-prefixed hex hashes.
     */
    private static final Pattern BD_NID_PATTERN = Pattern.compile(
            "(?<![0-9A-Za-z_])(?:\\d{17}|\\d{13}|\\d{10})(?![0-9A-Za-z_])"
    );

    /**
     * Structured outcome of a PII redaction pass (contains counts only, never raw PII).
     */
    public record RedactionResult(
            String redactedText,
            int mobileNumbersRedacted,
            int nidNumbersRedacted,
            boolean piiDetected
    ) {
    }

    /**
     * Redacts Bangladesh mobile/bKash numbers and 10/13/17-digit NIDs from free text.
     * Returns {@code null} if {@code input} is {@code null}.
     */
    public String redactText(String input) {
        if (input == null || input.isEmpty()) {
            return input;
        }
        return redactWithReport(input).redactedText();
    }

    /**
     * Redacts Bangladesh PII from {@code input} and returns a redaction telemetry report.
     * Supports both ASCII digits ({@code 0-9}) and Bengali Unicode digits ({@code ০-৯}).
     */
    public RedactionResult redactWithReport(String input) {
        if (input == null || input.isEmpty()) {
            return new RedactionResult(input, 0, 0, false);
        }

        String normalizedDigits = normalizeBengaliDigits(input);

        // Pass 1: Redact +8801[3-9]xxxxxxxx / 01[3-9]xxxxxxxx mobile & bKash numbers first
        // so 11-digit or 13-digit country-prefixed numbers are classified as mobile rather than NID.
        MatchPass mobilePass = replaceAllWithCount(normalizedDigits, BD_MOBILE_PATTERN, REDACTED_BD_MOBILE);

        // Pass 2: Redact 17-digit, 13-digit, and 10-digit Bangladesh NID numbers.
        MatchPass nidPass = replaceAllWithCount(mobilePass.output(), BD_NID_PATTERN, REDACTED_BD_NID);

        boolean detected = mobilePass.count() > 0 || nidPass.count() > 0;
        if (detected) {
            log.debug("PII_REDACTED mobileCount={} nidCount={}", mobilePass.count(), nidPass.count());
        }
        return new RedactionResult(nidPass.output(), mobilePass.count(), nidPass.count(), detected);
    }

    /**
     * Redacts all Bangladesh PII from {@code rawPayload} before computing a {@code 0x}-prefixed
     * SHA-256 digest, preventing raw NIDs or bKash numbers from entering audit or on-chain hashes.
     */
    public String computeRedactedSha256Hex(String rawPayload) {
        String sanitized = rawPayload != null ? redactText(rawPayload) : "";
        try {
            MessageDigest digest = MessageDigest.getInstance(SHA256_ALGORITHM);
            byte[] hash = digest.digest(sanitized.getBytes(StandardCharsets.UTF_8));
            return "0x" + HEX.formatHex(hash);
        } catch (GeneralSecurityException ex) {
            throw new IllegalStateException("SHA-256 algorithm unavailable", ex);
        }
    }

    /**
     * Returns a sanitized copy of {@link MonceTriRequest} with Bangladesh NIDs and mobile/bKash
     * numbers redacted across campaign narrative text, payment number, and attached document texts.
     */
    public MonceTriRequest sanitizeForLoggingAndHashing(MonceTriRequest request) {
        if (request == null) {
            return null;
        }
        List<DocumentInput> sanitizedDocs = null;
        if (request.documents() != null) {
            sanitizedDocs = new ArrayList<>(request.documents().size());
            for (DocumentInput doc : request.documents()) {
                if (doc == null) {
                    continue;
                }
                sanitizedDocs.add(new DocumentInput(
                        doc.docId(),
                        doc.docType(),
                        redactText(doc.text()),
                        doc.imageB64()
                ));
            }
        }

        String sanitizedPayment = request.paymentNumber() != null
                ? redactText(request.paymentNumber())
                : null;

        return new MonceTriRequest(
                request.campaignId(),
                request.category(),
                request.source(),
                redactText(request.text()),
                sanitizedPayment,
                request.conformalAlpha(),
                sanitizedDocs,
                request.images(),
                request.modalitySignals()
        );
    }

    /**
     * Recursively redacts string values inside structured metadata or evidence maps
     * prior to structured logging or serialization.
     */
    @SuppressWarnings("unchecked")
    public Map<String, Object> sanitizeMap(Map<String, Object> input) {
        if (input == null || input.isEmpty()) {
            return input;
        }
        Map<String, Object> sanitized = new LinkedHashMap<>(input.size());
        for (Map.Entry<String, Object> entry : input.entrySet()) {
            sanitized.put(entry.getKey(), sanitizeValue(entry.getValue()));
        }
        return sanitized;
    }

    /**
     * Returns a reactive {@link ExchangeFilterFunction} that logs outbound WebClient
     * request URIs only after passing through Bangladesh PII redaction.
     */
    public ExchangeFilterFunction webClientLoggingFilter() {
        return ExchangeFilterFunction.ofRequestProcessor(clientRequest -> {
            String safeUri = redactText(clientRequest.url().toString());
            log.debug("OUTBOUND_REQUEST method={} uri={}", clientRequest.method(), safeUri);
            return Mono.just(clientRequest);
        });
    }

    private Object sanitizeValue(Object value) {
        if (value instanceof String str) {
            return redactText(str);
        }
        if (value instanceof Map<?, ?> map) {
            Map<String, Object> nested = new LinkedHashMap<>(map.size());
            for (Map.Entry<?, ?> entry : map.entrySet()) {
                nested.put(String.valueOf(entry.getKey()), sanitizeValue(entry.getValue()));
            }
            return nested;
        }
        if (value instanceof List<?> list) {
            List<Object> nestedList = new ArrayList<>(list.size());
            for (Object item : list) {
                nestedList.add(sanitizeValue(item));
            }
            return nestedList;
        }
        return value;
    }

    private static MatchPass replaceAllWithCount(String input, Pattern pattern, String replacement) {
        Matcher matcher = pattern.matcher(input);
        StringBuilder sb = new StringBuilder(input.length());
        int count = 0;
        while (matcher.find()) {
            count++;
            matcher.appendReplacement(sb, Matcher.quoteReplacement(replacement));
        }
        matcher.appendTail(sb);
        return new MatchPass(sb.toString(), count);
    }

    /**
     * Converts Bengali Unicode digits ({@code \u09E6-\u09EF}) to ASCII {@code 0-9}
     * while leaving all Bengali letters and punctuation intact.
     */
    private static String normalizeBengaliDigits(String text) {
        StringBuilder sb = null;
        for (int i = 0; i < text.length(); i++) {
            char ch = text.charAt(i);
            if (ch >= '\u09E6' && ch <= '\u09EF') {
                if (sb == null) {
                    sb = new StringBuilder(text.length());
                    sb.append(text, 0, i);
                }
                sb.append((char) ('0' + (ch - '\u09E6')));
            } else if (sb != null) {
                sb.append(ch);
            }
        }
        return sb != null ? sb.toString() : text;
    }

    private record MatchPass(String output, int count) {
    }
}
