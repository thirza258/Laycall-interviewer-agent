import 'package:flutter/foundation.dart';

import '../core/storage/app_store.dart';
import 'learning_state.dart';

class LearningController extends ChangeNotifier {
  LearningController(this._store) : _state = _store.loadLearning();

  final AppStore _store;
  LearningState _state;

  int get completedLessonCount => _state.completedLessons.length;
  int get bookmarkedCourseCount => _state.bookmarkedCourses.length;
  int get noteCount => _state.notes.length;
  int get practicedQuestionCount => _state.practiceAnswers.values
      .where((answer) => answer.trim().isNotEmpty)
      .length;

  bool isLessonComplete(String lessonKey) =>
      _state.completedLessons.contains(lessonKey);

  bool isCourseBookmarked(String courseId) =>
      _state.bookmarkedCourses.contains(courseId);

  int completedInCourse(String courseId) => _state.completedLessons
      .where((key) => key.startsWith('$courseId/'))
      .length;

  String noteFor(String lessonKey) => _state.notes[lessonKey] ?? '';

  String answerFor(String questionId) =>
      _state.practiceAnswers[questionId] ?? '';

  void toggleLesson(String lessonKey) {
    if (!_state.completedLessons.add(lessonKey)) {
      _state.completedLessons.remove(lessonKey);
    }
    _persist();
  }

  void toggleBookmark(String courseId) {
    if (!_state.bookmarkedCourses.add(courseId)) {
      _state.bookmarkedCourses.remove(courseId);
    }
    _persist();
  }

  void saveNote(String lessonKey, String value) {
    if (value.trim().isEmpty) {
      _state.notes.remove(lessonKey);
    } else {
      _state.notes[lessonKey] = value;
    }
    _persist();
  }

  void savePracticeAnswer(String questionId, String value) {
    if (value.trim().isEmpty) {
      _state.practiceAnswers.remove(questionId);
    } else {
      _state.practiceAnswers[questionId] = value;
    }
    _persist();
  }

  void clearLearningData() {
    _state = LearningState();
    _store.saveLearning(_state);
    notifyListeners();
  }

  void _persist() {
    _store.saveLearning(_state);
    notifyListeners();
  }
}
