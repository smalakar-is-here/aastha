import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models/triage_models.dart';

/// Supported mobile app locales for Bangladesh donors and campaigners.
enum AasthaLocale {
  bnBD('bn-BD', 'bn-BD,bn;q=0.9,en;q=0.8'),
  enUS('en-US', 'en-US,en;q=0.9,bn;q=0.7');

  const AasthaLocale(this.localeTag, this.acceptLanguage);

  /// Compact locale identifier sent in `X-Aastha-Locale`.
  final String localeTag;

  /// RFC 9110 `Accept-Language` header value.
  final String acceptLanguage;

  bool get isBangla => this == AasthaLocale.bnBD;
}

/// Typed exception thrown by [AasthaApiClient] on network, timeout, or HTTP errors.
class AasthaApiException implements Exception {
  const AasthaApiException({
    required this.message,
    this.statusCode,
    this.errorCode,
    this.requestId,
    this.responseBody,
  });

  final String message;
  final int? statusCode;
  final String? errorCode;
  final String? requestId;
  final String? responseBody;

  @override
  String toString() {
    final codePart = statusCode != null ? ' (HTTP $statusCode)' : '';
    final errPart = errorCode != null ? ' [$errorCode]' : '';
    return 'AasthaApiException$codePart$errPart: $message';
  }
}

/// HTTP client for the Project AASTHA v0.2.0 Spring Boot mobile gateway.
///
/// Communicates with:
/// - `POST /api/v2/campaigns/{id}/verify` (MONCE-Tri campaign verification)
/// - `POST /api/v2/prescriptions/verify` (CW-ALG v3 prescription OCR verification)
class AasthaApiClient {
  AasthaApiClient({
    required String baseUrl,
    http.Client? httpClient,
    this.defaultLocale = AasthaLocale.bnBD,
    this.requestTimeout = const Duration(seconds: 30),
    this.authTokenProvider,
  })  : _baseUrl = _stripTrailingSlash(baseUrl),
        _httpClient = httpClient ?? http.Client(),
        _ownsClient = httpClient == null;

  static const String sdkUserAgent = 'aastha-flutter-sdk/0.2.0';

  final String _baseUrl;
  final http.Client _httpClient;
  final bool _ownsClient;
  final AasthaLocale defaultLocale;
  final Duration requestTimeout;
  final Future<String?> Function()? authTokenProvider;

  /// Runs MONCE-Tri campaign verification via `POST /api/v2/campaigns/{id}/verify`.
  ///
  /// The [payload] typically includes campaign text, category, document records,
  /// and optional pre-hashed payment identifiers (never log raw bKash/Nagad numbers).
  Future<MonceTriResult> verifyCampaign({
    required String campaignId,
    required Map<String, dynamic> payload,
    AasthaLocale? locale,
    String? requestId,
    String? correlationId,
  }) async {
    final trimmedId = campaignId.trim();
    if (trimmedId.isEmpty) {
      throw const AasthaApiException(
        message: 'campaignId must not be empty.',
        errorCode: 'INVALID_CAMPAIGN_ID',
      );
    }

    final encodedId = Uri.encodeComponent(trimmedId);
    final uri = Uri.parse('$_baseUrl/api/v2/campaigns/$encodedId/verify');
    final body = <String, dynamic>{
      'campaign_id': trimmedId,
      ...payload,
    };

    final jsonMap = await _postJson(
      uri: uri,
      body: body,
      locale: locale ?? defaultLocale,
      requestId: requestId,
      correlationId: correlationId,
    );

    return MonceTriResult.fromJson(jsonMap);
  }

  /// Verifies a handwritten prescription via `POST /api/v2/prescriptions/verify`
  /// using the CW-ALG v3 OCR and adaptive lexicon pipeline.
  ///
  /// Provide either [imageBase64] (camera capture / gallery upload) or [rawText].
  Future<CwAlgRxResult> verifyPrescription({
    required String docId,
    String? imageBase64,
    String? rawText,
    String mode = 'auto',
    String? campaignId,
    AasthaLocale? locale,
    String? requestId,
    String? correlationId,
  }) async {
    final trimmedDocId = docId.trim();
    if (trimmedDocId.isEmpty) {
      throw const AasthaApiException(
        message: 'docId must not be empty.',
        errorCode: 'INVALID_DOC_ID',
      );
    }
    if ((imageBase64 == null || imageBase64.trim().isEmpty) &&
        (rawText == null || rawText.trim().isEmpty)) {
      throw const AasthaApiException(
        message: 'Either imageBase64 or rawText must be provided.',
        errorCode: 'MISSING_RX_INPUT',
      );
    }

    final uri = Uri.parse('$_baseUrl/api/v2/prescriptions/verify');
    final body = <String, dynamic>{
      'doc_id': trimmedDocId,
      'mode': mode,
      if (campaignId != null && campaignId.trim().isNotEmpty)
        'campaign_id': campaignId.trim(),
      if (imageBase64 != null && imageBase64.trim().isNotEmpty)
        'image_b64': imageBase64.trim(),
      if (rawText != null && rawText.trim().isNotEmpty) 'text': rawText.trim(),
    };

    final jsonMap = await _postJson(
      uri: uri,
      body: body,
      locale: locale ?? defaultLocale,
      requestId: requestId,
      correlationId: correlationId,
    );

    return CwAlgRxResult.fromJson(jsonMap);
  }

  Future<Map<String, dynamic>> _postJson({
    required Uri uri,
    required Map<String, dynamic> body,
    required AasthaLocale locale,
    String? requestId,
    String? correlationId,
  }) async {
    final headers = await _buildHeaders(
      locale: locale,
      requestId: requestId,
      correlationId: correlationId,
    );

    late http.Response response;
    try {
      response = await _httpClient
          .post(
            uri,
            headers: headers,
            body: jsonEncode(body),
          )
          .timeout(requestTimeout);
    } on TimeoutException {
      throw AasthaApiException(
        message: 'Request timed out after ${requestTimeout.inSeconds}s.',
        errorCode: 'REQUEST_TIMEOUT',
        requestId: headers['X-Request-Id'],
      );
    } on http.ClientException catch (err) {
      throw AasthaApiException(
        message: 'Network error communicating with AASTHA API: ${err.message}',
        errorCode: 'NETWORK_ERROR',
        requestId: headers['X-Request-Id'],
      );
    }

    final decoded = _tryDecodeJson(response.body);

    if (response.statusCode < 200 || response.statusCode >= 300) {
      final serverMessage = decoded?['message']?.toString() ??
          decoded?['detail']?.toString() ??
          'AASTHA API request failed with status ${response.statusCode}.';
      final serverCode = decoded?['code']?.toString() ??
          decoded?['error_code']?.toString();

      throw AasthaApiException(
        message: serverMessage,
        statusCode: response.statusCode,
        errorCode: serverCode,
        requestId: response.headers['x-request-id'] ?? headers['X-Request-Id'],
        responseBody: response.body,
      );
    }

    if (decoded == null) {
      throw AasthaApiException(
        message: 'Expected a JSON object response from ${uri.path}.',
        statusCode: response.statusCode,
        errorCode: 'INVALID_JSON_RESPONSE',
        requestId: response.headers['x-request-id'] ?? headers['X-Request-Id'],
        responseBody: response.body,
      );
    }

    return decoded;
  }

  Future<Map<String, String>> _buildHeaders({
    required AasthaLocale locale,
    String? requestId,
    String? correlationId,
  }) async {
    final resolvedRequestId = (requestId != null && requestId.trim().isNotEmpty)
        ? requestId.trim()
        : 'mob-${DateTime.now().toUtc().microsecondsSinceEpoch}';

    final headers = <String, String>{
      'Content-Type': 'application/json; charset=utf-8',
      'Accept': 'application/json',
      'Accept-Language': locale.acceptLanguage,
      'X-Aastha-Locale': locale.localeTag,
      'X-Aastha-Client': sdkUserAgent,
      'X-Request-Id': resolvedRequestId,
      if (correlationId != null && correlationId.trim().isNotEmpty)
        'X-Correlation-Id': correlationId.trim(),
    };

    if (authTokenProvider != null) {
      final token = await authTokenProvider!();
      if (token != null && token.trim().isNotEmpty) {
        headers['Authorization'] = 'Bearer ${token.trim()}';
      }
    }

    return headers;
  }

  Map<String, dynamic>? _tryDecodeJson(String source) {
    if (source.trim().isEmpty) return null;
    try {
      final parsed = jsonDecode(source);
      if (parsed is Map<String, dynamic>) {
        return parsed;
      }
      return null;
    } on FormatException {
      return null;
    }
  }

  static String _stripTrailingSlash(String url) {
    var cleaned = url.trim();
    while (cleaned.endsWith('/')) {
      cleaned = cleaned.substring(0, cleaned.length - 1);
    }
    return cleaned;
  }

  /// Releases the internal [http.Client] if it was created by this instance.
  void close() {
    if (_ownsClient) {
      _httpClient.close();
    }
  }
}
