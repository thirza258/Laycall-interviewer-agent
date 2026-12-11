class LearningState {
  LearningState({
    Set<String>? completedLessons,
    Set<String>? bookmarkedCourses,
    Map<String, String>? notes,
    Map<String, String>? practiceAnswers,
  }) : completedLessons = completedLessons ?? <String>{},
       bookmarkedCourses = bookmarkedCourses ?? <String>{},
       notes = notes ?? <String, String>{},
       practiceAnswers = practiceAnswers ?? <String, String>{};

  final Set<String> completedLessons;
  final Set<String> bookmarkedCourses;
  final Map<String, String> notes;
  final Map<String, String> practiceAnswers;

  factory LearningState.fromJson(Map<String, dynamic> json) {
    final completed = json['completed_lessons'];
    final bookmarked = json['bookmarked_courses'];
    final rawNotes = json['notes'];
    final rawAnswers = json['practice_answers'];
    return LearningState(
      completedLessons: completed is List
          ? completed.whereType<String>().toSet()
          : <String>{},
      bookmarkedCourses: bookmarked is List
          ? bookmarked.whereType<String>().toSet()
          : <String>{},
      notes: rawNotes is Map
          ? rawNotes.map(
              (key, value) => MapEntry(key.toString(), value.toString()),
            )
          : <String, String>{},
      practiceAnswers: rawAnswers is Map
          ? rawAnswers.map(
              (key, value) => MapEntry(key.toString(), value.toString()),
            )
          : <String, String>{},
    );
  }

  Map<String, dynamic> toJson() => {
    'completed_lessons': completedLessons.toList()..sort(),
    'bookmarked_courses': bookmarkedCourses.toList()..sort(),
    'notes': notes,
    'practice_answers': practiceAnswers,
  };
}
