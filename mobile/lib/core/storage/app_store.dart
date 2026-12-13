import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../../data/models/hr_interview.dart';
import '../../data/models/interview.dart';
import '../../domain/learning_state.dart';

enum AppThemePreference { system, light, dark }

/// Small, explicit local cache. It deliberately stores no credentials.
///
/// Interview answers and HR transcripts are kept on-device so a draft or
/// session survives process death. Settings offers one-tap deletion.
class AppStore {
  AppStore._(this._preferences);

  final SharedPreferences _preferences;

  static const _interviewKey = 'laycall.interview.active.v1';
  static const _interviewHistoryKey = 'laycall.interview.history.v1';
  static const _hrSessionKey = 'laycall.hr.session.v1';
  static const _hrHistoryKey = 'laycall.hr.history.v1';
  static const _hrDraftKey = 'laycall.hr.draft.v1';
  static const _learningKey = 'laycall.learning.v1';
  static const _themeKey = 'laycall.theme.v1';

  static Future<AppStore> create() async =>
      AppStore._(await SharedPreferences.getInstance());

  MockInterviewSession? loadInterview() {
    final json = _readObject(_interviewKey);
    if (json == null) return null;
    try {
      return MockInterviewSession.fromJson(json);
    } catch (_) {
      return null;
    }
  }

  Future<void> saveInterview(MockInterviewSession? session) async {
    if (session == null) {
      await _preferences.remove(_interviewKey);
      return;
    }
    await _writeObject(_interviewKey, session.toJson());
  }

  List<InterviewSummary> loadInterviewHistory() => _readList(
    _interviewHistoryKey,
    (json) => InterviewSummary.fromJson(json),
  );

  Future<void> saveInterviewHistory(List<InterviewSummary> history) =>
      _writeList(
        _interviewHistoryKey,
        history.map((item) => item.toJson()).toList(),
      );

  HrSession? loadHrSession() {
    final json = _readObject(_hrSessionKey);
    if (json == null) return null;
    try {
      return HrSession.fromJson(json);
    } catch (_) {
      return null;
    }
  }

  Future<void> saveHrSession(HrSession? session) async {
    if (session == null) {
      await _preferences.remove(_hrSessionKey);
      return;
    }
    await _writeObject(_hrSessionKey, session.toJson());
  }

  List<HrSummary> loadHrHistory() =>
      _readList(_hrHistoryKey, (json) => HrSummary.fromJson(json));

  Future<void> saveHrHistory(List<HrSummary> history) =>
      _writeList(_hrHistoryKey, history.map((item) => item.toJson()).toList());

  HrDraft? loadHrDraft(String sessionId) {
    final json = _readObject(_hrDraftKey);
    if (json == null || json['session_id'] != sessionId) return null;
    try {
      return HrDraft.fromJson(json);
    } catch (_) {
      return null;
    }
  }

  Future<void> saveHrDraft(String sessionId, HrDraft draft) async {
    await _writeObject(_hrDraftKey, {
      'session_id': sessionId,
      ...draft.toJson(),
    });
  }

  Future<void> clearHrDraft() => _preferences.remove(_hrDraftKey);

  LearningState loadLearning() {
    final json = _readObject(_learningKey);
    if (json == null) return LearningState();
    try {
      return LearningState.fromJson(json);
    } catch (_) {
      return LearningState();
    }
  }

  Future<void> saveLearning(LearningState learning) =>
      _writeObject(_learningKey, learning.toJson());

  AppThemePreference loadThemePreference() {
    final value = _preferences.getString(_themeKey);
    return switch (value) {
      'light' => AppThemePreference.light,
      'dark' => AppThemePreference.dark,
      _ => AppThemePreference.system,
    };
  }

  Future<void> saveThemePreference(AppThemePreference preference) =>
      _preferences.setString(_themeKey, preference.name);

  Future<void> clearInterviewData() async {
    await _preferences.remove(_interviewKey);
    await _preferences.remove(_interviewHistoryKey);
  }

  Future<void> clearHrData() async {
    await _preferences.remove(_hrSessionKey);
    await _preferences.remove(_hrHistoryKey);
    await _preferences.remove(_hrDraftKey);
  }

  Future<void> clearLearningData() => _preferences.remove(_learningKey);

  Future<void> clearAllLocalData() async {
    await clearInterviewData();
    await clearHrData();
    await clearLearningData();
  }

  Map<String, dynamic>? _readObject(String key) {
    final raw = _preferences.getString(key);
    if (raw == null || raw.isEmpty) return null;
    try {
      final value = jsonDecode(raw);
      return value is Map ? value.cast<String, dynamic>() : null;
    } catch (_) {
      return null;
    }
  }

  List<T> _readList<T>(String key, T Function(Map<String, dynamic>) parse) {
    final raw = _preferences.getString(key);
    if (raw == null || raw.isEmpty) return <T>[];
    try {
      final value = jsonDecode(raw);
      if (value is! List) return <T>[];
      return value
          .whereType<Map>()
          .map((item) => parse(item.cast<String, dynamic>()))
          .toList();
    } catch (_) {
      return <T>[];
    }
  }

  Future<void> _writeObject(String key, Map<String, dynamic> value) =>
      _preferences.setString(key, jsonEncode(value));

  Future<void> _writeList(String key, List<Map<String, dynamic>> value) =>
      _preferences.setString(key, jsonEncode(value));
}
