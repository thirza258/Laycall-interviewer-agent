import 'package:flutter/foundation.dart';

import '../core/network/api_client.dart';
import '../core/network/api_exception.dart';
import '../data/models/auth.dart';

enum AuthState { checking, signedOut, signedIn }

class AuthController extends ChangeNotifier {
  AuthController(this._api, {AuthUser? initialUser})
    : _state = initialUser == null ? AuthState.checking : AuthState.signedIn,
      _user = initialUser;

  final ApiClient _api;
  AuthState _state;
  AuthUser? _user;
  ApiException? _error;
  bool _busy = false;

  AuthState get state => _state;
  AuthUser? get user => _user;
  ApiException? get error => _error;
  bool get busy => _busy;
  bool get isSignedIn => _state == AuthState.signedIn;

  Future<void> initialize() async {
    if (_state != AuthState.checking) return;
    final restored = await _api.restoreSession();
    _user = restored;
    _state = restored == null ? AuthState.signedOut : AuthState.signedIn;
    notifyListeners();
  }

  Future<bool> login({required String email, required String password}) async {
    if (_busy) return false;
    _busy = true;
    _error = null;
    notifyListeners();
    try {
      final session = await _api.login(email: email, password: password);
      _user = session.user;
      _state = AuthState.signedIn;
      return true;
    } on ApiException catch (error) {
      _error = error;
      _state = AuthState.signedOut;
      return false;
    } finally {
      _busy = false;
      notifyListeners();
    }
  }

  Future<bool> register({
    required String email,
    required String password,
    required String displayName,
  }) async {
    if (_busy) return false;
    _busy = true;
    _error = null;
    notifyListeners();
    try {
      final session = await _api.register(
        email: email,
        password: password,
        displayName: displayName,
      );
      _user = session.user;
      _state = AuthState.signedIn;
      return true;
    } on ApiException catch (error) {
      _error = error;
      _state = AuthState.signedOut;
      return false;
    } finally {
      _busy = false;
      notifyListeners();
    }
  }

  Future<void> signOut() async {
    _busy = true;
    notifyListeners();
    await _api.logout();
    _user = null;
    _state = AuthState.signedOut;
    _busy = false;
    notifyListeners();
  }

  void clearError() {
    if (_error == null) return;
    _error = null;
    notifyListeners();
  }
}
