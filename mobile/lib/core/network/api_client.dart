import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';

import '../../data/models/ai_credentials.dart';
import '../../data/models/auth.dart';
import '../../data/models/hr_interview.dart';
import '../../data/models/interview.dart';
import '../config/app_config.dart';
import '../storage/secure_token_store.dart';
import 'api_exception.dart';

class HealthStatus {
  const HealthStatus({required this.status, required this.environment});

  final String status;
  final String environment;

  bool get isHealthy => status == 'healthy';
}

/// Thin, strongly typed wrapper over the existing FastAPI contract.
///
/// Only GET requests are retried automatically. POSTs are user-visible,
/// explicitly retryable actions because the answer endpoint is not idempotent.
class ApiClient {
  ApiClient({
    String? baseUrl,
    http.Client? client,
    SecureTokenStore? tokenStore,
  }) : baseUrl = (baseUrl ?? AppConfig.apiBaseUrl).replaceAll(
         RegExp(r'/+$'),
         '',
       ),
       _client = client ?? http.Client(),
       // ignore: prefer_initializing_formals
       _tokenStore = tokenStore {
    final uri = Uri.tryParse(this.baseUrl);
    if (uri == null || !uri.hasScheme || uri.host.isEmpty) {
      throw ArgumentError('LAYCALL_API_BASE_URL is not a valid HTTP(S) URL.');
    }
    final local =
        uri.host == 'localhost' ||
        uri.host == '127.0.0.1' ||
        uri.host == '10.0.2.2';
    if (uri.scheme != 'https' &&
        !(local && this.baseUrl != AppConfig.productionBaseUrl)) {
      throw ArgumentError('LAYCALL_API_BASE_URL must use HTTPS.');
    }
  }

  final String baseUrl;
  final http.Client _client;
  final SecureTokenStore? _tokenStore;

  String? _accessToken;
  String? _refreshToken;
  AuthUser? _currentUser;

  AuthUser? get currentUser => _currentUser;

  static const _jsonHeaders = <String, String>{
    'Accept': 'application/json',
    'Content-Type': 'application/json',
    'User-Agent': 'Laycall-Interviewer-Android/${AppConfig.appVersion}',
  };

  static const _shortTimeout = Duration(seconds: 30);
  static const _modelTimeout = Duration(minutes: 6);

  Uri _uri(String path, [Map<String, String?> query = const {}]) {
    final uri = Uri.parse('$baseUrl$path');
    final values = <String, String>{
      for (final entry in query.entries)
        if (entry.value != null && entry.value!.isNotEmpty)
          entry.key: entry.value!,
    };
    return values.isEmpty ? uri : uri.replace(queryParameters: values);
  }

  Future<HealthStatus> health() async {
    final data = await _getJson(
      '/health',
      timeout: const Duration(seconds: 15),
      retries: 2,
    );
    return HealthStatus(
      status: _stringFrom(data, 'status') ?? 'unknown',
      environment: _stringFrom(data, 'env') ?? 'unknown',
    );
  }

  Future<InterviewDto> createInterview(String jobDescription) async {
    final data = await _postJson(
      '/api/v1/interviews',
      body: {'job_description': jobDescription},
    );
    return InterviewDto.fromJson(_requireObject(data));
  }

  Future<ResumeUploadResult> uploadResume({
    required int interviewId,
    required String filename,
    required Uint8List bytes,
    required String contentType,
  }) async {
    Future<http.Response> send() async {
      final request = http.MultipartRequest('POST', _uri('/api/v1/resumes'));
      final authorization = (await _authorizedHeaders())['Authorization'];
      request.headers['Accept'] = 'application/json';
      request.headers['User-Agent'] = _jsonHeaders['User-Agent']!;
      if (authorization != null) {
        request.headers['Authorization'] = authorization;
      }
      request.fields['interview_id'] = interviewId.toString();
      request.files.add(
        http.MultipartFile.fromBytes(
          'file',
          bytes,
          filename: filename,
          contentType: MediaType.parse(contentType),
        ),
      );
      final streamed = await _client.send(request).timeout(_modelTimeout);
      return http.Response.fromStream(streamed).timeout(_modelTimeout);
    }

    http.Response response;
    try {
      response = await send();
      if (response.statusCode == 401 && await _refreshSession()) {
        response = await send();
      }
    } on TimeoutException {
      throw ApiException.network(timeout: true);
    } on SocketException {
      throw ApiException.network();
    } on http.ClientException {
      throw ApiException.network();
    }

    final data = _decodeResponse(response);
    return ResumeUploadResult.fromJson(_requireObject(data));
  }

  Future<QuestionDto> getNextQuestion({
    required int interviewId,
    int? lastQuestionId,
  }) async {
    final data = await _getJson(
      '/api/v1/interviews/$interviewId/question',
      query: {'last_question_id': lastQuestionId?.toString()},
      timeout: _modelTimeout,
      retries: 1,
    );
    return QuestionDto.fromJson(_requireObject(data));
  }

  Future<AnswerDto> submitAnswer({
    required int interviewId,
    required int questionId,
    required String answer,
  }) async {
    final data = await _postJson(
      '/api/v1/interviews/$interviewId/answers',
      body: {'question_id': questionId, 'answer': answer},
      timeout: _shortTimeout,
    );
    return AnswerDto.fromJson(_requireObject(data));
  }

  Future<AnswerEvaluation> evaluateAnswer({
    required int interviewId,
    required int answerId,
  }) async {
    final data = await _postJson(
      '/api/v1/interviews/$interviewId/answers/$answerId/evaluate',
      timeout: _modelTimeout,
    );
    final object = _requireObject(data);
    return AnswerEvaluation.fromJson(
      (object['evaluation'] as Map?)?.cast<String, dynamic>() ?? const {},
    );
  }

  Future<InterviewResults> getResults(int interviewId) async {
    final data = await _getJson(
      '/api/v1/interviews/$interviewId/results',
      timeout: _modelTimeout,
      retries: 1,
    );
    return InterviewResults.fromJson(_requireObject(data));
  }

  Future<HrSession> createHrInterview({
    required String id,
    required HrCandidateProfile profile,
  }) async {
    final data = await _postJson(
      '/api/v1/hr-interviews',
      body: {'id': id, 'profile': profile.toJson()},
    );
    return HrSession.fromJson(_requireObject(data));
  }

  Future<HrSession> getHrInterview(String id) async {
    final data = await _getJson(
      '/api/v1/hr-interviews/${Uri.encodeComponent(id)}',
      timeout: _shortTimeout,
      retries: 1,
    );
    return HrSession.fromJson(_requireObject(data));
  }

  Future<HrSession> askHrCandidate({
    required String id,
    required String question,
    required String requestId,
    required int expectedTurnCount,
  }) async {
    final data = await _postJson(
      '/api/v1/hr-interviews/${Uri.encodeComponent(id)}/questions',
      body: {
        'question': question,
        'request_id': requestId,
        'expected_turn_count': expectedTurnCount,
      },
      timeout: _modelTimeout,
    );
    return HrSession.fromJson(_requireObject(data));
  }

  Future<HrSession> finishHrInterview(String id) async {
    final data = await _postJson(
      '/api/v1/hr-interviews/${Uri.encodeComponent(id)}/finish',
      timeout: _modelTimeout,
    );
    return HrSession.fromJson(_requireObject(data));
  }

  /// Restores a session from Keystore-backed rotating credentials.
  Future<AuthUser?> restoreSession() async {
    _accessToken = await _tokenStore?.readAccessToken();
    _refreshToken = await _tokenStore?.readRefreshToken();
    if (_refreshToken == null || _refreshToken!.isEmpty) return null;
    final refreshed = await _refreshSession();
    return refreshed ? _currentUser : null;
  }

  Future<AuthSession> login({
    required String email,
    required String password,
  }) => _authenticate('/api/v1/auth/login', {
    'email': email.trim(),
    'password': password,
  });

  Future<AuthSession> register({
    required String email,
    required String password,
    required String displayName,
  }) => _authenticate('/api/v1/auth/register', {
    'email': email.trim(),
    'password': password,
    'display_name': displayName.trim(),
  });

  Future<void> logout() async {
    final refresh = _refreshToken;
    if (refresh != null && refresh.isNotEmpty) {
      try {
        await _client
            .post(
              _uri('/api/v1/auth/logout'),
              headers: {..._jsonHeaders, 'X-Client': 'native'},
              body: jsonEncode({'refresh_token': refresh}),
            )
            .timeout(const Duration(seconds: 10));
      } on Object {
        // Local sign-out must still succeed when the network is down.
      }
    }
    _accessToken = null;
    _refreshToken = null;
    _currentUser = null;
    await _tokenStore?.clear();
  }

  Future<AuthUser> me() async {
    final data = await _getJson(
      '/api/v1/users/me',
      timeout: _shortTimeout,
      retries: 1,
    );
    return AuthUser.fromJson(_requireObject(data));
  }

  Future<List<InterviewSummary>> listInterviewHistory() async {
    final data = await _getJson(
      '/api/v1/interviews?page_size=50',
      timeout: _shortTimeout,
      retries: 1,
    );
    final items = (_requireObject(data)['items'] as List?) ?? const [];
    return items.whereType<Map>().map((item) {
      final json = item.cast<String, dynamic>();
      final created =
          DateTime.tryParse(json['created_at'] as String? ?? '') ??
          DateTime.now();
      final completed = DateTime.tryParse(
        json['completed_at'] as String? ?? '',
      );
      return InterviewSummary(
        id: (json['id'] as num?)?.toInt() ?? 0,
        role: (json['title'] ?? json['role'] ?? 'Interview practice') as String,
        status: json['status'] as String? ?? 'pending',
        questionCount: (json['question_count'] as num?)?.toInt() ?? 0,
        answeredCount: (json['answered_count'] as num?)?.toInt() ?? 0,
        createdAt: created,
        updatedAt: completed ?? created,
        overallScore: (json['overall_score'] as num?)?.toInt(),
      );
    }).toList();
  }

  Future<OpenRouterKeyStatus> getOpenRouterKey() async {
    final data = await _getJson(
      '/api/v1/ai/openrouter-key',
      timeout: _shortTimeout,
      retries: 1,
    );
    return OpenRouterKeyStatus.fromJson(_requireObject(data));
  }

  Future<OpenRouterKeyStatus> saveOpenRouterKey(String apiKey) async {
    final data = await _requestJson(
      'PUT',
      '/api/v1/ai/openrouter-key',
      body: {'api_key': apiKey.trim()},
      timeout: _shortTimeout,
    );
    return OpenRouterKeyStatus.fromJson(_requireObject(data));
  }

  Future<OpenRouterKeyStatus> deleteOpenRouterKey() async {
    final data = await _requestJson(
      'DELETE',
      '/api/v1/ai/openrouter-key',
      timeout: _shortTimeout,
    );
    return OpenRouterKeyStatus.fromJson(_requireObject(data));
  }

  Future<Map<String, dynamic>> dashboard() async {
    final data = await _getJson(
      '/api/v1/interviews/dashboard',
      timeout: _shortTimeout,
      retries: 1,
    );
    return _requireObject(data);
  }

  Future<Map<String, dynamic>> coachingPlans() async {
    final data = await _getJson(
      '/api/v1/coaching/plans',
      timeout: _shortTimeout,
      retries: 1,
    );
    return {'items': data};
  }

  Future<Map<String, dynamic>> performance() async {
    final data = await _getJson(
      '/api/v1/users/me/performance',
      timeout: _shortTimeout,
      retries: 1,
    );
    return _requireObject(data);
  }

  Future<Map<String, dynamic>> notifications() async {
    final data = await _getJson(
      '/api/v1/users/me/notifications?page_size=20',
      timeout: _shortTimeout,
      retries: 1,
    );
    return _requireObject(data);
  }

  Future<void> markNotificationRead(String id) async {
    await _postJson('/api/v1/users/me/notifications/$id/read');
  }

  Future<AuthSession> _authenticate(
    String path,
    Map<String, dynamic> body,
  ) async {
    http.Response response;
    try {
      response = await _client
          .post(
            _uri(path),
            headers: {..._jsonHeaders, 'X-Client': 'native'},
            body: jsonEncode(body),
          )
          .timeout(_shortTimeout);
    } on TimeoutException {
      throw ApiException.network(timeout: true);
    } on SocketException {
      throw ApiException.network();
    } on http.ClientException {
      throw ApiException.network();
    }
    final data = _decodeResponse(response);
    final session = AuthSession.fromJson(_requireObject(data));
    if (session.refreshToken == null || session.refreshToken!.isEmpty) {
      throw const ApiException(
        message:
            'The server did not return a usable session. Please try again.',
        statusCode: 502,
      );
    }
    _accessToken = session.accessToken;
    _refreshToken = session.refreshToken;
    _currentUser = session.user;
    await _tokenStore?.save(
      accessToken: session.accessToken,
      refreshToken: session.refreshToken,
    );
    return session;
  }

  Future<bool> _refreshSession() async {
    final refresh = _refreshToken ?? await _tokenStore?.readRefreshToken();
    if (refresh == null || refresh.isEmpty) return false;
    try {
      final response = await _client
          .post(
            _uri('/api/v1/auth/refresh'),
            headers: {..._jsonHeaders, 'X-Client': 'native'},
            body: jsonEncode({'refresh_token': refresh}),
          )
          .timeout(_shortTimeout);
      if (response.statusCode != 200) {
        _accessToken = null;
        _refreshToken = null;
        _currentUser = null;
        await _tokenStore?.clear();
        return false;
      }
      final data = jsonDecode(response.body);
      final session = AuthSession.fromJson(_requireObject(data));
      if (session.refreshToken == null || session.refreshToken!.isEmpty) {
        return false;
      }
      _accessToken = session.accessToken;
      _refreshToken = session.refreshToken;
      _currentUser = session.user;
      await _tokenStore?.save(
        accessToken: session.accessToken,
        refreshToken: session.refreshToken,
      );
      return true;
    } on Object {
      return false;
    }
  }

  Future<Map<String, String>> _authorizedHeaders() async {
    final headers = <String, String>{..._jsonHeaders};
    final token = _accessToken ?? await _tokenStore?.readAccessToken();
    if (token != null && token.isNotEmpty) {
      headers['Authorization'] = 'Bearer $token';
    }
    return headers;
  }

  void close() => _client.close();

  Future<Object?> _getJson(
    String path, {
    Map<String, String?> query = const {},
    required Duration timeout,
    int retries = 0,
  }) async {
    Object? lastError;
    for (var attempt = 0; attempt <= retries; attempt++) {
      try {
        return await _requestJson('GET', path, query: query, timeout: timeout);
      } on ApiException catch (error) {
        lastError = error;
        if (!_isRetryable(error) || attempt == retries) rethrow;
      }
      await Future<void>.delayed(Duration(milliseconds: 600 * (attempt + 1)));
    }
    throw lastError is ApiException ? lastError : ApiException.network();
  }

  Future<Object?> _postJson(
    String path, {
    Map<String, dynamic>? body,
    Duration timeout = _shortTimeout,
  }) => _requestJson('POST', path, body: body, timeout: timeout);

  Future<Object?> _requestJson(
    String method,
    String path, {
    Map<String, String?> query = const {},
    Map<String, dynamic>? body,
    required Duration timeout,
  }) async {
    final uri = _uri(path, query);
    for (var attempt = 0; attempt < 2; attempt++) {
      http.Response response;
      try {
        final headers = await _authorizedHeaders();
        final encoded = body == null ? null : jsonEncode(body);
        response = switch (method) {
          'GET' => await _client.get(uri, headers: headers).timeout(timeout),
          'PUT' =>
            await _client
                .put(uri, headers: headers, body: encoded)
                .timeout(timeout),
          'DELETE' =>
            await _client
                .delete(uri, headers: headers, body: encoded)
                .timeout(timeout),
          _ =>
            await _client
                .post(uri, headers: headers, body: encoded)
                .timeout(timeout),
        };
      } on TimeoutException {
        throw ApiException.network(timeout: true);
      } on SocketException {
        throw ApiException.network();
      } on http.ClientException {
        throw ApiException.network();
      }

      if (response.statusCode == 401 &&
          attempt == 0 &&
          !path.startsWith('/api/v1/auth/') &&
          await _refreshSession()) {
        continue;
      }
      return _decodeResponse(response);
    }
    throw const ApiException(
      message: 'Your session has expired. Please sign in again.',
      statusCode: 401,
    );
  }

  bool _isRetryable(ApiException error) {
    if (error.isNetwork) return !error.isTimeout;
    final status = error.statusCode;
    return status == 500 || status == 502 || status == 503 || status == 504;
  }

  Object? _decodeResponse(http.Response response) {
    final status = response.statusCode;
    Object? decoded;
    if (response.body.trim().isNotEmpty) {
      try {
        decoded = jsonDecode(response.body);
      } catch (_) {
        if (status >= 200 && status < 300) {
          throw const ApiException(
            message:
                'The server returned an unreadable response. Please try again.',
            statusCode: 502,
          );
        }
      }
    }

    if (status >= 200 && status < 300) return decoded;

    String? detail;
    if (decoded is Map) {
      final rawDetail = decoded['detail'];
      if (rawDetail is String) {
        detail = rawDetail;
      } else if (rawDetail is List) {
        detail = rawDetail
            .map(_validationMessage)
            .where((item) => item.isNotEmpty)
            .join('; ');
      }
    }
    throw ApiException.fromStatus(status, detail: detail);
  }

  String _validationMessage(Object? item) {
    if (item is String) return item;
    if (item is Map && item['msg'] is String) return item['msg'] as String;
    return '';
  }

  Map<String, dynamic> _requireObject(Object? value) {
    if (value is Map) return value.cast<String, dynamic>();
    throw const ApiException(
      message: 'The server returned an unexpected response. Please try again.',
      statusCode: 502,
    );
  }

  String? _stringFrom(Object? value, String key) {
    if (value is Map && value[key] is String) return value[key] as String;
    return null;
  }
}
