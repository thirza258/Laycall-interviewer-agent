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

class InterviewDto {
  InterviewDto({
    required this.id,
    required this.status,
    required this.createdAt,
  });

  final int id;
  final String status;
  final DateTime createdAt;

  factory InterviewDto.fromJson(Map<String, dynamic> json) => InterviewDto(
    id: _int(json['id']) ?? 0,
    status: _string(json['status']) ?? 'pending',
    createdAt: _date(json['created_at']) ?? DateTime.now(),
  );
}

class ResumeUploadResult {
  ResumeUploadResult({
    required this.message,
    required this.questionsGenerated,
    this.generationError,
  });

  final String message;
  final int questionsGenerated;
  final String? generationError;

  factory ResumeUploadResult.fromJson(Map<String, dynamic> json) =>
      ResumeUploadResult(
        message: _string(json['message']) ?? 'Resume uploaded successfully.',
        questionsGenerated: _int(json['questions_generated']) ?? 0,
        generationError: _string(json['generation_error']),
      );
}

class QuestionDto {
  QuestionDto({required this.questionId, required this.question});

  final int questionId;
  final String question;

  factory QuestionDto.fromJson(Map<String, dynamic> json) => QuestionDto(
    questionId: _int(json['question_id']) ?? 0,
    question: _string(json['question']) ?? '',
  );

  Map<String, dynamic> toJson() => {
    'question_id': questionId,
    'question': question,
  };
}

class AnswerDto {
  AnswerDto({
    required this.id,
    required this.questionId,
    required this.answer,
    required this.createdAt,
  });

  final int id;
  final int questionId;
  final String answer;
  final DateTime createdAt;

  factory AnswerDto.fromJson(Map<String, dynamic> json) => AnswerDto(
    id: _int(json['id']) ?? 0,
    questionId: _int(json['question_id']) ?? 0,
    answer: _string(json['answer']) ?? '',
    createdAt: _date(json['created_at']) ?? DateTime.now(),
  );

  Map<String, dynamic> toJson() => {
    'id': id,
    'question_id': questionId,
    'answer': answer,
    'created_at': createdAt.toIso8601String(),
  };
}

class AnswerEvaluation {
  AnswerEvaluation({
    this.technicalScore,
    this.communicationScore,
    this.feedback,
  });

  final int? technicalScore;
  final int? communicationScore;
  final String? feedback;

  factory AnswerEvaluation.fromJson(Map<String, dynamic> json) =>
      AnswerEvaluation(
        technicalScore: _int(json['technical_score']),
        communicationScore: _int(json['communication_score']),
        feedback: _string(json['feedback']),
      );

  Map<String, dynamic> toJson() => {
    'technical_score': technicalScore,
    'communication_score': communicationScore,
    'feedback': feedback,
  };
}

class InterviewTurn {
  InterviewTurn({
    required this.question,
    required this.answer,
    required this.evaluation,
    required this.answeredAt,
  });

  final QuestionDto question;
  final String answer;
  final AnswerEvaluation evaluation;
  final DateTime answeredAt;

  factory InterviewTurn.fromJson(Map<String, dynamic> json) => InterviewTurn(
    question: QuestionDto.fromJson(
      (json['question'] as Map?)?.cast<String, dynamic>() ?? const {},
    ),
    answer: _string(json['answer']) ?? '',
    evaluation: AnswerEvaluation.fromJson(
      (json['evaluation'] as Map?)?.cast<String, dynamic>() ?? const {},
    ),
    answeredAt: _date(json['answered_at']) ?? DateTime.now(),
  );

  Map<String, dynamic> toJson() => {
    'question': question.toJson(),
    'answer': answer,
    'evaluation': evaluation.toJson(),
    'answered_at': answeredAt.toIso8601String(),
  };
}

class InterviewResults {
  InterviewResults({
    required this.interviewId,
    required this.status,
    this.overallScore,
    this.technicalScore,
    this.communicationScore,
    this.strengths = const [],
    this.weaknesses = const [],
    this.recommendations = const [],
    this.completedAt,
  });

  final int interviewId;
  final String status;
  final int? overallScore;
  final int? technicalScore;
  final int? communicationScore;
  final List<String> strengths;
  final List<String> weaknesses;
  final List<String> recommendations;
  final DateTime? completedAt;

  bool get isCompleted => status == 'completed';
  bool get hasReport => overallScore != null;

  factory InterviewResults.fromJson(Map<String, dynamic> json) =>
      InterviewResults(
        interviewId: _int(json['interview_id']) ?? 0,
        status: _string(json['status']) ?? 'pending',
        overallScore: _int(json['overall_score']),
        technicalScore: _int(json['technical_score']),
        communicationScore: _int(json['communication_score']),
        strengths: _strings(json['strengths']),
        weaknesses: _strings(json['weaknesses']),
        recommendations: _strings(json['recommendations']),
        completedAt: _date(json['completed_at']),
      );

  Map<String, dynamic> toJson() => {
    'interview_id': interviewId,
    'status': status,
    'overall_score': overallScore,
    'technical_score': technicalScore,
    'communication_score': communicationScore,
    'strengths': strengths,
    'weaknesses': weaknesses,
    'recommendations': recommendations,
    'completed_at': completedAt?.toIso8601String(),
  };
}

/// Locally persisted mock-interview state.
///
/// The backend remains authoritative. This cache lets the app restore a
/// session, an in-flight evaluation or an unsent draft after process death.
class MockInterviewSession {
  MockInterviewSession({
    required this.id,
    required this.role,
    required this.jobDescription,
    required this.resumeName,
    required this.questionCount,
    required this.answeredCount,
    required this.status,
    required this.createdAt,
    required this.updatedAt,
    this.currentQuestion,
    this.pendingAnswer,
    this.lastEvaluation,
    this.lastAnswer,
    this.draftAnswer = '',
    this.draftQuestionId,
    this.noMoreQuestions = false,
    this.notice,
    this.results,
    List<InterviewTurn>? turns,
  }) : turns = turns ?? [];

  final int id;
  final String role;
  final String jobDescription;
  final String resumeName;
  int questionCount;
  int answeredCount;
  String status;
  final DateTime createdAt;
  DateTime updatedAt;
  QuestionDto? currentQuestion;
  AnswerDto? pendingAnswer;
  AnswerEvaluation? lastEvaluation;
  String? lastAnswer;
  String draftAnswer;
  int? draftQuestionId;
  bool noMoreQuestions;
  String? notice;
  InterviewResults? results;
  final List<InterviewTurn> turns;

  bool get hasOpenQuestion =>
      currentQuestion != null &&
      pendingAnswer == null &&
      lastEvaluation == null;

  bool get awaitingEvaluation => pendingAnswer != null;

  bool get canAdvance =>
      currentQuestion == null ||
      (lastEvaluation != null && pendingAnswer == null);

  double? get progress {
    if (questionCount <= 0) return null;
    return (answeredCount / questionCount).clamp(0.0, 1.0).toDouble();
  }

  InterviewSummary toSummary() => InterviewSummary(
    id: id,
    role: role,
    status: status,
    questionCount: questionCount,
    answeredCount: answeredCount,
    createdAt: createdAt,
    updatedAt: updatedAt,
    overallScore: results?.overallScore,
  );

  factory MockInterviewSession.fromJson(Map<String, dynamic> json) {
    final current = json['current_question'];
    final pending = json['pending_answer'];
    final evaluation = json['last_evaluation'];
    final results = json['results'];
    final rawTurns = json['turns'];
    return MockInterviewSession(
      id: _int(json['id']) ?? 0,
      role: _string(json['role']) ?? 'Interview practice',
      jobDescription: _string(json['job_description']) ?? '',
      resumeName: _string(json['resume_name']) ?? '',
      questionCount: _int(json['question_count']) ?? 0,
      answeredCount: _int(json['answered_count']) ?? 0,
      status: _string(json['status']) ?? 'pending',
      createdAt: _date(json['created_at']) ?? DateTime.now(),
      updatedAt: _date(json['updated_at']) ?? DateTime.now(),
      currentQuestion: current is Map
          ? QuestionDto.fromJson(current.cast<String, dynamic>())
          : null,
      pendingAnswer: pending is Map
          ? AnswerDto.fromJson(pending.cast<String, dynamic>())
          : null,
      lastEvaluation: evaluation is Map
          ? AnswerEvaluation.fromJson(evaluation.cast<String, dynamic>())
          : null,
      lastAnswer: _string(json['last_answer']),
      draftAnswer: _string(json['draft_answer']) ?? '',
      draftQuestionId: _int(json['draft_question_id']),
      noMoreQuestions: json['no_more_questions'] == true,
      notice: _string(json['notice']),
      results: results is Map
          ? InterviewResults.fromJson(results.cast<String, dynamic>())
          : null,
      turns: rawTurns is List
          ? rawTurns
                .whereType<Map>()
                .map(
                  (item) =>
                      InterviewTurn.fromJson(item.cast<String, dynamic>()),
                )
                .toList()
          : <InterviewTurn>[],
    );
  }

  Map<String, dynamic> toJson() => {
    'id': id,
    'role': role,
    'job_description': jobDescription,
    'resume_name': resumeName,
    'question_count': questionCount,
    'answered_count': answeredCount,
    'status': status,
    'created_at': createdAt.toIso8601String(),
    'updated_at': updatedAt.toIso8601String(),
    'current_question': currentQuestion?.toJson(),
    'pending_answer': pendingAnswer?.toJson(),
    'last_evaluation': lastEvaluation?.toJson(),
    'last_answer': lastAnswer,
    'draft_answer': draftAnswer,
    'draft_question_id': draftQuestionId,
    'no_more_questions': noMoreQuestions,
    'notice': notice,
    'results': results?.toJson(),
    'turns': turns.map((turn) => turn.toJson()).toList(),
  };
}

class InterviewSummary {
  InterviewSummary({
    required this.id,
    required this.role,
    required this.status,
    required this.questionCount,
    required this.answeredCount,
    required this.createdAt,
    required this.updatedAt,
    this.overallScore,
  });

  final int id;
  final String role;
  final String status;
  final int questionCount;
  final int answeredCount;
  final DateTime createdAt;
  final DateTime updatedAt;
  final int? overallScore;

  bool get isCompleted => status == 'completed';

  factory InterviewSummary.fromJson(Map<String, dynamic> json) =>
      InterviewSummary(
        id: _int(json['id']) ?? 0,
        role: _string(json['role']) ?? 'Interview practice',
        status: _string(json['status']) ?? 'pending',
        questionCount: _int(json['question_count']) ?? 0,
        answeredCount: _int(json['answered_count']) ?? 0,
        createdAt: _date(json['created_at']) ?? DateTime.now(),
        updatedAt: _date(json['updated_at']) ?? DateTime.now(),
        overallScore: _int(json['overall_score']),
      );

  Map<String, dynamic> toJson() => {
    'id': id,
    'role': role,
    'status': status,
    'question_count': questionCount,
    'answered_count': answeredCount,
    'created_at': createdAt.toIso8601String(),
    'updated_at': updatedAt.toIso8601String(),
    'overall_score': overallScore,
  };
}
