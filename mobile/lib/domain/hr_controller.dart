import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';

import '../core/network/api_exception.dart';
import '../core/storage/app_store.dart';
import '../core/utils/ids.dart';
import '../data/models/hr_interview.dart';
import '../data/repositories/hr_repository.dart';

class HrController extends ChangeNotifier {
  HrController(this._repository, this._store)
    : _recent = _store.loadHrHistory() {
    final cached = _store.loadHrSession();
    _session = cached;
    if (cached != null) {
      _draft = _store.loadHrDraft(cached.id) ?? HrDraft();
    }
  }

  final HrRepository _repository;
  final AppStore _store;

  HrSession? _session;
  List<HrSummary> _recent;
  HrDraft _draft = HrDraft();
  bool _busy = false;
  String? _busyLabel;
  ApiException? _error;
  String? _pendingCreationId;
  String? _pendingCreationProfile;
  Timer? _draftTimer;

  HrSession? get session => _session;
  List<HrSummary> get recent => List.unmodifiable(_recent);
  HrDraft get draft => _draft;
  bool get busy => _busy;
  String? get busyLabel => _busyLabel;
  ApiException? get error => _error;
  bool get hasActiveSession => _session != null;

  void clearError() {
    if (_error == null) return;
    _error = null;
    notifyListeners();
  }

  Future<bool> createSession(HrCandidateProfile profile) async {
    if (_busy) return false;
    final profileJson = jsonEncode(profile.toJson());
    if (_pendingCreationId == null || _pendingCreationProfile != profileJson) {
      _pendingCreationId = generateUuidV4();
      _pendingCreationProfile = profileJson;
    }

    _begin('Preparing your practice candidate…');
    try {
      final result = await _repository.create(
        id: _pendingCreationId!,
        profile: profile,
      );
      _session = result;
      _draft = HrDraft();
      _pendingCreationId = null;
      _pendingCreationProfile = null;
      _error = null;
      await _persist(clearDraft: true);
      _upsertRecent();
      await _store.saveHrHistory(_recent);
      return true;
    } on ApiException catch (error) {
      _error = error;
      return false;
    } finally {
      _end();
    }
  }

  Future<bool> openSession(String id) async {
    final current = _session;
    if (current?.id == id) return true;
    _begin('Loading the interview…');
    try {
      final result = await _repository.get(id);
      _session = result;
      _draft = _store.loadHrDraft(id) ?? HrDraft();
      _error = null;
      _upsertRecent();
      await _persist(clearDraft: false);
      return true;
    } on ApiException catch (error) {
      _error = error;
      return false;
    } finally {
      _end();
    }
  }

  Future<void> reloadSession() async {
    final current = _session;
    if (current == null || _busy) return;
    _begin('Refreshing the conversation…');
    try {
      final result = await _repository.get(current.id);
      _session = result;
      _draft.clearPending();
      _error = null;
      _upsertRecent();
      await _persist(clearDraft: false);
    } on ApiException catch (error) {
      _error = error;
    } finally {
      _end();
    }
  }

  Future<void> ask(String rawQuestion) async {
    final current = _session;
    if (current == null || _busy || current.isCompleted) return;
    final question = rawQuestion.trim();
    if (question.isEmpty) {
      _error = const ApiException(
        message: 'Write a question for the candidate.',
      );
      notifyListeners();
      return;
    }
    if (question.length > 2000) {
      _error = const ApiException(
        message: 'Questions can be up to 2,000 characters.',
      );
      notifyListeners();
      return;
    }
    if (current.isAtLimit) {
      _error = const ApiException(
        message: 'You have reached the 30-question limit. Finish to see your feedback.',
      );
      notifyListeners();
      return;
    }

    final canReuse =
        _draft.isPendingRequest &&
        _draft.requestQuestion == question &&
        _draft.expectedTurnCount == current.turns.length;
    if (!canReuse) {
      _draft
        ..requestId = generateUuidV4()
        ..expectedTurnCount = current.turns.length
        ..requestQuestion = question;
    }
    _draft.text = question;
    _saveDraftNow();

    _begin('Waiting for ${current.profile.name}…');
    try {
      final result = await _repository.ask(
        id: current.id,
        question: question,
        requestId: _draft.requestId!,
        expectedTurnCount: _draft.expectedTurnCount!,
      );
      _session = result;
      _draft = HrDraft();
      _error = null;
      _upsertRecent();
      await _persist(clearDraft: true);
    } on ApiException catch (error) {
      _error = error;
      if (error.isConflict) {
        _draft.clearPending();
        _saveDraftNow();
      } else {
        await _store.saveHrDraft(current.id, _draft);
      }
    } finally {
      _end();
    }
  }

  Future<void> finish() async {
    final current = _session;
    if (current == null ||
        _busy ||
        (current.isCompleted && current.feedback != null) ||
        current.turns.isEmpty) {
      return;
    }
    _begin('Reviewing your interviewing technique…');
    try {
      final result = await _repository.finish(current.id);
      _session = result;
      _draft = HrDraft();
      _error = null;
      _upsertRecent();
      await _persist(clearDraft: true);
    } on ApiException catch (error) {
      _error = error;
    } finally {
      _end();
    }
  }

  void updateDraft(String value) {
    _draft.text = value;
    _draftTimer?.cancel();
    _draftTimer = Timer(const Duration(milliseconds: 350), _saveDraftNow);
  }

  Future<void> flushDraft() async {
    _draftTimer?.cancel();
    final current = _session;
    if (current != null) await _store.saveHrDraft(current.id, _draft);
  }

  Future<void> clearActiveSession() async {
    _draftTimer?.cancel();
    _session = null;
    _draft = HrDraft();
    _error = null;
    await _store.saveHrSession(null);
    await _store.clearHrDraft();
    notifyListeners();
  }

  Future<void> clearLocalData() async {
    _draftTimer?.cancel();
    _session = null;
    _draft = HrDraft();
    _recent = [];
    _error = null;
    await _store.clearHrData();
    notifyListeners();
  }

  void _saveDraftNow() {
    final current = _session;
    if (current != null) {
      _store.saveHrDraft(current.id, _draft);
    }
  }

  Future<void> _persist({required bool clearDraft}) async {
    _draftTimer?.cancel();
    await _store.saveHrSession(_session);
    await _store.saveHrHistory(_recent);
    if (clearDraft) {
      await _store.clearHrDraft();
    } else if (_session != null) {
      await _store.saveHrDraft(_session!.id, _draft);
    }
  }

  void _upsertRecent() {
    final current = _session;
    if (current == null) return;
    final summary = current.toSummary(DateTime.now());
    _recent = [summary, ..._recent.where((item) => item.id != summary.id)]
      ..sort((a, b) => b.updatedAt.compareTo(a.updatedAt));
    if (_recent.length > 12) {
      _recent = _recent.sublist(0, 12);
    }
  }

  void _begin(String label) {
    _busy = true;
    _busyLabel = label;
    _error = null;
    notifyListeners();
  }

  void _end() {
    _busy = false;
    _busyLabel = null;
    notifyListeners();
  }

  @override
  void dispose() {
    _draftTimer?.cancel();
    _saveDraftNow();
    super.dispose();
  }
}
