import 'package:flutter/foundation.dart';

import '../../core/network/api_client.dart';
import '../../core/network/api_exception.dart';
import '../../core/storage/app_store.dart';

class SettingsController extends ChangeNotifier {
  SettingsController(this._store, this._api)
    : _themePreference = _store.loadThemePreference();

  final AppStore _store;
  final ApiClient _api;

  AppThemePreference _themePreference;
  bool _checkingHealth = false;
  HealthStatus? _health;
  ApiException? _healthError;
  DateTime? _lastChecked;

  AppThemePreference get themePreference => _themePreference;
  bool get checkingHealth => _checkingHealth;
  HealthStatus? get health => _health;
  ApiException? get healthError => _healthError;
  DateTime? get lastChecked => _lastChecked;

  void setThemePreference(AppThemePreference preference) {
    if (_themePreference == preference) return;
    _themePreference = preference;
    _store.saveThemePreference(preference);
    notifyListeners();
  }

  Future<void> checkHealth() async {
    if (_checkingHealth) return;
    _checkingHealth = true;
    _health = null;
    _healthError = null;
    notifyListeners();
    try {
      _health = await _api.health();
      _lastChecked = DateTime.now();
    } on ApiException catch (error) {
      _healthError = error;
      _lastChecked = DateTime.now();
    } finally {
      _checkingHealth = false;
      notifyListeners();
    }
  }
}
