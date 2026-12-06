import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Keystore-backed storage for the rotating refresh token and access token.
///
/// Tokens are never written to SharedPreferences or bundled into the app.
class SecureTokenStore {
  SecureTokenStore({FlutterSecureStorage? storage})
    : _storage =
          storage ??
          const FlutterSecureStorage(
            aOptions: AndroidOptions(encryptedSharedPreferences: true),
          );

  static const _accessKey = 'laycall.auth.access.v1';
  static const _refreshKey = 'laycall.auth.refresh.v1';

  final FlutterSecureStorage _storage;

  Future<String?> readAccessToken() => _safeRead(_accessKey);

  Future<String?> readRefreshToken() => _safeRead(_refreshKey);

  Future<void> save({required String accessToken, String? refreshToken}) async {
    try {
      await _storage.write(key: _accessKey, value: accessToken);
      if (refreshToken != null && refreshToken.isNotEmpty) {
        await _storage.write(key: _refreshKey, value: refreshToken);
      }
    } catch (_) {
      // Secure storage can be unavailable on a locked device. The session
      // then lasts only for this process instead of crashing the app.
    }
  }

  Future<void> clear() async {
    try {
      await _storage.delete(key: _accessKey);
      await _storage.delete(key: _refreshKey);
    } catch (_) {
      // Best effort.
    }
  }

  Future<String?> _safeRead(String key) async {
    try {
      return await _storage.read(key: key);
    } catch (_) {
      return null;
    }
  }
}
