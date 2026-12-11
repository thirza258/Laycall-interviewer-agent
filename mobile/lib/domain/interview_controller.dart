import 'dart:async';

import 'package:flutter/foundation.dart';

import '../core/network/api_exception.dart';
import '../core/storage/app_store.dart';
import '../data/models/interview.dart';
import '../data/models/picked_resume.dart';
import '../data/repositories/interview_repository.dart';

class InterviewController extends ChangeNotifier {
  InterviewController(this._repository, this._store)
    : _session = _store.loadInterview(),
      _recent = _store.loadInterviewHistory();

  final InterviewRepository _repository;
  final AppStore _store;

  MockInterviewSession? _session;
  List<InterviewSummary> _recent;
  bool _busy = false;
  String? _busyLabel;
  ApiException? _error;
  Timer? _draftTimer;
  _PendingUpload? _pendingUpload;

  MockInterviewSession? get session => _session;
  List<InterviewSummary> get recent => List.unmodifiable(_recent);
  bool get busy => _busy;
  String? get busyLabel => _busyLabel;
  ApiException? get error => _error;
  bool get hasActiveSession => _session != null;
  bool get resultsPending =>
      _session?.noMoreQuestions == true &&
      _session?.results?.isCompleted != true;
  bool get canRetryFailedUpload => _pendingUpload != null;

  void clearError() {
    if (_error == null) return;
    _error = null;
    notifyListeners();
  }

  Future<bool> startInterview({
    required String role,
    required String jobDescription,
    required PickedResume resume,
  }) async {
    if (_busy) return false;
    final normalizedRole = role.trim();
    final normalizedDescription = jobDescription.trim();
    final previous = _pendingUpload;
    final retryingUpload =
        previous != null &&
        previous.role == normalizedRole &&
        previous.jobDescription == normalizedDescription &&
        previous.resume.name == resume.name &&
        identical(previous.resume.bytes, resume.bytes);

    _begin(
      retryingUpload
          ? 'Retrying your résumé upload…'
          : 'Creating your interview…',
    );
    int? interviewId = retryingUpload ? previous.interviewId : null;
    var interviewStatus = 'pending';
    try {
      if (!retryingUpload) {
        final interview = await _repository.createInterview(
          normalizedDescription,
        );
        interviewId = interview.id;
        interviewStatus = interview.status;
        // Keep the created interview if the upload fails so the user's retry
        // does not leave an orphaned session behind.
        _pendingUpload = _PendingUpload(
          interviewId: interview.id,
          role: normalizedRole,
          jobDescription: normalizedDescription,
          resume: resume,
        );
      }
      final activeInterviewId = interviewId;
      if (activeInterviewId == null) {
        throw StateError('Interview creation did not return an ID.');
      }
      _busyLabel = 'Uploading your resume and preparing questions…';
      notifyListeners();

      final upload = await _repository.uploadResume(
        interviewId: activeInterviewId,
        filename: resume.name,
        bytes: resume.bytes,
        contentType: resume.contentType,
      );

      final now = DateTime.now();
      final session = MockInterviewSession(
        id: activeInterviewId,
        role: normalizedRole,
        jobDescription: normalizedDescription,
        resumeName: resume.name,
        questionCount: upload.questionsGenerated,
        answeredCount: 0,
        status: upload.questionsGenerated > 0 ? 'in_progress' : interviewStatus,
        createdAt: now,
        updatedAt: now,
        notice: upload.generationError != null
            ? 'Your resume is saved. Question generation hit a temporary issue; '
                  'we will retry when you begin.'
            : upload.questionsGenerated > 0
            ? '${upload.questionsGenerated} questions are ready. Your answers save as you go.'
            : 'Your resume is saved. Questions are being prepared.',
      );
      _pendingUpload = null;
      _session = session;
      _error = null;
      _upsertRecent();
      await _persist();
      return true;
    } on ApiException catch (error) {
      _error = error;
      return false;
    } catch (_) {
      _error = const ApiException(
        message: 'The interview could not be started. Please try again.',
      );
      return false;
    } finally {
      _end();
    }
  }

  Future<void> fetchNextQuestion() async {
    final session = _session;
    if (session == null || _busy || session.noMoreQuestions) return;
    if (session.currentQuestion != null && session.lastEvaluation == null) {
      return;
    }

    _begin('Preparing your next question…');
    try {
      final lastQuestion = session.currentQuestion?.questionId;
      final question = await _repository.getNextQuestion(
        session.id,
        lastQuestion,
      );
      session.currentQuestion = question;
      session.pendingAnswer = null;
      session.lastEvaluation = null;
      session.lastAnswer = null;
      session.noMoreQuestions = false;
      session.notice = null;
      session.status = 'in_progress';
      session.updatedAt = DateTime.now();
      if (session.draftQuestionId != question.questionId) {
        session.draftAnswer = '';
      }
      session.draftQuestionId = question.questionId;
      await _persist();
      _upsertRecent();
    } on ApiException catch (error) {
      if (error.statusCode == 404 && _isNoMoreQuestions(error)) {
        session.noMoreQuestions = true;
        session.updatedAt = DateTime.now();
        await _loadResults(session, quiet: true);
      } else {
        _error = error;
      }
    } finally {
      _end();
    }
  }

  Future<void> submitAnswer(String rawAnswer) async {
    final session = _session;
    final question = session?.currentQuestion;
    if (session == null ||
        question == null ||
        _busy ||
        session.pendingAnswer != null ||
        session.lastEvaluation != null) {
      return;
    }

    final answer = rawAnswer.trim();
    if (answer.isEmpty) {
      _error = const ApiException(
        message: 'Write an answer before submitting.',
      );
      notifyListeners();
      return;
    }
    if (answer.length > 5000) {
      _error = const ApiException(
        message: 'Answers can be up to 5,000 characters.',
      );
      notifyListeners();
      return;
    }

    _begin('Saving your answer…');
    session.lastAnswer = answer;
    session.draftAnswer = answer;
    session.draftQuestionId = question.questionId;
    await _persist();
    try {
      final saved = await _repository.submitAnswer(
        interviewId: session.id,
        questionId: question.questionId,
        answer: answer,
      );
      session.pendingAnswer = saved;
      session.lastAnswer = answer;
      session.draftAnswer = '';
      session.updatedAt = DateTime.now();
      await _persist();
      notifyListeners();
      await _evaluate(session);
    } on ApiException catch (error) {
      // The answer stays in the local draft. The POST is never retried
      // automatically because the backend does not expose idempotency keys.
      _error = error;
    } finally {
      _end();
    }
  }

  Future<void> retryEvaluation() async {
    final session = _session;
    if (session == null || session.pendingAnswer == null || _busy) return;
    _begin('Evaluating your answer…');
    try {
      await _evaluate(session);
    } finally {
      _end();
    }
  }

  Future<void> _evaluate(MockInterviewSession session) async {
    final question = session.currentQuestion;
    final savedAnswer = session.pendingAnswer;
    if (question == null || savedAnswer == null) return;

    _busyLabel = 'Evaluating your answer…';
    notifyListeners();
    try {
      final evaluation = await _repository.evaluateAnswer(
        interviewId: session.id,
        answerId: savedAnswer.id,
      );
      session.turns.add(
        InterviewTurn(
          question: question,
          answer: session.lastAnswer ?? savedAnswer.answer,
          evaluation: evaluation,
          answeredAt: DateTime.now(),
        ),
      );
      session.pendingAnswer = null;
      session.lastEvaluation = evaluation;
      session.answeredCount += 1;
      session.draftAnswer = '';
      session.updatedAt = DateTime.now();
      session.status = 'in_progress';

      if (session.questionCount > 0 &&
          session.answeredCount >= session.questionCount) {
        await _loadResults(session, quiet: true);
      }
      await _persist();
      _upsertRecent();
    } on ApiException catch (error) {
      // The answer is already saved server-side. Retrying evaluation is safe:
      // the API returns the existing evaluation instead of creating another.
      _error = error;
      await _persist();
    } finally {
      notifyListeners();
    }
  }

  Future<void> refreshResults() async {
    final session = _session;
    if (session == null || _busy) return;
    _begin('Preparing your interview report…');
    try {
      await _loadResults(session);
    } finally {
      _end();
    }
  }

  Future<void> _loadResults(
    MockInterviewSession session, {
    bool quiet = false,
  }) async {
    try {
      final results = await _repository.getResults(session.id);
      session.results = results;
      if (results.isCompleted) {
        session.status = 'completed';
      }
      session.updatedAt = DateTime.now();
      if (!quiet && !results.hasReport) {
        session.notice =
            'Your final report is still being prepared. Retry in a moment.';
      }
      await _persist();
      _upsertRecent();
      notifyListeners();
    } on ApiException catch (error) {
      if (quiet) {
        session.notice = 'Your interview is complete. The final report is not ready yet; retry it below.';
        await _persist();
      } else {
        _error = error;
      }
    }
  }

  void updateDraft(String value) {
    final session = _session;
    if (session == null) return;
    session.draftAnswer = value;
    _draftTimer?.cancel();
    _draftTimer = Timer(const Duration(milliseconds: 350), () {
      _store.saveInterview(session);
    });
  }

  Future<void> flushDraft() async {
    _draftTimer?.cancel();
    if (_session != null) await _persist();
  }

  Future<void> abandonSession() async {
    _draftTimer?.cancel();
    _session = null;
    _error = null;
    await _store.saveInterview(null);
    notifyListeners();
  }

  /// Pulls server-owned history into the local cache after sign-in or while
  /// reconnecting. Server state stays authoritative.
  Future<bool> syncHistory() async {
    if (_busy) return false;
    _begin('Syncing interview history…');
    try {
      final history = await _repository.listHistory();
      _recent = history;
      await _store.saveInterviewHistory(_recent);
      return true;
    } on ApiException catch (error) {
      _error = error;
      return false;
    } finally {
      _end();
    }
  }

  Future<void> clearLocalData() async {
    _draftTimer?.cancel();
    _session = null;
    _recent = [];
    _error = null;
    _pendingUpload = null;
    await _store.clearInterviewData();
    notifyListeners();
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

  void _upsertRecent() {
    final session = _session;
    if (session == null) return;
    _recent = [
      session.toSummary(),
      ..._recent.where((item) => item.id != session.id),
    ]..sort((a, b) => b.updatedAt.compareTo(a.updatedAt));
    if (_recent.length > 12) {
      _recent = _recent.sublist(0, 12);
    }
  }

  Future<void> _persist() async {
    _draftTimer?.cancel();
    await _store.saveInterview(_session);
    await _store.saveInterviewHistory(_recent);
  }

  bool _isNoMoreQuestions(ApiException error) {
    final detail = (error.detail ?? error.message).toLowerCase();
    return detail.contains('no more questions') ||
        detail.contains('no questions available');
  }

  @override
  void dispose() {
    _draftTimer?.cancel();
    if (_session != null) {
      _store.saveInterview(_session);
    }
    super.dispose();
  }
}

class _PendingUpload {
  const _PendingUpload({
    required this.interviewId,
    required this.role,
    required this.jobDescription,
    required this.resume,
  });

  final int interviewId;
  final String role;
  final String jobDescription;
  final PickedResume resume;
}
