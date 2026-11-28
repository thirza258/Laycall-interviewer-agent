DateTime? _date(Object? value) =>
    value is String ? DateTime.tryParse(value) : null;

int? _int(Object? value) => value is num ? value.toInt() : null;

String? _string(Object? value) => value is String ? value : null;

List<String> _strings(Object? value) => value is List
    ? value
          .whereType<String>()
          .map((item) => item.trim())
          .where((item) => item.isNotEmpty)
          .toList()
    : <String>[];

class HrCandidateProfile {
  const HrCandidateProfile({
    required this.name,
    required this.role,
    required this.level,
    required this.skills,
    required this.background,
  });

  final String name;
  final String role;
  final String level;
  final List<String> skills;
  final String background;

  factory HrCandidateProfile.fromJson(Map<String, dynamic> json) =>
      HrCandidateProfile(
        name: _string(json['name']) ?? 'Alex Morgan',
        role: _string(json['role']) ?? '',
        level: _string(json['level']) ?? 'mid',
        skills: _strings(json['skills']),
        background: _string(json['background']) ?? '',
      );

  Map<String, dynamic> toJson() => {
    'name': name,
    'role': role,
    'level': level,
    'skills': skills,
    'background': background,
  };
}

class HrTurn {
  HrTurn({
    required this.requestId,
    required this.question,
    required this.answer,
    required this.createdAt,
  });

  final String requestId;
  final String question;
  final String answer;
  final DateTime createdAt;

  factory HrTurn.fromJson(Map<String, dynamic> json) => HrTurn(
    requestId: _string(json['request_id']) ?? '',
    question: _string(json['question']) ?? '',
    answer: _string(json['answer']) ?? '',
    createdAt: _date(json['created_at']) ?? DateTime.now(),
  );

  Map<String, dynamic> toJson() => {
    'request_id': requestId,
    'question': question,
    'answer': answer,
    'created_at': createdAt.toIso8601String(),
  };
}

class InterviewerFeedback {
  InterviewerFeedback({
    required this.summary,
    required this.questionQuality,
    required this.followUpQuality,
    required this.strengths,
    required this.improvements,
    required this.coveredSkills,
    required this.suggestedQuestions,
  });

  final String summary;
  final int questionQuality;
  final int followUpQuality;
  final List<String> strengths;
  final List<String> improvements;
  final List<String> coveredSkills;
  final List<String> suggestedQuestions;

  factory InterviewerFeedback.fromJson(Map<String, dynamic> json) =>
      InterviewerFeedback(
        summary: _string(json['summary']) ?? '',
        questionQuality: _int(json['question_quality']) ?? 0,
        followUpQuality: _int(json['follow_up_quality']) ?? 0,
        strengths: _strings(json['strengths']),
        improvements: _strings(json['improvements']),
        coveredSkills: _strings(json['covered_skills']),
        suggestedQuestions: _strings(json['suggested_questions']),
      );

  Map<String, dynamic> toJson() => {
    'summary': summary,
    'question_quality': questionQuality,
    'follow_up_quality': followUpQuality,
    'strengths': strengths,
    'improvements': improvements,
    'covered_skills': coveredSkills,
    'suggested_questions': suggestedQuestions,
  };
}

class HrSession {
  HrSession({
    required this.id,
    required this.profile,
    required this.status,
    required this.turns,
    required this.createdAt,
    required this.maxTurns,
    this.feedback,
  });

  final String id;
  final HrCandidateProfile profile;
  final String status;
  final List<HrTurn> turns;
  final DateTime createdAt;
  final int maxTurns;
  final InterviewerFeedback? feedback;

  bool get isCompleted => status == 'completed';
  bool get isAtLimit => turns.length >= maxTurns;

  factory HrSession.fromJson(Map<String, dynamic> json) => HrSession(
    id: _string(json['id']) ?? '',
    profile: HrCandidateProfile.fromJson(
      (json['profile'] as Map?)?.cast<String, dynamic>() ?? const {},
    ),
    status: _string(json['status']) ?? 'in_progress',
    turns: json['turns'] is List
        ? (json['turns'] as List)
              .whereType<Map>()
              .map((item) => HrTurn.fromJson(item.cast<String, dynamic>()))
              .toList()
        : <HrTurn>[],
    feedback: json['feedback'] is Map
        ? InterviewerFeedback.fromJson(
            (json['feedback'] as Map).cast<String, dynamic>(),
          )
        : null,
    createdAt: _date(json['created_at']) ?? DateTime.now(),
    maxTurns: _int(json['max_turns']) ?? 30,
  );

  Map<String, dynamic> toJson() => {
    'id': id,
    'profile': profile.toJson(),
    'status': status,
    'turns': turns.map((turn) => turn.toJson()).toList(),
    'feedback': feedback?.toJson(),
    'created_at': createdAt.toIso8601String(),
    'max_turns': maxTurns,
  };

  HrSummary toSummary(DateTime updatedAt) => HrSummary(
    id: id,
    candidateName: profile.name,
    role: profile.role,
    status: status,
    turnCount: turns.length,
    createdAt: createdAt,
    updatedAt: updatedAt,
    questionQuality: feedback?.questionQuality,
  );
}

class HrSummary {
  HrSummary({
    required this.id,
    required this.candidateName,
    required this.role,
    required this.status,
    required this.turnCount,
    required this.createdAt,
    required this.updatedAt,
    this.questionQuality,
  });

  final String id;
  final String candidateName;
  final String role;
  final String status;
  final int turnCount;
  final DateTime createdAt;
  final DateTime updatedAt;
  final int? questionQuality;

  bool get isCompleted => status == 'completed';

  factory HrSummary.fromJson(Map<String, dynamic> json) => HrSummary(
    id: _string(json['id']) ?? '',
    candidateName: _string(json['candidate_name']) ?? 'AI candidate',
    role: _string(json['role']) ?? '',
    status: _string(json['status']) ?? 'in_progress',
    turnCount: _int(json['turn_count']) ?? 0,
    createdAt: _date(json['created_at']) ?? DateTime.now(),
    updatedAt: _date(json['updated_at']) ?? DateTime.now(),
    questionQuality: _int(json['question_quality']),
  );

  Map<String, dynamic> toJson() => {
    'id': id,
    'candidate_name': candidateName,
    'role': role,
    'status': status,
    'turn_count': turnCount,
    'created_at': createdAt.toIso8601String(),
    'updated_at': updatedAt.toIso8601String(),
    'question_quality': questionQuality,
  };
}

/// Draft question and the idempotency key used for a pending HR turn.
///
/// Reusing [requestId] and [expectedTurnCount] after a timeout lets the server
/// return the already-saved turn rather than asking the candidate twice.
class HrDraft {
  HrDraft({
    this.text = '',
    this.requestId,
    this.expectedTurnCount,
    this.requestQuestion,
  });

  String text;
  String? requestId;
  int? expectedTurnCount;
  String? requestQuestion;

  bool get isPendingRequest => requestId != null && expectedTurnCount != null;

  void clearPending() {
    requestId = null;
    expectedTurnCount = null;
    requestQuestion = null;
  }

  factory HrDraft.fromJson(Map<String, dynamic> json) => HrDraft(
    text: _string(json['text']) ?? '',
    requestId: _string(json['request_id']),
    expectedTurnCount: _int(json['expected_turn_count']),
    requestQuestion: _string(json['request_question']),
  );

  Map<String, dynamic> toJson() => {
    'text': text,
    'request_id': requestId,
    'expected_turn_count': expectedTurnCount,
    'request_question': requestQuestion,
  };
}
