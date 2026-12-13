import 'package:flutter/foundation.dart';

/// Public configuration for the Laycall Interviewer client.
///
/// Only the REST base URL is configurable. No backend secret, LLM key,
/// database credential or object-storage credential belongs in this app.
class AppConfig {
  AppConfig._();

  static const String productionBaseUrl = 'https://interview.nevatal.id';
  static const String appVersion = '1.1.0';
  static const String privacyUrl = 'https://interview.nevatal.id/privacy';
  static const String termsUrl = 'https://interview.nevatal.id/terms';

  static const String _configuredBaseUrl = String.fromEnvironment(
    'LAYCALL_API_BASE_URL',
    defaultValue: productionBaseUrl,
  );

  static String get apiBaseUrl {
    final value = _configuredBaseUrl.trim();
    return (value.isEmpty ? productionBaseUrl : value).replaceAll(
      RegExp(r'/+$'),
      '',
    );
  }

  /// Cleartext HTTP is tolerated only for local development endpoints.
  static bool get allowsCleartext {
    final uri = Uri.tryParse(apiBaseUrl);
    if (uri == null || uri.scheme != 'http') return false;
    return !kReleaseMode ||
        uri.host == '10.0.2.2' ||
        uri.host == 'localhost' ||
        uri.host == '127.0.0.1';
  }
}
